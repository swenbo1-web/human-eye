"""Rebind ordinary pre-stroke evidence to the exact private native transaction."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from freeze062 import HERE, PRODUCT, ROOT, pin, read, write

sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_yanyite_patch_060"))
from audit_ordinary060 import capture_summary, checked, equal_native, operation, require, rpc


def tool_receipt(leaf, actual, name):
    raw = read(leaf/(name+".json"))
    require(raw["arguments"] == actual["request"]["arguments"] and raw["body"] == actual["body"]
            and raw["is_error"] == actual["is_error"] and raw["tool"] == actual["request"]["name"], "Ordinary tool summary does not rebind to raw authenticated stdio")
    return {"args": raw["arguments"], "ordinary_request": actual["sent"], "ordinary_response": actual["received"],
            "reported_is_error": raw["is_error"], "business_clock": actual["time"], "whole_tool_reply_utf8_bytes":raw["full_reply_utf8_bytes"]}


def baseline(root, out):
    by_case = {}
    for case in ("yanyite", "yunhex"):
        directory = root/f"a_{case}_001"
        summary = read(directory/"RESULT.json")
        result_file = checked(summary["raw"])
        result = read(result_file)
        leaf = result_file.parent
        rows = rpc(leaf)
        stage = read(checked(result["stage"]))
        chosen = read(leaf/"PUBLIC_INPUT.json")
        plan = read(directory/"PLAN.json")
        require(summary["status"] == "pass" and result["status"] == "baseline_read_closed" and stage["preview_requests"] == 0
                and result["product"]["commit"] == PRODUCT and result["model_sessions"] == 0 == stage["models"]
                and plan["exact_product"] == result["product"] and pin(checked(chosen["asset"]))["sha256"] == chosen["asset"]["sha256"],
                "Baseline source asset, actual source, arm or pre-stroke conditions changed")
        bound, marks, depth = (operation(rows,name) for name in ("bind", "measure_sparse", "measure"))
        require(len([item for item in rows if item["method"]=="tools/call"]) == 4
                and not bound["is_error"] and bound["body"] == stage["bound"] and marks["body"] == stage["sparse"]
                and depth["body"] == stage["other_current_read"] and depth["body"]["writes"] == 0
                and marks["body"]["wrote_shape_key"] is False
                and marks["body"]["preview_ref"] is bound["body"].get("preview_ref") is None
                and marks["body"]["scope_ref"] == depth["body"]["scope_ref"] == bound["body"]["scope_ref"]
                and equal_native(leaf/"NATIVE_BEFORE.npz", checked(stage["exact_native_after"])) and not list((leaf/"delivery").glob("*.blend*")),
                "Old read-only scenario had an unsafe tool sequence, mutated state or mixed native binding")
        m, d = marks["body"], depth["body"]
        require(d["status"] == "target_depth_unknown" and d["reason"] == "no_authorized_corresponding_reference"
                and d["target_depth_mm"] is None, "Existing local measure has valid independent healthy target evidence")
        if case == "yanyite":
            require(m["status"] == "insufficient_evidence" and not m["marked_target_measurement"]
                    and m["target_evidence"]["reason"] == "local_refine_sparse_source_triangle_not_inside_supported_skin",
                    "Actual original precise early read truncation did not reproduce")
        else:
            require(m["status"] == "measured" and len(m["marked_target_measurement"]) == 2 and m["target_evidence"]["status"] == "qualified",
                    "Original lawful positive register or ordinary observations changed")
        opts = m.get("strength_feasibility")
        by_case[case] = {"real_selected_input":pin(checked(chosen["asset"])),"exact_toolwise_cost_and_custody":capture_summary(leaf,result,rows),
                         "raw_bind":tool_receipt(leaf,bound,"ORDINARY_BIND"),"raw_sparse":tool_receipt(leaf,marks,"ORDINARY_SPARSE"),
                         "raw_floor_measure":tool_receipt(leaf,depth,"ORDINARY_MEASURE"),"sparse_target_status":m["status"],
                         "sparse_markers":m["marked_target_measurement"],"source_impl_reason":m["target_evidence"].get("reason"),
                         "ordinary_local_shape_measure":d,"actual_old_available_strength_result":opts,
                         "same_geometry_before":pin(leaf/"NATIVE_BEFORE.npz"),"same_geometry_after":stage["exact_native_after"]}
    write(out,{"status":"actual_baseline_readonly_yanyite_observation_gap", "cases":by_case,
               "denominator":"Two zero-model ordinary old-product scenarios; this finding concerns actual fixed configs. The enabled old guided forecast for a qualifying case must be measured independently if selected for formal."})


def match_tool(rows, leaf, tag, op):
    copy=read(leaf/(tag+".json"))
    actual=operation(rows,op,copy["arguments"])
    return actual,tool_receipt(leaf,actual,tag)


def detached_foreground(leaf, control, marks):
    witness=read(leaf/"PHYSICAL_FOREGROUND.json")
    before,after=(witness[key] for key in ("first_hit_before","first_hit_with_foreground"))
    identifier=str(witness["affected_triangle"])
    blocked=[mark for mark in marks if mark["triangle"] == int(identifier)][0]
    first_before,first_after=(hit[identifier][witness["affected_camera"]] for hit in (before,after))
    require(witness["status"] == "pass" and witness["saved"] is False and witness["binding_triangle"] != int(identifier)
            and before["binding_ray"] == after["binding_ray"] and first_before["object"] == before["binding_ray"]["object"]
            and first_after["object"] == witness["disposable_test_object"] and first_after["object"] != first_before["object"]
            and all(after[mark][view] == ray for mark,group in before.items() if mark != "binding_ray"
                    for view,ray in group.items() if mark != identifier or view != witness["affected_camera"]),
            "Physical control failed to isolate one nonbinding marker with actual native visibility")
    require(control["decision"] == "needs_source_visibility_evidence" and blocked["visibility"]["status"] != "verified"
            and not any(k in blocked for k in ("authored_outward_interval_mm", "actual_outward_since_bind_mm", "relaxed_reach"))
            and all(mark["visibility"]["status"] == "verified" for mark in marks if mark["triangle"] != int(identifier)),
            "Partial-view foreground gave an unproved numeric mark or erased the valid rest")
    return {"actual_foreground":pin(leaf/"PHYSICAL_FOREGROUND.json"), "real_lost_triangle":int(identifier),
            "lost_camera":witness["affected_camera"],"binding_retained":witness["binding_triangle"],
            "actual_distinct_foremost_occluder":first_after["object"],"position_before_m":first_before["point"],"position_after_m":first_after["point"]}


def candidate(lane, expected_commit, output):
    aggregate = read(lane/"RESULT.json")
    run = checked(aggregate["receipt"])
    result = read(run)
    leaf = run.parent
    plan = read(lane/"PLAN.json")
    stage = read(checked(result["stage"]))
    rows = rpc(leaf)
    bound,_ = match_tool(rows,leaf,"ORDINARY_BIND","bind")
    default,default_pin=match_tool(rows,leaf,"DEFAULT_SPARSE","measure_sparse")
    explicit,explicit_pin=match_tool(rows,leaf,"EXPLICIT_PRESTROKE","measure_sparse")
    data=explicit["body"]
    check=data["prestroke_check"]
    case, variant=aggregate["case"],aggregate["variant"]
    require(aggregate["status"]=="pass" and aggregate["product"]==result["product"]==plan["product"]
            and result["product"]["commit"]==expected_commit and result["model_sessions"]==0
            and bound["body"] == stage["bound"] and not bound["is_error"] and bound["body"]["status"]=="bound"
            and plan["variant"]==variant and plan["original_max_trials"] == check["trial_attempts_remaining"] == 1
            and explicit["request"]["arguments"]["strength"] == check["strength"] == plan["original_authorized_strength"] == "moderate"
            and check["authorized_strengths"] == ["moderate"] and data["scope_ref"]==bound["body"]["scope_ref"]
            and data["base_geometry_sha256"]==data["evaluated_geometry_sha256"]==bound["body"]["base_geometry_sha256"]
            and data["preview_ref"] is None and data["wrote_shape_key"] is False
            and data==stage["opt_in"] and default["body"]==stage["legacy_sparse"] and "prestroke_check" not in default["body"]
            and check["healthy_ideal_depth"]["status"]=="unknown" and check["per_point_bounds_spend_same_budget_independently"]
            and not list((leaf/"delivery").glob("*.blend*")) and equal_native(leaf/"NATIVE_BEFORE.npz",checked(stage["exact_after_reads"])),
            "Ordinary new route, exact draft identity, original allowance, read-only state or opt-in boundary invalid")
    marks=check["marks"]
    scene=read(leaf/"PUBLIC_INPUT.json")
    native_input=pin(checked(scene["asset"]))
    proof={"ordinary_preflight_path":pin(run),"frozen_source":native_input,"case":case,"variant":variant,
           "ordinary_gate_commit":expected_commit,"actual_nonopted_route":default_pin,"actual_opted_route":explicit_pin,
           "prehistorical_geometry_read_and_unchanged":stage["exact_after_reads"],"actual_scope_and_shape":data["base_geometry_sha256"],
           "business_and_owned_exit":capture_summary(leaf,result,rows),"same_dynamic_requested_trial_allowance_at_read":check["trial_attempts_remaining"],
           "actual_opted_facts":check,"actual_feasibility":data.get("strength_feasibility")}
    if variant=="foreground":
        require(case.startswith("yanyite") and not plan["mesh_trial_allowed"] and len(marks)==3,"Unexpected native foreground authorization")
        proof["isolated_noncenter_first_hit"]=detached_foreground(leaf,check,marks)
    elif case.startswith("yanyite"):
        require(check["decision"]=="unsupported_by_original_stroke" and len(marks)==3
                and all(mark["visibility"]["status"]=="verified" and mark["actual_outward_since_bind_mm"]==0 for mark in marks)
                and not plan["mesh_trial_allowed"] and data.get("strength_feasibility") is None,
                "Clear actual Yanyite was called occluded/available or granted a real write")
    else:
        feasibility=data["strength_feasibility"]
        require(len(marks)==2 and check["decision"]=="original_native_forecast_calculable"
                and len(feasibility["options"])==1 and feasibility["options"][0]["status"]=="calculable"
                and all(mark["visibility"]["status"]=="verified" and mark["actual_outward_since_bind_mm"]==0 for mark in marks),
                "The true matched Yunhex read did not contain the original solver proof at the old authorized strength")
    actions=[row["request"]["arguments"].get("op") for row in rows if row["method"]=="tools/call"]
    if variant=="preview_revert":
        require(actions.count("preview")==actions.count("revert")==1 and plan["mesh_trial_allowed"] and case=="yunhex",
                "Only one real engineering-positive trial and revert are within scope")
        preview,used=match_tool(rows,leaf,"TRUE_QUALIFIED_TRIAL","preview")
        revert,restored=match_tool(rows,leaf,"EXACT_REVERT","revert")
        require(not preview["is_error"] and not revert["is_error"] and preview["body"]==stage["preview"] and revert["body"]==stage["revert"]
                and preview["body"]["status"]=="previewed" and revert["body"]["base_evaluated_geometry_exact"]
                and not equal_native(leaf/"NATIVE_BEFORE.npz",checked(stage["native_trial"]))
                and equal_native(leaf/"NATIVE_BEFORE.npz",checked(stage["after_revert"])), "One actual preview could not be matched and restored")
        proof["actual_separate_engineering_preview_and_revert"]={"preview":used,"reverted":restored,"native_trial":stage["native_trial"],"exact_restored":stage["after_revert"]}
    else:
        require(not {"preview","commit","revert"}&set(actions),"Readonly candidate acted on the scene")
    if variant=="reject":
        errors={}
        security=("wrong_session","FOREIGN_SESSION","measure_sparse"),("stale_scope","STALE_SCOPE","measure_sparse"),(
                   "forbidden_strength","FORBIDDEN_STRENGTH","measure_sparse"),("unsupported_strength","UNSUPPORTED_STRENGTH","measure_sparse"),(
                   "forged_protection","FORGED_PROTECTION","bind")
        for kind,tag,op in security:
            refused,receipt=match_tool(rows,leaf,tag,op)
            response=refused["body"]
            require(stage["security_controls"][kind]==response and not response.get("host_mutation_started",False),
                    "Rejected route does not match the true read/permissions")
            if kind=="forbidden_strength":
                choice=response["prestroke_check"]
                require(choice["decision"]=="strength_not_authorized" and choice["authorized_strengths"]==["moderate"]
                        and choice["trial_attempts_remaining"]==1 and choice["total_displacement_cap_mm"] is None
                        and choice["peak_displacement_cap_mm"] is None and not response["next_actions"]
                        and "strength_feasibility" not in response and all("relaxed_reach" not in row for row in choice["marks"]),
                        "Nonpermitted strength returned a usable upper bound, proposal or action")
                reason=choice["decision"]
            else:
                require(refused["is_error"] and "prestroke_check" not in response,"Rejected route acquired a diagnostic above authority")
                reason=response.get("error")
            errors[kind]={"actual":receipt,"ordinary_reason":reason}
        require(equal_native(leaf/"NATIVE_BEFORE.npz",checked(stage["after_controls"])),"Rejection changed the actual bound source")
        proof["real_rejected_ordinary_inputs"]=errors
    write(output,{"status":"verified_actual_candidate_ordinary_control", **proof})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase",nargs="?",choices=("baseline","candidate"),default="baseline")
    cli.add_argument("--ordinary",type=Path,default=ROOT/"ordinary")
    cli.add_argument("--commit")
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    if args.phase=="baseline":
        baseline(args.ordinary,args.out)
    else:
        candidate(args.ordinary,args.commit,args.out)
