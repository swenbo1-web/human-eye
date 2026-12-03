"""Verify the wire, saved geometry, native images and limits of bilateral inference in 052."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_center_nose_balance_051_review"))
from review051 import digest, read, replay_boxes, same_native_bytes, wire
from review048 import FrontSurface


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052")
REGISTRATION = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048")
PIN = "6d564bc8576fa7eef04bfaf415624491dc3c33d638720752a1f57226e18211f0"
SOURCE = "55eadcb3f3e90746ce4154ea9e480f0164e89513dd70b5a6719745c3776a09d7"
FILE = "4ff33d440fd49d3987bb9a38663b7a8a1d814d35c31b6c6cf5b327091a53266c"
FORECAST = "6ad1a8faa482dd7b0fe97949773ef01c27cfca9844ce0fd70fd701d6fb5f4cf2"
NAMES = ("base", "subtle", "light", "balanced")


def inventory(root):
    manifest = root / "RAW_INVENTORY.json"
    assert digest(manifest) == PIN
    data = read(manifest)
    rows = data["files"]
    assert len({r["relative"] for r in rows}) == len(rows) == data["entries"] == 780
    for r in rows:
        p = (root / r["relative"]).resolve()
        assert p.is_relative_to(root.resolve()) and p.stat().st_size == r["bytes"] and digest(p) == r["sha256"]
    assert sum(r["bytes"] for r in rows) == data["file_bytes"]
    return {"sha256": PIN, "files": len(rows), "bytes": data["file_bytes"]}


def visibility(case, calls, geometry):
    d = calls[16][1]["deformation_visibility"]
    after, reg = d["after"], d["registered_source"]["visibility_ray"]
    work = after["work"]
    f = work["prefilter"]
    assert d["phase"] == "actual_endpoints" and after["status"] == "clear"
    assert work["cleared_faces"] == len(geometry["to_check"]) == 132
    assert work["unknown_faces"] == work["occluded_faces"] == 0
    r = replay_boxes(case / "COLD_BALANCED", geometry["to_check"], reg, after["coverage"]["depth_tolerance_mm"] / 1000)
    assert r["candidates"] == work["exact_pairs"] == 1828 and r["overlapping_outer_box"] == 298
    old_new = read(case / "INDEPENDENT_ACTUAL_OCCLUSION_NATIVE_TRACE.json")
    blocks = old_new["dense_blocks"]
    assert blocks == old_new["bounded_blocks"] == old_new["oracle_blocks"]
    assert old_new["dense_exact"] == old_new["bounded_exact"] == [
        [row, identity, candidate] for row, identity, ids in blocks for candidate in ids]
    ordered = hashlib.sha256()
    for row, identity, ids in blocks:
        assert identity == ["object", d["registered_source"]["object"]]
        ordered.update(np.asarray([row, 0, len(ids), *ids], dtype="<i8").tobytes())
    assert ordered.hexdigest() == r["ordered_candidates_sha256"]
    n, total, overlap = len(blocks), r["scene_faces"], r["overlapping_outer_box"]
    charged = [2*n, total, 2*total, overlap, n*overlap]
    assert charged == [f[k] for k in ("target_envelope_rows", "scene_scan_rows", "ordinal_scan_rows",
                                     "retained_pack_rows", "per_target_comparison_rows")]
    setup = (138 + 138 + 132 + 132) * total
    assert f["box_rows_available_at_start"] == work["box_rows_cap"] - setup == 2434080
    assert sum(charged) == work["box_rows"] and work["box_rows_cap"] - setup - sum(charged) == 2241038
    return {"actual_target_faces": n, "ordered_exact_candidates": r["candidates"], "identity_stream": ordered.hexdigest(),
            "box_rows_before": setup, "box_rows_after": sum(charged), "box_rows_after_breakdown": charged,
            "total": setup + sum(charged), "cap": work["box_rows_cap"], "clip_units_after": work["clip_units"]}


def geometry(case, calls):
    cold = case / "COLD_BALANCED"
    live = case / "states/balanced/after_views_and_review"
    base = case / "states/base/after_read"
    for name in ("NATIVE.npz", "NORMALS.npz"):
        same_native_bytes(cold / name, live / name)
    reg = read(case / "LIVE_PROFILE_050.json")["local_refine"]["registration"]
    protected = reg["hard_regions"]
    locks = calls[16][1]["visible_support"]["fixed_vertices"]
    with (np.load(cold / "NATIVE.npz") as b, np.load(base / "NATIVE.npz") as a,
          np.load(case / "states/subtle/after_read/NATIVE.npz") as subtle,
          np.load(case / "states/light/after_read/NATIVE.npz") as light, np.load(cold / "SHAPE_KEYS.npz") as keys):
        for k in ("triangles", "triangle_loops", "polygons", "material_slots", "matrix", "native_base"):
            np.testing.assert_array_equal(b[k], a[k])
        assert b["local"].tobytes() == b["shape_key_1"].tobytes() == keys["key_coordinates"][1].tobytes()
        assert a["local"].tobytes() == b["shape_key_0"].tobytes() == keys["key_coordinates"][0].tobytes()
        raw = (a["local"] != b["local"]).any(axis=1)
        union = raw | (b["local"] != subtle["local"]).any(axis=1)
        np.testing.assert_array_equal(union, (a["local"] != light["local"]).any(axis=1))
        allow = np.zeros(len(raw), dtype=bool)
        allow[reg["transition_vertices"]] = True
        cut = read(REGISTRATION / "INPUTS.json")["reference_side_motion_only_world_y_cut"]
        left = a["world"][:, 1] <= cut
        for fixed in (~allow, left, locks, *protected.values()):
            assert not union[fixed].any()
        faces = b["triangles"]
        rows = np.flatnonzero(union[faces].any(axis=1))
        checks = calls[19][1]["checks"]
        c = checks["contact_and_face_orientation"]
        assert c["changed_face_rows"] == np.flatnonzero(raw[faces].any(axis=1)).tolist()
        assert c["status"] == c["flips"]["status"] == c["contacts"]["status"] == "pass"
        assert c["flips"]["fail_count"] == c["flips"]["unknown_count"] == 0
        assert all(c["contacts"][k] == 0 for k in ("new_penetration_count", "new_boundary_touch_count", "unknown_pair_count"))
        with np.load(base / "NORMALS.npz") as a_norm, np.load(cold / "NORMALS.npz") as b_norm:
            assert a_norm["authored_normals"].tobytes() == b_norm["authored_normals"].tobytes()
            fixed_corners = np.ones(len(b_norm["corner_normals"]), dtype=bool)
            fixed_corners[b["triangle_loops"][raw[faces]]] = False
            changed_norm = (a_norm["corner_normals"] != b_norm["corner_normals"]).any(axis=1)
            fixed_changed = int((fixed_corners & changed_norm).sum())
            assert fixed_changed == checks["unchanged_position_changed_corner_normals"]
        assert [int(raw.sum()), int(union.sum()), len(c["changed_face_rows"]), len(rows)] == [56, 57, 130, 132]
        return {"to_check": rows, "points_moved_from_base": int(raw.sum()), "affected_from_base": len(c["changed_face_rows"]),
                "points_in_switch_union": int(union.sum()), "preserved_left_vertices": int(left.sum()),
                "lower_lid": len(protected["lower_lid"]), "locked": len(locks), "fixed_points_changed_corner_normals": fixed_changed}


def check_delivery(case, calls):
    cold = case / "COLD_BALANCED"
    saved, = (case / "delivery").glob("*.blend")
    assert digest(saved) == FILE
    reopened = wire(case / "independent_product_reopen")[2][1]
    partial = calls[16][1]
    assert reopened["saved_file"]["sha256"] == FILE and reopened["verified"] and not reopened["save_reapplied"]
    cold_read = read(cold / "NATIVE_REOPEN.json")
    assert Path(cold_read["input"]["path"]).samefile(saved) and cold_read["input"]["sha256"] == FILE
    assert read(cold / "CLOSED.json")["exit_code"] == 0
    process = reopened["verification"]["process"]
    assert process["process_reaped"] and process["exit_code"] == 0 and not process["forced"]
    assert len({process["pid"], cold_read["pid"], read(case / "OWNER_EXIT.json")["pid"]}) == 3
    assert cold_read["key_exercise"]["restored_geometry_exact"]
    assert [cold_read["key_exercise"][k] for k in ("reopened_initial_value", "disabled_value_used", "restored_value")] == [1, 0, 1]
    rb = reopened["verification"]["readback"]
    assert rb["restored_geometry_sha256"] == rb["evaluated_geometry_sha256"] == partial["evaluated_geometry_sha256"]
    assert partial["shape_key_coordinate_sha256"] == partial["visible_support"]["support_geometry_sha256"] == FORECAST
    frames = (case / "production/RX.jsonl").read_bytes().splitlines()
    frame = next(json.loads(raw) for raw in frames if json.loads(raw)["id"] == 18)["result"]["content"]
    roles = []
    for meta in calls[18][1]["images"]:
        data = base64.b64decode(frame[meta["content_index"]]["data"], validate=True)
        assert hashlib.sha256(data).hexdigest() == meta["sha256"]
        assert data == (case / "BALANCED_PNG" / (meta["role"] + ".png")).read_bytes()
        expected = partial["evaluated_geometry_sha256"] if meta["role"].endswith("preview") else partial["base_geometry_sha256"]
        assert meta["evaluated_geometry_sha256"] == expected
        roles.append(meta["role"])
    assert len(roles) == len(set(roles)) == 6
    return {"sha256": FILE, "bytes": saved.stat().st_size, "actual_hq_images": roles,
            "ordinary_verification_pid": process["pid"], "independent_native_reopen_pid": cold_read["pid"]}


def pictures(folder):
    data = read(folder / "RESULT.json")
    assert data["verified_file"]["sha256"] == FILE
    for stage in NAMES:
        renderer = read(folder / stage / "RENDER.json")
        job = read(folder / stage / "JOB.json")
        close = read(folder / stage / "CLOSED.json")
        assert renderer["source"] == job["source"] and digest(Path(job["source"]["path"])) == job["source"]["sha256"]
        assert renderer["visible_geometry_sha256"] == job["evaluated_file_geometry_sha256"]
        assert renderer["pid"] == close["pid"] and close["exit_code"] == 0 and renderer["repeat_closeup_bytes_exact"]
        if stage == "balanced":
            assert renderer["source"] == data["verified_file"]
            cold = folder.parents[1] / "ordinary/candidate_001/COLD_BALANCED/NATIVE_REOPEN.json"
            assert renderer["visible_geometry_sha256"] == read(cold)["evaluated_geometry_sha256"]
    results = {}
    for name, group in data["images"].items():
        with Image.open(group["unscaled_comparison"]["path"]) as sheet:
            for index, stage in enumerate(NAMES):
                source = group["individual_originals"][stage]
                assert digest(Path(source["path"])) == source["sha256"]
                with Image.open(source["path"]) as image:
                    w, h = image.size
                    assert sheet.size == (4*w, h+40)
                    tile = sheet.crop((index*w, 40, (index+1)*w, h+40))
                    assert tile.convert("RGB").tobytes() == image.convert("RGB").tobytes()
                assert source["camera"] == group["individual_originals"]["base"]["camera"]
            results[name] = list(sheet.size)
    peak = read(folder / "NASAL_PEAK_VISUAL.json")
    with Image.open(peak["unscaled_comparison"]["path"]) as sheet:
        for index, name in enumerate(NAMES):
            with Image.open(folder / name / "closeup.png") as image:
                tile = image.crop(peak["crop_xyxy"]).convert("RGB")
            w, h = tile.size
            assert sheet.crop((index*w, 38, (index+1)*w, 38+h)).convert("RGB").tobytes() == tile.tobytes()
        results["nasal_peak"] = list(sheet.size)
    return results


def grid(case, calls):
    binding = read(REGISTRATION / "registration/BASELINE_BINDING.json")
    centers = binding["yz_world"]
    sections = {}
    masks = []
    residuals = []
    files = [case / "states" / n / "after_read/NATIVE.npz" for n in NAMES[:-1]] + [case / "COLD_BALANCED/NATIVE.npz"]
    for name, i, path in zip(NAMES, (7, 10, 13, 17), files, strict=True):
        reply = calls[i][1]["opposite_eye_comparison"]
        patch = reply["patch"]
        assert patch["status"] == "unknown" and patch["valid"] == 251 and patch["total"] == 377
        masks.append(patch["paired_valid_rows"])
        assert masks[0] == masks[-1]
        with np.load(path) as data:
            surface = FrontSurface(data["world"], data["triangles"])
        target_y, target_z = centers["target"]
        ref_y, ref_z = centers["reference"]
        excess = surface.center_sag(target_y, target_z) - surface.center_sag(ref_y, ref_z)
        below = surface.center_sag(target_y, target_z-.0005) - surface.center_sag(ref_y, ref_z-.0005)
        profile = surface.extrema(target_y, target_z)
        target = reply["section"]["target"]
        np.testing.assert_allclose([excess, profile["outward_peak_mm"], profile["outward_peak_lateral_mm"]],
                                   [reply["section"]["target_excess_sag_mm"], target["nasal_crest"]["outward_above_own_chord_mm"],
                                    target["nasal_crest"]["offset_from_center_mm"]], rtol=0, atol=.00001)
        sections[name] = {"center_difference_mm": excess, "nasal_crest_mm": profile["outward_peak_mm"],
                          "nasal_offset_mm": profile["outward_peak_lateral_mm"], "lower_row_difference_mm": below}
        row_values = []
        for up, count, runs in masks[-1]:
            if not count:
                continue
            sample = np.array([p for p in np.arange(-3.5, 3.501, .25) if any(lo <= p <= hi for lo, hi in runs)])
            assert sample.size == count and [sample[0], sample[-1]] == [-3.5, 3.5]
            height = []
            for side, sign in (("target", 1), ("reference", -1)):
                y, z = centers[side]
                depths = np.array([surface.depth(y + sign*p/1000, z + up/1000) * 1000 for p in sample])
                height.append(depths - np.interp(sample, sample[[0, -1]], depths[[0, -1]]))
            row_values.extend(zip(np.full(count, up), sample, height[1] - height[0], strict=True))
        residuals.append(np.array(row_values))
    before, now = residuals[0], residuals[-1]
    np.testing.assert_array_equal(before[:, :2], now[:, :2])
    delta = abs(before[:, 2]) - abs(now[:, 2])
    worst = int(delta.argmin())
    assert before.shape == (251, 3)
    nominal = {"known": 251, "total": 377, "target_unverified_or_protected": 91, "missing_row_endpoints_only": 35,
               "whole_patch": "unknown", "numeric_deadband_mm_for_descriptive_counts": .008,
               "closer_at_nominal_mapping": int((delta > .008).sum()), "farther_at_nominal_mapping": int((delta < -.008).sum()),
               "within_deadband": int((abs(delta) <= .008).sum()), "worst_nominal_up_and_temple_mm": before[worst, :2].tolist(),
               "at_that_point_before_signed_mm": before[worst, 2], "at_that_point_after_signed_mm": now[worst, 2]}
    assert patch["side_sample_outcomes"]["target"]["measured"] == 251 + 35
    return sections, nominal


def mapping_probe(case, nominal):
    # Exploratory depth-only sensitivity. Angled-view/source checks are essential
    # before promoting any off-centre alternative correspondence to product evidence.
    data = read(REGISTRATION / "registration/BASELINE_BINDING.json")
    other = read(REGISTRATION / "registration/DETAIL.json")
    pixels = [v["pixels"] for v in other["corner_variants"]] + [v["pixel"] for v in data["registered_reference_center_sag_25_shift_samples"]]
    assert len(pixels) == 281
    cam = read(REGISTRATION / "INPUTS.json")["registered_front_camera"]
    matrix, dim = np.asarray(cam["world_camera"]), np.array(cam["resolution"])
    world_units_per_pixel = cam["scale"] / dim[0]
    possible = [(matrix[:3, 3] + matrix[:3, :2] @ ((p-dim/2)*[world_units_per_pixel, -world_units_per_pixel]))[1:]
                for p in np.asarray(pixels)]
    result = {}
    with (np.load(case / "states/base/after_read/NATIVE.npz") as base, np.load(case / "COLD_BALANCED/NATIVE.npz") as joint):
        surfaces = [FrontSurface(g["world"], g["triangles"]) for g in (base, joint)]
    for name, (up, x) in (("center", (0., 0.)), ("worst_at_nominal", nominal["worst_nominal_up_and_temple_mm"])):
        def height(surface, origin, sign):
            y, z = origin
            z += up*.001
            low, high = surface.depth(y-sign*.0035, z), surface.depth(y+sign*.0035, z)
            return (surface.depth(y+sign*x*.001,z) - (low + (x+3.5)/7*(high-low))) * 1000
        a, b = (height(sf, data["yz_world"]["target"], 1) for sf in surfaces)
        ref = np.array([height(surfaces[0], location, -1) for location in possible])
        gains = abs(a-ref) - abs(b-ref)
        result[name] = [float(gains.min()), float(gains.max())]
    return {"depth_only_unqualified_away_from_center": True, "nominal_worst_selected_after_inspection": True,
            "registration_positions_tested": len(pixels), "absolute_difference_reduction_mm_ranges": result}


def verify(root):
    evidence = inventory(root)
    case = root / "ordinary/candidate_001"
    calls = wire(case / "production")
    assert len(calls) == 20 and calls[1][1]["_meta"]["human_eye"]["source_sha256"] == SOURCE
    assert [i for i, (q, _, _, _) in calls.items() if q.get("arguments", {}).get("op") == "commit"] == [20]
    assert calls[20][1]["status"] == "saved"
    for i in (17, 18, 19):
        assert calls[i][1]["preview_ref"] == calls[16][1]["preview_ref"]
    native = geometry(case, calls)
    boxes = visibility(case, calls, native)
    del native["to_check"]
    saved = check_delivery(case, calls)
    sheets = pictures(root / "presentation/verified_001")
    sections, nominal = grid(case, calls)
    for folder, a, b, expected in (
        ("foreground_001", "blocked_base/before_plan", "blocked_base/after_plan", "visible_support_independent_foreground"),
        ("forced_rollback_001", "subtle/before_forced_preview", "subtle/after_forced_preview", "local_refine_deformation_visibility_unknown")):
        current = root / "ordinary" / folder
        controls = wire(current / "production")
        assert controls[1][1]["_meta"]["human_eye"]["source_sha256"] == SOURCE
        assert controls[max(controls)][1]["reason"] == expected
        if folder == "forced_rollback_001":
            refusal = controls[max(controls)][1]
            assert refusal["transiently_written"] and refusal["selected_draft_restored_exactly"]
        for raw in ("NATIVE.npz", "NORMALS.npz"):
            same_native_bytes(current / "states" / a / raw, current / "states" / b / raw)
        assert not list((current / "delivery").glob("*.blend"))
    return {"decision": "one_editable_Fengchi_draft_engineering_pass_appearance_open", "inventory": evidence,
            "source_sha256": SOURCE, "native": native, "actual_visibility": boxes, "file": saved,
            "montage_dimensions_pixel_checked": sheets, "native_lines": sections, "exploratory_nominal_grid": nominal,
            "next_question_probe": mapping_probe(case, nominal)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = json.dumps(verify(args.root), indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8", newline="\n")
    else:
        print(output)
