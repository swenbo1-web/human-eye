"""Audit real proposal preparation, phase gating, model input, and draft decisions."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path

from evidence081 import ORDER, PREPARE, ROOT, Study, actions, app_basis, checked_point, pin, read, save, wire


WRITE_PHASE = frozenset({PREPARE,"preview","commit","revert"})
STEP_OPS = frozenset({PREPARE,"compare_reference","diagnose_coarse_eye","bind","assess_eye_damage",
                      "preview","view_preview","review","commit","revert","verify_delivery"})
MODEL_VIEW_ROLES = frozenset({"closeup_before","closeup_preview","portrait_preview"})


def original_requirements(point, source, posted):
    refs = {role:face["input"]["image_ref"] for role,face in point.get("points",{}).items()}
    observed = {role:source.get(ref) for role,ref in refs.items()}
    return {"required_refs":refs,"actual_model_arrival_ns":observed,
            "previously_seen":len(observed) == 2 and posted is not None and
            all(stamp is not None and stamp <= posted for stamp in observed.values())}


def touched_operations(calls,actual,study):
    rows = []
    app = actual["actual_client_events"]
    bodies = defaultdict(list)
    for reply in app["model_text"]:
        bodies[reply["execution_id"]].append(reply)
    for call in calls:
        op = call["operation"] or call["tool"]
        if op not in STEP_OPS and op != "human_eye_scene_observe":
            continue
        identity = call["execution_id"]
        request = app["execution_starts"].get(identity,{})
        value = call["body"]
        result = {"tool":call["tool"],"operation":op,"execution_id":identity,"ordinal":call["provider_ordinal"],
                  "declared_turn":request.get("question"),"first_actual_attempt_ns":request.get("at_ns"),
                  "provider_returned_ns":call["wire_returned_ns"],"reply_status":call["status"],"is_error":call["is_error"],
                  "explicit_request":call["arguments"],"model_text_receipts":bodies[identity],
                  "ordinary_return_role":call["comparison_ref"],"preview_ref":call["preview_ref"]}
        if op in ("compare_reference",PREPARE):
            point = checked_point(study,call["arguments"],value)
            result["native_material_check"] = point
            result["earlier_received_originals"] = original_requirements(point,actual["gallery_arrival_by_reference_ns"],request.get("at_ns"))
        if op == PREPARE:
            possible = list(actions(value,"preview"))
            result["ordinary_prepared_response"] = value
            result["separate_preview_actions_in_this_reply"] = possible
            result["later_actual_preview_follow_calls"] = [other["execution_id"] for other in calls if other["operation"] == "preview" and
               other["arguments"] in possible and app["execution_starts"].get(other["execution_id"],{}).get("at_ns",-1) > request.get("at_ns",-1)]
        if op in ("bind","assess_eye_damage","preview","review","revert","commit","verify_delivery"):
            result["ordinary_receipt"] = value
        rows.append(result)
    return rows


def phase_audit(slot,leaf,actual):
    state_path = leaf / "COMBINED_BUSINESS_ATTEMPTS.json"
    if not state_path.is_file():
        return {"ledger_available":False}
    state = read(state_path)
    attempted = actual["actual_client_events"]["execution_starts"]
    rows = []
    for event in state.get("attempts",()):
        execution = event["execution_id"]
        start = attempted.get(execution,{})
        parameters = start.get("arguments") or {}
        op = parameters.get("op")
        if op not in WRITE_PHASE:
            continue
        provider = event.get("provider") or {}
        rows.append({"question":start.get("question"),"operation":op,"execution_id":execution,
                     "permitted_phase":slot.startswith("artec_") and start.get("question") == 2,
                     "forwarded":provider.get("wire_sent_ns") is not None,"returned":provider.get("wire_returned_ns") is not None,
                     "provider_outcome":provider.get("reason"),"ordinal":event["ordinal"],"first_app_attempt_ns":start.get("at_ns")})
    gate = state.get("budget") or {}
    return {"ledger_available":True,"ledger":pin(state_path),"shared_cap":state.get("registered_cap"),
            "shared_window_ns":gate.get("deadline_ns",0)-gate.get("begin_ns",0),
            "actual_total_dispatches":state.get("forwarded"),"actual_total_receipts":state.get("returned"),
            "every_write_phase_call_forwarded_only_when_allowed":all(row["permitted_phase"] or not row["forwarded"] for row in rows),
            "actual_edit_phase_dispatches":rows,
            "blocked_by_shared_budget":[event["execution_id"] for event in state.get("attempts",()) if (event.get("provider") or {}).get("reason") == "budget"]}


def review_timeline(actual):
    review_rows = []
    events = actual["actual_client_events"]
    for trial in actual["same_draft_trials"]:
        preview = trial["preview_ref"]
        stamps = {}
        for hit in events["model_images"]:
            for candidate in hit["match"]:
                if candidate.get("preview_ref") == preview and candidate.get("role") in MODEL_VIEW_ROLES:
                    stamps.setdefault(candidate["role"], {"at_ns":hit["at_ns"],"sha256":hit["sha256"],"source":candidate["file"]})
        dispositions = []
        for action in trial["explicit_review_save_revert_calls"]:
            if action["operation"] not in ("commit","revert"):
                continue
            timestamp = events["execution_starts"].get(action["execution_id"],{}).get("at_ns")
            dispositions.append({"operation":action["operation"],"status":action["status"],"execution_id":action["execution_id"],
                                 "at_ns":timestamp,"all_required_images_already_in_model":timestamp is not None and
                                 MODEL_VIEW_ROLES <= stamps.keys() and all(image["at_ns"] <= timestamp for image in stamps.values())})
        review_rows.append({"actual_preview":preview,"actual_preview_execution":trial["execution_id"],
                            "required_model_view_roles":sorted(MODEL_VIEW_ROLES),"bound_image_arrival":stamps,
                            "all_required_png_received":MODEL_VIEW_ROLES <= stamps.keys(),"explicit_model_choices":dispositions})
    return review_rows


def inspect(leaf,plan,cold):
    result = read(leaf/"RESULT.json")
    case = result["case"]
    actual = app_basis.inspect(leaf,plan,cold)
    calls,_,_ = app_basis.service(leaf,wire.gallery(case))
    phases = phase_audit(result["slot"],leaf,actual)
    observed_operations = touched_operations(calls,actual,Study(case))
    entry = [operation for operation in observed_operations if operation["operation"] == PREPARE]
    final = {number:pin(leaf/f"turn_{number}/FINAL.txt") for number in (1,2) if (leaf/f"turn_{number}/FINAL.txt").is_file()}
    return {**actual,"decision_ready_trace":observed_operations,"actual_model_prepare_calls":entry,
            "same_draft_before_after_and_decision":review_timeline(actual),"phase_gates":phases,"final_raw_answers":final}


def audit(generation,out,cold):
    summary = generation / "SUMMARY.json"
    records = read(summary)
    plan = read(wire.checked(records["plan"]))
    slots = {slot:inspect(wire.checked(records["slots"][slot]).parent,plan,cold) for slot in ORDER if slot in records["slots"]}
    save(out,{"summary":pin(summary),"slots":slots})
    print({"slots":{name:item["real_turn_count"] for name,item in slots.items()},"actual_prepare_calls":sum(
               len(item["actual_model_prepare_calls"]) for item in slots.values()),"raw_audit":str(out)})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--cold",action="store_true")
    args = cli.parse_args()
    audit(args.generation,args.out,args.cold)
