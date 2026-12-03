"""Verify the four 050 live states and track the original nasal surface point."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

VERIFY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VERIFY / "m6_opposite_eye_entry_049_review"))
from review049 import check_numeric, row_mask, wire
from review048 import FrontSurface, ROOT as PREVIOUS, digest, read, verify as verify_native


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-LIVE-OPPOSITE-EYE-050")
SAVED = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-ENTRY-049")
PIN = "22ce43eb0eabce28184fbc69fe397fd732288ab1e2b7681a2a9d712b912abe85"
SOURCE = "d11fe82e43726534c150e05902004e1365503bf820dae2950c38f4f83dcd31f8"
STATES = (("base", 7, 0), ("subtle", 10, 1), ("light", 13, 2), ("restored_subtle", 17, 2))


def check_manifest(root):
    manifest = root / "RAW_INVENTORY.json"
    assert digest(manifest) == PIN
    rows = read(manifest)["files"]
    assert len({r["relative"] for r in rows}) == len(rows) == 753
    for row in rows:
        path = (root / row["relative"]).resolve()
        assert path.is_relative_to(root.resolve()) and path.stat().st_size == row["bytes"]
        assert digest(path) == row["sha256"]
    return sum(r["bytes"] for r in rows)


def compare_arrays(a, b, *, require_same_keys=True):
    with np.load(a) as left, np.load(b) as right:
        if require_same_keys:
            assert set(left.files) == set(right.files)
        for key in right.files:
            np.testing.assert_array_equal(left[key], right[key])


def nasal_shape(path, center, offset_mm, oblique):
    # Both profiles run toward the temple. In this registered pose the two
    # directions have opposite signs along Y. Outward in both cases is +X.
    with np.load(path) as arrays:
        world, triangles = arrays["world"], arrays["triangles"]
    surface = FrontSurface(world, triangles)
    result = {}
    for side, sign in (("target", 1), ("reference", -1)):
        y, z = center[side]
        offsets = np.array([-3.5, offset_mm, 3.5])
        ys = y + sign * offsets / 1000
        xs = np.array([surface.depth(pos, z) for pos in ys])
        view = np.asarray(oblique[side], dtype=float)
        view /= np.linalg.norm(view)
        axis = np.cross([0, 0, 1], view)
        axis /= np.linalg.norm(axis)
        basis = np.column_stack((view, axis, np.cross(view, axis)))
        angles = FrontSurface(world @ basis, triangles)
        for x, pos in zip(xs, ys, strict=True):
            point = np.array([x, pos, z]) @ basis
            assert abs(angles.depth(*point[1:]) - point[0]) * 1000 < .02
        chord = np.interp(offset_mm, offsets[[0, 2]], xs[[0, 2]])
        result[side] = {"front_x_mm": float(xs[1] * 1000), "chord_x_mm": float(chord * 1000),
                        "height_mm": float((xs[1] - chord) * 1000)}
    return result


def verify(root, archived, previous):
    byte_count = check_manifest(root)
    truth = verify_native(previous)
    directory = root / "ordinary/candidate_001"
    calls = wire(directory / "production")
    identity = calls[1][1]["_meta"]["human_eye"]
    assert identity["production_mode"] and identity["source_sha256"] == SOURCE
    dossier = read(directory / "OPPOSITE_EYE_DOSSIER.json")
    assert set(dossier["stages"]) == {"base"}
    input_sha = digest(directory / "native/input.blend")
    assert dossier["stages"]["base"]["input_sha256"] == input_sha
    inputs = read(previous / "INPUTS.json")
    centers = read(previous / "registration/BASELINE_BINDING.json")["yz_world"]
    assert inputs["axes"]["outward"] == [1, 0, 0]
    reg = inputs["registration"]
    trials = [c for p, c, _, _ in calls.values() if p.get("arguments", {}).get("op") == "preview"]
    assert [t["strength"] for t in trials] == ["subtle", "light"]
    refs = [t["preview_ref"] for t in trials]
    assert refs[0] != refs[1]
    assert calls[16][1]["restored_selected_preview_ref"] == refs[0]
    assert all(p.get("arguments", {}).get("op") != "commit" for p, _, _, _ in calls.values())
    lock = trials[0]["visible_support"]["fixed_vertices"]
    assert lock == trials[1]["visible_support"]["fixed_vertices"] and len(lock) == 9

    original_file = directory / "states/base/before_read/NATIVE.npz"
    with np.load(original_file) as raw:
        original = raw["world"]
        protected = np.ones(len(original), dtype=bool)
        protected[reg["transition_vertices"]] = False
        protected[lock] = True
        for rows in reg["hard_regions"].values():
            protected[rows] = True
        protected |= original[:, 1] <= inputs["reference_side_motion_only_world_y_cut"]
    original_crest = calls[7][1]["opposite_eye_comparison"]["section"]["target"]["nasal_crest"]
    offset = truth["stages"]["base"]["target"]["outward_peak_lateral_mm"]
    face = original_crest["source"]
    vertices, bary = face["source_vertices"], np.array(face["barycentric"])
    assert abs(bary.sum() - 1) < 1e-10 and np.all(bary >= -1e-10)
    assert set(vertices).isdisjoint(reg["source_vertices"])
    assert len(set(vertices).intersection(lock)) == 1
    result, owner_pids = {}, set()
    for state, index, attempts in STATES:
        stage = "subtle" if state == "restored_subtle" else state
        before = directory / "states" / state / "before_read"
        after = before.with_name("after_read")
        compare_arrays(before / "NATIVE.npz", after / "NATIVE.npz")
        compare_arrays(before / "NORMALS.npz", after / "NORMALS.npz")
        compare_arrays(before / "NATIVE.npz", previous / "native" / stage / "NATIVE.npz", require_same_keys=False)
        a, b = (read(f / "STATE.json") for f in (before, after))
        assert a["scope"] == b["scope"] and a["scope"]["ordinary_attempts"] == attempts
        m, n = a["native"], b["native"]
        assert m["pid"] == n["pid"] and not m["occluder_arrays"] and not m["uncaptured_surface_reasons"]
        assert all(m[k] == n[k] for k in ("frame", "shape_keys", "active_shape_key_index", "shape_keys_relative"))
        assert m["source"]["sha256"] == input_sha and m["frame"] == reg["frame"]
        owner_pids.add(m["pid"])
        params, body, is_error, clock = calls[index]
        used = a["scope"]["preview_ref"]
        expected_ref = {"base": None, "subtle": refs[0], "light": refs[1]}[stage]
        assert used == expected_ref and params["arguments"]["preview_ref"] == body["preview_ref"] == (used or "base")
        assert not is_error and body["read_only"] and not body["writes"] and not body["trial_attempt_consumed"]
        assert "review_ref" not in body
        receipt = body["opposite_eye_comparison"]
        pin = receipt["binding"]
        assert pin["scope_ref"] == a["scope"]["scope_ref"] and pin["preview_ref"] == used and pin["file_sha256"] == input_sha
        assert pin["previous"]["preview_ref"] == (refs[0] if state == "light" else None)
        assert pin["registration_sha256"] == digest(directory / "OPPOSITE_EYE_DOSSIER.json")
        section = receipt["section"]
        error = check_numeric(section, receipt["registration_uncertainty"], truth["stages"][stage])
        row_mask(previous, stage, receipt["patch"])
        for kind, anchor in (("relative_to_original", "base"), ("relative_to_previous", "subtle" if state == "light" else "base")):
            start = truth["stages"][anchor]
            delta = receipt["comparison"][kind]
            assert delta["status"] == "measured" and delta["from"]["preview_ref"] == (refs[0] if anchor == "subtle" else None)
            assert abs(delta["excess_sag_decrease_mm"] - (start["excess_mm"] - section["target_excess_sag_mm"])) < .008
            assert abs(delta["nasal_crest_change_mm"] - (section["target"]["nasal_crest"]["outward_above_own_chord_mm"]
                                                         - start["target"]["outward_peak_mm"])) < .008
        with np.load(before / "NATIVE.npz") as data:
            world = data["world"]
            assert data["triangles"][face["source_triangle"]].tolist() == vertices
            moved = np.any(world != original, axis=1)
            assert moved.sum() == (0 if state == "base" else 57) and not moved[protected].any()
            material_point = bary @ world[vertices]
            material_shift = bary @ (world[vertices] - original[vertices]) * 1000
        local = nasal_shape(before / "NATIVE.npz", centers, offset, dossier["angle_world"])
        if state == "base":
            base_nose = local["target"]
            np.testing.assert_allclose(material_point[1:], np.asarray(centers["target"]) + [offset / 1000, 0],
                                       atol=1e-9, rtol=0)
            assert abs(material_point[0] * 1000 - base_nose["front_x_mm"]) < .00001
        nose = local["target"]
        result[state] = {"excess_mm": section["target_excess_sag_mm"], "nose_peak_mm": section["target"]["nasal_crest"]["outward_above_own_chord_mm"],
                         "duration_s": (clock["received_ns"] - clock["start_ns"]) / 1e9, "rx_bytes": clock["rx_bytes"],
                         "attempts": attempts, "moved": int(moved.sum()), "maximum_native_check_difference_mm": error,
                         "original_crest_material_outward_mm": float(material_shift[0]),
                         "original_crest_material_tangent_mm": float(np.linalg.norm(material_shift[1:])),
                         "fixed_offset_ray_outward_mm": nose["front_x_mm"] - base_nose["front_x_mm"],
                         "fixed_offset_chord_outward_mm": nose["chord_x_mm"] - base_nose["chord_x_mm"],
                         "fixed_offset_target_height_mm": nose["height_mm"],
                         "nominal_mirrored_reference_height_mm": local["reference"]["height_mm"]}
    assert len(owner_pids) == 1
    for file in ("NATIVE.npz", "NORMALS.npz"):
        compare_arrays(directory / f"states/subtle/after_read/{file}", directory / f"states/restored_subtle/after_read/{file}")
    old_keys, restored_keys = (read(directory / "states" / stage / "after_read/NATIVE.json")
                               for stage in ("subtle", "restored_subtle"))
    assert all(old_keys[k] == restored_keys[k] for k in ("shape_keys", "active_shape_key_index", "shape_keys_relative"))
    for idx, reason in ((14, "opposite_eye_live_scope_or_preview_expired"), (15, "opposite_eye_session_mismatch"),
                        (18, "opposite_eye_live_scope_or_preview_expired")):
        _, body, failed, _ = calls[idx]
        assert failed and body["status"] == "unknown" and body["opposite_eye_comparison"]["reason"] == reason
        assert "target_excess_sag_mm" not in body["opposite_eye_comparison"].get("section", {})
    assert calls[4][0]["arguments"]["region_ref"]["source_triangle_indices"] == [16730]
    assert calls[4][2] and not calls[4][1]["host_mutation_started"]
    baseline = wire(root / "ordinary/baseline_003/production")
    assert baseline[7][1]["status"] == "reviewed"
    assert baseline[8][1]["opposite_eye_comparison"]["reason"] == "opposite_eye_reference_not_registered"
    fg = root / "ordinary/foreground_001"
    witness = read(fg / "PHYSICAL_WITNESS.json")
    initial, with_panel = witness["initial"], witness["with_foreground"]
    assert initial["reference"]["object"] != with_panel["reference"]["object"]
    assert initial["target"]["object"] == with_panel["target"]["object"] and with_panel["reference"]["hit"]
    refused = wire(fg / "production")[7]
    assert refused[2] and refused[1]["opposite_eye_comparison"]["reason"] == "local_refine_external_edit_reobserve_or_revert"
    slot = root / "ordinary/saved_049_001/light"
    actual = wire(slot / "production")[3][1]["opposite_eye_comparison"]
    old = wire(archived / "ordinary/candidate_001/light/production")[5][1]["opposite_eye_comparison"]
    for key in ("section", "patch", "registration", "registration_uncertainty"):
        assert actual[key] == old[key]
    default = wire(slot / "unregistered")
    assert not default[3][2] and default[3][1]["status"] == "reviewed" and not default[4][2]
    for p in (directory, slot, fg, root / "ordinary/baseline_003"):
        close = read(p / "OWNER_EXIT.json")
        assert close["exit_code"] == 0 and close["process_reaped"] and close["released_port"]["rows"] == []
    snapshots = list((directory / "delivery").rglob("*.blend"))
    assert len(snapshots) == 1 and snapshots[0].parts[-2:] == ("before", "render_snapshot.blend")
    renderer = read(snapshots[0].with_name("RENDER_PROCESS.json"))
    assert renderer["reaped"] and renderer["exit_code"] == 0 and renderer["snapshot_sha256"] == digest(snapshots[0])
    assert all(read(directory / (name.upper() + "_STAGE.json"))["artifact_changes"] == 0 for name, _, _ in STATES)
    return {"inventory_sha256": PIN, "files": 753, "file_bytes": byte_count, "reads": result,
            "nose_offset_toward_temple_mm": offset, "nose_source_triangle": face["source_triangle"],
            "nose_source_vertices": vertices, "nose_source_barycentric": bary.tolist(),
            "center_source_triangle": reg["source_triangle"], "center_source_vertices": reg["source_vertices"],
            "locked_nose_vertices": sorted(set(vertices).intersection(lock)),
            "whole_patch_common": [251, 377], "main_slot_s": read(directory / "RESULT.json")["wall_ns"] / 1e9,
            "previously_saved_light_matches": True, "stale_rejected": 2, "session_mismatch_rejected": True,
            "foreground_rejected": True, "reference_edit_rejected": True, "delivery_saves": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    text = json.dumps(verify(args.root, SAVED, PREVIOUS), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8", newline="\n")
    else:
        print(text, end="")
