"""Connect the four historical requests to actual replayed ordinary receipts."""
from collections import Counter
from pathlib import Path
import sys

import numpy as np

from freeze063 import HERE, PRODUCT, ROOT, pin, read, write

sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_yanyite_patch_060"))
from audit_ordinary060 import capture_summary, checked, equal_native, operation, require, rpc


REQUESTS = ROOT/"audit/FROZEN_062_FIRST_REQUESTS_FOR_063.json"
EXPECTED_B = "122100bcb6b6f0d5dd2d2023780a26fd73f25bd4"
EXPECTED_B_SOURCE = "369cc0751ed9b75275a08c7d76f7441d27374975a828aa5c790843c12d01b4e9"


def bound_request(rows, name, request, receipt):
    args=dict(request)
    summary=read(checked(receipt))
    selected=[row for row in rows if row["method"]=="tools/call" and row["request"]["name"]=="human_eye_local_refine"
              and row["request"]["arguments"].get("op")==name and row["request"]["arguments"]==args
              and row.get("body")==summary["body"] and row.get("is_error")==summary["is_error"]]
    require(len(selected)==1 and summary["arguments"]==args,"Typed ordinary receipt drifted from real persisted stdio")
    actual,=selected
    return {"actual_args":actual["request"]["arguments"],"actual_request":actual["sent"],"actual_response":actual["received"],
            "body":actual["body"],"is_error":actual["is_error"],"clock":actual["time"]}


def normalized(value):
    if isinstance(value,list):
        return [normalized(row) for row in value]
    if isinstance(value,dict):
        return {key:normalized(row) for key,row in value.items() if not key.endswith("_ns")
                and key not in {"scope_ref","reference_ref"}}
    return value


def replays(root, lanes, output):
    originals={row["slot"]:row for row in read(REQUESTS)["requests"]}
    observed={}
    for lane_name in lanes:
        lane=root/lane_name
        planned=read(lane/"PLAN.json")
        summary=read(lane/"RESULT.json")
        result_path=checked(summary["ordinary"])
        runtime=read(result_path)
        leaf=result_path.parent
        local=read(leaf/"LIVE_MARKS_063.json")["local_refine"]
        stage=read(checked(runtime["stage"]))
        arm=planned["arm"]
        rows=rpc(leaf)
        bind=operation(rows,"bind")
        native=leaf/"NATIVE_BEFORE.npz"
        read_after=checked(stage["after"])
        require(summary["status"]=="pass" and runtime["status"]=="replay_verified" and runtime["model_sessions"]==0
                and planned["model_turns"]==planned["preview_or_writes"]==0 and local["trial_limits"]=={"strengths":["moderate"],"attempts":1}
                and runtime["product"]==planned["product"] and ((runtime["product"]["commit"]==PRODUCT)==(arm=="A"))
                and equal_native(native,read_after) and not list((leaf/"delivery").glob("*.blend*"))
                and not any(item["method"]=="tools/call" and item["request"]["arguments"].get("op") not in {None,"bind","measure_sparse"} for item in rows),
                "Replay left ordinary source, current scope or read-only protocol")
        if arm=="B":
            require(runtime["product"]["commit"]==EXPECTED_B and runtime["product"]["identity"]["source_sha256"]==EXPECTED_B_SOURCE,
                    "Actual source changed after freezing the 063 candidate")
        scope=bind["body"]
        require(not bind["is_error"] and scope==stage["binding"], "Current scene did not legally bind before replayed old requests")
        readbacks={}
        for slot,pair in stage["requests"].items():
            prior=originals[slot]
            declared=prior["exact_natural_failed_first_request"]
            requested={**declared,"session_id":"local-refine-063","scope_ref":scope["scope_ref"]}
            alternate={**prior["replay_on_old_remove_only_points_selector"],"session_id":"local-refine-063","scope_ref":scope["scope_ref"]}
            require({k:v for k,v in requested.items() if k!="measurement_detail"}==alternate, "A fallback removed more than the rejected field")
            typed=bound_request(rows,"measure_sparse",requested,pair["wire_receipt"])
            old=bound_request(rows,"measure_sparse",alternate,pair["fallback_receipt"])
            require(not old["is_error"] and old["body"]["scope_ref"]==scope["scope_ref"]
                    and old["body"]["wrote_shape_key"] is False,"Other real legal sparse read failed or obtained mutation authority")
            if arm=="A":
                require(typed["is_error"] and typed["body"]["error"]==prior["literal_ordinary_actual_error"], "Old exact initial error failed to reproduce")
            else:
                measured=typed["body"]["current_mark_readback"]
                require(not typed["is_error"] and measured["current_state"]=="original_bound_shape"
                        and measured["scope_ref"]==scope["scope_ref"] and measured["preview_ref"] is None
                        and measured["base_geometry_sha256"]==measured["evaluated_geometry_sha256"]==scope["base_geometry_sha256"]
                        and typed["body"]["wrote_shape_key"] is False and measured["trial_attempts_remaining"]==1
                        and ("prestroke_check" in typed["body"])==("strength" in declared),
                        "Selected replay relabelled reference, response type or unused native allowance")
                if planned["foreground"]:
                    control=read(leaf/"PHYSICAL_FOREGROUND.json")
                    old_rays,new_rays=(control[key] for key in ("first_hit_before","first_hit_with_foreground"))
                    blocked=control["affected_triangle"]
                    points={marker["triangle"]:marker for marker in measured["marks"]}
                    mark=points[blocked]
                    require(new_rays["binding_ray"]==old_rays["binding_ray"] and blocked!=control["binding_triangle"]
                            and new_rays[str(blocked)][control["affected_camera"]]["object"]==control["disposable_test_object"]
                            and measured["status"]=="partial" and measured["measured_mark_count"]==2 and measured["registered_mark_count"]==3
                            and mark["visibility"]["status"]=="unknown" and not any(s in mark for s in (
                                 "actual_outward_since_bind_mm","actual_remaining_to_authored_interval_mm","authored_outward_interval_mm"))
                            and all(p["visibility"]["status"]=="verified" for row,p in points.items() if row!=blocked),
                            "True partial observation reused stale blocked point or suppressed still visible content")
                else:
                    require(measured["status"]=="measured" and measured["measured_mark_count"]==measured["registered_mark_count"]
                            and all(p["actual_outward_since_bind_mm"]==0 for p in measured["marks"]),
                            "Points replay did not describe actual original zero draft")
            readbacks[slot]={"documented_old_raw":prior["business_frame"],"same_request_with_points":typed,"ordinary_legacy_legal":old}
        observed[lane_name]={"arm":arm,"role":summary["fixture"],"foreground_control":planned["foreground"],
                             "real_scene_bind":bind["sent"],"source_wire":readbacks,"local_before":pin(native),"local_after":pin(read_after),
                             "cost_and_cleanup":capture_summary(leaf,runtime,rows)}
    times=Counter((lane["arm"],slot) for lane in observed.values() if not lane["foreground_control"] for slot in lane["source_wire"])
    require(all(times[(arm,slot)]==1 for arm in ("A","B") for slot in originals),"Need the four exact replays in both arms before aggregate")
    checks={}
    for slot in originals:
        out_a,out_b=[next(lane["source_wire"][slot] for lane in observed.values()
                         if not lane["foreground_control"] and lane["arm"]==arm and slot in lane["source_wire"]) for arm in ("A","B")]
        path_a,path_b=[point["ordinary_legacy_legal"]["body"] for point in (out_a,out_b)]
        require(normalized(path_a)==normalized(path_b),"Candidate changed the old actual sparse default or legacy pre-stroke response")
        checks[slot]={"unchanged_legacy_body_excluding_actual_time_and_fresh_scope":True,
                      "A_original_bytes":out_a["ordinary_legacy_legal"]["actual_response"]["bytes"],
                      "B_original_bytes":out_b["ordinary_legacy_legal"]["actual_response"]["bytes"],
                      "B_explicit_points_bytes":out_b["same_request_with_points"]["actual_response"]["bytes"]}
    write(output,{"status":"four_real_wires_old_denial_and_valid_new_readback", "frozen_originals":pin(REQUESTS),
                  "tested_replays":observed,"semantic_parity_of_original_paths":checks,"models":0,
                  "scope_note":"Replays measure their actual original bound shape in freshly isolated sessions. Later true live draft readbacks need independent proof."})


def actual_tool(leaf,rows,tag,op):
    path=leaf/(tag+".json")
    return bound_request(rows,op,read(path)["arguments"],pin(path))


def true_active_control(lane, output):
    plan=read(lane/"PLAN.json")
    summary=read(lane/"RESULT.json")
    run=checked(summary["ordinary"])
    result=read(run)
    leaf=run.parent
    stage=read(checked(result["stage"]))
    rows=rpc(leaf)
    ids=read(leaf/"REAL_ACTIVE_DRAFT.json")
    config=read(leaf/"LIVE_TRUSTED_DRAFT_063.json")["local_refine"]
    require(summary["status"]=="pass" and result["status"]=="live_read_and_true_revert_verified" and plan["models"]==summary["models"]==0
            and result["product"]["commit"]==EXPECTED_B and result["product"]["identity"]["source_sha256"]==EXPECTED_B_SOURCE
            and config["trial_limits"]=={"strengths":["light","moderate"],"attempts":1}
            and config["partial_light"] and not config.get("measurement"), "Live controlled active/budget authorization or candidate changed")
    by_tag={key:actual_tool(leaf,rows,tag,op) for key,tag,op in (
        ("preview","OPERATOR_PREVIEW","preview"),("points","CURRENT_MARK_POINTS","measure_sparse"),
        ("read_with_forecast_attempt","CURRENT_AFTER_CAP_WITH_STRENGTH","measure_sparse"),("old","CURRENT_LEGACY_MEASURE","measure_sparse"),
        ("review","CURRENT_PROTECTION_REVIEW","review"),("wrong_token","WRONG_DRAFT","measure_sparse"),
        ("bad_strength","UNKNOWN_STRENGTH","measure_sparse"),("conflicting_half","CONFLICTING_PLAN","measure_sparse"),
        ("revert","OPERATOR_REVERT","revert"),("expired_token","REVERTED_DRAFT","measure_sparse"))}
    values={tag:row["body"] for tag,row in by_tag.items()}
    proof=values["points"]["current_mark_readback"]
    actuated=values["read_with_forecast_attempt"]
    root=ids["preview"]
    snapshot=checked(ids["actual_native"]["active"])
    before=checked(ids["actual_native"]["base"])
    require(not equal_native(before,snapshot) and equal_native(snapshot,checked(stage["same_native"]))
            and equal_native(before,checked(stage["after_revert"])) and equal_native(before,checked(stage["after_expired_check"]))
            and values["revert"]["base_evaluated_geometry_exact"] and root==values["preview"]
            and values["old"]==stage["legacy"] and values["review"]==stage["review"]
            and values["points"]==stage["report"] and actuated==stage["explicit"] and not list((leaf/"delivery").glob("*.blend*")),
            "Actual active points or later ordinary restoration lacks same native identity")
    require(proof==actuated["current_mark_readback"] and proof["current_state"]=="active_preview"
            and proof["preview_ref"]==root["preview_ref"] and proof["evaluated_geometry_sha256"]==root["evaluated_geometry_sha256"]
            and proof["scope_ref"]==ids["scoped_current_identity"]["scope_ref"] and proof["trial_attempts_remaining"]==0
            and actuated["prestroke_check"]["trial_attempts_remaining"]==0
            and actuated["prestroke_check"]["decision"]=="trial_attempt_limit_reached"
            and "prestroke_check" not in values["points"] and "strength_feasibility" not in actuated
            and "current_mark_readback" not in values["old"] and proof["healthy_ideal_depth"]["status"]=="unknown",
            "An after-cap current read consumed a budget, reused predicted data or relabelled the current preview")
    # Read coordinates from the ordinary scenario's source/prospective stage;
    # independently relate each actual packet to actual observed material points.
    axis=np.asarray(config["registration"]["view_direction_outward"],dtype=float)
    axis/=np.linalg.norm(axis)
    authored=proof["marks"]
    lower=[]
    with np.load(before,allow_pickle=False) as a, np.load(snapshot,allow_pickle=False) as b:
        for mark,legacy in zip(authored,values["old"]["marked_target_measurement"],strict=True):
            tri=a["triangles"][mark["triangle"]]
            distances=(b["world"][tri]-a["world"][tri])*config["registration"]["units_m"]*1000
            measure=np.asarray(mark["barycentric"])@distances
            residual=np.asarray(mark["authored_outward_interval_mm"])-(measure@axis)
            actual=float(measure@axis)
            near=bool(abs(residual[0])<=.105)
            lower.append(near)
            require(tri.tolist()==mark["vertices"] and abs(actual-mark["actual_outward_since_bind_mm"])<=2e-9
                    and abs(actual-legacy["axial_change_mm"])<=2e-9 and np.allclose(residual,mark["actual_remaining_to_authored_interval_mm"],atol=2e-9,rtol=0)
                    and mark["lower_endpoint_within_arrival_tolerance"]==near and not mark["whole_interval_within_arrival_tolerance"],
                    "Measured straight actual ordinate, old read or registered lower-end decision not reproduced from current native state")
        allowed=set(config["registration"]["transition_vertices"])
        protected={i for v in config["registration"]["hard_regions"].values() for i in v}
        moved=set(np.flatnonzero(np.any(a["local"]!=b["local"],axis=1)).tolist())
        require(moved<=allowed and not moved&protected and len(moved)==10,"Native protection or movement set changed")
    require(lower==([False,True] if plan["kind"]=="light" else [True,True]), "Expected light/full decisions differ in actual saved-start proof")
    for key in ("wrong_token","bad_strength","conflicting_half","expired_token"):
        require(by_tag[key]["is_error"] and "current_mark_readback" not in values[key] and not values[key].get("host_mutation_started",False),
                "Invalid or expired branch recovered an illegal current measure or mutation")
    touched=Counter(row["request"]["arguments"].get("op") for row in rows if row["method"]=="tools/call")
    require(touched["preview"]==touched["revert"]==1 and touched["commit"]==0,"Actual engineering lane wrote more than one owned trial or saved")
    write(output,{"status":"one_real_preview_live_truth_read_control_and_exact_revert", "ordinary_native_kind":plan["kind"],
                  "actual_scope_and_preview":ids["scoped_current_identity"],"actual_native_private":ids["actual_native"],
                  "lower_endpoint_expected_from_real_arrays":lower,"actual_live_actions":by_tag,"before":pin(before),"active":pin(snapshot),
                  "actual_final_restored":stage["after_expired_check"],"itemized_cost_and_process_results":capture_summary(leaf,result,rows)})


if __name__=="__main__":
    import argparse

    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--ordinary",type=Path,default=ROOT/"ordinary")
    cli.add_argument("--lanes",nargs="+")
    cli.add_argument("--active",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    if args.active:
        true_active_control(args.active,args.out)
    else:
        replays(args.ordinary,args.lanes,args.out)
