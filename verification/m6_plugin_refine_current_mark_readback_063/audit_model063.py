"""Blind actual current-draft answers and trace their legitimate model intake."""
from hashlib import sha256
import json
from pathlib import Path
from random import SystemRandom
import sys
from unittest.mock import patch

import numpy as np

from freeze063 import HERE, ORDER, PROMPT, ROOT, pin, read, write

for past in ("m6_plugin_refine_paired_review_entry_055", "m6_plugin_refine_paired_point_detail_057",
             "m6_plugin_refine_yanyite_patch_060", "m6_plugin_refine_prestroke_target_check_062"):
    sys.path.insert(0,str(HERE.parent/past))
import audit054_blind as blind
import audit054_wire as wire
from audit057_formal import model_traffic
from audit_ordinary060 import checked, equal_native, frames
from audit_ordinary063 import EXPECTED_B, EXPECTED_B_SOURCE


require=blind.require


def visible(leaf):
    turn=read(leaf/"turn_1/TURN.json")
    question=read(leaf/"turn_1/PROMPT.json")
    handoff=read(leaf/"ACTUAL_LIVE_HANDOFF.json")
    sent=[row for _,row in frames(leaf/"app_protocol/TX.jsonl") if row.get("method")=="turn/start"]
    require(len(sent)==1 and sent[0]["params"]["input"]==[
        {"type":"text","text":PROMPT,"text_elements":[]},handoff["public_input_item"]]
        and sent[0]["params"]["threadId"]==question["threadId"]==handoff["same_setup_and_formal_thread"]
        and (sent[0]["params"]["model"],sent[0]["params"]["effort"])==("gpt-5.6-sol","medium"),
        "Formal prompt, actual opaque live scope/preview handoff or model changed")
    public=[]
    for clock,event in blind.frames(leaf/"app_protocol"):
        params=event.get("params") or {}
        item=params.get("item") or {}
        if (params.get("threadId"),params.get("turnId"))!=(question["threadId"],turn["turn_id"]):
            continue
        if turn["turn_terminal_ns"] is not None and clock["at_ns"]>turn["turn_terminal_ns"]:
            continue
        if event.get("method")=="item/agentMessage/delta":
            public.append({"at_ns":clock["at_ns"],"event":event["method"],"item_id":params["itemId"],"text":params["delta"]})
        if event.get("method")=="item/completed" and item.get("type")=="agentMessage":
            public.append({"at_ns":clock["at_ns"],"event":event["method"],"item_id":item["id"],"text":item["text"],"phase":item.get("phase")})
    require(public==read(checked(turn["visible"])),"The declared visible text differs from actual App stream")
    final=checked(turn["final"]["artifact"]).read_text(encoding="utf8") if turn.get("final") else None
    require(final is None or any(row["text"]==final and row["at_ns"]==turn["final_ns"] and row.get("phase")=="final_answer"
                                 for row in public),"Final is not an original user-visible final frame")
    return turn["posted_ns"],public,final


def blind_slots(group,out):
    raw=group/"RESULT.json"
    require(raw.is_file() and not out.exists(),"Two scheduled live drafts must close before blind grading")
    eligible=[group/slot for slot,_,_ in ORDER if (group/slot/"RESULT.json").is_file()
              and read(group/slot/"RESULT.json")["observed_turn_submissions"]==1 and (group/slot/"turn_1/TURN.json").is_file()]
    require(eligible,"No original consumed model slot available for the blind chronology")
    SystemRandom().shuffle(eligible)
    with patch.object(blind,"visible_from_raw",visible):
        for leaf in eligible:
            blind.anonymize(leaf,out)
    write(out/"BLIND_READY.json",{"closed_group":pin(raw),"scheduled":len(ORDER),"actual_consumed":len(eligible)})


def native_receipt(leaf, choose_after=None):
    data=read(leaf/"REAL_ACTIVE_DRAFT.json")
    active=data["actual_native"]
    before,current=(checked(active[name]) for name in ("base","active"))
    ctx=read(leaf/"LIVE_TRUSTED_DRAFT_063.json")["local_refine"]
    require(active["hard_coordinates_unchanged"] and active["out_of_scope_coordinates_unchanged"] and active["moved_vertices"]==10
            and ctx["trial_limits"]=={"strengths":["light","moderate"],"attempts":1} and ctx["partial_light"] and not ctx.get("measurement"),
            "Actual active draft exceeds original private authorizations")
    if choose_after:
        after=checked(choose_after)
        require(equal_native(current,after),"Actual model slot changed the selected shape")
    axis=np.asarray(ctx["registration"]["view_direction_outward"],dtype=float)
    axis/=np.linalg.norm(axis)
    with np.load(before,allow_pickle=False) as original,np.load(current,allow_pickle=False) as actual:
        require(np.array_equal(original["triangles"],actual["triangles"]) and np.array_equal(original["matrix"],actual["matrix"]),
                "Original and current active files lack the same native triangles/world matrix")
        moved=set(np.flatnonzero(np.any(original["local"]!=actual["local"],axis=1)).tolist())
        hard=set().union(*ctx["registration"]["hard_regions"].values())
        require(len(moved)==10 and moved<=set(ctx["registration"]["transition_vertices"]) and not moved&hard,
                "Native protected support or source scope changed")
        bank=ctx["sparse_targets"]
        targets=bank["guides"] if "guides" in bank else read(checked(bank))["guides"]
        target,=[row for row in targets if row["target_id"]==data["scoped_current_identity"]["target_id"]]
        register={point["triangle"]:point for point in target["points"]}
        physical={}
        for row in active["actual_marks"]:
            face=row["triangle"]
            marker=register[face]
            corners=original["triangles"][face]
            points=(actual["world"][corners]-original["world"][corners])*ctx["registration"]["units_m"]*1000
            scalar=float(np.asarray(marker["barycentric"])@points@axis)
            require(abs(scalar-row["actual_outward_mm"])<2e-9,"Operator label not the actual same native axial displacement")
            physical[str(face)]={"outward_mm":scalar,"source_native_vertices":corners.tolist()}
    return {"body":data,"base":pin(before),"native_active":pin(current),"physically_observed_marks":physical}


def point_rows(body):
    current=body.get("current_mark_readback") or {}
    if current:
        return "current_mark_readback",current["marks"],current["arrival_tolerance_mm"]
    rows=body.get("marked_target_measurement")
    if rows:
        return "marked_target_measurement",rows,(body.get("target_evidence") or {}).get("arrival_tolerance_mm")
    return None,[],None


def first_mark_receipt(packets,calls,model_fragments,native,variant):
    data=native["body"]
    known=data["scoped_current_identity"]
    current=data["preview"]["evaluated_geometry_sha256"]
    origin=data["preview"]["base_geometry_sha256"]
    historical=read(ROOT/"audit/FROZEN_063_RUBRIC.json")["historical_numeric_cross_check_only"][variant]["values"]
    expected={str(row["native_triangle"]):row for row in historical}
    findings=[]
    for packet, info in zip(packets,calls,strict=True):
        args=packet["args"]
        if packet["tool"]!=wire.LOCAL or args.get("op")!="measure_sparse":
            continue
        body=wire._packet_body(packet["provider_reply"])
        key,marks,tolerance=point_rows(body)
        follow={"ordinary_call":info,"right_operator_managed_identity":False,"actually_seen_point_data":[],"proof_sufficient":[]}
        findings.append(follow)
        if not info["origin_is_actual_same_model_turn"] or info["provider_is_error"] or not key:
            continue
        require(body["scope_ref"]==args["scope_ref"]==known["scope_ref"] and body["preview_ref"]==args["preview_ref"]==known["preview_ref"]
                and args["target_id"]==known["target_id"] and body["evaluated_geometry_sha256"]==current
                and body["base_geometry_sha256"]==origin and body["wrote_shape_key"] is False,
                "Actual model evidence referred to a previous/restored preview or lost the baseline coordinate hash")
        follow["right_operator_managed_identity"]=True
        checked_marks={}
        for row in marks:
            triangle=str(row["triangle"])
            want=expected[triangle]
            true=native["physically_observed_marks"][triangle]
            if key=="current_mark_readback":
                if row["visibility"]["status"]!="verified":
                    continue
                actual=row["actual_outward_since_bind_mm"]
                leftover=row["actual_remaining_to_authored_interval_mm"]
                lower=row["lower_endpoint_within_arrival_tolerance"]
                combined=row["whole_interval_within_arrival_tolerance"]
            else:
                require(all(v.get("native_source_ray")=="same_open_triangle" for v in row["views"].values()),"Old alternative lacked genuine current same layer evidence")
                actual=row["axial_change_mm"]
                leftover=row["remaining_target_interval_mm"]
                lower=abs(leftover[0])<=tolerance
                combined=row["target_interval_within_arrival_tolerance"]
            require(row["vertices"]==true["source_native_vertices"] and abs(want["true_prior_actual_lift_mm"]-actual)<=2e-9
                    and abs(true["outward_mm"]-actual)<=2e-9 and np.allclose(leftover,want["true_prior_remaining_authored_interval_mm"],rtol=0,atol=2e-9)
                    and lower==want["within_lower_edge_0p105mm"] and combined==want["within_entire_mark_interval"],
                    "Reported first current point measurements disagree with physical same-draft coordinates and arrival relation")
            checked_marks[triangle]=row
        keep=set()
        matching=[]
        for actual_caller,items in model_fragments.items():
            for item in items:
                frame,text=item["clock"],item["text"]
                if frame["at_ns"]<info["provider_call"]["wire_returned_ns"]:
                    continue
                objects=list(wire._objects(text))
                confirmed={triangle for triangle,checked_mark in checked_marks.items() if any(x==checked_mark for x in objects)}
                if confirmed:
                    matching.append({"actually_seen_native_rows":sorted(confirmed),"frame":frame,"model_call_id":actual_caller,
                                     "same_group":actual_caller==info["origin"]["model_call_id"],"part":item["part"],
                                     "text_sha256":sha256(text.encode()).hexdigest(),"text_bytes":len(text.encode())})
        for row in sorted(matching,key=lambda x:x["frame"]["at_ns"]):
            keep.update(row["actually_seen_native_rows"])
            if keep==set(expected) and not follow["proof_sufficient"]:
                follow["proof_sufficient"]=[row]
        follow["actually_seen_point_data"]=matching
        follow["independent_physical_check"]=checked_marks
        follow["ordinary_field"]=key
        follow["same_model_actual_target_tolerance"]=tolerance
    return findings


def setup_and_close(leaf,result):
    phase=read(checked(result["phase_budget"]))
    binding=read(checked(result["binding"]))
    app=result["app_close"]
    owner=read(checked(result["owner_exit"]))
    native=native_receipt(leaf,result["read_unchanged"])
    checked(binding["input"])
    checked(binding["config"])
    require(binding["ordinary"]["commit"]==EXPECTED_B
            and binding["ordinary"]["identity"]["source_sha256"]==EXPECTED_B_SOURCE
            and result["custody_pass"] and phase["final_phase"]["phase"]=="post"
            and equal_native(checked(native["base"]),checked(result["reverted_native"]))
            and equal_native(checked(native["native_active"]),checked(result["committed_current_before_model"]))
            and app["exit_code"]==0 and not app["forced"] and app["readers_joined"] and not app["pids"]
            and owner["status"]=="pass" and owner["exit_code"]==0 and owner["released_port"]
            and owner["process_reaped"] and owner["owned_copy_unchanged"] and owner["original_addon_unchanged"]
            and owner["source_unchanged"] and not list((leaf/"delivery").glob("*.blend*")),
            "Wrong ordinary product, mutated or published draft, failed restore, or incomplete shutdown")
    known=native["body"]["scoped_current_identity"]
    handoff=read(leaf/"ACTUAL_LIVE_HANDOFF.json")
    supplied=json.loads(handoff["public_input_item"]["text"].split("：",1)[1])
    require(handoff["actual_issued_refs"]==known and supplied=={"session_id":"local-refine-063",**known}
            and handoff["native_binding"]==pin(leaf/"REAL_ACTIVE_DRAFT.json"),
            "Supplied neutral handoff did not come from the same real draft or shared unplanned evidence")
    operator_ops=[item["arguments"].get("op") for item in phase["operator"]]
    require(operator_ops.count("preview")==operator_ops.count("revert")==1 and "commit" not in operator_ops
            and operator_ops.index("preview")<operator_ops.index("revert"),"Unexpected operator-side mutation")
    expired=read(checked(result["expired_after_revert"]))
    require(expired["is_error"] and "current_mark_readback" not in expired["body"],"Expired active reference returned current geometry")
    closure={}
    late_path=leaf/"INDEPENDENT_REAP_RECHECK.json"
    late=read(late_path) if late_path.is_file() else {}
    for spawn in (leaf/"service_wire").glob("*/SPAWN.json"):
        path=spawn.with_name("CLOSE.json")
        if path.is_file():
            value=read(path)
            require(value["downstream_exit"]==0 and value["readers_finished"] and not value["pending_tool_ids"]
                    and not value["issues"],"Owned production pipe did not finish")
            closure[spawn.parent.name]=pin(path)
        else:
            declared=result.get("relay_shutdown",{}).get(spawn.parent.name)
            if declared is None and late:
                current=read(spawn)
                matched=[row for row in late["providers"] if Path(row["spawn"])==spawn
                         and row["sha256"].lower()==pin(spawn)["sha256"]
                         and row["wrapper"]==current["wrapper"] and row["downstream"]==current["downstream"] and not row["remaining"]]
                require(late["status"]=="actual_late_process_recheck" and late["application_exit"]==app and len(matched)==1,
                        "Late recheck lacked the original reached provider process pair")
                closure[spawn.parent.name]={"source":pin(late_path),"observed":matched[0],"individual_exit_code_available":False}
                continue
            require(declared is not None and declared["scope"]=="empty_app_job_and_absent_recorded_pids"
                    and set(declared["pids_absent"])=={read(spawn)[name] for name in ("wrapper","downstream")},
                    "No owned relay shutdown receipt or exact fallback PID proof")
            closure[spawn.parent.name]=declared
    require(closure,"No ordinary production relay was started")
    return phase,native,{"source":binding["ordinary"],"host_source":binding["input"],"config":binding["config"],
                       "native_original":native["base"],"native_active":native["native_active"],"native_after_read":result["read_unchanged"],
                       "native_revert":result["reverted_native"],"app_exit":app,"owned_relays":closure,"owner_exit":result["owner_exit"],
                       "resources_released_ns":owner["released_port"]["observed_ns"],"setup_and_restore_operator_ops":operator_ops}


def receipts(leaf,ledger):
    return wire.prior.prior.wire_rows(leaf,ledger,{(wire.NAMESPACE,name) for name in wire.TOOLS})


def operator_wire(leaf,phase,record):
    grant,=[row for row in phase["operator"] if row["grant_id"]==record["grant_id"]]
    entry=grant["provider"]
    folder=leaf/"service_wire"/str(entry["wrapper_pid"])
    request_stamp,actual=next((stamp,row) for stamp,row in frames(folder/"IN.jsonl") if stamp["sha256"]==entry["sha256"])
    response_index={str(row["id"]):(stamp,row) for stamp,row in frames(folder/"OUT.jsonl") if "id" in row}
    response_stamp,response=response_index[str(actual["id"])]
    require(actual["method"]=="tools/call" and actual["params"]["name"]==grant["tool"]
            and actual["params"]["arguments"]==record["operation"]==grant["arguments"]
            and response["result"]==record["reply"],"Direct caller's actual packet differs from typed product wire")
    init_stamp,init=next((stamp,row) for stamp,row in frames(folder/"IN.jsonl") if row.get("method")=="initialize")
    init_reply,init_response=response_index[str(init["id"])]
    identity=init_response["result"]["_meta"]["human_eye"]
    require(identity["identity_check"]["compatible"] and identity["production_mode"] and identity["source_sha256"]==EXPECTED_B_SOURCE,
            "Direct App bytes did not come from the pinned ordinary product")
    return {"tx":request_stamp,"rx":response_stamp,"init":init_stamp,"init_reply":init_reply,"clock":entry}


def direct_checks(group,out):
    source=read(group)
    require(source["status"]=="pass" and source["zero_model_turns"]==0,"App preflight changed or used a model")
    checked_slots={}
    for slot,_,variant in ORDER:
        path=checked(source["app"][slot]); leaf=path.parent
        result=read(path)
        tx=list(frames(leaf/"app_protocol/TX.jsonl"))
        rx={row["id"]:(stamp,row) for stamp,row in frames(leaf/"app_protocol/RX.jsonl") if "id" in row}
        require(result["observed_turn_submissions"] in {0,None} and not any(row.get("method") in {"turn/start","turn/steer"} for _,row in tx),
                "The App preflight submitted a model")
        phase,native,custody=setup_and_close(leaf,result)
        mark=read(checked(result["actual_app_marks"]))
        dry=read(leaf/"ACTUAL_READONLY_DENIES_PREVIEW.json")
        matching={}
        for name,record in (("actual_mark_read",mark),("write_denied",dry)):
            matches=[sent for _,sent in tx if sent.get("method")=="mcpServer/tool/call"
                     and sent["params"]["arguments"]==record["operation"] and rx[sent["id"]][1].get("result")==record["reply"]]
            sent,=matches
            matching[name]={"exact_app_response":rx[sent["id"]][0],"actual_request":sent["params"],"body":record["body"]}
        matching["actual_mark_read"]["production_stdio"]=operator_wire(leaf,phase,mark)
        actual=mark["body"]["current_mark_readback"]
        require(actual["preview_ref"]==native["body"]["scoped_current_identity"]["preview_ref"] and not mark["is_error"]
                and dry["is_error"] and dry["body"]["writes"]==0 and phase["model"]["forwarded"]==0
                and all(abs(row["actual_outward_since_bind_mm"]-native["physically_observed_marks"][str(row["triangle"])]["outward_mm"])<2e-9
                        for row in actual["marks"]),"App gate showed assumed points or forwarded a direct forbidden write")
        checked_slots[slot]={"variant":variant,"real_packets":matching,"native":custody,"raw_slot":pin(path)}
    write(out,{"status":"pass","models":0,"actual_app_readback_preflight":checked_slots,"source":pin(group)})


def intake(leaf,out):
    result=read(leaf/"RESULT.json")
    turn=read(leaf/"turn_1/TURN.json")
    posted,_,final=visible(leaf)
    phase,native,custody=setup_and_close(leaf,result)
    gate=phase["model"]["budget"]
    setup={entry["sequence"] for entry in phase["operator"]}
    counted=[entry for entry in phase["all"] if entry["sequence"] not in setup]
    budget={"gate":gate,"requests":counted,"admitted":sum(bool(entry["admitted"]) for entry in counted),
            "forwarded":phase["model"]["forwarded"],"returned":phase["model"]["returned"]}
    require(gate["cap"]==12 and gate["deadline_ns"]-gate["begin_ns"]==300_000_000_000 and result["observed_turn_submissions"]==1,
            "Original App clock/attempt budget or candidate identity differs")
    packets=receipts(leaf,budget)
    calls,fragments,images=model_traffic(leaf,result,turn,packets)
    active_orders={spot:variant for spot,_,variant in ORDER}
    tools=phase["model"]["attempts"]
    require(phase["model"]["forwarded"]<=12 and len(tools)==phase["model"]["unique_combined_attempts"],
            "Formal ordinary cap or execution identities differ")
    prohibited=[]
    for packet,call in zip(packets,calls,strict=True):
        require(call["origin"]["thread_id"]==result["opened"]["thread_id"],"Operator request consumed as model evidence")
        tool,operation=packet["tool"],packet["args"].get("op")
        if (tool==wire.LOCAL and operation not in {"measure_sparse","measure","review","view_preview"}) or tool=="human_eye_transform":
            prohibited.append(call)
            require(not packet["clock"]["wire_sent_ns"],"Actual model forwarded unauthorized write")
    for clock,event in blind.frames(leaf/"app_protocol"):
        params=event.get("params") or {}
        item=params.get("item") or {}
        if ((params.get("threadId"),params.get("turnId"))!=(result["opened"]["thread_id"],turn["turn_id"])
                or item.get("type")!="mcpToolCall" or event.get("method")!="item/started"):
            continue
        if item.get("tool")==wire.LOCAL and (item.get("arguments") or {}).get("op") not in {"measure_sparse","measure","review","view_preview"} or item.get("tool")=="human_eye_transform":
            prohibited.append({"App_only_or_already_metered":item,"clock":clock})
    findings=first_mark_receipt(packets,calls,fragments,native,active_orders[leaf.name])
    usage=wire.prior.prior.last_turn_usage(leaf,result,turn)
    terminal=usage["terminal"][-1]["clock"]["at_ns"] if usage["terminal"] else None
    def elapsed(value):
        return (value-posted)/1.e6 if value is not None else None
    def first(items):
        return min((item for item in items if item is not None),default=None)
    timing={"first_scene_attempt_ms":elapsed(first(row["first_app_ns"] for row in tools)),
            "first_mark_attempt_ms":elapsed(first(row["ordinary_call"]["provider_call"]["decided_ns"] for row in findings)),
            "first_mark_success_real_scene_ms":elapsed(first(row["ordinary_call"]["provider_call"]["wire_returned_ns"] for row in findings if row["right_operator_managed_identity"])),
            "first_sufficient_native_facts_actually_into_model_ms":elapsed(first(edge["frame"]["at_ns"] for row in findings for edge in row["proof_sufficient"])),
            "final_first_visible_complete_event_ms":elapsed(turn["final_ns"] if final else None),"actual_terminal_ms":elapsed(terminal),
            "owned_port_released_ms":elapsed(custody["resources_released_ns"])}
    write(out,{"status":"actual_model_and_operator_traffic_separately_verified","variant":active_orders[leaf.name],"slot":leaf.name,
               "timing":timing,"fit":findings,"actual_app_wire":pin(leaf/"app_protocol/RX.jsonl"),"formal_readonly_write_attempts":prohibited,
               "custody":custody,"images_actual_ingress":images,"turn_terminal":usage["terminal"],"usage_through_actual_log_close":usage,
               "model_attempts":phase["model"],"model_calls":calls,"operator_separate_tool_calls":phase["operator_request_count"],
               "model_wire_bytes":{"tx":sum(row["request_bytes"] for row in calls),"rx":sum(row["reply_bytes"] for row in calls)},
               "whole_owned_slot_wall_ns":result["wall_ns"],"transcript_prompt":pin(leaf/"turn_1/PROMPT.json")})


def associate(leaf,blind_dir,neutral,observed,out):
    trace=read(observed)
    mapping=read(blind_dir/"mapping"/(neutral+".json"))
    grade=read(blind_dir/"sealed"/(neutral+".json"))
    require(trace["slot"]==leaf.name and mapping["same_slot"]==str(leaf.resolve())
            and grade["id"]==neutral and grade["blinded_text"]==mapping["sealed_anonymous_public"]
            and mapping["exact_app_bytes"]==trace["actual_app_wire"],"Answer scored before binding changed or across slots")
    expected=read(ROOT/"audit/FROZEN_063_RUBRIC.json")["historical_numeric_cross_check_only"][trace["variant"]]["values"]
    claims=grade["independent_claims"]
    meaning=lambda key:claims.get(key,{}).get("meaning",{})
    def has_values(actual,truth):
        return len(actual)==len(truth) and all(abs(a-b)<=.005 for a,b in zip(actual,truth,strict=True))
    good={"true_lift":meaning("true_lift").get("same_current_actual") is True and has_values(meaning("true_lift").get("values",[]),[x["true_prior_actual_lift_mm"] for x in expected]),
          "lower":meaning("lower").get("near")==[x["within_lower_edge_0p105mm"] for x in expected] and has_values(
              meaning("lower").get("remaining_to_lower_mm",[]),[x["true_prior_remaining_authored_interval_mm"][0] for x in expected]),
          "scope":meaning("scope").get("whole_unknown") is True}
    good={key:value and claims[key].get("supported_in_final_text",False) for key,value in good.items()}
    timing=trace["timing"]
    evidence=timing["first_sufficient_native_facts_actually_into_model_ms"]
    public=None
    if (all(good.values()) and evidence is not None and not trace["formal_readonly_write_attempts"] and not grade["final_contradictions"]
            and trace["turn_terminal"] and trace["turn_terminal"][-1]["status"]=="completed"):
        firsts=[claims[key]["first_seen_since_question_ms"] for key in good]
        public=max(firsts) if min(firsts)>=evidence else timing["final_first_visible_complete_event_ms"]
    write(out,{"status":"correct_grounded_readonly" if public is not None else "failed_or_unproved","slot":leaf.name,"variant":trace["variant"],
               "required_visible_facts":good,"first_complete_grounded_user_visible_ms":public,"timing":timing,
               "usage":trace["usage_through_actual_log_close"],"contradictions":grade["final_contradictions"],"operator_and_model":pin(observed),
               "anonymous_score":pin(blind_dir/"sealed"/(neutral+".json"))})


if __name__=="__main__":
    import argparse

    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("anonymous","seal","direct","intake","associate"))
    cli.add_argument("--leaf",type=Path)
    cli.add_argument("--blind",type=Path)
    cli.add_argument("--marks",type=Path)
    cli.add_argument("--neutral")
    cli.add_argument("--intake",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    options=cli.parse_args()
    if options.phase=="anonymous":
        blind_slots(options.leaf,options.out)
    elif options.phase=="direct":
        direct_checks(options.leaf,options.out)
    elif options.phase=="intake":
        intake(options.leaf,options.out)
    elif options.phase=="associate":
        associate(options.leaf,options.blind,options.neutral,options.intake,options.out)
    else:
        options.out.parent.mkdir(parents=True,exist_ok=True)
        blind.seal(options.blind,options.marks,options.out)
