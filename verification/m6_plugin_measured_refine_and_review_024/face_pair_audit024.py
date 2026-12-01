"""Audit the Face reference pilot pair and preserved failures without a Blender run."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from face_engineering024 import ROOT, old, native_array


def row_receipts(folder, name):
    leaf = folder / name
    status = old.read(leaf / "RESULT.json")
    checks = old.read(leaf / "PHYSICAL_REVIEW.json")["business"]["checks"]
    review = checks["contact_and_face_orientation"]
    cost_names = ("BOUND","BEFORE","PREVIEW","ACTIVE_MEASURE","PHYSICAL_REVIEW","VIEW","SAVE","REOPENED_MEASURE")
    costs = {name:old.read(leaf/f"{name}.json")["wall_ns"] for name in cost_names}
    verified = old.read(leaf/"VERIFICATION_FIRST.json")
    verification = verified["body"]["verification"]
    clock = verified["clock"]
    costs["verify_delivery_call"] = clock["received_ns"]-clock["start_ns"]
    costs["independent_scores_blender"] = old.read(leaf/"independent_native_scoring/PROCESS.json")["wall_ns"]
    old.need(all(rec["status"]=="pass" for rec in (checks,review,review["contacts"],review["flips"])),
             "Current single-pose endpoint physical checks did not pass")
    return {"result":status,"status_record":old.pin(leaf/"RESULT.json"),"score":old.read(leaf/"SCORE.json"),
            "score_record":old.pin(leaf/"SCORE.json"),"costs_ns":costs,"wall_ns":status["wall_ns"],
            "within_verify_reopen_worker_ns":verification["process"]["duration_ns"],
            "unassigned_setup_observe_or_cleanup_ns":status["wall_ns"]-sum(costs.values()),
            "visible_png_bytes":sum(r["bytes"] for r in old.read(leaf/"VIEW.json")["business"]["images"]),
            "check_summary":{"corner_normals_at_unchanged_points":checks["unchanged_position_changed_corner_normals"],
                "max_normal_delta_at_fixed_points_deg":checks["max_evaluated_normal_delta_deg_on_fixed_positions"],
                "changed_faces":review["changed_face_count"],"new_crossing":review["contacts"]["new_penetration_count"],
                "unknown_pair":review["contacts"]["unknown_pair_count"],"flips":review["flips"]["fail_count"],
                "contact_scope":review["scope"]}}


def classify(first, final, out):
    base = row_receipts(first,"face_fixed")
    candidate = row_receipts(final,"face_measured")
    first_attempt = row_receipts(first,"face_measured")
    richie = row_receipts(final,"richie_underfill")
    no_writes = [old.read(first/name/"RESULT.json") for name in ("richie_overfill","richie_normal","face_reference_hidden")]
    expected = [("no_known_writable_outward_deficit","kept_original",-1),("no_known_writable_outward_deficit",
                                                                         "kept_original",0),
                ("no_authorized_corresponding_reference","kept_original",None)]
    for control, (reason,status,sign) in zip(no_writes,expected,strict=True):
        depth = control["target_depth_mm"]
        old.need(control["status"] == status and control["reason"] == reason and
                 (depth is None if sign is None else np.sign(depth)==sign), "A fixed no-write comparison did not hold")

    face_plan = next(row for row in old.read(first/"FROZEN_INPUTS.json")["rows"] if row["id"]=="face_measured")
    initial = native_array(face_plan["before_native"]["arrays"])
    changed = native_array(first_attempt["result"]["independent_native_read"]["arrays"])["world"]-initial["world"]
    edges = np.unique(np.sort(initial["triangles"][:, [[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    i,j = edges.T
    difference = np.linalg.norm(initial["world"][i]-initial["world"][j],axis=1)
    first_attempt["actual_edge_gradient"] = float(np.max(np.linalg.norm(changed[i]-changed[j],axis=1) /
                                                          np.maximum(difference,1e-12)))
    before = base["score"]["before"]
    fixed, measured = (r["score"]["after"] for r in (base,candidate))
    old.need(candidate["score"]["before"]==before and candidate["score"]["actual_edge_gradient"]<=.55,
             "Fresh fixed and measured lanes do not share an original source or native gradient budget")
    for repaired in (base,candidate,richie):
        facts = repaired["score"]
        old.need(not (facts["originally_normal_moved"] or any(facts["hard_moved"].values())
                      or facts["unmatched_or_unwritable_changed"] or facts["after"]["writable_overfill_area_mm2"]),
                 "A repaired endpoint exceeded source and movement protection")
    orig = old.read(ROOT.parent/"M6-PLUGIN-DENT-MEASURE-AND-VIEW-023/measurement_assets_002/QUALIFIED_INPUTS.json")
    old_fixed = native_array(orig["face"]["s72"]["reader"]["arrays"])["world"]
    current_fixed = native_array(base["result"]["independent_native_read"]["arrays"])["world"]
    old.need(np.array_equal(old_fixed,current_fixed), "Reexecuted fixed stroke differs from actual old delivery")
    rms = fixed["writable_rms_3d_mm"]-measured["writable_rms_3d_mm"]
    depth = fixed["anchor_mm"]-measured["anchor_mm"]
    difference_guard = .005
    old.need(rms>difference_guard and depth>difference_guard, "Final Face improvement does not exceed registered uncertainty")
    old.put(out,{
        "status":"pass","decision":"adopt_the_simple_bounded_axial_residual",
        "same_authorized_authored_start":True,"same_reference_scene":True,"same_022_light_stroke_cap_mm":.68,
        "actual_historical_fixed_delivery_reproduced_exact_native_world_coordinates":True,
        "additional_algorithm_branches":0,"fixed":base,"measured":candidate,"richie_underfill":richie,
        "initial_unreserved_attempt":first_attempt,"final_formula_rounding_correction":
            "same algorithm, cap with 2 µm and per-edge 4 µm native coordinate reserve, reject if actual cap or .55 geometry slope fails",
        "controls_zero_write":no_writes,"max_point_and_aggregate_comparison_uncertainty_mm":difference_guard,
        "relative_to_fixed":{"extra_writable_rms_improvement_mm":rms,
            "extra_writable_rms_improvement_pct":rms/fixed["writable_rms_3d_mm"]*100,
            "extra_anchor_improvement_mm":depth,
            "extra_remaining_dent_area_removed_mm2":fixed["writable_dent_area_mm2"]-measured["writable_dent_area_mm2"],
            "all_writable_within_tolerance":measured["writable_dent_area_mm2"]==0},
        "durations_apply_to_this_engineering_only":True,"model_turns":0})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first",type=Path)
    parser.add_argument("final",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    classify(args.first,args.final,args.output)
