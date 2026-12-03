"""Audit the 051 refused stroke and replay the projected-box filter on archived meshes."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_live_opposite_eye_050_review"))
from review050 import digest, read, wire


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051")
INVENTORY = "5a30daee14a2547fb1a69663e469bb8831c102d432a819cc314615ae3ee2e4c7"
SOURCE = "7dfe3bf0447d340bb3928d03e7117090f49bd8d32284543de004a58b74f06f3b"


def inventory(root):
    path = root / "RAW_INVENTORY.json"
    assert digest(path) == INVENTORY
    data = read(path)
    rows = data["files"]
    assert len({r["relative"] for r in rows}) == data["entries"] == len(rows) == 891
    for row in rows:
        p = (root / row["relative"]).resolve()
        assert p.is_relative_to(root.resolve()) and p.stat().st_size == row["bytes"] and digest(p) == row["sha256"]
    assert sum(r["bytes"] for r in rows) == data["file_bytes"]
    return {"files": len(rows), "bytes": data["file_bytes"], "sha256": INVENTORY}


def same_native_bytes(first, second):
    # Ignore ZIP packaging times; compare every .npy header and its raw contents.
    with ZipFile(first) as a, ZipFile(second) as b:
        assert set(a.namelist()) == set(b.namelist())
        for name in a.namelist():
            assert a.read(name) == b.read(name), (first, second, name)


def project_boxes(local, matrix, faces, ray):
    """Enclose exact affine coordinates before projecting. All box comparisons are inclusive."""
    local = np.asarray(local, dtype=np.float64)
    matrix = np.asarray(matrix, dtype=np.float64)
    low = np.broadcast_to(matrix[:3, 3], local.shape).copy()
    high = low.copy()
    for k in range(3):
        term = local[:, [k]] * matrix[:3, k]
        low = np.nextafter(low + np.nextafter(term, -np.inf), -np.inf)
        high = np.nextafter(high + np.nextafter(term, np.inf), np.inf)
    low, high = low[faces].min(axis=1), high[faces].max(axis=1)
    direction = np.array(ray["direction_world"])
    direction /= np.linalg.norm(direction)
    axis = int(np.argmax(abs(direction)))
    sign = 1 if direction[axis] < 0 else -1
    near, far = (low[:, axis], high[:, axis]) if sign == 1 else (-high[:, axis], -low[:, axis])
    lower, upper = [], []
    for k in range(3):
        if k == axis:
            continue
        slope = float(Fraction(float(direction[k])) / Fraction(float(direction[axis])))
        if slope == 0:
            lower.append(low[:, k])
            upper.append(high[:, k])
            continue
        ratios = (np.nextafter(slope, -np.inf), np.nextafter(slope, np.inf))
        stack = np.array([v * ratio for v in (low[:, axis], high[:, axis]) for ratio in ratios])
        lower.append(np.nextafter(low[:, k] - np.nextafter(stack.max(axis=0), np.inf), -np.inf))
        upper.append(np.nextafter(high[:, k] - np.nextafter(stack.min(axis=0), -np.inf), np.inf))
    return np.array(lower).T, np.array(upper).T, near, far


def replay_boxes(path, rows, ray, tolerance):
    with np.load(path / "NATIVE.npz", allow_pickle=False) as native:
        info = read(path / "NATIVE.json")
        assert not info["uncaptured_surface_reasons"]
        prefixes = [""] + [f"{name}__" for name in info["occluder_arrays"]]
        boxes = [project_boxes(*(native[p + k] for k in ("local", "matrix", "triangles")), ray) for p in prefixes]
    direction = np.asarray(ray["direction_world"])
    direction /= np.linalg.norm(direction)
    axis = int(np.argmax(abs(direction)))
    step = abs(Fraction(float(direction[axis])))
    high = Fraction(float(ray["origin_world"][axis])) * (1 if direction[axis] < 0 else -1)
    slab_low = np.nextafter(float(high - step * Fraction(float(ray["max_distance_world"]))), -np.inf)
    slab_high = np.nextafter(float(high), np.inf)
    epsilon = np.nextafter(float(step * Fraction(float(tolerance))), np.inf)
    target_low, target_high, target_near, _ = boxes[0]
    outer_low, outer_high = target_low[rows].min(axis=0), target_high[rows].max(axis=0)
    total = sum(len(box[0]) for box in boxes)
    candidates = [np.flatnonzero(((a <= outer_high) & (b >= outer_low)).all(axis=1)) for a, b, _, _ in boxes]
    stream = hashlib.sha256()
    pairs, other_pairs = 0, 0
    for row in rows:
        near = max(slab_low, np.nextafter(target_near[row] - epsilon, -np.inf))
        for index, ((lo, hi, zlow, zhigh), ids) in enumerate(zip(boxes, candidates, strict=True)):
            def eligible(k):
                return ((lo[k] <= target_high[row]) & (hi[k] >= target_low[row])).all(axis=1) & (
                    (zhigh[k] >= near) & (zlow[k] <= slab_high))

            full = np.flatnonzero(eligible(slice(None)))
            kept = ids[eligible(ids)]
            if index == 0:
                full, kept = full[full != row], kept[kept != row]
            np.testing.assert_array_equal(full, kept)
            pairs += len(kept)
            if index:
                other_pairs += len(kept)
            stream.update(np.asarray([row, index, len(kept), *kept], dtype="<i8").tobytes())
    survivors = sum(map(len, candidates))
    return {"scene_faces": total, "affected_faces": len(rows), "overlapping_outer_box": survivors,
            "dense_box_rows": len(rows) * total,
            "estimated_box_rows_including_two_bounds_per_target": 2 * len(rows) + total + len(rows) * survivors,
            "ordered_candidates_equal_for_every_face": True, "candidates": pairs,
            "other_mesh_candidates": other_pairs, "ordered_candidates_sha256": stream.hexdigest()}


def verify(root):
    listing = inventory(root)
    case = root / "ordinary/candidate_003"
    blocked = root / "ordinary/foreground_001"
    calls = wire(case / "production")
    fg = wire(blocked / "production")
    assert calls[1][1]["_meta"]["human_eye"]["source_sha256"] == SOURCE
    control_identity = read(root / "candidate_243a4c7e/PRODUCT.json")["product"]["identity"]["source_sha256"]
    assert control_identity == fg[1][1]["_meta"]["human_eye"]["source_sha256"] != SOURCE
    stages = case / "states"
    subtle_ref, light_ref = (calls[i][1]["preview_ref"] for i in (9, 12))
    plan = calls[15][1]["visible_support"]
    outcome = calls[16][1]
    comparison = plan["center_nose_balance"]
    assert comparison["center_preview_ref"] == light_ref and comparison["nose_preview_ref"] == subtle_ref
    assert [calls[i][1]["strength"] for i in (9, 12)] == ["subtle", "light"]
    assert calls[14][1]["restored_selected_preview_ref"] == outcome["existing_preview_ref"] == subtle_ref
    assert outcome["transiently_written"] and outcome["selected_draft_restored_exactly"] and not outcome["wrote_shape_key"]
    assert outcome["status"] == "no_repair" and len(calls) == 16
    assert calls[4][2] and "source_face_mismatch" in calls[4][1]["error"]
    for folder, records in ((case, calls), (blocked, fg)):
        assert all(q.get("arguments", {}).get("op") != "commit" for q, _, _, _ in records.values())
        assert not any(p.suffix == ".blend" for p in (folder / "delivery").iterdir())
        closed = read(folder / "OWNER_EXIT.json")
        assert closed["process_reaped"] and closed["exit_code"] == 0 and not closed["forced"]
        assert not closed["released_port"]["rows"] and closed["source_unchanged"] and closed["owned_copy_unchanged"]

    phases = [stages / "subtle/after_read"] + [stages / "restored_subtle" / phase for phase in (
        "before_balance_plan", "after_balance_plan", "after_refused_preview")]
    scopes = [read(p / "STATE.json")["scope"] for p in phases]
    for p, current in zip(phases, scopes, strict=True):
        for k in ("NATIVE.npz", "NORMALS.npz"):
            same_native_bytes(phases[0] / k, p / k)
        native, previous = read(p / "NATIVE.json"), read(phases[0] / "NATIVE.json")
        for k in ("shape_keys", "shape_keys_relative", "active_shape_key_index", "frame"):
            assert native[k] == previous[k]
        assert current["preview_ref"] == subtle_ref
        assert all(current[k] == scopes[0][k] for k in ("scope_ref", "geometry", "key_sha"))
    attempts = [x["ordinary_attempts"] for x in scopes]
    assert attempts == [1, 2, 2, 3]
    before_block, after_block = [blocked / "states/blocked_base" / n for n in ("before_plan", "after_plan")]
    for k in ("NATIVE.npz", "NORMALS.npz"):
        same_native_bytes(before_block / k, after_block / k)
    refused = next(d for _, d, _, _ in fg.values() if d.get("reason") == "visible_support_independent_foreground")
    assert refused["visible_support"]["before"]["status"] == "occluded" and not refused["trial_attempt_consumed"]

    verification = comparison["rounded_forecast"]
    assert verification == read(root / "audit/FROZEN_SOLVER_FORECAST.json")["verification"]
    observed = verification["actual"]
    assert len(verification["checks"]) == 6 and all(verification["checks"].values())
    sections = [calls[i][1]["opposite_eye_comparison"]["section"] for i in (7, 10, 13)]
    subtle, light = sections[1:]
    assert subtle["reference"]["center_sag_mm"] == light["reference"]["center_sag_mm"]
    excess = observed["center_sag_mm"] - light["reference"]["center_sag_mm"]
    np.testing.assert_allclose(excess, light["target_excess_sag_mm"], rtol=0, atol=.008)
    np.testing.assert_allclose(observed["nasal_crest_mm"], subtle["target"]["nasal_crest"]["outward_above_own_chord_mm"],
                               rtol=0, atol=.008)
    np.testing.assert_allclose(observed["lowest_relative_height_mm"], light["target"]["lowest_relative_height_mm"],
                               rtol=0, atol=.008)
    assert verification["native_dihedral"]["neighbor_pairs"] == 208 and verification["native_dihedral"]["pass"]

    post = outcome["deformation_visibility"]["after"]
    assert post["status"] == "unknown" and post["reason"] == "occlusion_broad_phase_work_limit"
    assert all(post["work"][k] == 0 for k in ("box_rows", "exact_pairs", "clip_units", "cleared_faces"))
    geom = post["coverage"]
    faces, count = geom["evaluated_triangles"], geom["changed_faces"]
    cap = post["work"]["box_rows_cap"]
    # The selected-basis proof was already available and was not charged again.
    full = plan["before"]["work"]["source_enumeration_faces"]
    dense_scans = [full, full, calls[11][1]["visible_support"]["forecast"]["coverage"]["changed_faces"],
                   plan["forecast"]["coverage"]["changed_faces"]]
    spent = sum(dense_scans) * faces
    assert [full, count, faces, cap, spent] == [138, 132, 51048, 30_000_000, 27_565_920]

    with (np.load(stages / "base/after_read/NATIVE.npz", allow_pickle=False) as base,
          np.load(stages / "light/after_read/NATIVE.npz", allow_pickle=False) as strong):
        changed = (base["local"] != strong["local"]).any(axis=1)
        rows = np.flatnonzero(changed[base["triangles"]].any(axis=1))
        assert int(changed.sum()) == 57 and len(rows) == count and not changed[plan["fixed_vertices"]].any()
        frozen = read(root / "audit/FROZEN.json")
        np.testing.assert_array_equal(rows, sorted(frozen["neighbor_face_indices"]))
    ray = outcome["deformation_visibility"]["registered_source"]["visibility_ray"]
    tol = geom["depth_tolerance_mm"] / (1000 * read(phases[0] / "NATIVE.json")["units_m"])
    tests = {name: replay_boxes(stages / name / "after_read", rows, ray, tol) for name in ("base", "subtle", "light")}
    tests["real_foreground"] = replay_boxes(before_block, rows, ray, tol)
    for i, name in ((9, "subtle"), (12, "light")):
        assert tests[name]["candidates"] == calls[i][1]["deformation_visibility"]["after"]["work"]["exact_pairs"]
    assert tests["real_foreground"]["other_mesh_candidates"] > 0
    assert all(x["estimated_box_rows_including_two_bounds_per_target"] <= cap - spent for x in tests.values())
    return {"cycle": "M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051", "inventory": listing, "source_sha256": SOURCE,
            "foreground_ordinary_control_source": control_identity,
            "decision": "joint_preview_rolled_back_no_delivery", "actual_prior_restored": "subtle",
            "attempt_counts": attempts, "native_snapshots_equal": len(scopes),
            "comparison_basis_center_excess_mm": [x["target_excess_sag_mm"] for x in sections],
            "forecast_only": {"center_excess_vs_reference_mm": excess, "nasal_crest_mm": observed["nasal_crest_mm"],
                              "nasal_crest_offset_mm": observed["nasal_crest_offset_mm"],
                              "original_site": verification["original_nasal_crest_site"],
                              "minimum_mm": observed["lowest_relative_height_mm"], "dihedral": verification["native_dihedral"]},
            "budget": {"counts_before_real_endpoint": dense_scans, "spent": spent, "cap": cap,
                       "remaining": cap - spent, "needed_for_dense_after": faces * count,
                       "shortfall": faces * count - cap + spent, "actual_endpoint_rows_enumerated": 0},
            "replayed_broad_phase_on_archived_endpoints_only": tests,
            "joint_postwrite_endpoint_clearance": "unknown", "joint_saved_files": 0,
            "plan_and_refusal_rtt_s": [(calls[i][3]["received_ns"] - calls[i][3]["start_ns"]) / 1e9 for i in (15, 16)]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(verify(args.root), ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(result, encoding="utf-8", newline="\n")
    else:
        print(result)
