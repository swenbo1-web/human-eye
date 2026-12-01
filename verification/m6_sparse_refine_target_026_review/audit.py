"""Independently evaluate the sealed 026 deliveries and a read-only marked-point calculation."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_dent_measure_view_023_review"))
from verify_delivery import blob_id, git, hash_file, read, trees

DELIVERY = "eb4214a9d0434a644e68dabd4d00a1f974cb4912"
PRODUCT = "dadfd748756df30c27b8bfa80c153effbab3a531"
FIRST = "3b122b74bf089745e4c4911ba103bd5bdf6a4403"
PREVIOUS = "857aa2b9de859980562ee4392a5a876e6b44e9ef"
FOLDER = "verification/m6_plugin_sparse_refine_target_026"
INVENTORY = "84f95118f12cad18541847fde2ccbea2c2dcc25ff35814380c0451565cd0a1b5"


def checked(pin):
    p = Path(pin["path"]).resolve(strict=True)
    assert p.stat().st_size == pin["bytes"] and hash_file(p) == pin["sha256"], p
    return p


def seal(raw, repo):
    table = read(repo / FOLDER / "EVIDENCE.json")
    p = checked(table["inventory"])
    assert p == raw / "RAW_INVENTORY.json" and hash_file(p) == INVENTORY
    manifest = read(p)
    seen = set()
    size = 0
    for row in manifest["files"]:
        path = checked(row)
        assert path.is_relative_to(raw) and path == (raw / row["relative"]).resolve() and path not in seen
        seen.add(path)
        size += row["bytes"]
    assert len(seen) == manifest["entries"] and size == manifest["file_bytes"]
    for key, pin in table["primary_evidence"].items():
        path = checked(pin)
        assert path == raw / key and path in seen
    tracked = trees(repo, DELIVERY)
    for pin in table["source_files"]:
        assert blob_id(checked(pin).read_bytes()) == tracked[FOLDER + "/" + pin["relative"]]
    changed = git(repo, "diff", "--name-only", PRODUCT, DELIVERY).decode().splitlines()
    assert changed and all(p.startswith(FOLDER + "/") and blob_id((repo / p).read_bytes()) == tracked[p] for p in changed)
    identities = {}
    for name, commit, parent in (("candidate", FIRST, PREVIOUS), ("candidate_recovery", PRODUCT, FIRST)):
        assert git(repo, "rev-parse", commit + "^").decode().strip() == parent
        product = read(raw / name / "PRODUCT.json")
        assert product["commit"] == product["product"]["commit"] == commit
        tree = trees(repo, commit)
        identity = product["product"]["identity"]
        with tarfile.open(checked(product["archive"])) as archive:
            for source in identity["source_files"]:
                path = source["path"]
                data = archive.extractfile(path).read()
                assert sha256(data).hexdigest() == source["sha256"] and blob_id(data) == tree[path]
                assert data == (raw / name / "src" / path).read_bytes()
        identities[name] = {"commit": commit, "files": len(identity["source_files"]), "sha256": identity["source_sha256"]}
    assert git(repo, "rev-parse", DELIVERY + "^").decode().strip() == PRODUCT
    return {"manifest": INVENTORY, "files": len(seen), "bytes": size, "git_changed_files": len(changed),
            "raw_evidence_pins": len(table["primary_evidence"]), "git_script_pins": len(table["source_files"]), "products": identities}


def arrays(pin):
    with np.load(checked(pin), allow_pickle=False) as grid:
        return {key: grid[key] for key in grid.files}


def mark_equations(guide, evidence, before, axis, mm):
    """Project each source point in the two original cameras. Intersect all four pixel strips."""
    triangles = before["triangles"]
    ids = np.unique([triangles[p["triangle"]] for p in guide["points"]])
    matrix = np.zeros((len(guide["points"]), len(ids)))
    limits = []
    for index, (target, receipt) in enumerate(zip(guide["points"], evidence["points"], strict=True)):
        assert target["triangle"] == receipt["triangle"] and set(target["target_pixels"]) == {"front", "target_angle"}
        native = triangles[target["triangle"]]
        np.testing.assert_array_equal(native, receipt["vertices"])
        bary = np.array(target["barycentric"])
        assert min(bary) >= 0 and np.isclose(bary.sum(), 1)
        matrix[index, np.searchsorted(ids, native)] = bary
        point = bary @ before["world"][native]
        lower, upper = -np.inf, np.inf
        for role, goal in target["target_pixels"].items():
            cam = evidence["cameras"][role]
            pose = np.array(cam["world_camera"])
            extent = np.array(cam["full_resolution"])
            rate = extent * [1, -1] / float(np.float32(cam["scale"]))
            pos = np.linalg.solve(pose[:3, :3], point - pose[:3, 3])[:2] * rate + extent / 2 - cam["crop"][:2]
            shift = np.linalg.solve(pose[:3, :3], axis / mm)[:2] * rate
            np.testing.assert_allclose(pos, receipt["views"][role]["original_crop_xy"], atol=1e-7, rtol=0)
            for delta, speed in zip(goal - pos, shift):
                half = evidence["pixel_uncertainty_each_axis"]
                if abs(speed) < 1e-9:
                    assert abs(delta) <= half
                else:
                    low, high = sorted(((delta - half) / speed, (delta + half) / speed))
                    lower, upper = max(lower, low), min(upper, high)
        assert lower <= upper
        np.testing.assert_allclose([lower, upper], receipt["interval_mm"], atol=1e-8, rtol=0)
        limits.append([lower, upper])
    return ids, matrix, np.array(limits)


def profile_steps(before, ids, matrix, low, mm, cap, reserve):
    # Independently split the original interpolation and per-face upper clamps.
    active = before["weights"] > 0
    weight = before["weights"]
    locations = matrix @ before["world"][ids]
    delta = (before["world"][active, None] - locations) * mm
    influence = 1 / ((delta * delta).sum(axis=2) + reserve ** 2)
    amp = (low - reserve) / (matrix @ weight[ids])
    stroke = np.zeros(len(weight))
    stroke[active] = np.minimum(weight[active] * (influence @ amp) / influence.sum(axis=1), cap - reserve)
    initial = matrix @ stroke[ids]
    factor = np.ones(len(ids))
    for row, high, value in zip(matrix, low - reserve, initial):
        if value > high:
            factor[row > 0] = np.minimum(factor[row > 0], high / value)
    return initial, matrix @ (stroke[ids] * factor)


def move_local(original, scalar_mm, transform, axis, mm):
    local_direction = np.linalg.solve(transform[:3, :3], axis / mm)
    return (original.astype(np.float64) + scalar_mm[:, None] * local_direction).astype(np.float32)


def world(local, transform):
    return local.astype(np.float64) @ transform[:3, :3].T + transform[:3, 3]


def rms(values):
    return float(np.sqrt(np.mean(values ** 2)))


def check_case(raw, case, public):
    home = raw / "engineering/live_002" / (case + "_sparse")
    score = read(home / "truth_026/INDEPENDENT_SCORE.json")
    source = read(checked(score["before_input"]))
    registration = read(checked(public["registration"]))
    original = arrays(source["native_before"]["arrays"])
    actual = arrays(score["independent_reopen"]["arrays"])
    result = read(home / "RESULT.json")
    verify = read(home / "VERIFICATION_FIRST.json")["body"]
    readback = verify["verification"]["readback"]
    preview = read(home / "PREVIEW.json")["business"]
    assert result["status"] == "saved_verified" and result["gui_close"]["process_reaped"] and result["gui_close"]["exit_code"] == 0
    assert checked(score["source"]) == checked(result["delivery"]) and verify["saved_file"]["sha256"] == result["delivery"]["sha256"]
    second = read(checked(score["independent_reopen"]["proof"]))
    assert second["source_sha256"] == result["delivery"]["sha256"] and second["source_unchanged"]
    assert sha256(actual["local"].astype("<f4").tobytes()).hexdigest() == readback["evaluated_positions_sha256"]
    assert len({int(second["pid"]), int(readback["pid"]), int(score["product_writer_pid"])}) == 3
    assert all(readback["checks"].values()) and readback["restored_geometry_sha256"] == preview["evaluated_geometry_sha256"]
    assert readback["shape_key_coordinate_sha256"] == preview["shape_key_coordinate_sha256"]
    mm = 1000 * registration["units_m"]
    axis = np.array(registration["view_direction_outward"], dtype=float)
    axis /= np.linalg.norm(axis)
    transform = original["matrix"]
    slide = (actual["world"] - original["world"]) @ axis * mm
    weights = original["weights"]
    guide = read(checked(public["sparse_targets"]))["guides"][0]
    estimate = preview["surface_estimate"]
    ids, m, limits = mark_equations(guide, estimate["evidence"], original, axis, mm)
    observed = m @ slide[ids]
    reserve = estimate["coordinate_rounding_reserve_mm"]
    initial, clipped = profile_steps(original, ids, m, limits[:, 0], mm, estimate["strength_cap_mm"], reserve)
    assert estimate["gradient_limited_vertices"] == 0
    np.testing.assert_allclose(clipped, observed, atol=0.00001, rtol=0)

    # A post-hoc local feasibility calculation. No scoring surface or target depths are used here.
    target = limits[:, 0] - reserve
    wmt = weights[ids, None] * m.T
    adjustment = wmt @ np.linalg.solve(m @ wmt, target - observed)
    predicted = actual["local"].copy()
    predicted[ids] = move_local(predicted[ids], adjustment, transform, axis, mm)
    predicted_sha = sha256(predicted.tobytes()).hexdigest()
    proposed_slide = (world(predicted, transform) - original["world"]) @ axis * mm
    np.testing.assert_allclose(m @ proposed_slide[ids], target, rtol=0, atol=0.00001)
    outside_marks = ~np.isin(np.arange(len(weights)), ids)
    assert np.array_equal(predicted[outside_marks], actual["local"][outside_marks])

    # Release private truths only for grading. This arithmetic reproduction is not a second delivered brush.
    truth = arrays(source["score_truth"])
    for data in (actual, truth):
        for key in ("matrix", "triangles", "polygons", "loops"):
            np.testing.assert_array_equal(original[key], data[key])
    intended = np.array([p["desired_operator_step_mm"] for p in source["valid_target_intent"]["points"]])
    prior_diff = (truth["world"] - original["world"]) * mm
    depth = prior_diff @ axis
    transverse = np.linalg.norm(prior_diff - depth[:, None] * axis, axis=1)
    axial_tol = score["score_bands"]["healthy_axial_mm"]
    error = score["score_bands"]["metrology_error_mm"]
    active = weights > 0
    unmarked = active & outside_marks & (transverse < score["score_bands"]["lateral_correspondence_mm"] - error)
    fixed_local = move_local(original["local"], weights * slide.sum() / weights.sum(), transform, axis, mm)
    fixed_slide = (world(fixed_local, transform) - original["world"]) @ axis * mm
    a, b = (depth - fixed_slide)[unmarked], (depth - slide)[unmarked]
    mean_a, mean_b = np.abs(a).mean(), np.abs(b).mean()
    diff = (slide - fixed_slide)[unmarked]
    overfill_term = 2 * (np.maximum(-a, 0).mean() - np.maximum(-b, 0).mean())
    np.testing.assert_allclose(mean_a - mean_b, diff.mean() + overfill_term, atol=1e-12)
    old = read(home / "truth_026/MATCHED_FIXED_SCORE.json")["zone_results"]["unmarked_comparable_brush_vertices"]
    np.testing.assert_allclose([mean_a, mean_b], [old["fixed_same_total_counterfactual"]["mean_absolute_mm"],
                               old["candidate_observed"]["mean_absolute_mm"]], atol=5e-8, rtol=0)
    real_rows = score["sparse_points"]
    np.testing.assert_allclose(observed, [p["actual_step_mm"] for p in real_rows], atol=1e-8, rtol=0)
    central = np.array(registration["barycentric"])
    principal = registration["source_vertices"]
    start, end = central @ depth[principal], central @ (depth - slide)[principal]
    np.testing.assert_allclose([start, end], [score["principal"]["before_mm"], score["principal"]["after_mm"]], atol=1e-8)
    normal = np.linalg.norm(prior_diff, axis=1) <= error
    hard = np.unique(np.concatenate(list(registration["hard_regions"].values())))
    movement = np.linalg.norm(actual["world"] - original["world"], axis=1) * mm
    assert movement[normal].max() <= error and not np.any(movement[~active]) and not np.any(movement[hard])
    contact = read(home / "REVIEW.json")["business"]["checks"]["contact_and_face_orientation"]
    assert contact["status"] == "pass" and not any(contact["contacts"][key] for key in
            ("new_penetration_count", "new_boundary_touch_count", "unknown_pair_count"))
    assert contact["flips"]["fail_count"] == contact["flips"]["unknown_count"] == 0
    i, j = original["edges"].T
    length_mm = original["edge_lengths_m"] * 1000
    nonzero = length_mm > 0
    def gradient(step):
        return float(np.max(np.abs(step[i] - step[j])[nonzero] / length_mm[nonzero]))
    assert proposed_slide.min() >= -error and proposed_slide.max() < estimate["strength_cap_mm"]
    assert gradient(proposed_slide) < estimate["slope_limit"] and proposed_slide.sum() < estimate["fixed_lift_budget_mm"]
    return {
        "delivery_sha256": result["delivery"]["sha256"], "independent_reopen_checks": len(readback["checks"]),
        "ordinary_elapsed_s": result["wall_ns"] / 1e9, "stroke_peak_mm": float(movement.max()),
        "normal_within_3um": int(normal.sum()), "hard_or_outside_moved": False, "new_endpoint_contacts_or_flips": 0,
        "central_health_mm": [float(start), float(end)], "guide_band_mm": axial_tol, "guide_intervals_mm": limits.tolist(),
        "desired_mm": intended.tolist(), "observed_mm": observed.tolist(), "guide_errors_mm": (intended-observed).tolist(),
        "guides_in_band": int(np.sum(np.abs(intended-observed) <= axial_tol)),
        "interpolated_at_marks_mm": initial.tolist(), "after_conservative_clamp_mm": clipped.tolist(),
        "shared_vertex_ids": ids[(m > 0).sum(axis=0) > 1].tolist(), "total_mm": float(slide.sum()),
        "authorized_sum_mm": estimate["fixed_lift_budget_mm"], "slope": gradient(slide), "slope_cap": estimate["slope_limit"],
        "unmarked": {"count": int(unmarked.sum()), "initially_above_band": int(np.sum(depth[unmarked] > axial_tol)),
                     "fixed_mae_mm": mean_a, "actual_mae_mm": mean_b, "gain_mm": mean_a-mean_b,
                     "signed_step_gain_mm": diff.mean(), "overfill_term_mm": overfill_term,
                     "fixed_residual_range_mm": [a.min(), a.max()], "actual_residual_range_mm": [b.min(), b.max()],
                     "fixed_rms_mm": rms(a), "actual_rms_mm": rms(b), "gain_rms_mm": rms(a)-rms(b),
                     "maximum_possible_mae_gain_mm": mean_a, "required_gain_mm": 2*error},
        "posthoc_joint_arithmetic_only": {"float32_local_sha256": predicted_sha, "changed_unmarked_points": 0,
                     "guide_errors_mm": (intended - m @ proposed_slide[ids]).tolist(), "peak_mm": proposed_slide.max(),
                     "total_mm": proposed_slide.sum(), "slope": gradient(proposed_slide), "new_native_contact_test": False},
    }


def controls(raw):
    summary = read(raw / "ENGINEERING_RESULT.json")
    states = {}
    for name, row in summary["lives"].items():
        lane = read(checked(row["result"]))
        assert lane["status"] == row["status"] and lane["gui_close"]["process_reaped"] and lane["gui_close"]["exit_code"] == 0
        if name in ("face_no_target", "face_contradictory", "holdout_normal_control"):
            assert lane["status"] == "kept_original" and "delivery" not in lane
        states[name] = lane["status"]
    old = read(raw / "engineering/live_001/holdout_full_reference/truth_026/INDEPENDENT_SCORE.json")
    zone = "originally_damaged_writable"
    assert old["start"][zone]["still_dented_vertices"] == 3 and old["end"][zone]["still_dented_vertices"] == 0
    args = read(checked(summary["arguments"]))
    app = read(checked(summary["ordinary_app"]))
    formal = read(checked(summary["formal"]))
    assert args["status"] == "pass" and len(args["checked"]) == 4
    assert len(app["slots"]) == 2 and all(s["status"] == "pass" and not s["body"]["wrote_shape_key"] for s in app["slots"])
    assert formal["actual_model_submissions"] == 0 and formal["fixed_slots"] == 3
    record = read(checked(summary["native_projection_and_controls"]))["cases"]["wind"]
    wind = read(checked(record["result"]))
    assert record["scene_file_unchanged"] and wind["observability_only"] and not wind["target_provided"]
    return {"engineering": states, "holdout_full_reference_initial_then_remaining": [3, 0],
            "argument_controls": 4, "client_read_preflights": 2, "formal_planned": 3, "model_submissions": 0,
            "wind_px_per_mm": wind["projected_axial_motion_px_per_mm"], "wind_screen_side": wind["source_side_in_portrait"],
            "wind_anatomical_side_verified": wind["anatomical_side_independently_verified"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026"))
    parser.add_argument("--repo", type=Path, default=Path("D:/CodexStorage/worktrees/m6-model-selection/hefe"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    raw = args.raw.resolve()
    evidence = seal(raw, args.repo)
    public = {row["id"]: row for row in read(raw / "fixture_026a/PUBLIC_INPUTS.json")}
    results = {"cycle": "M6-PLUGIN-SPARSE-REFINE-TARGET-026", "delivery": DELIVERY, "seal": evidence,
               "cases": {case: check_case(raw, case, public[case]) for case in ("face", "holdout")},
               "controls": controls(raw)}
    output = json.dumps(results, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.out:
        args.out.write_bytes(output.encode("utf-8"))
    else:
        print(output, end="")
