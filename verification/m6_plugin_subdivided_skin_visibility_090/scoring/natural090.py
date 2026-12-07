"""Independent closed App and model-input audit for the conditional natural tasks."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

from PIL import Image

from rays090 import ROOT, VERIFY, assert_that, checked, pin, read, save

sys.path.insert(0,str(VERIFY/"m6_plugin_refine_decision_argument_recovery_087"/"scoring"))
from audit_app087 import transport, wire
import audit_app083 as previous
from audit_app086 import choice_links, photo_audit, stage_receipts
from audit_app085 import immutable_formal_review_originals, raw_verbal_choices
from trial_images083 import picture_gate


REQUIRED_ROLES={"closeup_before","closeup_preview","portrait_before","portrait_preview"}


def gallery(lane):
    sources=read(checked(lane["gallery"]))["cases"][lane["case"]]["sources"]
    return {view["image_ref"]: {"source":alias,"role":role,"image_ref":view["image_ref"],
                               "size":view["full_resolution"],"source_file_sha256":source["source"]["sha256"],**view["file"]}
            for alias,source in sources.items() for role,view in source["views"].items()}


def disposition(calls,started):
    accepted=[]
    for call in calls:
        op,status=call["operation"],call["status"]
        if op not in {"decide_preview","commit","revert","verify_delivery"} or call["execution_id"] not in started:
            continue
        value=call["body"]
        if status not in {"saved","verified","reverted"}:
            continue
        saved=value.get("save_receipt") or (value if op=="commit" else {})
        proof=value.get("verification") or {}
        file=None
        if saved.get("path"):
            file=pin(Path(saved["path"]))
            assert_that(file["sha256"]==saved["saved_sha256"],"Actual model delivery vanished or bytes changed")
        accepted.append({"operation":op,"status":status,"selected_actual_preview_ref":value.get("preview_ref"),
                         "execution_id":call["execution_id"],"actual_file":file,
                         "ordinary_verified_read_in_independent_child":bool(proof.get("process",{}).get("process_reaped")),
                         "native_reverted_exact":value.get("current_state",{}).get("exact")})
    return accepted


def open_user_outputs(leaf,calls,assets,events,attachment,outcomes):
    known={row["path"]:row for row in assets.values()}
    for row in outcomes:
        if row["actual_file"]:
            file=row["actual_file"]
            known[file["path"]]=file
    for call in calls:
        for photo in call["images"]:
            if (file:=photo.get("file")) is not None:
                known[file["path"]]=file
    for row in attachment.get("app_payload_origins",[]):
        if row.get("exact_frozen_bytes") and row.get("file"):
            file=row["file"]
            known[file["path"]]=file
    # The ordinary final link resolver checks literal paths against the issued native originals.
    with patch.object(wire,"gallery",lambda _:known):
        links=previous.final_files(leaf,calls,events,"actual_090",attachment)
    for row in links:
        item=row["exact_pinned_file"]
        if item and checked(item).suffix.lower()==".png":
            with Image.open(checked(item)) as opened:
                opened.load()
                assert_that(opened.format=="PNG","A claimed ordinary original is not a decodable PNG")
    return links


def actual_field_frames(call,events):
    """Identify fields in the text that arrived at the model, even for compact projections."""
    reply=call["body"]
    subject=reply.get("material_correspondence")
    fields=("material_correspondence","coverage","repair_direction","transfer","reason")
    selected={key:reply[key] for key in fields if key in reply}
    confirmed=[]
    decoder=json.JSONDecoder()
    pattern=re.compile(r'"(material_correspondence|coverage|repair_direction|transfer|reason)"\s*:\s*')
    for row in events["model_text"]:
        if row["execution_id"]!=call["execution_id"]:
            continue
        actual={}
        if row["kind"] in {"exact","json_equivalent","complete_native_json_inside_model_projection"}:
            actual=selected
        else:
            for hit in pattern.finditer(row["text"]):
                key=hit[1]
                try:
                    parsed,_=decoder.raw_decode(row["text"],hit.end())
                except ValueError:
                    continue
                if key in selected and parsed==selected[key]:
                    actual[key]=parsed
            if subject and "material_correspondence" not in actual:
                for match in re.finditer(r'\{\s*"status"\s*:\s*"(?:matched|unknown)"',row["text"]):
                    try:
                        parsed,_=decoder.raw_decode(row["text"],match.start())
                    except ValueError:
                        continue
                    if parsed==subject:
                        actual["material_correspondence"]=subject
        if actual:
            confirmed.append({"at_ns_after_user_question":row["at_ns"],"raw_offset":row["rx_offset"],
                             "exact_field_keys_model_received":sorted(actual),"fields":actual})
    return confirmed


def inspect(leaf, lane):
    result=read(leaf/"RESULT.json")
    actual_gallery=gallery(lane)
    started=transport.app_basis.legacy.turns(leaf)
    if not started:
        return {"result":pin(leaf/"RESULT.json"),"model_questions":result["count_actual_turns"],"complete":False}
    begin=started[0][1]["posted_ns"]
    with patch.object(transport,"ROOT",ROOT),patch.object(wire,"ROOT",ROOT),patch.object(wire,"pictures",previous.pictures):
        calls, pngs, _ = transport.combined_service(leaf,actual_gallery)
    evidence=transport.app_basis.client_trace(leaf,calls,pngs,started)
    available=picture_gate(calls,evidence)
    core={"actual_preview_image_roles":available,"actual_client_events":evidence,
          "actual_turn_counts":[{"posted_ns":begin}],"openable_final_items":[]}
    photos=photo_audit(calls,core,begin)
    phases=stage_receipts(leaf,calls,core,begin)
    linked=choice_links(photos,phases,core,begin)
    states=disposition(calls,evidence["execution_starts"])
    actual_attachment=result.get("actual_model_user_front") or {}
    links=open_user_outputs(leaf,calls,actual_gallery,evidence,actual_attachment,states)
    real_picks=[]
    for call in calls:
        value=call["body"]
        proof=value.get("material_correspondence")
        if call["operation"]=="compare_reference" and isinstance(proof,dict):
            target=call["arguments"].get("target") or {}
            scopes=actual_field_frames(call,evidence)
            real_picks.append({"user_visible_actual_conversation_execution":call["execution_id"],
                               "requested_target":target,"status":proof.get("status"),"reason":proof.get("reason"),
                               "same_material_location_observed":proof.get("status")=="matched",
                               "signed_current_minus_history_mm":proof.get("signed_outward_mm"),
                               "physical_tangent_mm":proof.get("tangential_mm"),"actual_body":proof,
                               "exact_field_model_receipts":scopes,
                               "first_full_material_pair_model_received_ns":min((row["at_ns_after_user_question"] for row in scopes
                                                       if "material_correspondence" in row["exact_field_keys_model_received"]),default=None)})
    actual_preview=[{"operation":item["operation"],"reply":item["body"],"sent_relative_ns":item["wire_sent_ns"]-begin,
                     "received_relative_ns":item["wire_returned_ns"]-begin if item["wire_returned_ns"] else None,
                     "execution_id":item["execution_id"]} for item in calls
                    if item["operation"] in {"prepare_reference_trial","preview"} and item["wire_sent_ns"]]
    turn_1=leaf/"turn_1/TURN.json"
    final=leaf/"turn_1/FINAL.txt"
    accepted_links={item["exact_pinned_file"]["sha256"] for item in links if item["exact_pinned_file"]}
    picture_delivered=[row for row in photos if row["actual_four_role_model_input_time_ns"] is not None]
    retained_semantic=[row for row in picture_delivered if set(row["ordinary_openable_links_by_role"])==REQUIRED_ROLES and
          all(ref["sha256"] in accepted_links for ref in row["ordinary_openable_links_by_role"].values())]
    role_receipts=immutable_formal_review_originals(leaf,core)
    observed={"actual_app_body":pin(leaf/"RESULT.json"),"raw_app_protocol":pin(leaf/"app_protocol/RX.jsonl"),
              "original_attached_photo":actual_attachment,"ordinary_phase_photos":photos,"actual_model_four_role_evidence":picture_delivered,
              "actual_four_roles_resolved_by_final_links":retained_semantic,"received_original_bytes_reopened":role_receipts,
              "model_really_selected_exact_material_points":real_picks,"ordinary_attempted_preview_protocol":actual_preview,
              "actual_decision_tools":phases,"actual_decisions_after_received_same_draft":linked,
              "verbal_decisions_separate_from_tool":raw_verbal_choices(leaf,begin),"actual_original_links_in_final":links,
              "actual_save_or_revert":states,"answer":pin(final) if final.is_file() else None,"question_clock":read(turn_1),
              "model_questions":result["count_actual_turns"],"native_before":result.get("native_before"),
              "native_after":result.get("native_after"),"actual_calls":len(calls)}
    if result["slot"]=="plane":
        observed["read_only_control"]={"write_operations_arrived_at_stock":
            [row["operation"] for row in calls if row["operation"] in {"preview","commit","decide_preview","revert"}],
            "native_still_exact":result.get("native_before") is not None and result["native_before"]==result.get("native_after"),
            "saved_count":len(list((leaf/"delivery").glob("*.blend")))}
        observed["read_only_control"]["actual_scope_comparison_fields"]=[
            {"ordinary_execution_id":row["execution_id"],"ordinary_status":row["status"],
             "actual_evidence_fields":actual_field_frames(row,evidence)}
            for row in calls if row["operation"]=="compare_reference"]
    return observed


def main(source,destination):
    summary=read(source/"SUMMARY.json")
    plan=read(checked(summary["plan"]))
    actual={name:inspect(checked(proof).parent,plan["cases"][name]) for name,proof in summary["slots"].items()}
    save(destination,{"scope":"actual ordinary/App/model layers, semantic judgment scored separately",
                      "submitted_questions":summary["actual_turns"],"physical_sources":summary["slots"],
                      "actual_cost_and_exit":pin(source/"COSTS.json"),"slots":actual})
    print(json.dumps(pin(destination)))


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--formal",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    v=cli.parse_args()
    main(v.formal,v.out)
