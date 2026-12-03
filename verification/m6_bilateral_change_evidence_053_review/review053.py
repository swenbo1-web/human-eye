"""Recheck the ordinary 053 messages against the pinned files and native skin triangles."""
import argparse
import hashlib
import json
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_center_nose_balance_051_review"))
from review051 import digest, read, same_native_bytes, wire
from review048 import FrontSurface


RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053")
REG = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048")
PIN = "9e16e346114f3e0370dfb2ba0cafd45c7d9b41d98f22f40b0bc471c090ea32d2"
PRODUCT = "31328f50b13f30ff464726351d26d045155843db"
PAIRS = {"balanced": "base_to_balanced", "same": "balanced_to_balanced",
         "light_over_subtle": "subtle_to_light"}
REJECTIONS = {"foreground": "historical_live_reopen_does_not_match_pinned_draft",
              "wrong_layer": "native_registered_skin_material_mismatch",
              "wrong_source": "historical_native_endpoint_provenance_unverified"}


def inventory():
    assert digest(RAW / "RAW_INVENTORY.json") == PIN
    manifest = read(RAW / "RAW_INVENTORY.json")
    rows = manifest["files"]
    assert len({r["relative"] for r in rows}) == len(rows) == manifest["entries"] == 916
    for r in rows:
        path = (RAW / r["relative"]).resolve()
        assert path.is_relative_to(RAW.resolve())
        assert path.stat().st_size == r["bytes"] and digest(path) == r["sha256"], path
    assert sum(r["bytes"] for r in rows) == manifest["file_bytes"] == 380148514
    return {"files": len(rows), "bytes": manifest["file_bytes"], "sha256": PIN}


def source_files():
    bundle = RAW / "candidate_31328f50"
    src = bundle / "src"
    product = read(bundle / "PRODUCT.json")["product"]
    assert product["commit"] == PRODUCT
    rows = subprocess.check_output(["git", "ls-tree", "-rz", PRODUCT]).split(b"\0")
    entries = {}
    for row in filter(None, rows):
        meta, name = row.split(b"\t", 1)
        entries[name.decode()] = meta.split()[-1].decode()
    count = 0
    for path in src.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            git_id = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            assert entries[path.relative_to(src).as_posix()] == git_id, path
            count += 1
    identity = product["identity"]
    for f in identity["source_files"]:
        assert digest(src / f["path"]) == f["sha256"]
    assert identity["source_sha256"] == "2e2da9a8fed163b807ca1402f7135bba66e1273153daf186780289cbd7d5578d"
    return {"product_commit": PRODUCT, "archive_files_matched_to_git":count,
            "reported_module_count":product["module_count"], "source_identity":identity["source_sha256"]}


def registration():
    points = read(REG / "registration/BASE_POINTS.json")
    side_masks = [np.array([[p["status"] == "measured" for p in row] for row in points[s]])
                  for s in ("reference", "target")]
    visible = side_masks[0] & side_masks[1]
    mask = visible & visible[:, :1] & visible[:, -1:]
    assert mask.shape == (13, 29) and visible.sum() == 286 and mask.sum() == 251
    data = read(REG / "registration/BASELINE_BINDING.json")
    variants = read(REG / "registration/DETAIL.json")["corner_variants"]
    pixels = np.array([v["pixels"] for v in variants] +
                      [v["pixel"] for v in data["registered_reference_center_sag_25_shift_samples"]])
    camera = read(REG / "INPUTS.json")["registered_front_camera"]
    matrix, size = np.array(camera["world_camera"]), np.array(camera["resolution"])
    scale = camera["scale"] / size[0]
    locations = matrix[:3, 3] + ((pixels - size / 2) * [scale, -scale]) @ matrix[:3, :2].T
    assert locations.shape == (281, 3)
    return mask, data["yz_world"], pixels, locations[:, 1:]


class Native:
    def __init__(self, path, directions):
        with np.load(path) as src:
            self.xyz, self.faces = src["world"], src["triangles"]
            self.polygons, self.slots = src["polygons"], src["material_slots"]
        axes = {"front": np.eye(3)}
        for side, direction in directions.items():
            forward = np.asarray(direction) / np.linalg.norm(direction)
            right = np.cross([0., 0., 1.], forward)
            right /= np.linalg.norm(right)
            axes[side] = np.column_stack((forward, right, np.cross(forward, right)))
        self.axes = axes
        self.views = {k: FrontSurface(self.xyz @ axis, self.faces) for k, axis in axes.items()}

    @lru_cache(maxsize=20000)
    def depth(self, view, y, z):
        return self.views[view].depth(y, z)

    def height(self, center, u, v, sign):
        y, z = center
        z += v / 1000
        near = self.depth("front", y - sign * .0035, z)
        far = self.depth("front", y + sign * .0035, z)
        return 1000 * (self.depth("front", y + sign * u / 1000, z) - near - (far-near)*(u+3.5)/7)

    def witness(self, row, side):
        face = row["source_triangle"]
        assert self.faces[face].tolist() == row["source_vertices"]
        assert self.polygons[face] == row["source_polygon"] and self.slots[face] == row["material_slot"]
        weight = np.asarray(row["barycentric"])
        assert min(weight) >= -1e-7 and abs(weight.sum() - 1) < 1e-8
        point = weight @ self.xyz[self.faces[face]]
        np.testing.assert_allclose(point, row["world"], rtol=0, atol=1e-8)
        for view in ("front", side):
            x, y, z = point @ self.axes[view]
            assert abs(self.depth(view, y, z) - x) < .00002, (view, face)


def registered_pair(leaf, change, oracle_case, setup):
    mask, centers, pixels, locations = setup
    binding = change["binding"]
    directions = read(leaf / "OPPOSITE_EYE_DOSSIER.json")["angle_world"]
    n = []
    for role, file in (("before", "comparative.blend"), ("current", "native/input.blend")):
        arrays = leaf / f"profile_endpoints/{role}.npz"
        assert digest(leaf / file) == binding[f"{role}_file_sha256"]
        assert digest(arrays) == binding[f"{role}_native_sha256"]
        n.append(Native(arrays, directions))
    assert binding["read_only"] and not change["writes"] and not change["requests_further_edit"]
    patch = change["patch"]
    assert patch["reason"] == "insufficient_common_coverage" and patch["status"] == "unknown"
    assert patch["minimum_fraction"] == .8 and patch["numeric_resolution_mm"] == .008
    for key, val in (("valid", 251), ("missing_same_layer_or_visibility", 91),
                     ("missing_same_row_endpoints", 35), ("total", 377)):
        assert patch["common"][key] == val
    directory = RAW / "audit/independent_nominal_001"
    recorded = read(directory / "RESULT.json")["checks"][oracle_case]
    assert np.array_equal(mask, recorded["nominal_mask"])
    variants = read(directory / (oracle_case.upper() + "_VARIANTS.json"))
    nominal = {}
    for i, j in np.argwhere(mask):
        u, v = (j-14)*.25, (i-6)*.25
        target = [g.height(centers["target"], u, v, 1) for g in n]
        ref = [g.height(centers["reference"], u, v, -1) for g in n]
        assert abs(ref[0]-ref[1]) < 1e-7
        nominal[(u,v)] = abs(target[0]-ref[0]) - abs(target[1]-ref[1])
    values = np.array(list(nominal.values()))
    counts = tuple(int(a.sum()) for a in (values > .008, values < -.008, abs(values) <= .008))
    assert counts == tuple(patch["nominal"][k] for k in ("closer", "farther", "within_numeric_resolution"))
    interior = [k for k in nominal if abs(k[0]) < 3.5 and k != (0,0)]
    worst = min(interior, key=nominal.get)
    evidence = {}
    for key, rep in change["representatives"].items():
        if key == "largest_nominal_decline" and nominal[worst] >= -.008:
            assert rep["status"] == "no_decline_above_numeric_resolution"
            continue
        u,v = (0.,0.) if key == "center" else worst
        assert (u,v) == (rep["toward_temple_mm"], rep["up_mm"])
        assert abs(nominal[(u,v)]-rep["nominal"]["change_toward_reference_mm"]) < 5e-5
        for side, refs in rep["source"].items():
            surfaces = n if side == "reference_at_both_endpoints" else [n[int(side == "current_target")]]
            for g in surfaces:
                for row in refs.values():
                    g.witness(row, "reference" if side == "reference_at_both_endpoints" else "target")
        h0,h1 = [g.height(centers["target"], u, v, 1) for g in n]
        ref = np.array([n[0].height(loc, u,v,-1) for loc in locations])
        ref1 = np.array([n[1].height(loc, u,v,-1) for loc in locations])
        np.testing.assert_allclose(ref1, ref, rtol=0, atol=1e-7)
        gain = abs(h0-ref) - abs(h1-ref)
        trace = variants["center" if key == "center" else "noncenter"]
        assert [r["variant_index"] for r in trace] == list(range(281))
        np.testing.assert_allclose([r["pixel_center"] for r in trace], pixels, rtol=0, atol=1e-8)
        np.testing.assert_allclose([r["signed_improvement_mm"] for r in trace], gain, rtol=0, atol=5e-5)
        # Reconstruct every opposite-side witness on the original skin and retest both views.
        for record in trace:
            assert record["status"] == "measured"
            for raw in record["reference"]["evidence"]:
                row = {"source_" + field: raw["native_" + field] for field in ("triangle","polygon","vertices")}
                row.update({f: raw[f] for f in ("material_slot", "world", "barycentric")})
                for g in n:
                    g.witness(row, "reference")
        p = rep["perturbations"]
        assert p["total"] == p["tested"] == p["qualified"] == 281
        assert p["numeric_change_error_mm"] == .016
        limits = np.array([gain.min(), gain.max()])
        np.testing.assert_allclose(limits, p["raw_sampled_change_mm"], atol=5e-5, rtol=0)
        np.testing.assert_allclose(limits + [-.016,.016], p["with_numeric_error_mm"], atol=5e-5, rtol=0)
        indices = {}
        for role, witness in p.items():
            if not role.endswith("_witness"):
                continue
            index = witness["variant_index"]
            assert abs(gain[index] - witness["change_toward_reference_mm"]) < 5e-5
            for g in n:
                for row in witness["reference_at_both_endpoints"].values():
                    g.witness(row, "reference")
            indices[role] = index
        if p["status"] == "alignment_sensitive":
            assert gain[indices["closer_witness"]] > .016 and gain[indices["farther_witness"]] < -.016
        elif key == "center" and leaf.name != "same":
            assert p["status"] == "stable_closer" and limits[0] > .016
        else:
            assert leaf.name == "same" and np.all(gain == 0)
        evidence[key] = {"position_temple_up_mm":[float(u),float(v)], "nominal_toward_reference_mm":nominal[(u,v)],
                         "registered_changes_mm": limits.tolist(), "qualified": len(trace),
                         "status": p["status"], "native_witness_indices": indices}
    return {"before":binding["before_stage"], "current":binding["current_stage"],
            "comparable":len(values), "nominal_counts":list(counts), "evidence":evidence}


def ordinary():
    setup = registration()
    output = {}
    baseline = {}
    for case in ("base", "light", "balanced"):
        leaf = RAW / "ordinary/baseline_001" / case
        calls = wire(leaf / "production")
        default = read(leaf / "ORDINARY_OLD_BILATERAL.json")
        assert any(q.get("arguments") == default["args"] and b == default["body"]
                   for q,b,_,_ in calls.values())
        baseline[case] = default["body"]["opposite_eye_comparison"]
    assert baseline["balanced"]["reason"] == "opposite_eye_reference_not_registered"
    assert all(baseline[k]["section"]["status"] == "measured" for k in ("base","light"))
    for name in (*PAIRS, *REJECTIONS):
        leaf = RAW / "ordinary/candidate_001" / name
        calls = wire(leaf / "production")
        catalog = calls[2][1]["tools"]
        actual = next(t for t in catalog if t["name"] == "human_eye_local_refine")
        local = read(leaf / "READONLY_CALLER_PRODUCTION.json")
        assert len(catalog) == 7 and len(local) == 1 and "description" not in local[0]
        assert "opposite_eye_change" in actual["description"]
        assert set(actual["inputSchema"]["properties"]["op"]["enum"]) == {"review","measure","view_preview"}
        source = read(leaf / "CHANGE_EVIDENCE.json")
        (body,clock), = [(b,clk) for q,b,err,clk in calls.values() if q.get("arguments") == source["args"]]
        assert body == source["body"]
        change = body["bilateral_change"]
        allowed = {"review","measure","view_preview"}
        assert all(q["arguments"]["op"] in allowed for q,_,_,_ in calls.values() if "arguments" in q)
        same_native_bytes(leaf/"NATIVE_BEFORE.npz", leaf/"NATIVE_AFTER.npz")
        before, after = (read(leaf / f"READBACK_{when}.json") for when in ("BEFORE","AFTER"))
        assert before["probe"] == after["probe"] and before["scope"] == after["scope"]
        assert before["delivery_files"] == after["delivery_files"] == []
        owner = read(leaf / "OWNER_EXIT.json")
        assert owner["exit_code"] == 0 and owner["process_reaped"] and not owner["released_port"]["any_listener"]
        assert not list((leaf / "delivery").glob("*.blend"))
        if name in PAIRS:
            assert change["status"] == "sampled"
            schema = actual["inputSchema"]["properties"]
            assert source["args"]["reference_ref"] == schema["reference_ref"]["const"]
            assert source["args"]["session_id"] == schema["session_id"]["const"]
            out = registered_pair(leaf,change,PAIRS[name],setup)
            assert change["work"]["ray_box_rows"] <= 8_000_000 and change["work"]["ray_candidate_faces"] <= 100_000
            out.update({"work":change["work"], "capture":change["source_work"], "compute_ns":change["wall_ns"]})
        else:
            assert change["status"] == "unknown" and change["reason"] == REJECTIONS[name]
            assert all(r.get("status") == "unknown" and not r.get("nominal")
                       for r in change.get("representatives",{}).values())
            out = {"unknown_reason":change["reason"]}
        out.update({"response_bytes":clock["rx_bytes"], "round_trip_ns":clock["received_ns"]-clock["start_ns"]})
        if name == "light_over_subtle":
            default = read(leaf / "DEFAULT_BILATERAL.json")["body"]["opposite_eye_comparison"]
            for key in ("section","patch","registration_uncertainty","registration","work"):
                assert default[key] == baseline["light"][key]
        for label, reason in (("WRONG_SESSION","opposite_eye_session_mismatch"),
                              ("MISSING_REFERENCE","opposite_eye_reference_required"),
                              ("WRONG_FILE_REFERENCE","opposite_eye_reference_mismatch_or_expired")):
            path = leaf / f"{label}.json"
            if path.exists():
                control = read(path)
                assert any(q.get("arguments") == control["args"] and b == control["body"]
                           for q,b,_,_ in calls.values())
                assert control["body"]["bilateral_change"]["reason"] == reason
        output[name] = out
        Native.depth.cache_clear()
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    options = parser.parse_args()
    result = {"inventory":inventory(), "source":source_files(), "ordinary":ordinary(),
              "scope":"read-only saved pairs; actual ordinary wire; no model, images or aesthetic judgment"}
    report = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    if options.out:
        options.out.write_text(report + "\n", encoding="utf-8", newline="\n")
    else:
        print(report)
