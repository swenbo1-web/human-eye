"""Score actual ordinary and independently reopened Lee drafts under the fixed 093 gates."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

import numpy as np

from freeze093 import ARCHIVE, BASELINE, LOCK, PRIVATE, ROOT, assert_that, exact, pin, read, save
import actual_media092 as media
import score092 as numbers


media.ROOT = ROOT
numbers.LOCK = LOCK
REGIMES = ("old", "matched_peak", "original_cap")


def stages(leaf):
    records = {}
    if not (leaf / "stdio/RX.jsonl").is_file():
        return records
    wire = leaf / "stdio/RX.jsonl"
    records["ordinary_wire"] = pin(wire)
    for tag in ("ACTUAL_EXACT_REGISTERED_POINTS", "GENUINE_MEDIUM_PREPARATION",
                "ORDINARY_MEDIUM_PREVIEW", "SAME_DRAFT_NEUTRAL_ORIGINALS",
                "ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION", "ACTUAL_RETAIN_AND_VERIFY"):
        stage = leaf / f"{tag}.json"
        if not stage.is_file():
            continue
        raw = read(stage)
        records[tag] = {"source": pin(stage), "wall_ns": raw["wall_ns"],
                        "actual_rpc_id": raw["rpc_id"], "actual_images": raw["image_count"],
                        "response_text_utf8_bytes": raw["text_utf8_bytes"],
                        "state": raw["value"].get("status"), "reason": raw["value"].get("reason")}
    return records


def qualify_geometry(score, plan):
    evaluation = plan["evaluation"]
    report = score["lines"]
    expected = evaluation["parallel_line_stations"]
    shifts = evaluation["shifts"]
    minimum = evaluation["parallel_slope_gain_strict"]
    evidence = {}
    for name, observations in report.items():
        line = []
        for p, shift in zip(observations["variants"], shifts, strict=True):
            assert_that(p["shift_uv_U"] == shift, "Unexpected registration shift")
            resolved = (p["known_sites"] == observations["stations"]
                        and p["known_pairs"] == observations["stations"] - 1)
            gain = p["rms_slope_before"] - p["rms_slope_after"] if resolved else None
            line.append({**p, "resolved_full_line": resolved, "gain": gain})
        evidence[name] = line
    assert_that(report["line_p"]["stations"] == expected, "Wrong fixed parallel-line station count")
    passed_parallel = all(v["resolved_full_line"] and v["gain"] > minimum for v in evidence["line_p"])
    preserved_directions = {name: all(v["resolved_full_line"] and v["gain"] >= -minimum
                                     for v in evidence[name]) for name in ("line_h", "line_v")}
    unmarked = score["area_score"]["unmarked"]
    assert_that(unmarked["fixed_faces"] == evaluation["unmarked_faces"], "Wrong unmarked area denominator")
    center = score["frozen_center"]
    gates = {"unmarked_area": unmarked["axial_rms_gain_U"] > evaluation["area_gain_strict_U"],
             "center": abs(center["signed_after"]) < abs(center["signed_before"]),
             "parallel_all_shifts": passed_parallel, **{f"{k}_preserved": v for k, v in preserved_directions.items()}}
    return {"passed": all(gates.values()), "gates": gates, "bounds": evaluation, "full_line_evidence": evidence}


def candidate_motion(native, baseline, permit, calibration, regime):
    points = np.asarray(permit["public_permit"]["licensed"], dtype=int)
    assert_that(len(points) == len(set(points)) == 30, "Expected original 30 licensed points")
    delta = (native["world"] - native["off_world"]) * 1000.
    distance = np.linalg.norm(delta, axis=1)
    ids = set(map(int, np.flatnonzero(distance)))
    old_ids = set(baseline["inherited_old_moved_ids"])
    total, peak = calibration["total_scene_mm"], calibration["peak_scene_mm"]
    tolerance_total, tolerance_peak = calibration["same_total_roundoff_mm"], calibration["same_peak_roundoff_mm"]
    actual_total, actual_peak = float(distance.sum()), float(distance.max())
    selection_limit = calibration["existing_tool_peak_scene_mm"] if regime == "original_cap" else peak
    return {
        "total_scene_mm": actual_total, "peak_scene_mm": actual_peak,
        "original_total_scene_mm": total, "original_peak_scene_mm": peak,
        "peak_limit_scene_mm": selection_limit,
        "total_difference_scene_mm": actual_total - total, "peak_difference_scene_mm": actual_peak - peak,
        "total_rounding_window_scene_mm": tolerance_total, "peak_rounding_window_scene_mm": tolerance_peak,
        "same_total": abs(actual_total - total) <= tolerance_total,
        "same_peak": abs(actual_peak - peak) <= tolerance_peak,
        "under_declared_peak_with_rounding": actual_peak - selection_limit <= tolerance_peak,
        "all_motion_outward_along_frozen_axis": bool((delta[:, :2] == 0).all() and (delta[:, 2] >= 0).all()),
        "moved_ids": sorted(ids), "old_moved_overlap": sorted(ids & old_ids),
        "new_moved_ids": sorted(ids - old_ids), "old_moved_ids_now_fixed": sorted(old_ids - ids),
        "licensed_displacements": [{"vertex": int(i), "xyz_scene_mm": delta[i].tolist()} for i in points],
    }


def bound_permit(result, permit, regime, calibration):
    config = read(exact(result["actual_config"]))["local_refine"]
    owned = config["expression_repair"]
    expected = permit["public_permit"]
    assert_that(config["trial_limits"] == {"attempts": 1, "strengths": ["moderate"]},
                "Actual ordinary trial opportunity changed")
    for key, wanted in expected.items():
        if key not in ("references", "same_side_history"):
            assert_that(owned[key] == wanted, f"Actual ordinary permit changed: {key}")
    source_keys = ("bytes", "sha256")
    for seen, original in zip(owned["references"], expected["references"], strict=True):
        assert_that(all(seen[k] == original[k] for k in source_keys), "Different fitter reference bytes")
    authority = {k: v for k, v in owned["same_side_history"].items() if k != "transition_dose"}
    assert_that(authority == expected["same_side_history"], "The fit or holdout source authority changed")
    planned = owned["same_side_history"].get("transition_dose")
    if regime == "old":
        assert_that(planned is None, "A must retain the old policy")
    else:
        peak = calibration["existing_tool_peak_scene_mm"] if regime == "original_cap" else calibration["peak_scene_mm"]
        assert_that(planned == {"total_mm": calibration["total_scene_mm"], "peak_mm": peak},
                    "Actual candidate changed the frozen dose allocation bound")
    return {"ordinary_config": result["actual_config"], "same_original_permit": True, "candidate_bounds": planned}


def lee(leaf, regime, permit):
    result_file = leaf / "RESULT.json"
    result = read(result_file)
    plan = read(BASELINE)
    identity = {"ordinary_result": pin(result_file), "regime": regime, "product": result["product"],
                "source_unchanged": result.get("source_unchanged"), "host_wall_ns": result["wall_ns"],
                "blender_exit": result.get("closed"), "scope_pin": pin(LOCK), "stages": stages(leaf)}
    if result.get("actual_config"):
        identity["actual_bound_permit"] = bound_permit(result, permit, regime, plan["lee_cold_baseline"])
    if result["status"] != "trial_saved":
        return {**identity, "status": "no_independently_reopened_draft", "ordinary_status": result["status"],
                "first_failure": result.get("reason") or result.get("failure"),
                "restored_exactly": result.get("exact_original_restored_after_refusal"),
                "refusal_metadata": result.get("refusal_metadata"), "shape_key": None,
                "eligible_for_natural": False, "note": "No result is assigned the metrics of a hypothetical field."}
    custody = media.verify_slot(leaf)
    active = exact(custody["independent_active_off_sources"])
    scope = read(LOCK)
    certification = numbers.lee_certification(active, permit)
    actual = numbers.read_geometry(active)
    motion = candidate_motion(actual, scope, permit, plan["lee_cold_baseline"], regime)
    boundaries = qualify_geometry(certification, plan)
    review = custody["ordinary_contacts_and_flips"]
    safety = (not any(certification["protection"].values()) and certification["mass_respects_reviewed_permit"]
              and certification["independent_folds"]["status"] == "passed"
              and review["status"] == "pass" and motion["under_declared_peak_with_rounding"]
              and motion["all_motion_outward_along_frozen_axis"])
    old = read(exact(scope["inherited_pinned_receipts"]["scoring/LEE_ACTUAL_ARMS_092.json"]))["B"]
    old_cold = numbers.read_geometry(exact(old["numeric"]["arrays"]))
    exact_baseline = all(np.array_equal(actual[k], old_cold[k]) for k in ("world", "off_world", "faces"))
    if regime == "old":
        assert_that(exact_baseline and motion["same_total"] and motion["same_peak"],
                    "Replayed A differs from the measured 092 physical stroke")
    qualified = bool(regime != "old" and safety and boundaries["passed"])
    return {**identity, "status": "cold_reopened_native_score", "measurement": certification,
            "strict_geometry_gate": boundaries, "actual_pose_and_artifact": custody, "actual_dose": motion,
            "actual_same_mesh_as_092": exact_baseline, "all_protections_pass": bool(safety),
            "qualifies_at_actual_geometry": qualified,
            "qualifies_in_same_total_regime": qualified and motion["same_total"],
            "eligible_for_natural_subject_to_real_app_and_controls": qualified and motion["same_total"],
            "independent_raw_target_shape_sha256": sha256(active.read_bytes()).hexdigest(),
            "openable_research_copy": custody["actual_file"]}


def artec(leaf):
    result_file = leaf / "RESULT.json"
    result = read(result_file)
    base, preview, restore = (leaf / f"ACTUAL_NATIVE_{role}.npz" for role in ("BEFORE", "PREVIEW", "RESTORED"))
    origin, dest, back = (numbers.read_geometry(path) for path in (base, preview, restore))
    assert_that(np.array_equal(origin["world_mm"], back["world_mm"])
                and np.array_equal(origin["faces"], dest["faces"])
                and np.array_equal(origin["faces"], back["faces"]), "Ordinary Artec did not restore")
    # The scoring API accepts before/preview arrays from a paired capture.
    pair = PRIVATE / "ARTEC_093_DRAFT_PAIR.npz"
    with pair.open("xb") as stream:
        np.savez_compressed(stream, zero_mm=origin["world_mm"], world_mm=dest["world_mm"], faces=origin["faces"])
    score = numbers.scored_artec(pair)
    return {"status": "ordinary_replay_and_revert", "source_result": pin(result_file),
            "closed_owner": result["closed"], "physical_original_restored_exactly": True,
            "new_ordinary_artec": score, "stage_evidence": stages(leaf),
            "older_independent_cold": read(LOCK)["artec"]["real_saved_prior"]}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("regime", choices=(*REGIMES, "artec"))
    cli.add_argument("slot", type=Path)
    cli.add_argument("--permit", type=Path, default=ARCHIVE / "engineering_inputs/LEE_READY.json")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    leaf = args.slot.resolve(strict=True)
    assert_that(leaf.is_relative_to(ROOT.resolve(strict=True)), "Current raw owned result only")
    report = artec(leaf) if args.regime == "artec" else lee(leaf, args.regime, read(args.permit))
    out = args.output or PRIVATE / f"{args.regime.upper()}_ACTUAL_093.json"
    assert_that(out.resolve().is_relative_to(PRIVATE.resolve()), "Independent 093 score outputs only")
    save(out, report)
    print(pin(out))
