"""Bind actual review images, visible choice, real execution, and native proof for 086."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
from unittest.mock import patch
from urllib.parse import unquote

import numpy as np

from replay085_086 import ROLES,ROOT,book
from audit_app085 import immutable_formal_review_originals,raw_verbal_choices,shared_timeline
from ordinary084 import observed_sections,two_post_trial_bases
from section084 import PairedSection,pin,read,save,wire
import audit_app083 as carrier
import audit_app085 as previous
import transport082 as transport


ORDER=("prepared_A","prepared_B","end_to_end_B","wind_B")
ORIGINAL_ATTACHMENT=transport.user_attachment
ORIGINAL_CASEBOOK=transport.casebook
ACTUAL_CLOSE={"commit","revert","verify_delivery","decide_preview"}


def raw_casebook():
    configuration,_=book()
    fixed=configuration["formal"]["end_to_end_and_wind"]
    return {**configuration,"natural_questions":{"artec":fixed["artec_questions"],"wind":fixed["wind_questions"]},
            "m6_first_user_image_artec_both_arms":ORIGINAL_CASEBOOK()["m6_first_user_image_artec_both_arms"]}


def actual_submissions(leaf,case):
    if leaf.name not in {"prepared_A","prepared_B"}:
        return ORIGINAL_ATTACHMENT(leaf,case)
    planned,_=book()
    ready_path=leaf/"PREPARED_DRAFT_HANDOFF.json"
    ready=read(ready_path)
    identifier=ready["preview_ref"]
    question=planned["formal"]["prepared_question"]
    sent=[packet["params"] for _,packet,_ in wire.lines(leaf/"app_protocol/TX.jsonl") if packet.get("method")=="turn/start"]
    if len(sent)>1:
        raise ValueError("A prepared slot received more than one formal question")
    valid=bool(sent) and [item.get("text") for item in sent[0]["input"]]==[question,f"preview_ref: {identifier}"] and all(item["type"]=="text" for item in sent[0]["input"])
    actual_text=[]
    receipt=leaf/"turn_1/TURN.json"
    if receipt.is_file():
        for offset,when,contents in transport.raw_model_user_frame(leaf,read(receipt)["turn_id"]):
            text=[item.get("text") for item in contents if item.get("type")=="input_text"]
            actual_text.append({"rx_offset":offset,"rx_time_ns":when,"exact_only_frozen_question_and_active_preview":
                len(text)==len(contents) and (text==[question,f"preview_ref: {identifier}"] or text==[question+"\n\npreview_ref: "+identifier]),
                "separate_runtime_environment_context":len(text)==1 and text[0].startswith("<environment_context>\n")})
    return {"actual_submitted_turns":len(sent),"question_text_exact":[valid] if sent else [],"attachments_per_submission":[[] for _ in sent],
            "typed_input_form":"prepared_draft_reference_only", "actual_scoped_handoff":pin(ready_path),"same_live_draft":identifier,
            "exact_first_image_on_both_layers":None,"app_payload_origins":[],"actual_model_user_images":[],"actual_user_input_frames":actual_text}


def photo_audit(calls,core,gate_start):
    result=[]
    for grouping in core["actual_preview_image_roles"]:
        view,=[call for call in calls if call["operation"]=="view_preview" and call["execution_id"]==grouping["view_execution_id"]]
        body=view["body"]
        requested={role["role"]:role for role in grouping["roles"]}
        offered={row["role"]:row for row in body["originals_delivery"]["files"]}
        receipt_by_name={name:requested[name]["model_receipts"] for name in ROLES if name in requested}
        published={name:pin(wire.checked(offered[name])) for name in ROLES if name in offered}
        for name,file in published.items():
            if name not in requested or file["sha256"]!=requested[name]["sha256"]:
                raise ValueError("A user link does not use the original pixels of the corresponding stage")
        first=core["actual_turn_counts"][0]["posted_ns"]
        complete=all(receipt_by_name.get(name) for name in ROLES)
        model_at=(max(min(row["at_ns"] for row in receipt_by_name[name]) for name in ROLES)+first-gate_start) if complete else None
        result.append({"actual_preview_ref":body["preview_ref"],"view_execution":view["execution_id"],
            "actual_view_time_ns":view["wire_returned_ns"]-gate_start if view["wire_returned_ns"] is not None else None,
            "actual_four_role_model_input_time_ns":model_at,"actual_model_receipts_by_role":receipt_by_name,
            "actual_four_role_hashes":{name:row["sha256"] for name,row in requested.items()},
            "ordinary_openable_links_by_role":published,"unpublished_identity_bound_roles":[name for name in ROLES if name not in published],
            "actual_wire_order_png_count":len(body["images"]),"actual_wire_unique_pngs":len({row["sha256"] for row in body["images"]}),
            "same_local_camera":grouping["closeup_same_camera"],"same_portrait_camera":grouping["portrait_same_camera"],
            "ordinary_review_payload":body.get("reviewed_draft") or body.get("decision_evidence")})
    return result


def model_decision_exact_receipts(leaf,calls,gate_start):
    def decoded_capsule(block,limit=4):
        if not limit:
            return
        if isinstance(block,list):
            for element in block:
                yield from decoded_capsule(element,limit-1)
        elif isinstance(block,dict):
            if block.get("type") in {"text","input_text"}:
                yield from decoded_capsule(block["text"],limit-1)
            else:
                yield block
        elif isinstance(block,str):
            try:
                decoded=json.loads(block)
            except ValueError:
                return
            yield from decoded_capsule(decoded,limit-1)
    candidates=[row for row in calls if row["operation"] in ACTUAL_CLOSE|{"review"} and row["execution_id"] and row["wire_returned_ns"] is not None]
    if not candidates:
        return {}
    source=leaf/"app_protocol/RX.jsonl"
    timing={entry["offset"]:entry["at_ns"] for line in source.with_name("RX_TIMES.jsonl").open("rb") if (entry:=json.loads(line))}
    first=min(row["wire_returned_ns"] for row in candidates)
    actual={}
    with source.open("rb") as stream:
        while True:
            offset=stream.tell()
            raw=stream.readline()
            if not raw:
                break
            stamp=timing[offset]
            if stamp<first:
                continue
            packet=json.loads(raw)
            if packet.get("method")!="rawResponseItem/completed":
                continue
            item=packet["params"]["item"]
            if item.get("type")!="custom_tool_call_output" or not isinstance(item.get("output"),list):
                continue
            for block in item["output"]:
                if block.get("type")!="input_text":
                    continue
                for outcome in decoded_capsule(block,8):
                    matched=[call for call in candidates if call["wire_returned_ns"]<=stamp and call["body"]==outcome]
                    if len(matched)==1:
                        key=matched[0]["execution_id"]
                        actual.setdefault(key,{"at_ns_from_gate_start":stamp-gate_start,"raw_offset":offset,"raw_sha256":sha256(raw).hexdigest(),
                                               "literal_parsed_ordinary_body_identical":True,"turn_id":packet["params"]["turnId"]})
    return actual


def stage_receipts(leaf,calls,core,gate_start):
    per_execution=core["actual_client_events"]["execution_starts"]
    model_inputs=core["actual_client_events"]["model_text"]
    first=core["actual_turn_counts"][0]["posted_ns"] if core["actual_turn_counts"] else gate_start
    exact=model_decision_exact_receipts(leaf,calls,gate_start)
    rows=[]
    for call in calls:
        op=call["operation"]
        if op not in ACTUAL_CLOSE|{"review"}:
            continue
        value=call["body"]
        started=per_execution.get(call["execution_id"],{})
        at=started.get("at_ns")
        arrived=[item for item in model_inputs if item["execution_id"]==call["execution_id"] and call["execution_id"]]
        full=exact.get(call["execution_id"])
        available=[row["at_ns"]+first-gate_start for row in arrived]
        if full:
            available.append(full["at_ns_from_gate_start"])
        rows.append({"operation":op,"model_execution":call["execution_id"],"actual_question":started.get("question"),"model_initiated":bool(started),
                   "status":call["status"],"is_error":call["is_error"],"actual_request":call["arguments"],"actual_reply":value,
                   "request_start_ns":at+first-gate_start if at is not None else None,
                   "provider_returned_ns":call["wire_returned_ns"]-gate_start if call["wire_returned_ns"] else None,
                   "model_received_reply_ns":min(available,default=None),"independent_exact_model_caption":full,
                   "production_substages":value.get("decision_stages") or value.get("stages"),
                   "disk_copy_path":(value.get("save_receipt") or value).get("path") if op in {"commit","decide_preview"} else None})
    return rows


def choice_links(reviews,steps,core,gate_start):
    first=core["actual_turn_counts"][0]["posted_ns"] if core["actual_turn_counts"] else gate_start
    evidence=core["actual_client_events"]["model_text"]
    links=[]
    for outcome in steps:
        request=outcome["actual_request"]
        if outcome["operation"] not in {"commit","revert","decide_preview"} or "preview_ref" not in request:
            continue
        for view in reviews:
            if view["actual_preview_ref"]!=request["preview_ref"]:
                continue
            arrival=view["actual_four_role_model_input_time_ns"]
            start=outcome["request_start_ns"]
            typed=None
            if outcome["operation"]=="decide_preview":
                declared=(view["ordinary_review_payload"] or {}).get("choices",{})
                for role,action in declared.items():
                    if action["arguments"]!=request:
                        continue
                    actual_input=[item for item in evidence if item["execution_id"]==view["view_execution"]]
                    typed_at=previous.typed_caption_at(action,actual_input)
                    typed={"same_observed_choice":role,"model_received_choice_request_ns":typed_at+first-gate_start if typed_at is not None else None}
            links.append({"actual_operation":outcome["operation"],"same_selected_preview_ref":request["preview_ref"],
                          "model_initiated":outcome["model_initiated"],"actual_start_ns":start,"ordinary_status":outcome["status"],
                          "all_four_actual_inputs_before_action":arrival is not None and start is not None and arrival<=start,
                          "typed_explicit_choice":typed})
    return links


def scoped_native(leaf,actual,calls,plan,cold):
    prepared=leaf.name in {"prepared_A","prepared_B"}
    kept=[row for row in calls if row["operation"]=="decide_preview" and (row["body"].get("decision_stages") or {}).get("native_host_requests")==1 and
          isinstance(row["body"].get("save_receipt"),dict) and row["body"]["save_receipt"].get("status")=="saved"]
    # The cold evaluator consumes the single actual disk-write receipt, whether the connector
    # returns it by itself or inside an explicit reviewed-draft operation.
    disk=[{**row,"operation":"commit","status":"saved","body":row["body"]["save_receipt"]} for row in kept]
    if cold and actual["case"]=="artec":
        report=previous.audit_cold_once(leaf,[*calls,*disk],actual,plan["cases"][actual["slot"]]["registration"]["object_name"])
    else:
        report={"status":"not_independently_opened_in_this_audit"}
    native=(report.get("full_score") or {}).get("input_npz")
    preview=report.get("actual_preview_ref")
    captured_read=None
    if native and preview:
        motions=[row for row in calls if row["operation"]=="preview" and row["status"]=="previewed" and row["body"]["preview_ref"]==preview]
        if len(motions)==1:
            trial=motions[0]
            prep=[row for row in calls if row["operation"]=="prepare_reference_trial" and row["status"]=="prepared" and row["body"]["scope_ref"]==trial["body"]["scope_ref"]]
            if len(prep)==1:
                selection=prep[0]["body"]["selection"]
                reference=previous.resolved_preparation(calls[:calls.index(prep[0])],prep[0]["arguments"],selection)
                scorer=PairedSection()
                section=observed_sections({"feature":reference["feature"],**selection},scorer)["independent_original_sections"]
                if section:
                    with np.load(wire.checked(native),allow_pickle=False) as arrays:
                        captured_read=two_post_trial_bases(scorer,section,arrays["world_mm"],arrays["faces"])
    actual_live=actual.get("native_after")
    active_seed=None
    if prepared:
        handoff_path=wire.checked(actual["prepared_handoff"])
        handoff=read(handoff_path)
        actual_seed=read(wire.checked(handoff["actual_draft"]))
        trial=actual_seed.get("value") or actual_seed.get("body")
        if not isinstance(trial,dict):
            found=[item["body"] for item in calls if item["operation"]=="preview" and item["status"]=="previewed" and item["preview_ref"]==handoff["preview_ref"]]
            trial,=found
        if not (trial["preview_ref"]==handoff["preview_ref"] and handoff["physical_source_triangle"]==73271 and
                handoff["strength"]=="moderate" and handoff["operator_prepared_only"] and handoff["setup_business"]==3):
            raise ValueError("Actual prepared handoff differs from the freeze")
        active_seed={"physical_owner_setup":pin(handoff_path),"digest":trial["evaluated_geometry_sha256"],"before":handoff["native_before"],
                     "active":handoff["native_active"],"matches_native_end":handoff["native_active"]==actual_live,
                     "exact_native_base_after_turn":actual_live==handoff["native_before"],"not_a_model_selected_trial":True}
    return {"cold_file_or_snapshot_read":report,"same_selected_surface_readback":captured_read,"actual_seed":active_seed,
            "model_operation_is_internal_disk_receipt_translation_only":[row["execution_id"] for row in kept]}


def final_asset_delivery(leaf,core,photos,choices,native,steps):
    goal=2 if leaf.name=="end_to_end_B" else 1
    links=[row["exact_pinned_file"] for row in core["openable_final_items"] if row["turn"]==goal and row.get("exact_pinned_file")]
    parsed={row["sha256"]:row for row in links}
    ordinary=[row for row in choices if row["model_initiated"] and row["ordinary_status"] in ("saved","verified","reverted") and row["actual_start_ns"] is not None and
              row["actual_operation"] in {"commit","revert","decide_preview"}]
    measured={}
    if ordinary:
        final=ordinary[-1]
        approved=final["same_selected_preview_ref"]
        linked=[row for row in photos if row["actual_preview_ref"]==approved and row["actual_four_role_model_input_time_ns"] is not None and
                row["actual_four_role_model_input_time_ns"]<=final["actual_start_ns"]]
        if linked:
            measured={name:parsed[digest] for name,digest in linked[-1]["actual_four_role_hashes"].items() if digest in parsed}
    cold=native["cold_file_or_snapshot_read"]
    deliverable=cold.get("source") if cold.get("status") in {"model_selected_delivery","ordinary_commit_wrote_but_runner_final_did_not_confirm"} else None
    accepted_files=[]
    for step in steps:
        if step["model_initiated"] and step["disk_copy_path"] and step["status"] in {"verified","saved"}:
            metadata=step["actual_reply"].get("save_receipt") or step["actual_reply"]
            actual=pin(Path(metadata["path"]))
            if actual["sha256"]==metadata["saved_sha256"] and actual["bytes"]==metadata["bytes"]:
                accepted_files.append(actual)
    current=leaf/f"turn_{goal}/FINAL.txt"
    model_link=None
    if current.is_file():
        markdown=current.read_text(encoding="utf-8")
        destinations=[Path(unquote(raw.strip("<>"))).resolve() for raw in re.findall(r"\[[^]\n]+\]\((<[^>\n]+>|[^)\n]+)\)",markdown)]
        model_link=next((path for path in accepted_files if Path(path["path"]).resolve() in destinations),None)
    return {"goal_question":goal,"goal_final_file_present":current.is_file(),
            "literal_openable_final_photos_at_matching_chosen_draft":measured,"required_roles_missing":[name for name in ROLES if name not in measured],
            "literal_chosen_editable_file_link":model_link,"actual_declared_final_link_pins":links,
            "same_link_as_independent_cold_open":bool(model_link and deliverable and model_link==deliverable)}


def split_actual_meter(leaf,core):
    meter=shared_timeline(leaf,core)
    gate=meter["gate"]
    start=gate["begin_ns"]
    deadline=gate["deadline_ns"]
    def scene_counts(at):
        end=min(at,deadline)
        ordinary=sum(row["admitted"]==1 and start<=row["decided_ns"]<=end for row in meter["outer_rows"])
        nested=sum(row["admitted"]==1 and start<=row["checked_ns"]<=end for row in meter["child_rows"])
        return {"at_ns":at,"relative_to_model_scope_start_ns":at-start,"outer_admitted_model_window":ordinary,
                "nested_admitted_model_window":nested,"remaining_model_window":gate["cap"]-ordinary-nested}
    timeline={label:scene_counts(row["at_ns"]) for label,row in meter["timeline"].items()}
    outside={key:[row for row in meter["outer_rows"] if (row["decided_ns"]<start if key=="setup_before_scientific_window" else row["decided_ns"]>deadline)]
             for key in ("setup_before_scientific_window","after_absolute_deadline")}
    return {**meter,"actual_in_window_timeline":timeline,"actual_scripted_or_late_outer_dispatches":outside},scene_counts(deadline)


def inspect(leaf,plan,cold,publish):
    with patch.multiple(carrier,input083=raw_casebook,independent_geometry=previous.audit_cold_once),patch.object(transport,"user_attachment",actual_submissions):
        core=carrier.inspect(leaf,plan,False)
    actual=read(leaf/"RESULT.json")
    with patch.object(wire,"pictures",carrier.pictures):
        calls,_,_=transport.combined_service(leaf,wire.gallery(actual["case"]))
    meter,in_time=split_actual_meter(leaf,core)
    gate=meter["gate"]
    phases=stage_receipts(leaf,calls,core,gate["begin_ns"])
    reviews=photo_audit(calls,core,gate["begin_ns"])
    matches=choice_links(reviews,phases,core,gate["begin_ns"])
    native=scoped_native(leaf,actual,calls,plan,cold)
    return {**core,"actual_review_photos":reviews,"verbal_decision_raw":raw_verbal_choices(leaf,gate["begin_ns"]),
            "ordinary_written_or_reverted_actions":phases,"formal_shared_meter":meter,"in_time_only":in_time,
            "actual_four_photo_and_choice_chronology":matches,"actual_final_user_assets":final_asset_delivery(leaf,core,reviews,matches,native,phases),
            "actual_native_provenance_and_effect":native,
            "retained_actual_review_originals":immutable_formal_review_originals(leaf,core) if publish else []}


def main(generation,output,cold,publish):
    summary=generation/"SUMMARY.json"
    declared=read(summary)
    plan=read(wire.checked(declared["plan"]))
    with patch.object(wire,"ROOT",ROOT):
        results={name:inspect(wire.checked(declared["slots"][name]).parent,plan,cold,publish) for name in ORDER if name in declared["slots"]}
    slots=[name for name in ORDER if name not in results]
    save(output,{"summary":pin(summary),"formal_slots":results,"not_issued_slots":slots})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--cold",action="store_true")
    cli.add_argument("--materialize-actual-review-originals",action="store_true")
    args=cli.parse_args()
    if args.materialize_actual_review_originals and not args.generation.resolve(strict=True).is_relative_to(ROOT.resolve()):
        cli.error("New extracted originals stay under this batch's isolated evidence")
    main(args.generation,args.out,args.cold,args.materialize_actual_review_originals)
