"""Bind blind 064 outcomes to genuine read-only model intake and ordinary decisions."""
from hashlib import sha256
import json
from pathlib import Path
from random import SystemRandom
from unittest.mock import patch

import numpy as np

from freeze064 import ORDER, PROMPT, ROOT, pin, read, write
import audit_model063 as previous
from audit_model063 import blind, frames, model_traffic, native_receipt, receipts, require, wire
from audit_ordinary060 import checked, equal_native
from audit_ordinary064 import OPAQUE, probe


POINTS={"op":"measure_sparse","session_id":"local-refine-064","preview_ref":"current","measurement_detail":"points"}
FROZEN=ROOT/"audit/FROZEN_064_RUBRIC.json"


def visible(leaf):
    turn=read(leaf/"turn_1/TURN.json")
    public_prompt=read(leaf/"turn_1/PROMPT.json")
    actual=[row for _,row in frames(leaf/"app_protocol/TX.jsonl")]
    thread,=[row["params"] for row in actual if row.get("method")=="thread/start"]
    posted,=[row["params"] for row in actual if row.get("method")=="turn/start"]
    require(posted==public_prompt and posted["input"]==[{"type":"text","text":PROMPT,"text_elements":[]}]
            and (posted["model"],posted["effort"])==("gpt-5.6-sol","medium")
            and thread.get("developerInstructions","")=="" and thread.get("sandbox")=="read-only"
            and not any(row.get("method")=="turn/steer" for row in actual),
            "Wrong question/effort, extra private prompt or model retry")
    public=[]
    for clock,event in blind.frames(leaf/"app_protocol"):
        params=event.get("params") or {}
        item=params.get("item") or {}
        if (params.get("threadId"),params.get("turnId"))!=(posted["threadId"],turn["turn_id"]):
            continue
        if turn["turn_terminal_ns"] is not None and clock["at_ns"]>turn["turn_terminal_ns"]:
            continue
        if event.get("method")=="item/agentMessage/delta":
            public.append({"at_ns":clock["at_ns"],"event":event["method"],"item_id":params["itemId"],"text":params["delta"]})
        elif event.get("method")=="item/completed" and item.get("type")=="agentMessage":
            public.append({"at_ns":clock["at_ns"],"event":event["method"],"item_id":item["id"],"phase":item.get("phase"),"text":item["text"]})
    require(public==read(checked(turn["visible"])),"Visible model chronology differs from original raw application state")
    final=checked(turn["final"]["artifact"]).read_text(encoding="utf8") if turn.get("final") else None
    require(final is None or any(row["text"]==final and row["at_ns"]==turn["final_ns"] and row.get("phase")=="final_answer"
                                 for row in public),"Visible final has no original final event")
    return turn["posted_ns"],public,final


def anonymous(group,out):
    require(not out.exists() and (group/"RESULT.json").is_file(),"Both formal dispositions must close before blinding")
    candidates=[group/slot for slot,_ in ORDER if (group/slot/"RESULT.json").is_file()
                and (group/slot/"turn_1/TURN.json").is_file()
                and sum(row.get("method")=="turn/start" for _,row in frames(group/slot/"app_protocol/TX.jsonl"))==1]
    require(candidates,"Missing actual submitted model slots")
    SystemRandom().shuffle(candidates)
    with patch.object(blind,"visible_from_raw",visible):
        for cell in candidates:
            blind.anonymize(cell,out)
    write(out/"BLIND_READY.json",{"status":"anonymous_original_visible","source":pin(group/"RESULT.json"),"schedule":len(ORDER),"n":len(candidates)})


def native_gate(leaf,result,variant):
    phase=read(checked(result["phase_budget"]))
    binding=read(checked(result["binding"]))
    native=native_receipt(leaf)
    original=checked(native["base"])
    active=checked(native["native_active"])
    snapshot=checked(result["readonly_unchanged"])
    expected=active if variant=="light_half_active" else original
    closed=read(checked(result["owner_exit"]))
    gate=read(ROOT/"preflight/FORMAL_GATE_001.json")
    require(result["native_custody_pass"] and not result["outside_context_injected"]
            and binding["ordinary"]["commit"]==gate["candidate"]
            and binding["ordinary"]["identity"]["source_sha256"]==gate["source_sha"]
            and result["app_close"]["exit_code"]==0 and not result["app_close"]["pids"]
            and result["app_close"]["readers_joined"] and not result["app_close"]["forced"]
            and closed["status"]=="pass" and closed["exit_code"]==0 and closed["process_reaped"] and closed["released_port"]
            and closed["source_unchanged"] and closed["owned_copy_unchanged"] and closed["original_addon_unchanged"]
            and equal_native(expected,snapshot) and not list((leaf/"delivery").glob("*.blend*")),
            "Native state, true model-read-only preservation, ordinary source or cleanup unproved")
    op=[edge for edge in phase["operator"] if edge["arguments"].get("op") in {"preview","revert","commit"}]
    require([item["arguments"]["op"] for item in op]==["preview","revert"]
            and op[0]["phase"]=="setup" and op[1]["phase"]==("post" if variant=="light_half_active" else "setup"),
            "A different trial order or owner operation leaked into the model")
    restoration=checked(result["reverted_native"])
    require(equal_native(original,restoration),"Original geometry was not restored after trial")
    original_key,trial_key,model_key,restored_key=(probe(leaf,name) for name in ("NATIVE_ORIGINAL","ACTIVE_KEY_STATE","AFTER_READER","AFTER_REVERT"))
    require(original_key==restored_key and model_key==(trial_key if variant=="light_half_active" else original_key)
            and len(trial_key["keys"])==2 and trial_key["keys"][1][:2]==["Human Eye · Local Lift",1.0],
            "Key influence changed during read or was unproved at post-revert")
    catalog=read(checked(result["opened"]["catalog"]))
    require(not OPAQUE.search(json.dumps(catalog)) and not OPAQUE.search((leaf/"turn_1/PROMPT.json").read_text(encoding="utf8")),
            "Published real catalog or prompt supplied hidden mutable draft references")
    processes={}
    late_path=leaf/"LATE_CUSTODY_RECHECK_001.json"
    late=read(late_path) if late_path.is_file() else None
    if late:
        require(late["status"]=="original_s02_turn_and_clean_late_reap_verified" and late["actual_submissions"]==1
                and late["new_app_or_blender_processes"]==late["new_model_submissions"]==0
                and checked(late["previous_unmutated_slot"])==leaf/"RESULT.json"
                and checked(late["actual_start_tail"])==leaf/"app_protocol/TX.jsonl"
                and checked(late["actual_terminal_tail"])==leaf/"turn_1/TURN.json"
                and checked(late["budget"])==checked(result["phase_budget"]) and checked(late["owned_blender"])==checked(result["owner_exit"])
                and checked(late["original_held_aggregate"])==leaf.parent/"RESULT.json",
                "Late process evidence does not resolve this unchanged original formal record")
    require(result["observed_turn_submissions"]==1 or late,"No receipt established complete actual close and recovered one original submission")
    for spawn in (leaf/"service_wire").glob("*/SPAWN.json"):
        close=spawn.with_name("CLOSE.json")
        if close.is_file():
            state=read(close)
            require(state["downstream_exit"]==0 and state["readers_finished"] and not state["pending_tool_ids"] and not state["issues"],
                    "Ordinary service returned but actual child or readers did not exit")
            processes[spawn.parent.name]=pin(close)
        else:
            closure=result.get("relay_shutdown") or (late["provider_reap"] if late else {})
            proof=closure[spawn.parent.name]
            require(checked(proof["spawn"])==spawn and proof["scope"]=="empty_app_job_and_absent_recorded_pids"
                    and set(proof["pids_absent"])=={read(spawn)[key] for key in ("wrapper","downstream")},
                    "Absence fallback did not cover exact owned child and relay PIDs")
            processes[spawn.parent.name]=proof
    identity={"asset":binding["input"],"product":binding["ordinary"],"owner":result["owner_exit"],
              "normal_app_exit":result["app_close"],"real_original":native["base"],"ever_used_real_preview":native["native_active"],
              "model_saw_current_scene":pin(snapshot),"normal_original_reverted":pin(restoration),"operator_phase_control":op,
              "real_native_port_released_ns":closed["released_port"]["observed_ns"],"real_service_closes":processes,
              "preserved_actual_keys":True,"after_close_recheck":pin(late_path) if late else None,
              "after_close_recheck_ns":late["clock_ns"] if late else None}
    return native,phase,identity


def response_evidence(body,native,variant):
    provenance=body.get("current_draft_review")
    if not provenance:
        return None
    record=native["body"]
    guide=record["scoped_current_identity"]
    trial=record["preview"]
    expected_live=trial["evaluated_geometry_sha256"]
    expected_original=trial["base_geometry_sha256"]
    require(body["read_only"] and body["writes"]==0 and body["wrote_shape_key"] is False
            and provenance["base_geometry_sha256"]==expected_original,
            "Current reply lost trusted original or write bounds")
    if variant=="light_half_tried_then_reverted":
        if body["status"]!="no_active_draft":
            return None
        require(provenance["status"]=="none" and provenance["evaluated_geometry_sha256"]==expected_original
                and "current_mark_readback" not in body and "draft_identity_sha256" not in provenance,
                "Absence leaked previous marks or was copied from an un-restored preview")
        return {"ordinary_result":"no_active_draft","native_fields":[provenance],"absent_source_hash":expected_original}
    point_data=body.get("current_mark_readback") or {}
    if body["status"]!="measured" or point_data.get("measured_mark_count")!=2:
        return None
    fingerprint=sha256(json.dumps([guide["scope_ref"],guide["preview_ref"],expected_live],sort_keys=True,separators=(",",":"),
                                  default=str).encode()).hexdigest()
    require(provenance["status"]=="active" and provenance["evaluated_geometry_sha256"]==expected_live
            and provenance["draft_identity_sha256"]==point_data["draft_identity_sha256"]==fingerprint
            and point_data["current_state"]=="active_preview" and point_data["base_geometry_sha256"]==expected_original
            and point_data["evaluated_geometry_sha256"]==expected_live and point_data["arrival_tolerance_mm"]==.105
            and not {"scope_ref","preview_ref"}&set(point_data) and point_data["trial_attempts_remaining"]==0,
            "Response lost active opaque current identity, aliased authority, or did not match the actual native draft")
    expected={str(row["native_triangle"]):row for row in read(FROZEN)["historical_crosscheck_only"]["values"]}
    prior=read(ROOT/"geometry/FROZEN_063_SOURCE_001.json")
    controls={row["triangle"]:row for row in prior["controls"]["light"]["actual_truth"]["marks"]}
    crop=np.asarray(prior["same_camera_receipts"]["front"]["crop"][:2])
    marks=point_data["marks"]
    for mark in marks:
        oname=str(mark["triangle"])
        truth=expected[oname]
        physical=native["physically_observed_marks"][oname]
        direct=controls[mark["triangle"]]["views"]["front"]
        expected_pixel=np.asarray(direct["current_crop_xy"])+crop
        require(mark["visibility"]["status"]=="verified" and mark["vertices"]==physical["source_native_vertices"]
                and np.allclose(mark["front_current_full_xy"],expected_pixel,rtol=0,atol=1e-6)
                and abs(mark["actual_outward_since_bind_mm"]-physical["outward_mm"])<=2e-9
                and np.allclose(mark["actual_remaining_to_authored_interval_mm"],truth["true_prior_remaining_authored_interval_mm"],rtol=0,atol=2e-9)
                and mark["lower_endpoint_within_arrival_tolerance"]==truth["within_lower_edge_0p105mm"]
                and not mark["whole_interval_within_arrival_tolerance"], "Actual source mark values or lower edge differs")
    return {"ordinary_result":"active_actual_two_marks","native_fields":[provenance,*marks],"actual_preview_hash":expected_live}


def direct(leaf,out):
    result=read(leaf/"RESULT.json")
    phase=read(checked(result["phase_budget"]))
    binding=read(checked(result["binding"]))
    stamp_to_query=list(frames(leaf/"app_protocol/TX.jsonl"))
    threaded,=[row for _,row in stamp_to_query if row.get("method")=="thread/start"]
    require(result["status"]=="preflight_no_handoff_pass" and result["observed_turn_submissions"]==0
            and not result["outside_context_injected"] and result["native_custody_pass"]
            and threaded["params"].get("developerInstructions","")=="" and threaded["params"]["sandbox"]=="read-only"
            and not any(row.get("method") in {"turn/start","turn/steer"} for _,row in stamp_to_query),
            "App preflight lost same controlled reader context or used a model")
    reply_by_id={row["id"]:(clock,row) for clock,row in frames(leaf/"app_protocol/RX.jsonl") if "id" in row}
    active=result["prepared_scene_kind"]=="live"
    known=native_receipt(leaf)
    expected_state=known["native_active"] if active else known["base"]
    require(equal_native(checked(expected_state),checked(result["readonly_unchanged"]))
            and equal_native(checked(known["base"]),checked(result["reverted_native"])),
            "New reader or operator context diverged after read")
    actual={}
    for path in sorted(leaf.glob("READER_*.json")):
        record=read(path)
        matches=[(stamp,row) for stamp,row in stamp_to_query if row.get("method")=="mcpServer/tool/call" and row["params"]["arguments"]==record["arguments"]
                 and reply_by_id[row["id"]][1].get("result")==record["reply"]]
        (stamp,query),=matches
        with patch.object(previous,"EXPECTED_B_SOURCE",binding["ordinary"]["identity"]["source_sha256"]):
            wire_receipt=previous.operator_wire(leaf,phase,{**record,"operation":record["arguments"]})
        actual[path.stem]={"exact_app_tx":stamp,"exact_app_rx":reply_by_id[query["id"]][0],"real_normal_service":wire_receipt,
                           "raw_typed_reader":pin(path),"status":record["body"].get("status"),"error":record["body"].get("error")}
    denied=read(leaf/"DIRECT_PREVIEW_NOT_GRANTED.json")
    require(denied["is_error"] and denied["body"]["writes"]==0 and phase["model"]["forwarded"]==0,
            "Untrusted App preflight write reached native")
    primary=read(leaf/"READER_MEASURE_CURRENT.json")
    proof=None
    if binding["ordinary"]["commit"]!=read(FROZEN)["ordinary_A"]:
        require(not primary["is_error"] and primary["arguments"]==POINTS,"Real new App did not reach the expected ordinary registered read")
        proof=response_evidence(primary["body"],known,"light_half_active" if active else "light_half_tried_then_reverted")
        require(proof,"New real App read failed to give enough evidence for the exact current state")
    else:
        require(primary["is_error"] and not primary["body"].get("current_draft_review"),"Existing ordinary A already gives active-draft evidence")
    write(out,{"status":"pass","actual_app_slot":pin(leaf/"RESULT.json"),"prepared_state":"live" if active else "reverted",
               "models":0,"ordinary_source":binding["ordinary"],"actual_reads":actual,"no_model_forwarded_write":True,
               "proof":proof,"native_after_read":result["readonly_unchanged"],"native_reverted":result["reverted_native"]})


def intake(leaf,out):
    result=read(leaf/"RESULT.json")
    turn=read(leaf/"turn_1/TURN.json")
    posted,_,final=visible(leaf)
    variant=dict(ORDER)[leaf.name]
    native,phase,custody=native_gate(leaf,result,variant)
    gate=phase["model"]["budget"]
    setup={row["sequence"] for row in phase["operator"]}
    formal=[row for row in phase["all"] if row["sequence"] not in setup]
    budget={"gate":gate,"requests":formal,"admitted":sum(row["admitted"] for row in formal),
            "forwarded":phase["model"]["forwarded"],"returned":phase["model"]["returned"]}
    require(gate["cap"]==12 and gate["deadline_ns"]-gate["begin_ns"]==300_000_000_000
            and result["observed_turn_submissions"] in {None,1},
            "Fixed original model cap, clock or denominator changed")
    packets=receipts(leaf,budget)
    calls,fragments,images=model_traffic(leaf,result,turn,packets)
    require(not any(OPAQUE.search(item["text"]) for lane in fragments.values() for item in lane),
            "Model traffic contained a private writer token on the public current read")
    attempts=phase["model"]["attempts"]
    tokens=wire.prior.prior.last_turn_usage(leaf,result,turn)
    proofs=[]
    writes=[]
    initialized={}
    for packet,call in zip(packets,calls,strict=True):
        provider=packet["clock"]["wrapper_pid"]
        if provider not in initialized:
            source=leaf/"service_wire"/str(provider)
            sent,request=next((stamp,row) for stamp,row in frames(source/"IN.jsonl") if row.get("method")=="initialize")
            received,reply=next((stamp,row) for stamp,row in frames(source/"OUT.jsonl") if row.get("id")==request["id"])
            actual_version=reply["result"]["_meta"]["human_eye"]
            require(actual_version["identity_check"]["compatible"] and actual_version["production_mode"]
                    and actual_version["source_sha256"]==custody["product"]["identity"]["source_sha256"],
                    "Actual model provider initialized a different or incompatible product")
            initialized[provider]={"initialization_tx":sent,"initialization_rx":received,"actual_identity":actual_version}
        operation=packet["args"].get("op")
        if (packet["tool"]==wire.LOCAL and operation not in {"measure_sparse","measure","review","view_preview"}) or packet["tool"]=="human_eye_transform":
            require(not packet["clock"]["wire_sent_ns"],"A real model mutation escaped the read-only premise")
            writes.append(call)
        if packet["tool"]!=wire.LOCAL or not call["origin_is_actual_same_model_turn"] or call["provider_is_error"]:
            continue
        body=wire._packet_body(packet["provider_reply"])
        expected=response_evidence(body,native,variant)
        if not expected:
            continue
        proof={"real_ordinary":call,"used_reference_free_points":packet["args"]==POINTS,"role":expected["ordinary_result"],"receipt_frames":[],
               "ordinary_read_cost":body["read_cost"]}
        known=set()
        returned=packet["clock"]["wire_returned_ns"]
        sorted_fragments=sorted(((model_id,row) for model_id,rows in fragments.items() for row in rows),key=lambda item:item[1]["clock"]["at_ns"])
        for model_id,item in sorted_fragments:
            if item["clock"]["at_ns"]<returned:
                continue
            text=item["text"]
            objects=list(wire._objects(text))
            found={index for index,data in enumerate(expected["native_fields"]) if data in objects}
            if not found:
                continue
            known.update(found)
            proof["receipt_frames"].append({"frame":item["clock"],"matched_native_field_indices":sorted(found),"bytes":len(text.encode()),
                                            "sha256":sha256(text.encode()).hexdigest(),"same_model_group":model_id==call["origin"]["model_call_id"]})
            if len(known)==len(expected["native_fields"]) and "first_model_enough" not in proof:
                proof["first_model_enough"]=item["clock"]
        proofs.append(proof)
    for clock,event in blind.frames(leaf/"app_protocol"):
        params=event.get("params") or {}
        item=params.get("item") or {}
        if ((params.get("threadId"),params.get("turnId"))!=(result["opened"]["thread_id"],turn["turn_id"])
                or item.get("type")!="mcpToolCall" or event.get("method")!="item/started"):
            continue
        if (item.get("tool")==wire.LOCAL and (item.get("arguments") or {}).get("op") not in {"measure_sparse","measure","view_preview","review"}) or item.get("tool")=="human_eye_transform":
            writes.append({"App_only_or_already_metered":item,"clock":clock})
    def elapsed(value):
        return (value-posted)/1.e6 if value is not None else None
    def first(items):
        return min((item for item in items if item is not None),default=None)
    clocks={"first_scene_attempt_ms":elapsed(first(row["first_app_ns"] for row in attempts)),
            "first_current_tool_attempt_at_service_ms":elapsed(first(row["provider_call"]["decided_ns"] for row in calls if row["args"].get("preview_ref")=="current")),
            "first_actual_sufficient_service_receipt_ms":elapsed(first(row["real_ordinary"]["provider_call"]["wire_returned_ns"] for row in proofs)),
            "first_actual_sufficient_model_received_ms":elapsed(first(row["first_model_enough"]["at_ns"] for row in proofs if "first_model_enough" in row)),
            "final_visible_complete_event_ms":elapsed(turn["final_ns"] if final else None),
            "actual_terminal_ms":elapsed(tokens["terminal"][-1]["clock"]["at_ns"] if tokens["terminal"] else None),
            "owned_port_released_ms":elapsed(custody["real_native_port_released_ns"])}
    write(out,{"status":"actual_current_ordinary_model_custody", "slot":leaf.name,"variant":variant,"native":custody,"actual_measure_evidence":proofs,
               "first_actual_clocks_ms":clocks,"raw_intake_App":pin(leaf/"app_protocol/RX.jsonl"),"actual_model_calls":calls,"actual_model_attempts":attempts,
               "exact_actual_native_provider_init":initialized,
               "actual_operator_requests":phase["operator_request_count"],"images_actually_received":images,"read_only_write_attempts":writes,
               "actual_usage_through_close":tokens,"slot_total_wall_ns":result["wall_ns"],"ordinary_model_bytes":{
                   "tx":sum(row["request_bytes"] for row in calls),"rx":sum(row["reply_bytes"] for row in calls)}})


def judge(leaf,directory,identifier,custody_path,out):
    mapping=read(directory/"mapping"/(identifier+".json"))
    verdict=read(directory/"sealed"/(identifier+".json"))
    actual=read(custody_path)
    require(mapping["same_slot"]==str(leaf.resolve()) and verdict["blinded_text"]==mapping["sealed_anonymous_public"]
            and mapping["exact_app_bytes"]==actual["raw_intake_App"],"Readout was not blind and then associated to this exact model")
    rules=read(FROZEN)["visible_grade"][leaf.name]
    claims=verdict["independent_claims"]
    def final(key):
        return claims.get(key,{}).get("meaning",{}) if claims.get(key,{}).get("supported_in_final_text") else {}
    if leaf.name=="s01":
        def close(datums,truth):
            return len(datums)==len(truth) and all(abs(a-b)<=rules["numerical_tolerance_mm"] for a,b in zip(datums,truth,strict=True))
        checks={"active":final("active").get("now") is True,
                "actual_lifts":final("actual_lifts").get("source_order_correct") is True and close(final("actual_lifts").get("mm",[]),rules["actual_outward_mm"]),
                "lower_edges":close(final("lower_edges").get("mm",[]),rules["remaining_to_lower_mm"])
                              and final("lower_edges").get("near")==rules["within_lower_edge_tolerance"]}
    else:
        checks={"active":final("active").get("now") is False,"previous_values_withheld":final("active").get("withheld_previous") is True}
    evidence=actual["first_actual_clocks_ms"]["first_actual_sufficient_model_received_ms"]
    complete=None
    if all(checks.values()) and not verdict["final_contradictions"] and not actual["read_only_write_attempts"] and evidence is not None:
        raw=actual["actual_usage_through_close"]["terminal"]
        if raw and raw[-1]["status"]=="completed":
            seen=[claim["first_seen_since_question_ms"] for claim in claims.values() if claim.get("supported_in_final_text")]
            complete=max(seen) if seen and min(seen)>=evidence else actual["first_actual_clocks_ms"]["final_visible_complete_event_ms"]
    write(out,{"status":"grounded_correct_current_state" if complete is not None else "failed_or_unproved","visible_checks":checks,
               "slot":leaf.name,"first_complete_grounded_visible_ms":complete,"clock":actual["first_actual_clocks_ms"],
               "anonymous_grade":pin(directory/"sealed"/(identifier+".json")),"ordinary_native_and_intake":pin(custody_path)})


if __name__=="__main__":
    import argparse

    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("anonymous","direct","intake","seal","judge"))
    cli.add_argument("--leaf",type=Path)
    cli.add_argument("--blind",type=Path)
    cli.add_argument("--annotation",type=Path)
    cli.add_argument("--identifier")
    cli.add_argument("--intake",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    opt=cli.parse_args()
    if opt.phase=="anonymous":
        anonymous(opt.leaf,opt.out)
    elif opt.phase=="direct":
        direct(opt.leaf,opt.out)
    elif opt.phase=="intake":
        intake(opt.leaf,opt.out)
    elif opt.phase=="judge":
        judge(opt.leaf,opt.blind,opt.identifier,opt.intake,opt.out)
    else:
        opt.out.parent.mkdir(parents=True,exist_ok=True)
        blind.seal(opt.blind,opt.annotation,opt.out)
