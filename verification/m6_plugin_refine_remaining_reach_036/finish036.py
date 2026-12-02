"""Decide the frozen ordinary and mathematical gates for the isolated 036 product."""
from pathlib import Path

from review036 import B, FAMILIES, get_fields, normal_reply
from run036 import FREEZE, ROOT, checked, pin, put, read

CHECKS={}


def record(name,value):
    CHECKS[name]=bool(value)


def one(pair):
    row,=pair
    return row


def main():
    raw=ROOT/"scoring/evidence_001/RESULT.json"
    measured=read(raw)
    reference_path=ROOT/"independent_001/RESULT_WIDENED.json"
    reads=read(reference_path)["cases"]
    math_path=ROOT/"numeric_product_001/RESULT.json"
    test=read(math_path)["numerical"]
    cap=read(FREEZE)["cost"]
    record("independent_exact_small_problem_enumeration",test["bounded_against_exact_integer_optimum"]==1296
           and len(test["named"])==9)
    displayed={}
    for family,pair in measured["normal"].items():
        record(family+"_same_program_requested_work_and_cost",all(pair["checks"].values()))
        stage=B/(family+"_open")
        preview=normal_reply(stage,"ACTUAL_TRANSITION_PREVIEW")
        actual=preview["transition_detection"]["observed_repair"]
        expected=reads[family]["counts"]
        values=pair["new_read_only_blocks"]
        proof=one(values["ACTUAL_TRANSITION_PREVIEW"])
        record(family+"_observed_effect_exact",
               (actual["comparable_points"],actual["before_remaining_dent_points"],
                actual["trial_remaining_dent_points"],actual["confirmed_improved_points"])==
               tuple(expected[k] for k in ("both_qualified","before_dent","after_dent","confirmed_improved"))
               and not actual["before_only_points"] and not actual["trial_only_points"]
               and not actual["neither_endpoint_qualified_points"])
        bound=reads[family]["lower_bound"]["minimum_remaining_points_with_every_edge_also_padded"]
        record(family+"_from_same_medium_bound",
               proof["status"]=="positive_lower_bound" and proof["basis"]=="same_selected_medium_replan_of_one_bounded_stroke"
               and 0<proof["at_least_known_points_still_above_tolerance"]<=bound
               and proof["at_least_known_points_still_above_tolerance"]<=actual["trial_remaining_dent_points"]
               and proof["basis_preview_ref"]==normal_reply(stage,"SELECTED_MEDIUM")["preview_ref"]
               and proof["basis_geometry_sha256"]==normal_reply(stage,"SELECTED_MEDIUM")["evaluated_geometry_sha256"]
               and proof["basis_shape_key_coordinate_sha256"]==normal_reply(stage,"SELECTED_MEDIUM")["shape_key_coordinate_sha256"]
               and proof["basis_reference_sha256"]==preview["transition_detection"]["binding"]["approved_reference_sha256"]
               and proof["joint_reachability"]=="not_certified" and proof["writes"]==0
               and proof["requests_further_edit"] is False and proof["wall_ns"]<=cap["maximum_computation_wall_ns"])
        record(family+"_cached_current_trial_not_a_plan",not values["TRANSITION_READ"] and all(one(values[k])==proof
                   for k in ("READ_ASSIST_SUMMARY","REPEAT_ASSIST_SUMMARY","READ_DETECTION_POINTS"))
               and not list(get_fields(normal_reply(stage,"REVIEW_MEDIUM_BEFORE_TRIAL"),"observed_repair")))
        displayed[family]={"actual":actual,"proof":proof}
    for family,arms in measured["rollbacks"].items():
        record(family+"_real_write_after_occlusion_restores_only_medium",
               all(r["exactly_restored"] and r["correctly_forbidden"] and r["no_success_from_rejection"]
                   and r["scope_trials"]==[1,2] and not r["retained_actual_blocks"] and not r["reply_blocks"]
                   for r in arms.values()))

    reg=ROOT/"engineering/regressions_001"
    retained=[]
    for family in FAMILIES:
        leaf=reg/(family+"_point_only")
        cert=read(leaf/"RESULT.json")
        stage=read(checked(cert["stage"]))
        retained.append(cert)
        name="READ_DETECTION_POINTS" if (leaf/"READ_DETECTION_POINTS.json").is_file() else "READ_RETAINED_MEDIUM"
        detector=normal_reply(leaf,name)["transition_detection"]
        target={"face":7310,"richie":19021}[family]
        row=next(p for p in detector["points"] if p["source_vertex"]==target)
        proof=detector.get("remaining_reach")
        record(family+"_static_hidden_not_counted_or_written",row["classification"]=="unknown"
               and not row["within_authorized_write_support"] and row["new_displacement_mm"]==0
               and row["signed_residual_mm"] is None and row["before_signed_residual_mm"] is None
               and (proof is None or (proof["unknown_points"]>=1
                   and proof["comparable_points"]<proof["requested_points"]
                   and proof.get("representative_point_bound",{}).get("source_vertex")!=target)))
    wrong=read(reg/"face_wrong_layer/RESULT.json")
    record("wrong_layer_rejected",wrong["status"]=="wrong_layer_refused")
    controls=ROOT/"secondary/ordinary_001"
    hist=read(controls/"historical/RESULT.json")
    past=read(checked(hist["detection"]))["body"]["transition_detection"]
    record("archived_proof_never_current",hist["status"]=="historical_ordinary_readback"
           and past["binding"]["historical_trial"]["is_current_live_draft"] is False and not past.get("remaining_reach")
           and not past.get("observed_repair") and past["center"]["change_mm"] is None)
    wind=read(controls/"fengchi/RESULT.json")
    record("fengchi_true_no_reference_motion",wind["status"]=="verified_no_authorized_reference" and wind["movement"]>0)
    record("targeted_and_read_controls_closed",all(row["gui_close"]["status"]=="pass" for row in retained+[wrong])
           and all(row["owned_close"]["status"]=="pass" for row in (hist,wind)))
    passed=all(CHECKS.values())
    put(ROOT/"scoring"/"FINAL.json",{"status":"pass" if passed else "failed","checks":CHECKS,
        "passed":sum(CHECKS.values()),"denominator":len(CHECKS),"ordinary_evidence":pin(raw),
        "independent_reference":pin(reference_path),"numerical_gate":pin(math_path),
        "actual_readbacks":displayed,"model_sessions":0,"deployments":0})
    print("PASS" if passed else "FAIL",len(CHECKS),[k for k,v in CHECKS.items() if not v])


if __name__=="__main__":
    main()
