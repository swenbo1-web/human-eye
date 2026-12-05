"""Join actual 083 model requests, optical evidence, native binding, and persisted edits."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import unquote
from unittest.mock import patch

import numpy as np
from PIL import Image

from point083 import Caster,equal_point,frozen,selector,xy
from trial_images083 import ROOT,app_basis,picture_gate,pin,read,save,wire
from native_chain083 import OP,captured_stock,claimed_native,continuous_proof,ordinary_child_image,parents_by_execution,stock_identity,verified_subpick
from audit_app082 import COORDINATES,IMAGE_BOX,LOCATION_WORD,VISIBLE_SIDE,_dimensions,complete_model_projections,machine_hints,nominations,score_utterances
from cold082 import independent_geometry,ordinary_saves
from handoff082 import native_receipts
from routing082 import slot_costs
from transport082 import casebook as old_casebook
import audit_app081 as repair_audit
import transport082 as transport


ORDER = ("artec_B","artec_A","wind_readonly")
ROLE_PHRASE = re.compile(r"改选|改到|改为|换到|保留|更值得|更可疑|优先|第一候选|第二候选|同一处|不应修|继续|撤回|另存|保存",re.I)
JUSTIFICATION = re.compile(r"斜侧|历史|旧稿|旧图|同一组织|对齐|正脸|像素|前后|点|面|角度|核对|复看|改动|凹|隆|凹陷")
SENTENCE_END = re.compile(r"[。！？!?]|[\r\n]+")
PROJECTION_START = re.compile(r'\{\s*"(?:status|requested_original|current_address|original|oblique|current_correspondence)"\s*:')
CORNER_BOX = re.compile(r"[（(\[]\s*(\d{1,4})\s*[,，]\s*(\d{1,4})\s*[）)\]]\s*[–—−~至到-]\s*"
                        r"[（(\[]\s*(\d{1,4})\s*[,，]\s*(\d{1,4})\s*[）)\]]")
PHOTO_SIDE = re.compile(r"照片[的 ]?[左右](?:侧|边)?")
SEALED_GALLERY_PICTURE=wire.pictures


def input083():
    book=frozen("CASEBOOK.json")
    older=old_casebook()
    return {**book,"m6_first_user_image_artec_both_arms":older["m6_first_user_image_artec_both_arms"]}


def pictures(request,body,raw,assets):
    args=request.get("arguments") or {}
    if args.get("op")==OP:
        return ordinary_child_image(request,body,raw,assets)
    return SEALED_GALLERY_PICTURE(request,body,raw,assets)


def current_proof_text(leaf,calls,events,turns):
    known=[call for call in calls if call["operation"]==OP and call["execution_id"] and call["wire_returned_ns"] is not None]
    if not known or not turns:
        return
    source=leaf/"app_protocol/RX.jsonl"
    marks={row["offset"]:row["at_ns"] for _,row in app_basis.legacy.old.stream(source.with_name("RX_TIMES.jsonl"))}
    first=turns[0][1]["posted_ns"]
    found={(item["execution_id"],item["rx_offset"]) for item in events["model_text"]}
    decoder=json.JSONDecoder()
    for offset,envelope in app_basis.legacy.old.stream(source):
        body=(envelope.get("params") or {}).get("item") or {}
        if envelope.get("method")!="rawResponseItem/completed" or body.get("type") not in {"custom_tool_call_output","function_call_output"}:
            continue
        now=marks[offset]
        for block in body["output"] if isinstance(body.get("output"),list) else ():
            if not isinstance(block,dict) or not isinstance((text:=block.get("text")),str):
                continue
            for start in PROJECTION_START.finditer(text):
                try:
                    value,end=decoder.raw_decode(text,start.start())
                except ValueError:
                    continue
                keys=set(value)&{"requested_original","current_address","original","oblique","current_correspondence"}
                candidates=[call for call in known if call["wire_returned_ns"]<=now and (call["execution_id"],offset) not in found and (
                     value==call["body"] or len(keys)>=2 and keys&{"requested_original","current_address"} and
                     all(value[key]==call["body"].get(key) for key in keys))]
                if len(candidates)!=1:
                    continue
                call=candidates[0]
                identity=call["execution_id"]
                found.add((identity,offset))
                payload=text[start.start():end]
                events["model_text"].append({"execution_id":identity,"at_ns":now-first,"absolute_ns":now,"rx_offset":offset,
                    "question":events["execution_starts"].get(identity,{}).get("question"),"kind":"actual_selected_point_response_projection",
                    "text_slice":[start.start(),end],"text_sha256":sha256(payload.encode()).hexdigest(),"text_bytes":len(payload.encode()),
                    "text":payload,"candidate_execution_ids":[identity],"operation":OP,"status":call["status"],"matched_keys":sorted(keys)})
    events["model_text"].sort(key=lambda row:row["at_ns"])


def final_files(leaf,calls,events,case,attachment):
    known={}
    for entry in wire.gallery(case).values():
        known[Path(entry["path"]).resolve().as_posix().casefold()]=entry
    for item in attachment.get("app_payload_origins",[]):
        if item.get("exact_frozen_bytes") and item.get("file") and attachment.get("exact_first_image_on_both_layers"):
            file=item["file"]
            known[Path(file["path"]).resolve().as_posix().casefold()]={**file,"actual_user_attachment":True}
    for call in calls:
        for photo in call["images"]:
            if photo.get("file"):
                item=photo["file"]
                known[Path(item["path"]).resolve().as_posix().casefold()]=item
        if call["operation"]=="commit" and call["status"]=="saved" and call["body"].get("path"):
            body=call["body"]
            known[Path(body["path"]).resolve().as_posix().casefold()]={"path":body["path"],"sha256":body["saved_sha256"],"bytes":body["bytes"]}
    rows=[]
    for turn in (1,2):
        answer=leaf / f"turn_{turn}/FINAL.txt"
        if not answer.is_file():
            continue
        for match in re.finditer(r"\[[^\]\n]+\]\(<?([^)\r\n>]+)>?\)",answer.read_text(encoding="utf8")):
            target=unquote(match.group(1))
            if re.match(r"^/[A-Za-z]:/",target):
                target=target[1:]
            file=Path(target)
            record=known.get(file.resolve().as_posix().casefold()) if file.is_absolute() else None
            observed={"turn":turn,"literal":match.group(0),"exact_pinned_file":None}
            if record:
                checked=wire.checked(record)
                observed["exact_pinned_file"]=pin(checked)
                if checked.suffix.lower()==".png":
                    with Image.open(checked) as opened:
                        opened.load()
                        observed.update(size=list(opened.size),format=opened.format)
                    observed["actual_model_image_receipts"]= [{key:item[key] for key in ("at_ns","rx_offset","sha256")} for item in
                        events["model_images"] if item["sha256"]==record["sha256"]]
                    if record.get("actual_user_attachment"):
                        observed["actual_model_user_attachment_receipts"]=attachment.get("actual_model_user_images",[])
            rows.append(observed)
    return rows


def visible_decisions(leaf,turns,evidence):
    if not turns:
        return []
    route=leaf / "app_protocol/RX.jsonl"
    stamp={row["offset"]:row["at_ns"] for _,row in app_basis.legacy.old.stream(route.with_name("RX_TIMES.jsonl"))}
    first=turns[0][1]["posted_ns"]
    by_turn={turn["turn_id"]:number for number,turn in turns}
    seen=set()
    buffers={}
    rows=[]
    for offset,response in app_basis.legacy.old.stream(route):
        params=response.get("params") or {}
        turn=by_turn.get(params.get("turnId"))
        body=params.get("item") or {}
        method=response.get("method")
        if turn is None:
            continue
        if method=="item/agentMessage/delta" and isinstance(params.get("delta"),str):
            identity=params.get("itemId")
            text=buffers.get(identity,"")+params["delta"]
            buffers[identity]=text
            ends=list(SENTENCE_END.finditer(text))
            sentences=[]
            start=0
            for end in ends:
                sentences.append(text[start:end.end()])
                start=end.end()
        elif method=="item/completed" and body.get("type")=="agentMessage":
            identity=body["id"]
            sentences=re.split(r"(?<=[。！？!?])|[\r\n]+",body.get("text",""))
        else:
            continue
        started=stamp[offset]-first
        for sentence in sentences:
            text=sentence.strip()
            if not text or not ROLE_PHRASE.search(text) or not JUSTIFICATION.search(text) or (turn,text) in seen:
                continue
            seen.add((turn,text))
            rows.append({"turn":turn,"text":text,"message_id":identity,"completed_text_at_ns":started,"offset":offset,
                "evidence_already_in_model":[row for row in evidence if row["at_ns"]<=started]})
    return rows


def visible_locations(leaf,turns):
    if not turns:
        return []
    route=leaf / "app_protocol/RX.jsonl"
    timings={row["offset"]:row["at_ns"] for _,row in app_basis.legacy.old.stream(route.with_name("RX_TIMES.jsonl"))}
    posted=turns[0][1]["posted_ns"]
    by_turn={item["turn_id"]:number for number,item in turns}
    text_by_id={}
    shown=set()
    fresh=[]
    for offset,event in app_basis.legacy.old.stream(route):
        params=event.get("params") or {}
        turn=by_turn.get(params.get("turnId"))
        body=params.get("item") or {}
        method=event.get("method")
        if turn is None:
            continue
        if method=="item/agentMessage/delta" and isinstance(params.get("delta"),str):
            identity=params.get("itemId")
            text=text_by_id.get(identity,"")+params["delta"]
            text_by_id[identity]=text
        elif method=="item/completed" and body.get("type")=="agentMessage":
            identity=body["id"]
            text=body.get("text","")
        else:
            continue
        box_corners=list(CORNER_BOX.finditer(text))
        during_delta=method=="item/agentMessage/delta"
        for pattern,kind in ((CORNER_BOX,"box_text_candidate"),(IMAGE_BOX,"box_text_candidate"),
                             (COORDINATES,"coordinate_text_candidate"),(VISIBLE_SIDE,"broad_screen_side_text"),
                             (PHOTO_SIDE,"broad_screen_side_text")):
            for match in pattern.finditer(text):
                if pattern is COORDINATES and any(box.start()<=match.start()<box.end() for box in box_corners):
                    continue
                beginning=max(0,match.start()-260)
                excerpt=text[beginning:match.end()+45]
                origin_history=text[beginning:match.start()]
                line_prefix=origin_history.rsplit("\n",1)[-1]
                if kind=="coordinate_text_candidate" and (not LOCATION_WORD.search(excerpt) or
                    ("框" in line_prefix and during_delta and not SENTENCE_END.search(text[match.end():]))):
                    continue
                if pattern is COORDINATES and (float(match.group(1)),float(match.group(2)))==(0.,0.) and "左上" in line_prefix:
                    continue
                key=(identity,match.start(),match.group(0))
                if key in shown:
                    continue
                shown.add(key)
                row={"kind":kind,"question":turn,"id":identity,"raw_offset":offset,"at_ns":timings[offset]-posted,
                     "visible_utterance_part":excerpt,"literal":match.group(0),"automatically_commits_to_target":False}
                if pattern is IMAGE_BOX:
                    x1,x2,y1,y2=map(int,match.groups())
                    row["box_candidate"]=[x1,y1,x2,y2]
                elif pattern is CORNER_BOX:
                    row["box_candidate"]=list(map(int,match.groups()))
                elif pattern is COORDINATES:
                    row["pixel_candidate"]=list(map(float,match.groups()))
                fresh.append(row)
    return sorted(fresh,key=lambda row:row["at_ns"])


def manual_handoffs(leaf,caster,picks,visible,events,ordinary_calls,routes):
    calls=[]
    by_id={call["execution_id"]:call for call in ordinary_calls if call["execution_id"]}
    root=leaf / "m4_runtime/stock_wire"
    stock_sources={}
    for route in routes:
        if route["namespace"]!="m4" or not route["source"]:
            continue
        folder=Path(route["source"]["path"]).parent
        if not folder.is_relative_to(root):
            continue
        identity=stock_identity(folder)
        for row in route["records"]:
            for execution in row["matched_model_execution_ids"]:
                if execution not in stock_sources and identity and row["stock_response_wire_exact"]:
                    stock_sources[execution]=identity
    genuine=[row for row in picks if row.get("oblique",{}).get("status")=="observed_same_surface"]
    for event in genuine:
        native=event.get("parent_pick_from_oblique") or {}
        incoming=event.get("actual_request",{}).get("query",{})
        raw=by_id[event["id"]]["body"]
        if not native.get("eligible") and event["id"] in stock_sources:
            native=verified_subpick((raw.get("oblique_observation") or {}).get("prior_pick"),caster,stock_sources[event["id"]])
        if not native.get("eligible") or event["first_app_ns"] is None:
            continue
        ids=[known for item in events["model_images"] for known in item["match"] if
             known["execution_id"]==event["id"] and known.get("native_frame_bound") and
             known.get("native_frame")==event["oblique"]["new_frame"]]
        arrivals=[item["at_ns"] for item in events["model_images"] if any(known["execution_id"]==event["id"] and
                  known.get("native_frame")==event["oblique"]["new_frame"] for known in item["match"])]
        camera=(raw.get("facts") or {}).get("native_appearance",{}).get("camera")
        authors=[]
        for row in visible:
            point=row.get("physical_if_anchored_to_first_original")
            if point and "box_candidate" in row:
                coords=row["box_candidate"]
                formed=dict(zip(("x1","y1","x2","y2"),coords,strict=True))
                point=caster.original_point({"image_ref":caster.original,"box":formed})
            if not point or "independent_world_mm" not in point or row["at_ns"]>event["first_app_ns"]:
                continue
            authors.append({"utterance":row["literal"],"question":row["question"],"at_ns":row["at_ns"],
                            "original_material_point":point,"compared_to_actual_manual_parent":equal_point(point,native),
                            "independent_source_visibility_in_manual_child":caster.placed_rays(camera,point) if camera else None})
        calls.append({"execution_id":event["id"],"actual_manual_parent":native,"actual_manual_selected_pixel":incoming.get("pixel"),
                      "actual_native_child_frame":event["oblique"]["new_frame"],"child_png_received_ns":min(arrivals,default=None),
                      "child_png_sources":ids,"previous_model_original_points":authors,
                      "later_actual_child_repicks":[row["id"] for row in picks if row.get("pick",{}).get("frame")==event["oblique"]["new_frame"] and
                                                    row.get("first_app_ns") is not None and row["first_app_ns"]>=event["first_app_ns"]]})
    return calls


def available_m6_bindings(calls,events,caster):
    rows=[]
    for call in calls:
        body=call["body"]
        latest=events["execution_starts"].get(call["execution_id"],{})
        if call["is_error"] or call["operation"] not in {"compare_reference","prepare_reference_trial","bind"} or not latest:
            continue
        item={"operation":call["operation"],"status":call["status"],"execution_id":call["execution_id"],
              "at_ns":latest["at_ns"],"question":latest["question"],"scope_ref":body.get("scope_ref"),"arguments":call["arguments"]}
        if call["operation"]=="bind" and body.get("status")=="bound" and body.get("source_triangle") is not None and "anchor_world" in body:
            triangle=body["source_triangle"]
            corners=caster.nomination.faces[triangle]
            points=caster.nomination.world[corners]
            anchor=np.asarray(body["anchor_world"])*1000.*body.get("metres_per_blender_unit",1.)
            u,v=np.linalg.lstsq((points[1:]-points[0]).T,anchor-points[0],rcond=None)[0]
            if min(u,v,1-u-v)>=-1e-7 and np.linalg.norm(np.r_[1-u-v,u,v]@points-anchor)<=.008:
                item["physical"]=caster.nomination.material_point(triangle,[1-u-v,u,v])
            item.update(kind="ordinary_bound_source",declared_vertices=body.get("source_vertices"),
                        actually_bound=triangle is not None,nominal_object=body.get("object"),layer=body.get("layer"))
        else:
            selected=body.get("selection") if call["operation"]=="prepare_reference_trial" else body
            target=(selected or {}).get("target")
            reference=(selected or {}).get("reference")
            if not target or target.get("status")!="observed" or "world" not in target:
                continue
            point=claimed_native({**target,"world_m":target["world"]},caster)
            if not point:
                continue
            item.update(kind="ordinary_same_location_reference",physical=point,tool_original_target=target,reference=reference,
                        does_return_bound_scope=body.get("status")=="prepared" and bool(body.get("scope_ref")))
        rows.append(item)
    return rows


def link_selected_bindings(selections,manual,m6,events):
    rows=[]
    for source in selections:
        if not source["same_surface_in_continuous_oblique_verified"] or not source["new_native_frame_actually_received"]:
            continue
        first=min(item["at_ns"] for item in source["model_received_child_png"])
        material=source["actual_selection"]
        for target in m6:
            if target["at_ns"]<first:
                continue
            relation=equal_point(material,target.get("physical"))
            reference=target.get("reference") or {}
            rows.append({"reinspection_execution":source["execution_id"],"actual_m6_execution":target["execution_id"],
                         "route":"combined_caller_selected_point","bound_or_compared":target["operation"],"same_native":relation,
                         "after_m4_child_was_received":True,"historical_reference_selected_by_model":reference.get("source")=="historical" and
                             target["arguments"].get("reference") is not None,"actual_bound_scope_ref":target["scope_ref"]})
    for source in manual:
        if source["child_png_received_ns"] is None:
            continue
        for target in m6:
            if target["at_ns"]>=source["child_png_received_ns"]:
                rows.append({"reinspection_execution":source["execution_id"],"actual_m6_execution":target["execution_id"],
                             "route":"direct_manual_m4","bound_or_compared":target["operation"],
                             "same_native":equal_point(source["actual_manual_parent"],target.get("physical")),
                             "matches_original_points_before_manual":source["previous_model_original_points"],
                             "after_m4_child_was_received":True,"actual_bound_scope_ref":target["scope_ref"]})
    return rows


def inspect(leaf,plan,cold):
    result=read(leaf / "RESULT.json")
    case=result["case"]
    with patch.object(transport,"casebook",input083):
        initial=transport.user_attachment(leaf,case)
    partial=transport.combined_service
    def read_services(leaf,assets):
        with patch.object(wire,"pictures",pictures):
            return partial(leaf,assets)
    with patch.object(app_basis,"service",read_services):
        core=repair_audit.inspect(leaf,plan,False)
    calls,_,ledger=read_services(leaf,wire.gallery(case))
    turns=app_basis.legacy.turns(leaf)
    events=core["actual_client_events"]
    complete_model_projections(leaf,calls,events,turns)
    current_proof_text(leaf,calls,events,turns)
    costs=slot_costs(leaf,result,ledger)
    nested,children=captured_stock(leaf)
    catalog=[pin(path) for name in ("VISIBLE_CATALOG.json","APP_CATALOG.json") if (path:=leaf/name).is_file()]
    frames=[{**_dimensions(event),"image_ref":picture["image_ref"],"execution_id":picture["execution_id"]}
            for event in events["model_images"] for picture in event.get("match",[]) if picture.get("native_frame_bound")]
    edits=ordinary_saves(leaf,calls,result)
    deadline=(ledger.get("budget") or {}).get("deadline_ns")
    for edit in edits:
        execution=edit["execution_id"]
        start=events["execution_starts"].get(execution) or {}
        edit["actual_model_requested_commit_in_second_turn"]=start.get("question")==2 and case=="artec"
        edit["actual_model_commit_started_ns"]=start.get("at_ns")
        edit["returned_by_absolute_deadline"]=bool(deadline and edit["wire_returned_ns"] and edit["wire_returned_ns"]<=deadline)
        edit["real_model_receipts"]=[row for row in events["model_text"] if row["execution_id"]==execution]
    core.update(actual_first_image=initial,actual_preview_image_roles=picture_gate(calls,events),
                real_files_written_by_commit=edits,openable_final_items=final_files(leaf,calls,events,case,initial),
                actual_catalogs=catalog,actual_paired_stock_costs=costs,actual_nested_meter=nested,actual_model_native_frames=frames)
    if case!="artec":
        history=[]
        for evidence in core["recognizable_regional_model_inputs"]:
            ordinary=evidence["ordinary_reply"]
            history.append({"ordinal":evidence["ordinal"],"final_visible_receipts":evidence["actual_model_receipts"],
                            "target_local":ordinary["target"]["section"],"reference_local":ordinary["reference"]["section"],
                            "target_coverage":ordinary["target"]["coverage"],"reference_coverage":ordinary["reference"]["coverage"],
                            "supported_restoration_direction":ordinary.get("repair_direction")})
        core["read_only_control_actual_regional_evidence"]=history
        return core
    caster=Caster()
    hints=machine_hints(calls,events)
    words=score_utterances(visible_locations(leaf,turns),caster.nomination,hints,events,initial)
    parents=parents_by_execution(nested,costs["actual_stock_routes"])
    combined=[]
    for call in calls:
        if call["operation"]==OP and call["execution_id"]:
            parent=parents.get(call["execution_id"])
            chain=[row for row in children if parent and row["parent"]==parent["sequence"]]
            proof=continuous_proof(call,caster,parent,chain,events)
            started=events["execution_starts"].get(call["execution_id"],{})
            at=started.get("at_ns")
            matches=[]
            for word in words:
                if at is None or word["at_ns"]>at or "physical_if_anchored_to_first_original" not in word:
                    continue
                physical=word["physical_if_anchored_to_first_original"]
                if "box_candidate" in word:
                    box=dict(zip(("x1","y1","x2","y2"),word["box_candidate"],strict=True))
                    physical=caster.original_point({"image_ref":caster.original,"box":box})
                if equal_point(physical,proof["actual_selection"])["same_native_material_point"]:
                    matches.append({"at_ns":word["at_ns"],"literal":word["literal"],"question":word["question"]})
            combined.append({**proof,"actual_model_invocation_at_ns":at,"actual_model_invocation_question":started.get("question"),
                             "first_tool_target_matches_actual_app_arguments":started.get("arguments")==call["arguments"],
                             "same_point_as_model_uttered_before":[*matches],"earlier_actual_machine_hints":
                             [hint["id"] for hint in hints if at is not None and hint["at_ns"]<=at]})
    direct=native_receipts(calls,events,caster.nomination)
    manual=manual_handoffs(leaf,caster,direct,words,events,calls,costs["actual_stock_routes"])
    observed_native=available_m6_bindings(calls,events,caster)
    links=link_selected_bindings(combined,manual,observed_native,events)
    arrivals=[{"at_ns":row["at_ns"],"kind":"m4_child_original_png","execution_id":item["execution_id"]}
              for item in combined for row in item["model_received_child_png"]]
    arrivals.extend({"at_ns":item["child_png_received_ns"],"kind":"m4_manual_child_original_png","execution_id":item["execution_id"]}
                    for item in manual if item["child_png_received_ns"] is not None)
    arrivals.extend({"at_ns":item["at_ns"],"kind":"ordinary_historical_comparison","execution_id":item["execution_id"]}
                    for item in events["model_text"] if item["operation"] in {"compare_reference","prepare_reference_trial","assess_eye_damage"})
    arrivals.extend({"at_ns":item["at_ns_after_post"],"kind":"registered_first_user_front_png","sha256":item["sha256"]}
                    for item in initial.get("actual_model_user_images",[]) if item["literal_png_equal"])
    if cold:
        try:
            core["actual_geometry"]=independent_geometry(leaf,calls,result,plan["cases"][result["slot"]]["registration"]["object_name"])
        except (AssertionError,RuntimeError,ValueError,KeyError,OSError) as exc:
            core["actual_geometry"]={"status":"independent_native_reopen_unverified","error":str(exc)}
    trace_scope=[]
    for call in calls:
        if call["operation"]=="preview" and call["status"]=="previewed":
            scope=call["body"]["scope_ref"]
            trace_scope.append({"preview_ref":call["body"]["preview_ref"],"prepared_or_bound_to_actual_scope":
                      [row for row in observed_native if row["scope_ref"]==scope],"cross_view_same_point_links_to_same_scope":
                      [row for row in links if row["actual_bound_scope_ref"]==scope and row["same_native"]["same_native_material_point"]],
                      "operation":call["execution_id"]})
    return {**core,"raw_initial_model_nominations":words,"ordinary_model_selected_requests":nominations(calls,events,frames,direct,caster.nomination,hints),
            "appropriate_machine_hints_seen":hints,"actual_combined_reinspections":combined,"actual_manual_m4_receipts":direct,
            "actual_manual_child_sequences":manual,"real_m6_selected_bindings":observed_native,"binding_source_relations":links,
            "actual_final_preview_binding":trace_scope,
            "available_model_evidence_in_time_order":sorted(arrivals,key=lambda item:item["at_ns"]),
            "visible_decision_sentences":visible_decisions(leaf,turns,arrivals)}


def audit(generation,output,cold):
    source=generation / "SUMMARY.json"
    summary=read(source)
    plan=read(wire.checked(summary["plan"]))
    with patch.object(wire,"ROOT",ROOT):
        slots={name:inspect(wire.checked(summary["slots"][name]).parent,plan,cold) for name in ORDER if name in summary["slots"]}
    save(output,{"formal_summary":pin(source),"slots":slots})
    print({"slots":len(slots),"actual_combined_model_requests":sum(len(item.get("actual_combined_reinspections",[])) for item in slots.values()),
           "verified_native_oblique":sum(record["same_surface_in_continuous_oblique_verified"] for item in slots.values()
                                    for record in item.get("actual_combined_reinspections",[]))})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--cold",action="store_true")
    args=cli.parse_args()
    audit(args.generation,args.out,args.cold)
