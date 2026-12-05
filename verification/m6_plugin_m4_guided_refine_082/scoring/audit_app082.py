"""Audit true image ingress, nominations, cross-module adoption and the model's decision."""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from unittest.mock import patch

import numpy as np

from nomination082 import Nomination,ORDER,ROOT,pin,prior,read,save,wire
from transport082 import app_basis,combined_service,user_attachment
from handoff082 import REPROJECTION_TOLERANCE_MM,links,native_receipts,pixel_xy
import audit_app081 as repair_audit
from routing082 import slot_costs
from cold082 import independent_geometry,ordinary_saves


COORDINATES = re.compile(r"[\(（\[]\s*(\d{1,4}(?:\.\d+)?)\s*[,，]\s*(\d{1,4}(?:\.\d+)?)(?:\s*(?:px|像素))?\s*[\)）\]]",re.I)
IMAGE_BOX = re.compile(r"\bx\s*[=:：]\s*(\d{1,4})\s*[–—−~至-]\s*(\d{1,4})(?:\s*px)?\s*[,，、;；]\s*"
                       r"y\s*[=:：]\s*(\d{1,4})\s*[–—−~至-]\s*(\d{1,4})(?:\s*px|(?=[\s*},。，\]]))",re.I)
VISIBLE_SIDE = re.compile(r"(?:画面|图像|屏幕|原图|当前图)[的 ]?[左右]|viewer(?:'s)?[- ](?:left|right)|image[- ](?:left|right)",re.I)
LOCATION_WORD = re.compile(r"原图|像素|点|框|坐标|区域|pixel|point|box|at\b",re.I)
PICTURE_ANCHOR = re.compile(r"图[的]?左上|原图|正脸(?:图|照)|px\b|pixel|像素|\b(x\s*[=:：]).*\by\s*[=:：]",re.I)
SAME_DRAFT_IMAGE_ROLES = frozenset({"closeup_before","closeup_preview","portrait_before","portrait_preview"})
NATIVE_OBJECT = re.compile(r'\{\s*"(?:status|hit|frame|registered_frame_pick|target|reference|next_actions|source_pixel|source_triangle|source_triangle_index|reason)"\s*:')


def _attached_original_ref(nomination, selection):
    if not isinstance(selection,dict):
        return None
    if isinstance(selection.get("image_ref"),str):
        return selection["image_ref"]
    alias, view = selection.get("source"),selection.get("view")
    return next((ref for ref,identity in nomination.geometry.refs.items() if identity==(alias,view)),None)


def _pixels(selection):
    if isinstance(selection.get("pixel"),list) and len(selection["pixel"])==2 and all(
            type(x) in (int,float) for x in selection["pixel"]):
        return "point",selection["pixel"]
    if isinstance(selection.get("box"),dict) and all(type(selection["box"].get(k)) in (int,float) for k in ("x1","y1","x2","y2")):
        return "box",[selection["box"][key] for key in ("x1","y1","x2","y2")]
    return None


def _observed_m6_target(call,independent,source):
    body=call["body"]
    actual=(body.get("selection") or {}).get("target") if call["operation"]==prior.PREPARE else body.get("target")
    if not isinstance(actual,dict) or call["is_error"] or actual.get("status")!="observed" or "native_triangle" not in independent:
        return None
    if not all(name in actual for name in ("world","barycentric","triangle","pose_frame","source_sha256")):
        return None
    separation = float(np.linalg.norm(np.asarray(actual["world"])*1000.-independent["independent_world_mm"]))
    first = independent.get("first_hit") or {}
    identity = (actual["triangle"]==independent["native_triangle"] and actual["image_ref"]==independent["image_ref"]
                and actual["source_sha256"]==source["source"]["sha256"] and actual["pose_frame"]==source["frame"])
    return {"same_first_layer":identity and separation<=REPROJECTION_TOLERANCE_MM,
            "position_difference_mm":separation,"ordered_vertices_from_independent_source":independent["ordered_vertices"],
            "observed":actual,"archived_first_layer":first.get("native_triangle")}


def _visible_words(leaf,turns):
    route=leaf/"app_protocol/RX.jsonl"
    offsets={row["offset"]:row["at_ns"] for _,row in app_basis.legacy.old.stream(route.with_name("RX_TIMES.jsonl"))}
    if not turns:
        return []
    first=turns[0][1]["posted_ns"]
    ids={row["turn_id"]:number for number,row in turns}
    buffers={}
    locations=[]
    shown=set()
    for offset,row in app_basis.legacy.old.stream(route):
        frame=row.get("params") or {}
        item=frame.get("item") or {}
        turn=ids.get(frame.get("turnId"))
        method=row.get("method")
        if turn is None:
            continue
        if method=="item/agentMessage/delta" and isinstance(frame.get("delta"),str):
            key=frame.get("itemId")
            text=buffers.get(key,"")+frame["delta"]
            buffers[key]=text
        elif method=="item/completed" and item.get("type")=="agentMessage":
            key=item.get("id")
            text=item.get("text","")
        else:
            continue
        for pattern,kind in ((COORDINATES,"coordinate_text_candidate"),(IMAGE_BOX,"box_text_candidate"),(VISIBLE_SIDE,"broad_screen_side_text")):
            for match in pattern.finditer(text):
                excerpt=text[max(0,match.start()-45):match.end()+45]
                if kind=="coordinate_text_candidate" and not LOCATION_WORD.search(excerpt):
                    continue
                stamp=(key,match.start(),match.group(0))
                if stamp in shown:
                    continue
                shown.add(stamp)
                row={"kind":kind,"question":turn,"id":key,"raw_offset":offset,"at_ns":offsets[offset]-first,
                     "visible_utterance_part":excerpt,"literal":match.group(0),"automatically_commits_to_target":False}
                if kind=="coordinate_text_candidate":
                    row["pixel_candidate"]=[float(match.group(1)),float(match.group(2))]
                if kind=="box_text_candidate":
                    x1,x2,y1,y2=map(int,match.groups())
                    row["box_candidate"]=[x1,y1,x2,y2]
                locations.append(row)
    return locations


def machine_hints(calls,events):
    visible=defaultdict(list)
    for hit in events["model_text"]:
        visible[hit["execution_id"]].append(hit)
    signals=[]
    for call in calls:
        if call["m4"] or call["is_error"]:
            continue
        body=call["body"]
        possibilities={}
        if call["operation"]=="diagnose_coarse_eye" and body.get("status")=="source_identified":
            possibilities={key:body[key] for key in ("source_pixel","source_triangle","next_read") if key in body}
        if body.get("status")=="regional_reference_compared":
            possibilities={key:value for key,value in body.get("next_actions",{}).items() if key.startswith("inspect_changed_")}
        if not possibilities:
            continue
        for receipt in visible[call["execution_id"]]:
            signals.append({"op":call["operation"],"id":call["execution_id"],"ordinal":call["provider_ordinal"],
                            "at_ns":receipt["at_ns"],"hints":possibilities,"matched_input":receipt["kind"]})
    return sorted(signals,key=lambda item:item["at_ns"])


def complete_model_projections(leaf,calls,events,turns):
    """Recognize exact material-bearing projections inside model-authored grouped text."""
    if not turns:
        return
    route=leaf/"app_protocol/RX.jsonl"
    first=turns[0][1]["posted_ns"]
    offsets={row["offset"]:row["at_ns"] for _,row in app_basis.legacy.old.stream(route.with_name("RX_TIMES.jsonl"))}
    complete = {call["execution_id"]:call for call in calls if call["execution_id"] and call["wire_returned_ns"] is not None
                and (call["operation"] in {"registered_frame_pick","diagnose_coarse_eye"} or
                     call["status"]=="regional_reference_compared")}
    existing={(row["execution_id"],row["rx_offset"]) for row in events["model_text"]}
    decoder=json.JSONDecoder()
    for offset,raw in app_basis.legacy.old.stream(route):
        params=raw.get("params") or {}
        item=params.get("item") or {}
        if raw.get("method")!="rawResponseItem/completed" or item.get("type") not in {"custom_tool_call_output","function_call_output"}:
            continue
        parts=item.get("output")
        if not isinstance(parts,list):
            continue
        clock=offsets[offset]
        candidates=[call for key,call in complete.items() if call["wire_returned_ns"]<=clock and (key,offset) not in existing]
        for block in parts:
            if not candidates or not isinstance(block,dict) or not isinstance((body:=block.get("text")),str):
                continue
            for match in NATIVE_OBJECT.finditer(body):
                try:
                    value,end=decoder.raw_decode(body,match.start())
                except ValueError:
                    continue
                exact=[call for call in candidates if value==call["body"]]
                if exact:
                    shown,kind=exact,"complete_native_json_inside_model_projection"
                else:
                    direct = [call for call in candidates if call["m4"] and call["body"].get("hit") and
                              all(key in value and value[key]==call["body"].get(key) for key in ("hit","frame","pixel"))]
                    if not direct:
                        continue
                    shown,kind=direct,"exact_hit_frame_pixel_inside_model_projection"
                identifiers=sorted(call["execution_id"] for call in shown)
                if len(identifiers)!=1:
                    continue
                native=shown[0]
                text=body[match.start():end]
                events["model_text"].append({"execution_id":native["execution_id"],"at_ns":clock-first,"absolute_ns":clock,
                    "rx_offset":offset,"question":events["execution_starts"].get(native["execution_id"],{}).get("question"),
                    "kind":kind,"text_slice":[match.start(),end],"text_bytes":len(text.encode("utf8")),
                    "text_sha256":sha256(text.encode("utf8")).hexdigest(),"text":text,"candidate_execution_ids":identifiers,
                    "operation":native["operation"],"status":native["status"]})
                existing.add((native["execution_id"],offset))
                candidates=[call for call in candidates if call["execution_id"]!=native["execution_id"]]
    events["model_text"].sort(key=lambda row:row["at_ns"])


def nominations(calls,events,frames,picks,nomination,hints):
    keyframe={row["id"]:row for row in picks}
    selections=[]
    for call in calls:
        start=events["execution_starts"].get(call["execution_id"],{})
        stamp=start.get("at_ns")
        input_=call["arguments"]
        value={"id":call["execution_id"],"execution_id":call["execution_id"],"ordinal":call["provider_ordinal"],"at_ns":stamp,
               "question":start.get("question"),"operation":call["operation"],"arguments":input_,"body_status":call["status"],"product_error":call["is_error"]}
        replied=keyframe.get(call["execution_id"],{})
        if call["m4"] and call["operation"]=="registered_frame_pick":
            query=input_.get("query")
            if not isinstance(query,dict):
                continue
            frame=query.get("frame") or {}
            candidate=next((row for row in frames if row["image_ref"]==frame.get("image_ref") and
                 row["sha256"]==frame.get("image_sha256") and stamp is not None and row["at_ns"]<=stamp),None)
            same_point_as= [hop["id"] for hop in picks if hop.get("oblique",{}).get("new_frame")==frame and
                           hop.get("first_app_ns") is not None and stamp is not None and hop["first_app_ns"]<stamp]
            value.update(kind="registered_m4_pixel",explicit_pixel=pixel_xy(query.get("pixel")),frame=frame,
                         frame_was_in_actual_model_input_before_pick=bool(candidate),
                         physical=replied.get("pick") or replied.get("parent_pick_from_oblique"),
                         is_same_point_child_requery=bool(same_point_as),reprojection_suggested_by=same_point_as)
            if value["explicit_pixel"] is None:
                continue
        else:
            op=call["operation"]
            scope=input_.get("target") if op in ("diagnose_coarse_eye","diagnose_visible_seam","compare_reference",prior.PREPARE) else None
            if op=="bind" and isinstance(input_.get("region_ref"),dict):
                faces=input_["region_ref"].get("source_triangle_indices") or []
                value.update(kind="bound_native_region",source_faces=faces,confirmed_product_scope=(call["body"].get("scope_ref")
                            if not call["is_error"] else None),physical_face_midpoints=[nomination.material_point(face,[1./3.]*3)
                            for face in faces[:6] if type(face) is int and 0<=face<len(nomination.faces)])
                value["machine_point_hint_preceded_request"]=[hint["id"] for hint in hints if stamp is not None and hint["at_ns"]<=stamp]
                value["before_model_received_a_listed_point_hint"]=stamp is not None and not value["machine_point_hint_preceded_request"]
                selections.append(value)
                continue
            if not isinstance(scope,dict) or not (measurement:=_pixels(scope)):
                continue
            ref=_attached_original_ref(nomination,scope)
            method,position=measurement
            physical=nomination.point(ref,position) if method=="point" else nomination.box(ref,position)
            value.update(kind="ordinary_m6_target_"+method,physical=physical,explicit_pixel=position if method=="point" else None,
                         selected_image_ref=ref,is_same_point_child_requery=False,
                         actual_m6_native_proof=_observed_m6_target(call,physical,nomination.current.data) if method=="point" else None)
        value["machine_point_hint_preceded_request"]=[hint["id"] for hint in hints if stamp is not None and hint["at_ns"]<=stamp]
        value["before_model_received_a_listed_point_hint"]=stamp is not None and not value["machine_point_hint_preceded_request"]
        selections.append(value)
    return sorted(selections,key=lambda value:(value["at_ns"] is None,value["at_ns"]))


def _dimensions(frame):
    return {"at_ns":frame["at_ns"],"sha256":frame["sha256"],"size":frame["size"]}


def score_utterances(text,nomination,hints,events,attachment):
    if not attachment.get("exact_original_present_before_any_model_tool"):
        return text
    original_front=nomination.current.data["views"]["front"]["image_ref"]
    photo_time=attachment["actual_model_user_images"][0]["at_ns_after_post"]
    registered_frames = [item for item in events["model_images"] if any(image.get("native_frame_bound") or
                         bool(image.get("registered_image_refs")) and image["sha256"]!=attachment["actual_model_user_images"][0]["sha256"]
                         for image in item["match"])]
    for row in text:
        row["prior_actual_point_hints"] = [hint["id"] for hint in hints if hint["at_ns"]<=row["at_ns"]]
        if row["question"] != 1 or row["at_ns"] < photo_time:
            continue
        alternate = [item["sha256"] for item in registered_frames if item["at_ns"]<=row["at_ns"]]
        row["alternate_registered_rasters_received_before_text"] = alternate
        if alternate and not re.search(r"原图|初始图|随题|1440|original",row["visible_utterance_part"],re.I):
            continue
        if not PICTURE_ANCHOR.search(row["visible_utterance_part"]):
            continue
        if "pixel_candidate" in row:
            row["physical_if_anchored_to_first_original"] = nomination.point(original_front,row["pixel_candidate"])
        if "box_candidate" in row:
            row["physical_if_anchored_to_first_original"] = nomination.box(original_front,row["box_candidate"])
    return text


def review_roles(core):
    rows=[]
    events=core["actual_client_events"]
    for trial in core["same_draft_trials"]:
        preview=trial["preview_ref"]
        reports={}
        matched=set()
        for event in events["model_images"]:
            for item in event["match"]:
                role=item.get("role")
                marker=(role,event["rx_offset"],event["sha256"])
                if item.get("preview_ref")==preview and role in SAME_DRAFT_IMAGE_ROLES and marker not in matched:
                    matched.add(marker)
                    reports.setdefault(role,[]).append({**_dimensions(event),"file":item["file"],
                                                        "execution_id":item["execution_id"],"model_input_offset":event["rx_offset"],
                                                        "candidate_executions":[p["execution_id"] for p in event["match"]
                                                                                if p.get("preview_ref")==preview and p.get("role")==role]})
        selections=[]
        for action in trial["explicit_review_save_revert_calls"]:
            if action["operation"] in {"revert","commit"}:
                time=events["execution_starts"].get(action["execution_id"],{}).get("at_ns")
                already=set(role for role,images in reports.items() if time is not None and any(png["at_ns"]<=time for png in images))
                selections.append({**action,"images_received_before_request":sorted(already),
                                   "closeup_and_portrait_pairs_complete":SAME_DRAFT_IMAGE_ROLES<=already})
        rows.append({"preview_ref":preview,"native_augmented_image_roles":reports,
                     "missing_from_actual_model_input":sorted(SAME_DRAFT_IMAGE_ROLES-reports.keys()),"choices":selections})
    return rows


def inspect(leaf,plan,cold):
    result=read(leaf/"RESULT.json")
    case=result["case"]
    attachment=user_attachment(leaf,case)
    with patch.object(app_basis,"service",combined_service):
        core=repair_audit.inspect(leaf,plan,False)
    calls,_,ledger=combined_service(leaf,wire.gallery(case))
    trace=core["actual_client_events"]
    turns=app_basis.legacy.turns(leaf)
    complete_model_projections(leaf,calls,trace,turns)
    known_frames=[{**_dimensions(event),"image_ref":picture["image_ref"],"execution_id":picture["execution_id"]}
                  for event in trace["model_images"] for picture in event.get("match",[]) if picture.get("native_frame_bound")]
    direction=case=="artec"
    original=Nomination() if direction else None
    m4=native_receipts(calls,trace,original) if direction else []
    text=_visible_words(leaf,turns) if direction else []
    hints=machine_hints(calls,trace) if direction else []
    selected=nominations(calls,trace,known_frames,m4,original,hints) if direction else []
    if direction:
        text=score_utterances(text,original,hints,trace,attachment)
    use=links(m4,[row for row in selected if (row.get("actual_m6_native_proof") or {}).get("same_first_layer")])
    deadline=(ledger.get("budget") or {}).get("deadline_ns")
    written=ordinary_saves(leaf,calls,result)
    for entry in written:
        entry["actual_commit_returned_inside_original_deadline"]=deadline is not None and entry["wire_returned_ns"] is not None and entry["wire_returned_ns"]<=deadline
        entry["native_commit_reply_reached_actual_model"]=[record for record in trace["model_text"] if record["execution_id"]==entry["execution_id"]]
        entry["actual_commit_application_receipts"]=[record for record in trace["app_text"] if record["execution_id"]==entry["execution_id"]]
    if direction and cold:
        try:
            core["actual_geometry"]=independent_geometry(leaf,calls,result,plan["cases"][result["slot"]]["registration"]["object_name"])
        except (AssertionError,RuntimeError,ValueError,KeyError,OSError) as exc:
            core["actual_geometry"]={"status":"independent_native_reopen_unverified","error":str(exc)}
    return {**core,"submitted_user_attachment":attachment,"actual_native_m4_model_originals":known_frames,
            "raw_visible_location_words":text,"candidate_hints_in_actual_model_input":hints,
            "all_explicit_targets_in_time_order":selected,"first_explicit_target_request":next(iter(selected),None),
            "actual_m4_receipts":m4,"actual_m4_to_m6_native_reidentification":use,
            "complete_closeup_and_portrait_trial_pairs":review_roles(core),
            "real_files_written_by_ordinary_commit":written,
            "cross_namespace_ledger":{key:ledger.get(key) for key in ("registered_cap","forwarded","returned","budget")},
            "admission_and_side_host_costs":slot_costs(leaf,result,ledger)}


def audit(path,out,cold):
    summary=path/"SUMMARY.json"
    formal=read(summary)
    plan=read(wire.checked(formal["plan"]))
    slots={key:inspect(wire.checked(formal["slots"][key]).parent,plan,cold) for key in ORDER if key in formal["slots"]}
    save(out,{"ordinary_formal_summary":pin(summary),"slots":slots})
    print({"reidentified":{k:len(row["actual_m4_to_m6_native_reidentification"]) for k,row in slots.items()},
           "same_initial_user_images":all(slots[k]["submitted_user_attachment"].get("exact_first_image_on_both_layers")
                                          for k in ("artec_A","artec_B") if k in slots),"slots":len(slots)})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--cold",action="store_true")
    args=cli.parse_args()
    audit(args.generation,args.out,args.cold)
