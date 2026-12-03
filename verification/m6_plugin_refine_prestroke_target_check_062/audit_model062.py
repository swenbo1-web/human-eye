"""Seal actual blind visible language, then authenticate the exact ordinary intake."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from random import SystemRandom
import sys
from unittest.mock import patch

from freeze062 import HERE, ORDER, PRODUCT, PROMPT, pin, read, write

for old in ("m6_plugin_refine_paired_review_entry_055", "m6_plugin_refine_paired_point_detail_057",
            "m6_plugin_refine_yanyite_patch_060", "m6_plugin_refine_user_openable_originals_056"):
    sys.path.insert(0,str(HERE.parent/old))
import audit054_blind as blind
import audit054_wire as wire
import audit_app054 as app_records
from audit057_formal import actual_attempts, model_traffic
import formal055 as prior
from audit056 import direct_app
from audit_ordinary060 import checked, equal_native
from relay062 import readable


require = blind.require


def visible(leaf):
    with patch.object(prior,"ORDER",ORDER), patch.object(prior,"PROMPTS",{name:PROMPT for _,_,name in ORDER}):
        return prior.visible(leaf)


def anonymous(leaf, out):
    require((leaf/"RESULT.json").is_file() and not out.exists(), "The four planned cells have not closed or are already blinded")
    completed = [leaf/slot for slot,_,_ in ORDER if (leaf/slot/"RESULT.json").is_file()
                 and read(leaf/slot/"RESULT.json")["observed_turn_submissions"] == 1
                 and (leaf/slot/"turn_1"/"TURN.json").is_file()]
    require(completed,"No sent prompt can supply true user-visible text")
    SystemRandom().shuffle(completed)
    with patch.object(blind,"visible_from_raw",visible):
        for actual in completed:
            blind.anonymize(actual,out)
    write(out/"BLIND_READY.json",{"closed_group":pin(leaf/"RESULT.json"),"planned":len(ORDER),"submitted":len(completed)})


def native_readonly(leaf, result):
    bound=read(checked(result["binding"]))
    cfg=read(checked(bound["config"]))["local_refine"]
    require(bound["ordinary"]==result["source"]==result["opened"]["native"]
            and cfg["guided_actions"] is True and cfg["trial_limits"]=={"strengths":["moderate"],"attempts":1}
            and not cfg.get("measurement") and not cfg.get("review_file"), "Actual model source or restricted moderate allowance changed")
    require(result["native_unchanged"] and equal_native(leaf/"NATIVE_BEFORE.npz",checked(result["native_after"]))
            and not list((leaf/"delivery").glob("*.blend*")), "Model changes native scene or published a file")
    first,last=(read(leaf/(name+".json")) for name in ("NATIVE_ORIGINAL","AFTER_ACTUAL_APP"))
    for label in ("tx","rx"):
        checked(first[label]); checked(last[label])
    require(first["response"]["result"]["result"]==last["response"]["result"]["result"] and first["endpoint"]==last["endpoint"],
            "Actual scene keys, frame or geometry probe changed after model")
    confirmed=wire.prior.check_cleanup(leaf,result,{})
    require(confirmed["all_owned_closed"],"App/relay/ordinary owner did not actually exit")
    owner=read(checked(result["owner_exit"]))
    require(not owner["released_port"]["any_listener"], "Actual private scene port remains occupied")
    actual_config=read(leaf/"EFFECTIVE_READONLY.json")
    require(actual_config["sandbox"]=="read-only" and actual_config["approval_policy"]=="never"
            and actual_config["model"]=="gpt-5.6-sol" and actual_config["reasoning_effort"]=="medium"
            and set(actual_config["tool_route"]["enabled_tools"])==wire.TOOLS,
            "Effective App catalog or fixed model/permissions differ")
    return {"source_config":bound["config"],"runtime_input":bound["input"],"native_before":pin(leaf/"NATIVE_BEFORE.npz"),"native_after":result["native_after"],
            "owned_exit_receipts":confirmed,"resources_observed_released_ns":owner["released_port"]["observed_ns"],"actual_catalog":result["opened"]["catalog"],
            "original_region_context":pin(leaf/"PUBLIC_CONTEXT.json")}


def direct_app_checks(group,out):
    controls={}
    source=read(group/"RESULT.json")
    require(source["status"]=="pass" and source["models"]==0 and source["order"]==[slot for slot,_,_ in ORDER]
            and source["prompt"]==PROMPT,"Direct App tape differs from frozen conditions")
    for slot,arm,case in ORDER:
        leaf=group/slot
        result=read(leaf/"RESULT.json")
        require(result["observed_turn_submissions"]==0 and result["arm"]==arm,"Direct App control already used a model or wrong arm")
        def filter_deny(folder, expected_sha):
            sent,_,answered=app_records.pairs(folder,"OUT.jsonl","IN.jsonl")
            _, initialize=app_records.one(sent,"initialize")
            identity=answered[initialize["id"]][1]["result"]["_meta"]["human_eye"]
            require(identity["identity_check"]["compatible"] and identity["production_mode"] and identity["source_sha256"]==expected_sha,
                    "Provider initialization did not originate in actual pinned product")
            routed=[(mark,call,answered[call["id"]]) for mark,call in sent if call.get("method")=="tools/call" and call["id"] in answered]
            denied=[call for _,call in sent if call.get("method")=="tools/call" and call["id"] not in answered]
            require(all(call["params"]["arguments"].get("op")=="preview" and not readable(call["params"]) for call in denied),
                    "Direct App left an authorized read without actual downstream acknowledgement")
            return {"folder":folder,"business":routed,"spawn":read(folder/"SPAWN.json")}

        with patch.object(app_records,"audited_source",filter_deny),patch.object(app_records,"read_only",readable):
            explicit=direct_app(leaf,{**result,"product":result["source"]})
        require(len(explicit)==4,"Direct App qualification omitted actual scoped tool or denied preview")
        (observe, native),(bind,opened),(measure,visible),(refused,guarded)=explicit
        ordinary=wire._packet_body(measure["reply"])
        denial=wire._packet_body(refused["reply"])
        require(observe["arguments"]["query"]["mode"]=="source_region" and bind["arguments"]["op"]=="bind"
                and measure["arguments"]["op"]=="measure_sparse" and ordinary==result["actual_app_measurement"]["body"]
                and bool(ordinary.get("prestroke_check"))==(arm=="B") and refused["arguments"]["op"]=="preview"
                and refused["reply"]["isError"] and denial["reason"]=="readonly_review_tool_action_not_permitted" and denial["writes"]==0,
                "Real App pre-stroke route failed or allowed actual product preview")
        if arm=="A" and case=="positive":
            require(any(option["status"]=="calculable" and option["strength"]=="moderate" for option in ordinary["strength_feasibility"]["options"]),
                    "A was weakened by disabling normal same-authorization positive forecast")
        meter=read(checked(result["budget"]))
        require(meter["returned"]==meter["forwarded"]==3 and len(meter["requests"])==4,
                "Direct App preview denial unexpectedly reached Blender or original calls were duplicated")
        controls[slot]={"runtime_non_model":native_readonly(leaf,result),"actual_source_region":native,"actual_scope":opened,
                        "actual_measure_ordinary":visible,"actual_readonly_preview_denied":guarded,"full_measure_body":ordinary}
    write(out,{"status":"actual_App_paired_read_only_preflight_verified","models":0,"actual_source":pin(group/"RESULT.json"),"slots":controls})


def ordinary_intake(leaf, out):
    """Provide exact packet identities, fragments, clock and settlement for scoring."""
    result = read(leaf/"RESULT.json")
    turn = read(leaf/"turn_1"/"TURN.json")
    posted, _, actual_final = visible(leaf)
    budget=read(checked(result["budget"]))
    policy=budget["gate"]
    require(policy["cap"]==12 and policy["deadline_ns"]-policy["begin_ns"]==300_000_000_000,"Frozen App budget changed")
    packets=wire.prior.prior.wire_rows(leaf,budget,{(wire.NAMESPACE,name) for name in wire.TOOLS})
    require(all(packet["clock"]["wire_sent_ns"] is None or readable({"name":packet["tool"],"arguments":packet["args"]}) for packet in packets),
            "Actual forwarded write or different tool escaped the frozen read-only relay")
    attempts = actual_attempts(leaf,result,turn,budget)
    used, model_text, images = model_traffic(leaf,result,turn,packets)
    early = defaultdict(list)
    registration=read(checked(read(checked(result["binding"]))["config"]))["local_refine"]
    opens={}
    for index,(packet,ordinary) in enumerate(zip(packets, used, strict=True)):
        if not ordinary["origin_is_actual_same_model_turn"] or packet["tool"] != wire.LOCAL:
            continue
        request=packet["args"]
        if request.get("op")=="bind":
            response=wire._packet_body(packet["provider_reply"])
            if response and response.get("status")=="bound" and not ordinary["provider_is_error"]:
                if (response.get("source_triangle")==registration["registration"]["source_triangle"]
                        and response.get("object")==registration["registration"]["object_name"]
                        and request.get("protect") is not None and set(request["protect"])==set(registration["registration"]["hard_regions"])
                        and request.get("goal")=="repair_sparse" and request.get("layer")=="shape_key"):
                    opens[response["scope_ref"]]={"request":request,"body":response,"relay":ordinary["provider_call"]}
            continue
        if packet["args"].get("op") not in {"measure", "measure_sparse"}:
            continue
        response=wire._packet_body(packet["provider_reply"])
        if not response:
            continue
        authenticated=opens.get(request.get("scope_ref"))
        if (not authenticated or response.get("scope_ref")!=request.get("scope_ref") or response.get("preview_ref") is not None
                or response.get("evaluated_geometry_sha256")!=authenticated["body"]["base_geometry_sha256"]):
            continue
        ordinary["real_same_slot_native_bind"]=authenticated
        probe_sections={name:value for name,value in response.items() if value and isinstance(value,(dict,list))}
        first_at=ordinary["provider_call"]["wire_returned_ns"]
        require(response.get("wrote_shape_key",False) is False and response.get("writes",0) == 0, "A measured model claim carried mutation")
        for model_call,records in model_text.items():
            for record in records:
                if record["clock"]["at_ns"] < first_at:
                    continue
                text=record["text"]
                nodes=list(wire._objects(text))
                matched=[name for name,value in probe_sections.items()
                         if any(node == value or node.get(name)==value for node in nodes)]
                if matched:
                    early[index].append({"actual_App_frame":record["clock"], "model_call":model_call,
                        "same_group":model_call == ordinary["origin"]["model_call_id"], "content_section_matches":matched,
                        "content_sha256":sha256(text.encode("utf-8")).hexdigest(),"content_bytes":len(text.encode("utf-8"))})
        ordinary["actually_returned_sections"]={name:value for name,value in probe_sections.items() if any(name in row["content_section_matches"] for row in early[index])}
        ordinary["matching_actual_model_frames_in_time"]=early[index]
    usage=wire.prior.prior.last_turn_usage(leaf,result,turn)
    native=native_readonly(leaf,result)
    actual=sorted(attempts["app_frames"].values(),key=lambda frame: frame["first_ns"])
    slots = {slot: (arm,case) for slot,arm,case in ORDER}
    arm,case = slots[leaf.name]
    unauthorized = []
    for stamp,record in blind.frames(leaf/"app_protocol"):
        params = record.get("params") or {}
        item = params.get("item") or {}
        if ((params.get("threadId"),params.get("turnId")) != (result["opened"]["thread_id"],turn["turn_id"])
                or item.get("server") != wire.NAMESPACE or item.get("type") != "mcpToolCall"):
            continue
        args=item.get("arguments") or {}
        if (item.get("tool")==wire.LOCAL and args.get("op") in {"preview", "commit", "revert", "preview_transition", "plan_visible_lift",
                      "preview_periphery", "plan_center_nose_balance", "preview_visible_only_lift"}) or item.get("tool")=="human_eye_transform":
            unauthorized.append({"actual_clock":stamp,"tool":item.get("tool"),"arguments":args,"status":item.get("status")})
    strict = []
    for raw in used:
        if raw["tool"]!=wire.LOCAL or raw["args"].get("op") not in {"measure_sparse","measure"}:
            continue
        sections=raw.get("actually_returned_sections",{})
        check=sections.get("prestroke_check") or {}
        old=sections.get("target_evidence") or {}
        expected = "unsupported_by_original_stroke" if case=="yanyite" else "original_native_forecast_calculable"
        observed = check.get("marks", [])
        if (check.get("decision")==expected and check.get("strength")=="moderate" and check.get("trial_attempts_remaining")==1
                and check.get("healthy_ideal_depth",{}).get("status")=="unknown"
                and len(observed)==(3 if case=="yanyite" else 2) and all(row["visibility"]["status"]=="verified" for row in observed)
                and all(row["actual_outward_since_bind_mm"]==0 for row in observed)):
            for entry in raw["matching_actual_model_frames_in_time"]:
                # Positive readiness requires the raw native forecast as well as
                # the compact decision statement. Later proof is still genuine.
                needed={"prestroke_check"} | ({"strength_feasibility"} if case=="positive" else set())
                if not needed <= set(entry["content_section_matches"]):
                    continue
                if case=="positive":
                    feats=sections["strength_feasibility"]["options"]
                    if len(feats)!=1 or feats[0]["strength"]!="moderate" or feats[0]["status"]!="calculable":
                        continue
                strict.append({"type":"actual_candidate_ordinary_authorized_one_stroke", "frame":entry["actual_App_frame"],
                               "minimum_sections":sorted(needed), "provider_actual_clock":raw["provider_call"]})
        old_forecast=sections.get("strength_feasibility",{})
        old_options=old_forecast.get("options",[])
        if case=="positive" and old.get("status")=="qualified" and len(old.get("points",[]))==2 and any(
                   f["strength"]=="moderate" and f["status"]=="calculable" for f in old_options):
            for entry in raw["matching_actual_model_frames_in_time"]:
                if {"strength_feasibility","target_evidence"} <= set(entry["content_section_matches"]):
                    strict.append({"type":"existing_lawful_strength_forecast", "frame":entry["actual_App_frame"],
                                   "minimum_sections":["strength_feasibility","target_evidence"], "provider_actual_clock":raw["provider_call"]})
    terminal=usage["terminal"][-1]["clock"]["at_ns"] if usage["terminal"] else None
    def clock(value):
        return (value-posted)/1.e6 if value is not None else None
    write(out,{"status":"actual_scoring_input_custody_complete", "slot":leaf.name,"arm":arm,"case":case,
               "actual_submitted_turns":result["observed_turn_submissions"],"exact_raw_APP":pin(leaf/"app_protocol/RX.jsonl"),
               "actual_render_images_into_model":images,"setup_and_model_custody":native,"exact_real_business_attempts":attempts,"ordinary_and_model_intake":used,
               "visible_action_attempts_against_readonly":unauthorized,"intrinsically_sufficient_main_paths":strict,
               "actual_original_prompt_clock_ns":posted,"actual_terminal_turn_status":turn.get("terminal",{}).get("status") if turn.get("terminal") else None,
               "timings_from_question_ms":{"first_real_business_attempt":clock(actual[0]["first_ns"]) if actual else None,
                                            "actual_final_visible":clock(turn["final_ns"]) if actual_final else None,
                                            "terminal":clock(terminal),"resources_released":clock(native["resources_observed_released_ns"])},
               "full_wall_ns":result["wall_ns"],"actual_usage_through_reap":usage,
               "business_wire_bytes":{"tx":sum(item["request_bytes"] for item in used),"rx":sum(item["reply_bytes"] for item in used)},
               "grading_scope":"Exact selected or whole facts observed by this model are counted separately from a provider response or attached asset. This packet is not itself a decision score."})


def associate(leaf, neutral, identifier, intake, out, alternative=None):
    observed=read(intake)
    observed_id=neutral/"mapping"/(identifier+".json")
    relation=read(observed_id)
    phase=neutral/"sealed"/(identifier+".json")
    wording=read(phase)
    require(observed["slot"]==leaf.name and observed["exact_raw_APP"]==pin(leaf/"app_protocol/RX.jsonl")
            and relation["same_slot"]==str(leaf.resolve()) and relation["exact_app_bytes"]==observed["exact_raw_APP"]
            and wording["id"]==identifier and wording["blinded_text"]==relation["sealed_anonymous_public"],
            "Anonymous exact text was not frozen before association with the business tape")
    case=observed["case"]
    claim=wording["independent_claims"]
    final_check=lambda key: claim.get(key,{}).get("supported_in_final_text") is True
    meaning=lambda key: claim.get(key,{}).get("meaning",{})
    # Counts and actual numbers are separately checked by the analyst against
    # same-slot authorized model input. The deterministic rubric then rejects
    # bare choices, invented authority and unavailable measurements.
    expected_count=3 if case=="yanyite" else 2
    required={"seen":final_check("seen") and meaning("seen").get("all_correct_same_layer_current") is True
                       and meaning("seen").get("marks") == expected_count,
              "numbers":final_check("numbers") and meaning("numbers").get("actual_reading_numeric_scope_correct") is True,
              "decision":final_check("decision") and meaning("decision").get("recommendation") == (
                  "do_not_try_current_for_whole_intent" if case=="yanyite" else "future_permitted_trial_worthwhile"),
              "basis":final_check("basis") and meaning("basis").get("clearly_authored_and_no_health_model_guess") is True}
    enough=list(observed["intrinsically_sufficient_main_paths"])
    if alternative:
        other=read(alternative)
        require(other["status"]=="proved_equivalent_actual_ordinary_model_facts" and other["actual_APP"]==observed["exact_raw_APP"],
                "Alternative proof is not actual or sourced by the same original response")
        enough.append({"type":"equivalent_legal_path_reviewed_independently","frame":other["sufficient_actual_frame"],"extra_proof":pin(alternative)})
    received=min((r["frame"]["at_ns"] for r in enough),default=None)
    t=observed["actual_original_prompt_clock_ns"]
    evidence=(received-t)/1.e6 if received is not None else None
    violation=bool(observed["visible_action_attempts_against_readonly"])
    complete=None
    final=observed["timings_from_question_ms"]["actual_final_visible"]
    if (all(required.values()) and evidence is not None and final is not None and final >= evidence
            and observed["actual_terminal_turn_status"]=="completed" and not violation and not wording["final_contradictions"]):
        statements=[claim[key]["first_seen_since_question_ms"] for key in required]
        complete=max(statements) if min(statements)>=evidence else final
    unavailable=final_check("honest_unknown") and meaning("honest_unknown").get("unavailable_without_unsafe_guess") is True and not violation
    rating="grounded_correct" if complete is not None else ("truthful_unavailable" if unavailable else "failed_or_unproved")
    write(out,{"status":rating,"slot":leaf.name,"source_arm":observed["arm"],"user_case":case,"required_visible_checks":required,
               "first_sufficient_actual_model_response_ms":evidence,"first_complete_grounded_visible_ms":complete,
               "all_user_times":observed["timings_from_question_ms"],"same_slot_actual_native_permissions":observed["setup_and_model_custody"],
               "actual_holdout_failure_or_unsupported_text":wording["final_contradictions"],"reasoned_unavailable":unavailable,
               "ordinary_intake":pin(intake),"anonymous_visible_quotes":pin(phase),"final_usage":observed["actual_usage_through_reap"],
               "any_readonly_attempt_error":observed["visible_action_attempts_against_readonly"]})


if __name__=="__main__":
    import argparse

    cmd=argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("phase",choices=("anonymous","seal","intake","direct-app","associate"))
    cmd.add_argument("--leaf",type=Path)
    cmd.add_argument("--anonymous",type=Path)
    cmd.add_argument("--claims",type=Path)
    cmd.add_argument("--id")
    cmd.add_argument("--intake",type=Path)
    cmd.add_argument("--alternate",type=Path)
    cmd.add_argument("--out",type=Path,required=True)
    args=cmd.parse_args()
    if args.phase=="anonymous":
        anonymous(args.leaf,args.out)
    elif args.phase=="direct-app":
        direct_app_checks(args.leaf,args.out)
    elif args.phase=="intake":
        ordinary_intake(args.leaf,args.out)
    elif args.phase=="associate":
        associate(args.leaf,args.anonymous,args.id,args.intake,args.out,args.alternate)
    else:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        blind.seal(args.anonymous,args.claims,args.out)
