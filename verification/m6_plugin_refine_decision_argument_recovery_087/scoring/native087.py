"""Score the two original points after a genuine rejected request and separate ordinary retry."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from replay086_087 import ROOT,OLD,book
from native086 import true_view,independent_equal_geometry
from native085 import verify_cold
from ordinary084 import observed_sections,raw_engineering_calls,two_post_trial_bases
from score078 import draft_score
from section084 import PairedSection,pin,read,save,wire
from trial_equivalence084 import one


def measured_gui_state(path,prefix="QA021="):
    reply=read(path)["response"]
    text,=[line.removeprefix(prefix) for line in reply["result"]["result"].splitlines() if line.startswith(prefix)]
    return json.loads(text)


def frozen_before_after(source_slot,actual):
    old_audit=read(OLD/"AUDITED.json")["formal_slots"][source_slot]
    stable=old_audit["actual_native_provenance_and_effect"]["cold_file_or_snapshot_read"]
    native=wire.checked(stable["full_score"]["input_npz"])
    with np.load(native,allow_pickle=False) as frozen,np.load(actual,allow_pickle=False) as current:
        exact={key:bool(np.array_equal(frozen[key],current[key])) for key in ("world_mm","zero_mm","faces")}
        maximum=float(np.linalg.norm(frozen["world_mm"]-current["world_mm"],axis=1).max())
    if not all(exact.values()):
        raise ValueError("Actual same-point draft differs from the archived 086 selected part")
    return {"archived_086_native_pair":pin(native),"arrays_exact":exact,"maximum_difference_mm":maximum}


def actual_error_overhead(leaf,wrong):
    native=leaf/"AUDIT.jsonl"
    line,record,_=next((line,row,raw) for line,row,raw in wire.lines(native) if row.get("trace",{}).get("annotations",{}).get("mcp_request_id")==wrong["rpc_id"])
    trace=record["trace"]
    source=read(wire.checked(wrong["detailed_receipt"]))
    if trace["annotations"]["mcp_native_image_block_count"] or wrong["image_count"] or trace["image_events"] or trace["attempt_index"]!=0:
        raise ValueError("Argument correction unexpectedly rendered an image or retried")
    return {"ordinary_text_utf8_bytes":source["text_utf8_bytes"],"ordinary_roundtrip_ns":source["wall_ns"],
            "actual_connector_audit":pin(native),"actual_error_trace_line":line,"connector_elapsed_ns":trace["duration_ns"],
            "reported_readonly_host_checks":wrong["body"].get("decision_argument_recovery",{}).get("native_read_requests",0),
            "reported_readonly_host_elapsed_ns":wrong["body"].get("decision_argument_recovery",{}).get("native_read_wall_ns"),
            "model_calls":0,"ordinary_png_blocks":0,"connector_image_events":0}


def audit(leaf,allow_later_old_ticket_error=False):
    actual=read(leaf/"RESULT.json")
    later_refusal=None
    if actual["status"]!="passed":
        old=leaf/"OLD_SAVE_TICKET_AFTER_ACTUAL_VERIFIED_WRITE.json"
        expected="reviewed_draft_changed_or_not_published"
        if not allow_later_old_ticket_error or not old.is_file() or "OLD_SAVE_TICKET_AFTER_ACTUAL_VERIFIED_WRITE" not in actual.get("error","") or expected not in actual["error"]:
            raise ValueError("Isolated positive stages do not substitute for the complete engineering gate")
        denial=read(old)
        d=denial["value"]
        if (not denial["is_error"] or d["writes"]!=0 or d["executed"] or d["automatic_retry"] or
            d["decision_argument_recovery"]!={"reason":expected,"native_read_requests":0,"status":"unavailable"}):
            raise ValueError("Later actual obsolete ticket did not refuse safely as recorded")
        later_refusal={"status":"failed_later_reason_assertion_kept","real_old_ticket":pin(old),"observed_no_writes_or_next_action":True}
    arm=actual["arm"]
    calls=raw_engineering_calls(leaf)
    by_tag={record["tag"]:record for record in calls}
    regular=one(calls,"prepare_reference_trial","prepared")
    selected=regular["body"]["selection"]
    frozen,_=book()
    place=selected["target"]["triangle"]
    source,fixed=next((name,entry) for name,entry in frozen["historical_requests_engineering_only"].items() if entry["previous_face"]==place)
    view=true_view(leaf)
    caption=view["actual_view"]["body"]["reviewed_draft"]
    action=caption["choices"]["retain_and_verify"]
    if {key:value["hash"] for key,value in view["four_roles"].items()}!=fixed["required_originals"] or view["required_missing_roles"]:
        raise ValueError("087 primary point must use the corresponding 086 view and four exact originals")
    bad=by_tag["EXACT_OLD_WRONG_RETAIN"]
    done=by_tag["ACTUAL_RETAIN_AND_VERIFY"]
    duplicate=by_tag["IDENTICAL_OPERATION_AFTER_LOST_REPLY"]
    body=bad["body"]
    diff={key:bad["request"][key] for key in bad["request"].keys()-done["request"].keys()}
    if not (bad["error"] and body["executed"] is False and body["automatic_retry"] is False and body["execution_authority"] is False and not body["host_mutation_started"] and
            diff=={"delivery":"save_copy_and_reopen"} and {key:value for key,value in bad["request"].items() if key not in diff}==done["request"]==action["arguments"] and
            bad["rpc_id"]<done["rpc_id"]<duplicate["rpc_id"] and done["body"]["status"]==duplicate["body"]["status"]=="verified" and
            done["body"]["operation_id"]==duplicate["body"]["operation_id"]==caption["operation_id"]):
        raise ValueError("Real rejection or subsequent ordinary menu action does not match the duly selected draft")
    guide=body.get("decision_argument_recovery")
    if arm=="B":
        if not (body["writes"]==0 and guide["native_read_requests"]==1 and guide["next_request"]==action and
                guide["preserved_choice"]=="retain" and guide["unexpected_field"]=="delivery" and guide["status"]=="same_draft_request_available"):
            raise ValueError("B did not actually return only the current verified action without writing")
    elif guide is not None or body.get("next_actions"):
        raise ValueError("The baseline's actual old refusal unexpectedly gives a new correction")
    live=leaf/"ACTUAL_ACTIVE_DRAFT.json"
    after=leaf/"NATIVE_AFTER_ACTUAL_ERROR_SAME_DRAFT.json"
    state=measured_gui_state(after)
    if state!=measured_gui_state(live) or not read(leaf/"UNMODIFIED_DRAFT_AND_ORIGINALS.json")["active_geometry_unchanged"]:
        raise ValueError("Rejected request changed the verified native preview or shape keys")
    slots=[leaf/(label+".json") for label in ("NATIVE_ATTEMPTS_ACTIVE_AND_COMMITS_BEFORE_ERROR","NATIVE_ATTEMPTS_ACTIVE_AND_COMMITS_AFTER_ERROR")]
    availability=None
    if all(path.is_file() for path in slots):
        a,b=[measured_gui_state(path,"QA087=") for path in slots]
        if a!=b or a["used"]!=1 or a["native_commits"] or a["active"]!=caption["preview_ref"]:
            raise ValueError("Actual bad request changed the active draft, trial quota or native commits")
        availability={"before":pin(slots[0]),"after":pin(slots[1]),"same_state":a}
    if done["body"]["decision_stages"]["native_host_requests"]!=1 or duplicate["body"]["decision_stages"]["native_host_requests"]!=0 or not duplicate["body"]["verification_cache_hit"]:
        raise ValueError("Actual file selection or same-operation lookup has an unexpected native work count")
    pair=leaf/"ACTUAL_NATIVE_PAIR.npz"
    proof=verify_cold(leaf,{**done,"body":done["body"]["save_receipt"]},pair)
    prior=PairedSection()
    section=observed_sections({"feature":regular["request"]["feature"],**selected},prior)["independent_original_sections"]
    with np.load(pair,allow_pickle=False) as values:
        geometry=two_post_trial_bases(prior,section,values["world_mm"],values["faces"])
    return {"arm":arm,"complete_engineering_slot_status":actual["status"],"later_old_ticket_assertion":later_refusal,
            "native_73271_or_73260":place,"ordinary_same_draft_photos":view,
            "actual_attempt_and_failure_no_mutation":bad,"separately_sent_correct_action":done,"real_request_repeat_same_id_no_native_write":duplicate,
            "actual_exact_reject_native_state":[pin(live),pin(after)],"active_native_keys_after_reject":state["keys"],
            "actual_native_attempt_and_operation_state":availability,
            "actual_argument_error_cost":actual_error_overhead(leaf,bad),"native_trial_pair":pin(pair),
            "historical_086_same_point_geometry":frozen_before_after(source,pair),"cold_reopen_in_independent_Blender":proof,
            "native_effect_current_material_and_camera":geometry,"fixed_524_faces_and_protection":draft_score(pair),"scope_terminal":pin(leaf/"RESULT.json")}


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--slots",nargs="+",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--audit-positive-stages-before-later-old-ticket-assertion",action="store_true")
    args=parser.parse_args()
    if not all(path.resolve(strict=True).is_relative_to(ROOT.resolve()) for path in (*args.slots,args.out.parent)):
        parser.error("Actual native evidence under the isolated 087 scope only")
    cells=[audit(path,args.audit_positive_stages_before_later_old_ticket_assertion) for path in args.slots]
    pairs={}
    for point in {cell["native_73271_or_73260"] for cell in cells}:
        relevant={cell["arm"]:cell for cell in cells if cell["native_73271_or_73260"]==point}
        if set(relevant)=={"A","B"}:
            pairs[str(point)]=independent_equal_geometry(relevant["A"],relevant["B"])
    save(args.out,{"actual_science_slots":cells,"same_geometry_by_actual_point":pairs})
