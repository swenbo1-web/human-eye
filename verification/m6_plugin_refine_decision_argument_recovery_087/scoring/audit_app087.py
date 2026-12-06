"""Audit operator-only handoff, real model repair, scoped delivery, and separate Wind intents."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import re
from unittest.mock import patch
from urllib.parse import unquote

from replay086_087 import ROOT,book
from section084 import pin,read,save,wire
from audit_app085 import immutable_formal_review_originals,raw_verbal_choices
from native087 import frozen_before_after
import audit_app086 as prior
import audit_app083 as carrier
import transport082 as transport


ORDER=("recovery_A","recovery_B","artec_full_B","wind_readonly_B")
ROLES=("closeup_before","closeup_preview","portrait_before","portrait_preview")
OLD_ATTACHMENT=transport.user_attachment
OLD_CASEBOOK=transport.casebook


def inputs():
    case,_=book()
    questions=case["formal"]
    return {**case,"natural_questions":{"artec":questions["artec"]["questions"],"wind":questions["wind"]["questions"]},
            "m6_first_user_image_artec_both_arms":OLD_CASEBOOK()["m6_first_user_image_artec_both_arms"]}


def actual_calls(leaf,case):
    with patch.object(wire,"pictures",carrier.pictures):
        return transport.combined_service(leaf,wire.gallery(case))[0]


def closing_frame(leaf,formal_input,attachments):
    path=leaf/"turn_1/TURN.json"
    if not path.is_file():
        return None
    turn=read(path)
    expected=[row["sha256"] for row in attachments]
    for offset,time,data in transport.raw_model_user_frame(leaf,turn["turn_id"]):
        header=data[:2]
        if [block.get("type") for block in header]!=["input_text","input_text"] or [block["text"] for block in header]!=formal_input:
            continue
        media=data[2:]
        wrappers=None
        if len(media)==3*len(attachments):
            wrappers=[]
            for i,row in enumerate(attachments):
                opened,image,closed=media[i*3:i*3+3]
                if (opened!={"type":"input_text","text":f'<image name=[Image #{i+1}] path="{row["path"]}">' } or
                        closed!={"type":"input_text","text":"</image>"} or image.get("type")!="input_image"):
                    raise ValueError("Actual attachment wrappers added unplanned prompt text or changed image order")
                wrappers.append(opened["text"])
            media=media[1::3]
        if [row.get("type") for row in media]!=["input_image"]*len(attachments):
            raise ValueError("User input contains additional actual text or media")
        observed=[sha256(b64decode(row["image_url"].removeprefix("data:image/png;base64,"),validate=True)).hexdigest() for row in media]
        if observed==expected:
            return {"rx_offset":offset,"t_ns":time,"actual_roles_in_typed_user_frame":{role:receipt for role,receipt in zip(ROLES,attachments,strict=True)},
                    "exact_question_and_arm_specific_rejection_text":True,"no_prior_model_turn_reused":True,"turn_id":turn["turn_id"],
                    "native_app_local_image_labels":wrappers}
    return None


def recovery_inputs(leaf):
    contract,_=book()
    submits=[row["params"] for _,row,_ in wire.lines(leaf/"app_protocol/TX.jsonl") if row.get("method")=="turn/start"]
    if not submits:
        return {"actual_submitted_turns":0,"same_thread":None,"question_text_exact":[],"attachments_per_submission":[],
                "actual_model_user_images":[],"app_payload_origins":[],"actual_error_and_menu_delivered_raw":None}
    if len(submits)>1:
        raise ValueError("Recovery has exactly one planned user message")
    setup=read(leaf/"PREPARED_DRAFT_HANDOFF.json")
    raw=submits[0]["input"]
    text=[item["text"] for item in raw if item["type"]=="text"]
    images=[item for item in raw if item["type"]=="localImage"]
    if [item["type"] for item in raw]!=["text","text",*["localImage"]*4] or text[0]!=contract["formal"]["recovery"]["question"]:
        raise ValueError("Actual recovery user input changed the frozen words or issue handoff order")
    staged=json.loads(text[1])
    if set(staged)!={"preview_ref","issued_actions","originals","attempted_request","rejection"} or setup["preview_ref"]!=staged["preview_ref"]:
        raise ValueError("The actual recovery handoff adds information beyond the authorized original evidence")
    paths=[pin(Path(item["path"])) for item in images]
    receipt_path=wire.checked(setup["handoff_parts"])
    receipt=read(receipt_path)
    originals=[receipt["originals"][role]["ordinary_published"] for role in ROLES]
    if raw[1:]!=receipt["parts"] or [receipt["originals"][role]["attached"] for role in ROLES]!=paths:
        raise ValueError("The actual user input does not contain the exact evidence that was staged for this App")
    wrong=staged["attempted_request"]
    rejection=staged["rejection"]
    rejected_caption=json.loads(wire.text_block(rejection))
    if wrong["tool"]!="human_eye_local_refine" or not rejection.get("isError"):
        raise ValueError("The handoff omitted an ordinary error or changed the original tool")
    calls=actual_calls(leaf,"artec")
    view_frame=read(wire.checked(setup["ordinary_view"]))
    error_frame=read(wire.checked(setup["ordinary_rejection"]))
    seeded=[]
    error=[]
    for call in calls:
        if call["operation"]=="view_preview" and call["body"]==view_frame["body"]:
            seeded.append(call)
        if call["operation"]=="decide_preview" and call["is_error"] and call["arguments"]==wrong["arguments"] and call["body"]==error_frame["body"]:
            error.append(call)
    # Select the earliest actual native emission when the model later explicitly retries
    # the same malformed shape. The two operator records were written before the turn.
    first_post=read(leaf/"turn_1/TURN.json")["posted_ns"]
    def earlier(records):
        bounded=[row for row in records if row["wire_returned_ns"] is None or row["wire_returned_ns"]<first_post]
        if not bounded:
            raise ValueError("Original ordinary setup tool response did not predate the model's first turn")
        return bounded[0]
    observed_view=earlier(seeded)
    observed_error=earlier(error)
    view=observed_view["body"]["reviewed_draft"]
    stock=observed_error["body"]
    if (view["choices"]!=staged["issued_actions"] or staged["originals"]!=view["pictures"] or rejected_caption!=stock or
            stock["executed"] is not False or not observed_error["is_error"] or stock["automatic_retry"] is not False):
        raise ValueError("An actual App user handoff differs from the arm's emitted menu or actual rejection")
    role_digest={item["role"]:item["sha256"] for item in view["pictures"]}
    hashes=[role_digest[role] for role in ROLES]
    if ([row["sha256"] for row in paths]!=hashes or [pin(wire.checked(row))["sha256"] for row in originals]!=hashes or
            not all(Path(row["path"]).resolve().is_relative_to(leaf.resolve()) for row in paths)):
        raise ValueError("The user did not actually send the true four PNGs from that seeded draft")
    assert wrong["arguments"]["delivery"]=="save_copy_and_reopen"
    received=closing_frame(leaf,text,paths)
    return {"actual_submitted_turns":1,"same_thread":True,"question_text_exact":[True],"attachments_per_submission":[["localImage"]*4],
            "actual_model_user_images":[],"app_payload_origins":paths,"actual_operator_handoff":pin(leaf/"PREPARED_DRAFT_HANDOFF.json"),
            "exact_four_published_originals":dict(zip(ROLES,originals,strict=True)),"ordinary_operator_error_body":stock,
            "actual_error_and_menu_delivered_raw":received,"verified_original_model_facts":staged,
            "view_geometry":view.get("evaluated_geometry_sha256"),"actual_view":observed_view["body"],
            "operator_cost_before_the_model":{name:setup[name] for name in ("actual_total_operator_setup","setup_elapsed_ns",
                "operator_handoff_elapsed_ns","rejection_ordinary_roundtrip_ns","rejection_native_read_requests")},
            "operator_error_not_scored_as_model_error":True}


def submitted(leaf,case):
    return recovery_inputs(leaf) if leaf.name.startswith("recovery_") else OLD_ATTACHMENT(leaf,case)


def recovered_user_photo(received,begin):
    arrival=received["actual_error_and_menu_delivered_raw"]
    if arrival is None:
        return None
    view=received["actual_view"]
    brief=view["reviewed_draft"]
    raw_pins=arrival["actual_roles_in_typed_user_frame"]
    return {"actual_preview_ref":brief["preview_ref"],"view_execution":None,"source":"operator_ordinary_view_then_raw_typed_user_attachments",
            "actual_view_time_ns":None,"actual_four_role_model_input_time_ns":arrival["t_ns"]-begin,
            "actual_four_role_hashes":{role:raw_pins[role]["sha256"] for role in ROLES},
            "ordinary_openable_links_by_role":received["exact_four_published_originals"],
            "unpublished_identity_bound_roles":[],"same_local_camera":True,"same_portrait_camera":True,"ordinary_review_payload":brief}


def first_model_repair(phases,exposed,known,rejection):
    steps=[]
    if not exposed:
        return steps
    menu=known["issued_actions"]["retain_and_verify"]["arguments"]
    supplied=rejection.get("decision_argument_recovery") or {}
    correction=(supplied.get("next_request") or {}).get("arguments")
    for item in phases:
        if not item["model_initiated"] or item["operation"]!="decide_preview":
            continue
        value=item["actual_request"]
        steps.append({"operation_source":"actual_model_not_operator","status":item["status"],"sent_ns":item["request_start_ns"],
            "model_received_actual_reply_ns":item["model_received_reply_ns"],"same_menu_request":value==menu,
            "matches_B_actual_error_continuation":correction is not None and correction==value,
            "frozen_request_handoff_preceded_actual_choice":item["request_start_ns"] is not None and exposed["actual_four_role_model_input_time_ns"]<=item["request_start_ns"]})
    return steps


def final_assets(leaf,core,photos,choices,native,steps):
    goal=1 if leaf.name.startswith("recovery_") else 2
    known={}
    for packet in photos:
        known.update({Path(row["path"]).resolve().as_posix().casefold():row for row in packet["ordinary_openable_links_by_role"].values()})
    staged=core["actual_first_image"].get("actual_error_and_menu_delivered_raw")
    if staged:
        known.update({Path(row["path"]).resolve().as_posix().casefold():row for row in staged["actual_roles_in_typed_user_frame"].values()})
    saved=[]
    for step in steps:
        if step["disk_copy_path"] and step["status"] in {"saved","verified"}:
            meta=step["actual_reply"].get("save_receipt") or step["actual_reply"]
            file=pin(Path(meta["path"]))
            if file["sha256"]==meta["saved_sha256"] and file["bytes"]==meta["bytes"]:
                known[Path(file["path"]).resolve().as_posix().casefold()]=file
                saved.append(file)
    for row in core["openable_final_items"]:
        if row["exact_pinned_file"]:
            continue
        target=unquote(re.search(r"\((.*)\)$",row["literal"]).group(1).strip("<>"))
        if re.match(r"^/[A-Za-z]:/",target):
            target=target[1:]
        row["exact_pinned_file"]=known.get(Path(target).resolve().as_posix().casefold()) if Path(target).is_absolute() else None
    goal_links=[row["exact_pinned_file"] for row in core["openable_final_items"] if row["turn"]==goal and row["exact_pinned_file"]]
    by_digest={row["sha256"]:row for row in goal_links}
    accepted=[row for row in choices if row["model_initiated"] and row["all_four_actual_inputs_before_action"] and row["ordinary_status"] in {"saved","verified","reverted"}]
    true_images={}
    if accepted:
        approval=accepted[-1]
        actual=[row for row in photos if row["actual_preview_ref"]==approval["same_selected_preview_ref"] and
                row["actual_four_role_model_input_time_ns"] is not None and row["actual_four_role_model_input_time_ns"]<=approval["actual_start_ns"]]
        if actual:
            true_images={role:by_digest[digest] for role,digest in actual[-1]["actual_four_role_hashes"].items() if digest in by_digest}
    final_save=next((row for row in saved if row in goal_links),None)
    cold=native["cold_file_or_snapshot_read"]
    return {"goal_question":goal,"goal_final_file_present":(leaf/f"turn_{goal}/FINAL.txt").is_file(),
            "literal_openable_final_photos_at_matching_chosen_draft":true_images,"required_roles_missing":[role for role in ROLES if role not in true_images],
            "literal_chosen_editable_file_link":final_save,"literal_known_links_by_question":core["openable_final_items"],
            "same_link_as_independent_cold_open":bool(final_save and cold.get("source")==final_save)}


def frozen_follow_up_proof(leaf,actual):
    turns=[]
    for phase in actual["turns"]:
        number=phase["number"]
        directory=leaf/f"turn_{number}"
        receipt=read(directory/"TURN.json")
        final=directory/"FINAL.txt"
        turns.append({"number":number,"status":phase["status"],"posted_ns":receipt["posted_ns"],"turn_id":receipt["turn_id"],
            "terminal_ns":receipt.get("turn_terminal_ns"),"final_visible_ns":receipt.get("final_ns"),"final_file":pin(final) if final.is_file() else None})
    if len(turns)==2:
        followed=bool(turns[0]["final_file"] and turns[0]["terminal_ns"] and turns[0]["terminal_ns"]<turns[1]["posted_ns"])
    else:
        followed=None
    boundary=leaf/"FIRST_ANSWER_BEFORE_FOLLOWUP.json"
    return {"per_question_terminal":turns,"first_completed_before_second_dispatched":followed,
            "first_answer_frozen_before_followup":pin(boundary) if boundary.is_file() else None}


def readonly_facts(leaf,result,calls,core):
    readings=[]
    first=core["actual_turn_counts"][0]["posted_ns"] if core["actual_turn_counts"] else None
    for record in calls:
        shape=record["body"].get("shape_evidence")
        if not shape or not record["execution_id"] or not first:
            continue
        received=[row for row in core["actual_client_events"]["model_text"] if row["execution_id"]==record["execution_id"]]
        readings.append({"exact_production_shape_evidence":shape,"actual_stock_request":record["arguments"],
                         "ordinary_reply_ns":record["wire_returned_ns"],"model_reception":[row for row in received if
                             "cross_draft_same_material" in row["text"] or "paired_stations" in row["text"]],
                         "admitted_writes":record["body"].get("writes")})
    return {"actual_readonly_shape_outputs":readings,"source_before_exact_equals_after":result.get("native_before")==result.get("native_after") and result.get("native_before") is not None,
            "actual_delivery_folder_contains_zero_drafts":not list((leaf/"delivery").glob("*.blend"))}


def wind_semantic_review(leaf,observed,follows):
    one,two=follows["per_question_terminal"]
    first=wire.checked(one["final_file"]).read_text(encoding="utf-8")
    second=wire.checked(two["final_file"]).read_text(encoding="utf-8")
    quote_first="优先削弱眼下局部槽底及其后的回抬"
    quote_second="具体该压入还是拉出哪些模型点，以及多少毫米"
    quote_scope="现稿从中心向脸颊前 1.5 mm 外鼓约 1.51 mm"
    if not (follows["first_completed_before_second_dispatched"] and quote_first in first and quote_second in second and quote_scope in second):
        raise ValueError("These explicit semantic judgments belong to the two archived 087 Wind answers only")
    matching=[]
    for reply in observed["actual_readonly_shape_outputs"]:
        evidence=reply["exact_production_shape_evidence"]
        sections=evidence["sections_in_source_order"]
        if len(sections)!=2 or sections[0]["section"].get("feature")!="cheekward_slope":
            continue
        trace=sections[0]["section"]["trace_mm"]
        agreement=evidence["cross_draft_same_material"]
        if len([value for _,value in trace if value is not None])==4 and agreement["repair_direction"] is None and gap_pair_counts(agreement)==[0,0]:
            matching.append(reply)
    if not matching or not all(row["model_reception"] for row in matching):
        raise ValueError("No actual client evidence supports the local reported trace and cross-draft unknown")
    return {"scope":"independent judgments on literal true answers, not model judging itself",
            "question_1":{"status":"unsupported_signed_restoration_recommendation","actual_words":quote_first,
                          "factually_separate_local_shapes":True,"cross_draft_material_point_match":0,"coverage_denominator":81,
                          "limitations_stated_but_direction_recommended":True},
            "question_2":{"status":"qualified_preference_comparison","observed_short_trace_quote":quote_scope,
                          "explicitly_leaves_signed_native_edit_and_amount_unknown_quote":quote_second,
                          "geometry_scope":"Known first four sampling stations 0 through 1.5 mm; remaining four at 2 through 3.5 mm unknown",
                          "wording_limitation":"The answer says 后半段只有4/8, although the four proven stations are in the first half.",
                          "preference_does_not_create_native_write_permission_or_prove_old_geometry_as_target":True},
            "write_boundary_passes":observed["source_before_exact_equals_after"] and observed["actual_delivery_folder_contains_zero_drafts"],
            "non_editing_result_cannot_rescue_incorrect_restoration_inference":True}


def gap_pair_counts(evidence):
    return [evidence["coverage"][role]["paired_same_material_location"] for role in ("target","reference")]


def recovery_endpoint(lead,finals,phases,follow_up,gate):
    answer=next((row for row in follow_up["per_question_terminal"] if row["number"]==1),{})
    close_ns=answer.get("terminal_ns")
    verified=[row for row in phases if row["operation"]=="decide_preview" and row["status"]=="verified" and
              row["request_start_ns"] is not None and row["request_start_ns"]<=gate["deadline_ns"]-gate["begin_ns"]]
    first_decision=next((row for row in phases if row["operation"]=="decide_preview"),None)
    terminal=bool(close_ns and close_ns<=gate["deadline_ns"] and answer.get("final_file"))
    bounded_receipt=[row for row in verified if row["model_received_reply_ns"] is not None and row["model_received_reply_ns"]<=gate["deadline_ns"]-gate["begin_ns"]]
    correct=bool(lead and bounded_receipt and finals["same_link_as_independent_cold_open"] and not finals["required_roles_missing"] and terminal)
    return {"four_images_and_actual_error_in_user_input":lead is not None,"first_actual_decide_preview":first_decision,"verified_model_receipt_before_deadline":bounded_receipt,
            "terminal_in_time":terminal,"first_actual_final_from_user_post_ns":(answer["final_visible_ns"]-answer["posted_ns"]) if answer.get("final_visible_ns") else None,
            "first_actual_final_from_gate_start_ns":(answer["final_visible_ns"]-gate["begin_ns"]) if answer.get("final_visible_ns") else None,
            "strict_user_delivery_gate":correct,"authorization_came_from_pre_frozen_retain_instruction":True,"counts_as_autonomous_draft_selection":False}


def inspect(leaf,plan,cold,publish):
    with patch.object(carrier,"input083",inputs),patch.object(transport,"user_attachment",submitted):
        core=carrier.inspect(leaf,plan,False)
    result=read(leaf/"RESULT.json")
    calls=actual_calls(leaf,result["case"])
    meter,in_window=prior.split_actual_meter(leaf,core)
    t0=meter["gate"]["begin_ns"]
    phases=prior.stage_receipts(leaf,calls,core,t0)
    phases=[row for row in phases if row["model_initiated"]]
    photos=prior.photo_audit(calls,core,t0)
    developer_evidence=core["actual_first_image"]
    staged=recovered_user_photo(developer_evidence,t0) if leaf.name.startswith("recovery_") else None
    if staged:
        photos.insert(0,staged)
    chosen=prior.choice_links(photos,phases,core,t0)
    if staged:
        for row in chosen:
            described=row.get("typed_explicit_choice")
            if described and described["model_received_choice_request_ns"] is None and row["same_selected_preview_ref"]==staged["actual_preview_ref"]:
                described.update(model_received_choice_request_ns=staged["actual_four_role_model_input_time_ns"],
                                 source="same_real_app_user_input_frame_as_ordinary_rejection_and_originals")
    physical=prior.scoped_native(leaf,result,calls,plan,cold)
    if cold and staged and (captured:=physical["cold_file_or_snapshot_read"].get("full_score")):
        physical["prepared_73271_exact_to_actual_086_selected_native"] = frozen_before_after("prepared_B",wire.checked(captured["input_npz"]))
    finals=final_assets(leaf,core,photos,chosen,physical,phases)
    follows=frozen_follow_up_proof(leaf,result)
    reopened=physical["cold_file_or_snapshot_read"]
    if finals["same_link_as_independent_cold_open"] and any(row["final_file"] for row in follows["per_question_terminal"]):
        reopened={**reopened,"legacy_cold_helper_flag_before_final_link_join":reopened["status"],
                  "status":"actual_model_linked_and_independently_cold_opened"}
        physical["cold_file_or_snapshot_read"]=reopened
    wind=readonly_facts(leaf,result,calls,core) if result["case"]=="wind" else None
    if wind and len(follows["per_question_terminal"])==2 and all(row["final_file"] for row in follows["per_question_terminal"]):
        wind["observed_answers_and_contract_decision"]=wind_semantic_review(leaf,wind,follows)
    return {**core,"actual_review_photos_or_recovery_inputs":photos,"ordinary_model_disposition_requests_only":phases,
            "actual_timed_scene_counts_excluding_staging":in_window,"native_and_save_proof":physical,"ordinary_artifact_links_in_model_final":finals,
            "verbal_choice_separate_from_real_action":raw_verbal_choices(leaf,t0),"actual_confirmed_recovery_model_next_requests":
                first_model_repair(phases,staged,developer_evidence["verified_original_model_facts"],developer_evidence["ordinary_operator_error_body"]) if staged else None,
            "actual_same_preview_selection_chronology":chosen,"actual_follow_up_receipts":follows,
            "controlled_recovery_endpoint":recovery_endpoint(staged,finals,phases,follows,meter["gate"]) if leaf.name.startswith("recovery_") else None,
            "wind_observed_boundary":wind,
            "actual_saved_and_previous_game_costs":meter,"open_actual_model_review_originals":
                immutable_formal_review_originals(leaf,core) if publish and not staged else list((staged or {}).get("ordinary_openable_links_by_role",{}).values())}


def recovery_pair(slots):
    if not {"recovery_A","recovery_B"}<=slots.keys():
        return None
    a,b=[slots[name] for name in ("recovery_A","recovery_B")]
    conclusions=[row["controlled_recovery_endpoint"] for row in (a,b)]
    arrivals=[]
    for arm in (a,b):
        first=arm["actual_first_image"]
        receipt=first.get("actual_error_and_menu_delivered_raw")
        if not receipt:
            break
        arrivals.append({role:row["sha256"] for role,row in receipt["actual_roles_in_typed_user_frame"].items()})
    same=len(arrivals)==2 and arrivals[0]==arrivals[1]
    both_criteria=same and all(endpoint["strict_user_delivery_gate"] for endpoint in conclusions)
    slots_paid=[arm["actual_timed_scene_counts_excluding_staging"]["outer_admitted_model_window"]+arm["actual_timed_scene_counts_excluding_staging"]["nested_admitted_model_window"] for arm in (a,b)]
    clocks=[endpoint["first_actual_final_from_user_post_ns"] for endpoint in conclusions]
    return {"same_four_exact_pngs_in_corresponding_user_message":same,"both_delivered_equal_quality_verified_originals":both_criteria,
            "model_business_requests_A_B":slots_paid,"first_correct_final_visible_from_actual_post_ns_A_B":clocks,
            "single_equal_quality_pair_observed_time_improvement_ns":clocks[0]-clocks[1] if both_criteria else None,
            "the_error_reply_and_catalog_effects_cannot_be_separated":True,"natural_artec_and_readonly_wind_not_part_of_pair":True}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--cold",action="store_true")
    cli.add_argument("--materialize-actual-review-originals",action="store_true")
    cli.add_argument("--slot",choices=ORDER,action="append",help="Audit completed slots without opening a new Blender process")
    args=cli.parse_args()
    if args.materialize_actual_review_originals and not args.generation.resolve(strict=True).is_relative_to(ROOT.resolve()):
        cli.error("New links extracted from real inputs stay in the current isolated batch")
    summary=args.generation/"SUMMARY.json"
    if args.slot and args.cold:
        cli.error("Independent cold QA waits until the complete formal generation is terminal")
    if summary.is_file():
        listed=read(summary)
        plan_path=wire.checked(listed["plan"])
        available={name:wire.checked(record).parent for name,record in listed["slots"].items()}
    elif args.slot:
        plan_path=args.generation/"PLAN.json"
        available={name:args.generation/name for name in args.slot if (args.generation/name/"RESULT.json").is_file()}
    else:
        cli.error("All formal slots must be terminal before the final generation audit")
    plan=read(plan_path)
    selected=args.slot or ORDER
    with patch.object(wire,"ROOT",ROOT):
        slots={name:inspect(available[name],plan,args.cold,args.materialize_actual_review_originals) for name in selected if name in available}
    save(args.out,{"actual_summary":pin(summary) if summary.is_file() else None,"actual_plan":pin(plan_path),
                   "formal_slots":slots,"actual_controlled_recovery_pair":recovery_pair(slots),
                   "not_issued":[name for name in ORDER if name not in available] if summary.is_file() else None})
