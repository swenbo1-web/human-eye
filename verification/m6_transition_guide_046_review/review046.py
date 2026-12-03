"""Independently score the sealed 046 Blender readbacks and their actual image replies."""

from base64 import b64decode
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_explicit_strength_044_review"))
from review044 import check_pin, digest, git, packets, read

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046")
IMPL = "d4feaf988b92b6427614dc9b98fdc28a9b8ace81"
PRODUCT = "3522e7331f75543e0914b8f1ea847a48b3ecbb5a"
REFERENCE = "cd05c01ebf05628861e4f1c78097bf121c51d232"
FOLDER = "verification/m6_plugin_refine_transition_guide_046"
PRIVATE = ROOT / "private_scoring/face_frozen_001"
PUBLIC = ROOT / "fixture_face_controlled_002/public"
ARMS = [ROOT / "engineering/controlled_pair_001/A", ROOT / "engineering/controlled_pair_bundle_recovery_001/B"]


def seal():
    evidence = json.loads(git("show", f"{IMPL}:{FOLDER}/EVIDENCE.json"))
    assert git("rev-parse", IMPL + "^").decode().strip() == PRODUCT
    assert git("rev-parse", IMPL + "~3").decode().strip() == evidence["parent"]
    frozen = read(ROOT / "intake/FROZEN.json")
    assert git("rev-parse", evidence["contract"]).decode().strip() == frozen["contract_blob"]
    for entry in evidence["source_files"]:
        assert check_pin(entry).read_bytes() == git("show", f"{IMPL}:{FOLDER}/{entry['relative']}")
    inventory = check_pin(evidence["inventory"])
    assert digest(inventory) == "9c81a2cb696775a1fb3568d265c3234db93eceabdcbe38fe4fd8d2f2ddc94b86"
    entries = read(inventory)
    files = set()
    for entry in entries["files"]:
        path = check_pin(entry).resolve()
        assert path == (ROOT / entry["relative"]).resolve() and path.is_relative_to(ROOT.resolve()) and path not in files
        files.add(path)
    assert len(files) == entries["entries"] == 1613
    assert sum(item["bytes"] for item in entries["files"]) == entries["file_bytes"] == 264105329
    for entry in evidence["primary_evidence"].values():
        assert check_pin(entry).resolve() in files
    for key in ("method", "main_public", "score"):
        check_pin(frozen["locked"][key])
    method = read(check_pin(frozen["locked"]["method"]))
    assert method["A"] == REFERENCE and method["paired_order"] == ["A", "B"] and method["models"] == 0
    assert method["maximum_total_dose_gap_mm"] == .006 and method["pose_tolerance_mm"] == .105
    assert "Yanyite" in frozen["independent_family"] and "insufficient" in frozen["independent_family"]
    return {"files": len(files), "bytes": entries["file_bytes"], "inventory_sha256": digest(inventory)}


def fraction_above(triple, limit):
    """Area fraction above a scalar affine threshold, by similar triangles."""
    low, mid, high = sorted(triple)
    if high <= limit:
        return 0.0
    if low >= limit:
        return 1.0
    if limit < mid:
        return 1.0 - (limit - low) ** 2 / ((mid - low) * (high - low))
    return (high - limit) ** 2 / ((high - low) * (high - mid))


def excess_area(residual, areas, limit):
    fractions = [fraction_above(z, limit) + fraction_above(-z, limit) for z in residual]
    return float(areas @ fractions)


def read_arm(arm, before):
    direct = read(arm / "RESULT.json")
    assert direct["product"]["commit"] == (REFERENCE if arm == ARMS[0] else PRODUCT)
    saved = read(arm / "cold_saved/NATIVE_REOPEN.json")
    base = read(arm / "cold_base/NATIVE_REOPEN.json")
    assert saved["pid"] != base["pid"] and check_pin(saved["input"]) == check_pin(direct["delivery"])
    turn = saved["key_exercise"]
    assert [turn[k] for k in ("reopened_initial_value", "disabled_value_used", "restored_value")] == [1, 0, 1]
    assert turn["restored_geometry_exact"] and turn["zero_weight_geometry_sha256"] == base["evaluated_geometry_sha256"]
    with np.load(arm / "cold_saved/NATIVE.npz") as arrays, np.load(arm / "NATIVE_TRIAL.npz") as trial:
        for key in ("world", "local", "triangles", "matrix"):
            assert np.array_equal(trial[key], arrays[key])
        assert np.array_equal(before["local"], arrays["shape_key_0"])
        assert np.array_equal(arrays["local"], arrays["shape_key_1"])
        world = arrays["world"].copy()
    with np.load(arm / "cold_base/NATIVE.npz") as raw:
        assert all(np.array_equal(raw[k], before[k]) for k in ("world", "local", "matrix", "triangles"))

    images = []
    calls = 0
    checks = None
    for folder in ("ordinary", "ordinary_reopen"):
        for tx, rx in zip(packets(arm / folder / "TX.jsonl"), packets(arm / folder / "RX.jsonl"), strict=True):
            assert tx["id"] == rx["id"] and "result" in rx
            calls += 1
            args = tx.get("params", {}).get("arguments", {})
            parts = rx["result"].get("content", [])
            if args.get("op") == "review":
                checks = json.loads(parts[0]["text"])["checks"]
            images.extend(sha256(b64decode(part["data"], validate=True)).hexdigest() for part in parts if part["type"] == "image")
    assert calls == 13 and len(images) == 6
    assert Counter(images) == Counter(digest(path) for path in (arm / "photos").glob("*.png"))
    assert checks["status"] == "pass" and not any(checks["hard_position_changes"].values()) and not checks["outside_support_changes"]
    contacts = checks["contact_and_face_orientation"]
    assert contacts["flips"]["fail_count"] == contacts["flips"]["unknown_count"] == 0
    assert contacts["contacts"]["completed"] and all(contacts["contacts"][k] == 0 for k in (
        "new_penetration_count", "new_boundary_touch_count", "unknown_pair_count"))
    return world, {"requests": calls, "images": len(images), "saved_sha256": direct["delivery"]["sha256"],
                   "fixed_max_corner_normal_deg": checks["max_evaluated_normal_delta_deg_on_fixed_positions"],
                   "full_seconds": direct["wall_ns"] / 1e9}


def score(spec, freeze, truth, before, states):
    mesh = truth["triangles"]
    seeds = np.asarray(spec["score_seed_face_ids"])
    mark_faces = [m["triangle"] for m in spec["marks"]]
    mark_points = np.unique(mesh[mark_faces])
    guide = np.asarray(read(PUBLIC / "TRANSITION_GUIDE.json")["vertices"])
    excluded = np.unique(mesh[mark_faces + spec["guide_face_ids"]])
    faces = seeds[~np.isin(mesh[seeds], excluded).any(axis=1)]
    assert np.array_equal(np.sort(faces), freeze["domain"]["face_ids"])
    triangles = mesh[faces]
    vertices = np.unique(triangles)
    coords = truth["world"][triangles] * 1000
    area = np.linalg.norm(np.cross(coords[:, 1]-coords[:, 0], coords[:, 2]-coords[:, 0]), axis=1) / 2
    assert len(faces) == 206 and len(vertices) == 140 and len(guide) == 12
    assert np.array_equal(states["A"][mark_points], states["B"][mark_points])
    assert np.array_equal(states["B"][guide], before["world"][guide])
    normal = np.all(truth["world"] == before["world"], axis=1)
    fixed = np.array(spec["fixed_vertices"])
    summaries, face_means = {}, {}
    for name, world in {"before": before["world"], **states}.items():
        error = (world - truth["world"]) * 1000
        assert np.all(error[:, :2] == 0)  # Allows exact linear threshold areas for this particular fixture.
        z = error[triangles, 2]
        # An equal-weight three-midpoint quadrature integrates a quadratic exactly.
        midpoints = (z + np.roll(z, 1, axis=1)) / 2
        face_means[name] = np.mean(midpoints**2, axis=1)
        rms = float(np.sqrt(np.average(face_means[name], weights=area)))
        dist = np.linalg.norm((world-before["world"]) * 1000, axis=1)
        assert not np.any(dist[fixed])
        above = error[vertices, 2] > freeze["threshold_mm"]
        below = error[vertices, 2] < -freeze["threshold_mm"]
        summaries[name] = {"rms_mm": rms, "excess_mm2": excess_area(z, area, .105),
                           "excess_at_0_108_mm2": excess_area(z, area, .108), "excess_at_0_102_mm2": excess_area(z, area, .102),
                           "overfilled": int(above.sum()), "underfilled": int(below.sum()),
                           "total_mm": float(dist.sum()), "peak_mm": float(dist.max()), "moved": int((dist > 0).sum()),
                           "initially_exact_moved": int((dist[normal] > 0).sum()), "initially_exact_peak_mm": float(dist[normal].max())}
    A, B = summaries["A"], summaries["B"]
    delta = face_means["A"] - face_means["B"]
    bounds = read(PRIVATE / "reopened_pair_001/METRICS.json")["states"]
    for k, actual in (("A", A), ("B", B)):
        published = bounds[k]["surface"]
        assert abs(published["rms_mm"] - actual["rms_mm"]) < 1e-12
        low, high = published["excess_area_bounds_with_metrology_mm2"]
        assert low <= actual["excess_mm2"] <= high
    assert 0 <= A["total_mm"] - B["total_mm"] <= .006 and A["peak_mm"] == B["peak_mm"]
    assert A["underfilled"] == 4 and B["underfilled"] == 0 and A["overfilled"] == 3 and B["overfilled"] == 2
    return {"mm2": float(area.sum()), "faces": len(faces), "vertices": len(vertices), "states": summaries,
            "faces_better": int((delta > 0).sum()), "faces_worse": int((delta < 0).sum()),
            "worse_area_mm2": float(area[delta < 0].sum()), "rms_gain_mm": A["rms_mm"]-B["rms_mm"],
            "excess_gain_mm2": A["excess_mm2"]-B["excess_mm2"],
            "excess_gain_with_prior_uncertainty_mm2": A["excess_at_0_108_mm2"]-B["excess_at_0_102_mm2"]}


def photos(before):
    evidence = read(ROOT / "engineering/EDGE_APPEARANCE.json")["views"]
    guide = before["world"][read(PUBLIC / "TRANSITION_GUIDE.json")["vertices"]]
    cameras = [read(arm / "STAGE.json")["active_target"]["target_evidence"]["cameras"] for arm in ARMS]
    assert cameras[0] == cameras[1]
    output = {}
    for view in ("target_angle", "portrait"):
        cam = cameras[0][view]
        width, height = cam["full_resolution"]
        transform = np.asarray(cam["world_camera"])
        view_xyz = np.linalg.solve(transform[:3, :3], (guide-transform[:3, 3]).T).T
        scale = float(np.float32(cam["scale"]))
        uv = view_xyz[:, :2] * (np.array([width, -height]) / scale) + np.array([width, height])/2
        if cam["crop"]:
            uv -= cam["crop"][:2]
        assert np.allclose(uv, evidence[view]["guide_projected_pixels"], rtol=0, atol=1e-8)
        def rgb(arm, tag):
            with Image.open(arm / "photos" / f"{view}_{tag}.png") as im:
                return np.asarray(im.convert("RGB"), dtype=np.int16)
        assert np.array_equal(rgb(ARMS[0], "before"), rgb(ARMS[1], "before"))
        difference = np.max(np.abs(rgb(ARMS[0], "preview") - rgb(ARMS[1], "preview")), axis=2)
        radius = width / (scale * 1000)
        low = np.maximum(0, np.floor(uv.min(axis=0) - radius - 1).astype(int))
        high = np.minimum(difference.shape[::-1], np.ceil(uv.max(axis=0) + radius + 1).astype(int))
        y, x = np.mgrid[low[1]:high[1], low[0]:high[0]]
        pixels = np.stack((x + .5, y + .5), axis=2)
        mask = np.zeros(x.shape, dtype=bool)
        for start, end in zip(uv[:-1], uv[1:], strict=True):
            edge = end-start
            factor = np.clip(np.sum((pixels-start)*edge, axis=2) / (edge @ edge), 0, 1)
            mask |= np.linalg.norm(pixels-start-factor[:, :, None]*edge, axis=2) <= radius
        samples = difference[y, x][mask]
        assert len(samples) == evidence[view]["count_band_pixels"] and int(samples.max()) == evidence[view]["A_to_B"]["maximum_channel_levels"]
        output[view] = {"verified_band_pixels": len(samples), "band_max_0_to_255": int(samples.max()),
                        "frame_max_0_to_255": int(difference.max())}
    return output


def main():
    archive = seal()
    freeze = read(PRIVATE / "PRIVATE_SCORE_FREEZE.json")
    spec = read(check_pin(freeze["definition"]))
    for repeat in freeze["same_state_repeats"]:
        first, reopened = [check_pin(pin) for pin in repeat["measurements"]]
        assert first != reopened and digest(first) == digest(reopened)
    with np.load(check_pin(spec["truth"])) as truth, np.load(check_pin(spec["before"])) as before:
        assert np.array_equal(truth["triangles"], before["triangles"]) and spec["units_m"] == 1
        states, costs = {}, {}
        for key, arm in zip(("A", "B"), ARMS, strict=True):
            states[key], costs[key] = read_arm(arm, before)
        metrics = score(spec, freeze, truth, before, states)
        pixels = photos(before)
    controls = read(ROOT / "engineering/controlled_safety_001/RESULT.json")
    assert len(controls["results"]) == 9
    for case, entry in controls["results"].items():
        leaf = check_pin(entry["result"]).parent / case
        name = "REVERTED" if case == "ordinary_revert" else "TRIAL"
        with np.load(leaf / "NATIVE_BEFORE.npz") as initial, np.load(leaf / f"NATIVE_{name}.npz") as end:
            assert set(initial.files) == set(end.files)
            assert all(np.array_equal(initial[key], end[key]) for key in initial.files)
        assert not list((leaf / "delivery").glob("*.blend"))
    result = {"implementation": IMPL, "candidate": PRODUCT, "archive": archive, "geometry": metrics, "photos": pixels,
              "ordinary_files": costs, "unchanged_controls": len(controls["results"]),
              "decision": "single_controlled_face_only", "independent_family_qualified": False,
              "natural_aesthetic_effect_established": False, "scope": "archived readbacks; no new modeling or Blender launches"}
    (HERE / "RESULTS.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                      encoding="utf-8", newline="\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
