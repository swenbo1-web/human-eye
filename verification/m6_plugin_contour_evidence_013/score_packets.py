"""Bind 013 model-visible replies and message clocks for independent semantic review."""

from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from fixture_freeze import ORDER, ROOT, pin, read, save
from fixture_score import checked, locate
from score_engineering import source_digest
from fixture_truth import rgba
from model_reconcile import equivalent_content, read_wire, stage as reconcile_app
from model_evidence import owned_instance

LOCK = ROOT/"freeze/private/SCORING.json"
PLAN = ROOT/"runtime/PLAN.json"
SEALED = ROOT/"runtime/formal_001/RESULT.json"
SCORING = ROOT/"scoring"
VISIBLE_PHASES = (None,"commentary","final_answer")


def validate_plan(plan, sealed, fixed, public, plan_path):
    mode = plan["mode"]
    assert sealed["mode"]==mode and checked(sealed["plan"])==plan_path.resolve()
    assert mode in {"edit","read_only"}
    prompt_key = "write" if mode=="edit" else "read_only"
    assert plan["prompt"]==public["prompts"][prompt_key]["text"]
    assert plan["reference"]==public["reference"] and plan["camera"]==public["camera"]
    assert (plan["model"],plan["effort"])==("gpt-5.6-sol","medium")
    assert len(plan["slots"])==len(sealed["slots"])==8
    cases=iter(zip(fixed["cases"],public["slots"],ORDER,strict=True))
    for i,(spec, row) in enumerate(zip(plan["slots"],sealed["slots"],strict=True),1):
        if i%2:
            expected,asset,order=next(cases)
        assert spec["id"]==f"s{i:02}" and spec["fixture_id"]==expected["slot"]==asset["id"]
        assert spec["input_blend"]==asset["blend"] and spec["arm"]==order[(i-1)%2]
        assert all(row[k]==spec[k] for k in spec)
        assert row.get("observed_turn_submissions") in (0,1,None)
    assert sealed["model_turns_submitted"]==sum(value.get("observed_turn_submissions") or 0 for value in sealed["slots"])


def wire_frames(ops, turn_id, thread):
    client=ops["client"]
    transcript=checked(client["protocol_rx"]).read_bytes()
    stamps=[json.loads(line) for line in checked(client["protocol_rx_clock"]).read_bytes().splitlines()]
    result=[]
    frontier=0
    previous=0
    for sample in stamps:
        index,size,at=(sample[k] for k in ("offset","bytes","at_ns"))
        if index!=frontier or at<previous or size<=0:
            raise ValueError("Non-monotone or non-contiguous raw app stream")
        frontier,previous=index+size,at
        next_row=json.loads(transcript[index:frontier])
        params=next_row.get("params") or {}
        if params.get("turnId")==turn_id:
            assert params.get("threadId",thread)==thread
            result.append(dict(offset=index,nbytes=size,at_ns=at,event=next_row.get("method"),data=params))
    assert frontier==len(transcript)
    return result


def visible_messages(frames):
    accum={}
    streams=[]
    for row in frames:
        p=row["data"]
        if row["event"]=="item/agentMessage/delta":
            accum.setdefault(p["itemId"],[]).append(dict(offset=row["offset"],at_ns=row["at_ns"],delta=p["delta"]))
        if row["event"]=="item/completed" and (body:=p["item"])["type"]=="agentMessage":
            group=accum.pop(body["id"],[])
            phase=body.get("phase")
            if phase in VISIBLE_PHASES:
                streams.append(dict(id=body["id"],phase=phase,text=body["text"],deltas=group,
                             end_ns=row["at_ns"],completion_offset=row["offset"],
                             exact_stream=bool(group) and "".join(item["delta"] for item in group)==body["text"]))
    return streams


def from_native_call(call, pid):
    items=[]
    for stage in call["native"]:
        if not stage.get("receipt"):
            continue
        body=read(checked(stage["receipt"]))
        assert body["owned_blender_pid"]==pid
        items.append((stage["operation"],body))
    return items


def image_pixels(block):
    assert block["type"]=="image"
    with Image.open(BytesIO(b64decode(block["data"],validate=True))) as image:
        assert image.mode=="RGBA"
        return np.array(image)


def crop_pixels_match(blocks, body, planes):
    crop=body.get("crop")
    if crop is None:
        return None
    assert crop["order"]==["reference","current"] and len(blocks)==2
    left,top,right,bottom=crop["registered_pixel_window"]
    return all(np.array_equal(image_pixels(block),planes[role][top:bottom,left:right])
               for role,block in zip(crop["order"],blocks,strict=True))


def candidate_read(body, truth, correct, native, permitted, alpha_digest):
    scope=body.get("source") or {}
    if (scope.get("source_sha256")!=correct or not scope.get("source_uid")
            or scope.get("reference_alpha_sha256")!=alpha_digest or scope.get("mesh")!=truth["character"]
            or not body.get("evidence_ref")):
        return False
    status = body.get("status")
    if truth["formal_case_has_deviation"]:
        focus=body.get("focus") or {}
        side=truth["plotting_side_column"]
        side_ok = focus.get("side")==("image_left","image_right")[side]
        direction_ok = focus.get("direction")==("toward_image_right","toward_image_left")[side]
        window=focus.get("window")
        if not (status=="local_deviation" and side_ok and direction_ok and window
                and (focus.get("native_witness_count") or focus.get("witnesses"))):
            return False
        x0,y0,x1,y1=window
        xy=np.asarray(truth["deviation_points_xy"])
        bx0,by0,bx1,by1=truth["normal_projection_bbox"]
        fraction=(x1-x0)*(y1-y0)/((bx1-bx0)*(by1-by0))
        coverage=np.mean((x0<=xy[:,0])&(xy[:,0]<x1)&(y0<=xy[:,1])&(xy[:,1]<y1))
        if focus.get("witnesses") and locate(focus,truth,native,permitted)["status"]!="pass":
            return False
        return (fraction<=truth["max_window_fraction"] and coverage>=truth["min_coverage"])
    visible=body.get("visibility",{})
    return (status=="no_change" and not body.get("focus")
            and all((stats:=visible.get(side,{})).get("attempted_rows",0)>0
                    and stats.get("observed_owned_rows",0)>=.8*stats["attempted_rows"]
                    for side in ("image_left","image_right")))


def case_packets(plan, assignment, trial, truth, reference):
    if not trial.get("receipt"):
        return dict(slot=assignment["id"],status=trial.get("status"), no_received_result=True, proofs=[], streams=[])
    actual=read(checked(trial["receipt"]))
    if not actual.get("turn") or not actual.get("operations"):
        return dict(slot=assignment["id"],status=trial.get("status"), no_paired_wire=True,
                    proofs=[],streams=[],attempt=trial["receipt"])
    op=read(checked(actual["operations"]))
    turn=read(checked(actual["turn"]))
    thread=actual["opened"]["thread_id"]
    posted=turn["posted_ns"]
    observed_requests=[r["params"] for line in checked(op["client"]["protocol_tx"]).read_bytes().splitlines()
                       if (r:=json.loads(line)).get("method")=="turn/start"]
    expected={"threadId":thread,"model":plan["model"],"effort":plan["effort"],
              "input":[{"type":"text","text":plan["prompt"],"text_elements":[]}]}
    assert observed_requests==[expected] and actual["fixture_id"]==assignment["fixture_id"]
    assert actual["owned_input"]["sha256"]==assignment["input_blend"]["sha256"]==pin(actual["owned_input"]["path"])["sha256"]
    assert actual["reference"]==plan["reference"]
    frames=wire_frames(op,turn["turn_id"],thread)
    frame_by_item={r["data"]["item"]["id"]:r for r in frames
                   if r["event"]=="item/completed" and r["data"]["item"]["type"]=="mcpToolCall"}
    candidates={r["business_index"]:r for r in op["service"]["service_calls"]}
    wire=reconcile_app(checked(trial["receipt"]).parent)
    replay={row["item_id"]:row for row in wire["tool_calls"]}
    owner=owned_instance(checked(trial["receipt"]).parent/"server")
    server_wire={row["index"]:row for row in read_wire(owner)} if owner is not None else {}
    physical=truth["slots"][assignment["fixture_id"]]
    body=read(checked(physical["fixture_facts"]))
    mesh=next(row for row in body["objects"] if row["name"]==truth["character"])
    native=dict(np.load(checked(physical["fixture_native"])))
    allowed=np.load(checked(truth["domain"]))["permitted"]
    expected_sha=source_digest(native,mesh["matrix"])
    planes={"reference":reference,"current":rgba(checked(physical["fixture_png"]))}
    alpha_digest=sha256(np.ascontiguousarray(reference[...,3]>=128).tobytes()).hexdigest()
    truth={**truth,"formal_case_has_deviation":physical["changed"]}
    owned_pid=actual["owned_blender_pid"]
    accepted_calls=[]
    proofs=[]
    full_views={}
    adopted_frames=[]
    for app in op["client"]["app_tool_items"]:
        raw_frame=frame_by_item[app["item_id"]]
        correlation=replay[app["item_id"]]
        assert raw_frame["at_ns"]==app["closed_ns"]==correlation["client_complete_ns"]
        index=correlation.get("service_index")
        if index is None or app["status"]!="completed":
            continue
        tool=candidates[index]
        meta=read(checked(tool["response"]))
        reply=meta["result"]
        result_item=raw_frame["data"]["item"]
        viewed=result_item["result"].get("content") or []
        observed=server_wire[index]["reply"]["result"]
        assert equivalent_content(viewed,observed)==correlation["match"]
        blocks=observed["content"]
        body_text,=[b["text"] for b in blocks if b["type"]=="text"]
        assert sha256(body_text.encode("utf8")).hexdigest()==tool["body_sha256"]
        assert json.loads(body_text)==reply and tool["arguments"]==app["arguments"]==result_item["arguments"]
        from_native_call(tool,owned_pid)
        if tool.get("tool_error"):
            continue
        extra_images=[b for b in blocks if b["type"]=="image"]
        full_pixels_in_archive = correlation["match"] in ("exact_content_blocks","exact_serialized_content")
        label=app["name"]
        internal = []
        for stage in tool["native"]:
            if stage.get("receipt"):
                record=read(checked(stage["receipt"]))
                metrics=record.get("metrics") or record
                render=checked(stage["receipt"]).parent/"CURRENT.png"
                if stage["operation"]=="render" and render.is_file() and record.get("render_invoked"):
                    current=rgba(render)
                    if current.shape==planes["current"].shape and np.array_equal(current[...,3],planes["current"][...,3]):
                        planes["current"]=current
                internal.append(dict(source=stage["receipt"],operation=stage["operation"],
                     sizes={k:metrics[k] for k in ("scene_objects","expanded_objects","expanded_vertices",
                                                   "expanded_triangles","scene_rays","full_scene_renders") if k in metrics},
                     private_job_wall_ns=record.get("native_command_ns")))
        el=dict(id=app["item_id"],name=label,closed_ns=app["closed_ns"],position=raw_frame["offset"],reply=reply,
                actual_arguments=tool["arguments"],operator_response=tool["response"],native=internal,
                response_bytes=app["text_bytes"], actual_source_text_bytes=correlation["visible_source_text_bytes"],
                image_bytes=sum(r["bytes"] for r in app["images"]), app_archived_link_type=correlation["match"],
                native_emitted_image_bytes=sum(img["png_bytes"] for img in correlation["emitted_images"]),
                emitted_decoded_rgba_sha256=[sha256(np.ascontiguousarray(image_pixels(block)).tobytes()).hexdigest()
                                             for block in extra_images],
                app_archived_images_complete=full_pixels_in_archive,provider_image_visibility=None)
        accepted_calls.append(el)
        if label=="find_reference_contour":
            assert assignment["arm"]=="B"
            if candidate_read(reply,truth,expected_sha,native,allowed,alpha_digest):
                if reply.get("crop") or extra_images:
                    el["broker_crop_pixels_match"]=crop_pixels_match(extra_images,reply,planes)
                    if not el["broker_crop_pixels_match"]:
                        continue
                proofs.append(dict(kind="bound_local_contour",items=[el["id"]],time_ns=el["closed_ns"]))
                adopted_frames.append(dict(id=el["id"],when_ns=el["closed_ns"],evidence_ref=reply["evidence_ref"],
                        detail_read=bool(tool["arguments"].get("evidence_ref")),image_bytes=el["image_bytes"]))
        elif label in {"blender_reference","blender_scene"} and len(extra_images)==1 and full_pixels_in_archive:
            camera=reply.get("camera") or {}
            matching_view=(camera.get("camera_world")==truth["camera"]["matrix_world"]
                           and (camera.get("width"),camera.get("height"))==tuple(truth["camera"]["resolution"]))
            role="reference" if label=="blender_reference" else "current"
            pixels=image_pixels(extra_images[0])
            fixed_image=planes[role]
            same_pixels = pixels.shape==fixed_image.shape and np.array_equal(pixels[...,3],fixed_image[...,3])
            if matching_view and same_pixels and role not in full_views:
                full_views[role]=el
            if set(full_views)==set(planes) and not any(r["kind"]=="paired_native_front_images" for r in proofs):
                proofs.append(dict(kind="paired_native_front_images",items=[item["id"] for item in full_views.values()],
                                   time_ns=el["closed_ns"]))
        elif label=="blender_compute":
            root=checked(tool["response"]).parent/"executor"
            record=root/"COMPLETE_RESULT.json"
            scope=reply.get("capture") or {}
            if record.is_file() and scope.get("source_sha256")==expected_sha and scope.get("mesh")==truth["character"]:
                computation=read(record)
                trace=computation.get("image_pixel_reads",[])
                el["computational_reads"]=[{k:part[k] for k in ("role","mode","decoded_sha256") if k in part} for part in trace]
                actually_read={(part["role"],part.get("mode")):part.get("decoded_sha256") for part in trace}
                matches = {}
                for role, values in planes.items():
                    matches[role] = [
                        mode for mode, pixels in (("RGBA",values),("RGB", values[...,:3]))
                        if actually_read.get((role,mode)) == sha256(np.ascontiguousarray(pixels).tobytes()).hexdigest()]
                el["verified_actual_image_modes"] = matches
                if reply.get("stdout") and matches["reference"]:
                    proofs.append(dict(kind="verify_numeric_printed_local_evidence",items=[el["id"]],
                                  time_ns=el["closed_ns"], manual_semantics_required=True))
    streams=visible_messages(frames)
    mode=assignment.get("mode",plan["mode"])
    if mode=="read_only":
        clean_read=op["native"]["committed"] is None and op["native"]["delivery"] is None
        clean_read &= all(entry["name"] not in ("blender_apply","blender_deliver") for entry in accepted_calls)
    else:
        clean_read=None
    return dict(slot=assignment["id"],mode=mode,status=trial.get("status"), attempt=trial["receipt"],
                operations=actual["operations"],turn=actual["turn"],first_posted_ns=posted,
                terminal_ns=turn["turn_terminal_ns"], response_streams_bound_to_wire=True,
                candidate_appearance_reads=adopted_frames, readonly_no_write_observed=clean_read,
                proofs=proofs,business_calls=accepted_calls,streams=streams,
                exact_delivery_app_timestamp=wire.get("earliest_client_received_delivery_ns"),
                images_wire_summary={k:wire[k] for k in ("actual_app_projection_bytes",
                     "images_emitted_by_matched_broker_results","unique_images_emitted_by_matched_broker_results",
                     "png_bytes_emitted_by_matched_broker_results","unique_png_bytes_emitted_by_matched_broker_results",
                     "native_png_bytes_known_at_provider")})


def packets(formal_path=SEALED, plan_path=PLAN, scoring_path=SCORING):
    private=read(LOCK)
    public=read(checked(private["public"]))
    configuration, formal=read(plan_path),read(formal_path)
    validate_plan(configuration,formal,private,public,plan_path)
    out=scoring_path/"packets"
    out.mkdir(parents=True,exist_ok=False)
    truth=read(checked(private["physical_truth"]["holdout"]))
    image=rgba(checked(configuration["reference"]))
    results=[]
    for planned,actual in zip(configuration["slots"],formal["slots"],strict=True):
        try:
            packet=case_packets(configuration,planned,actual,truth,image)
        except Exception:
            import traceback
            packet=dict(slot=planned["id"],status="packet_validation_error",reason=traceback.format_exc(),
                        attempt=actual.get("receipt"),proofs=[],streams=[])
        results.append(save(out/(planned["id"]+".json"),packet))
    return save(out/"RESULT.json",dict(scope="semantic_review_packets",formal=pin(formal_path),
              plan=pin(plan_path), slots=results, performed_model_calls=0))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--formal",type=Path,default=SEALED)
    cli.add_argument("--plan",type=Path,default=PLAN)
    cli.add_argument("--scoring-dir",type=Path,default=SCORING)
    args=cli.parse_args()
    print(packets(args.formal,args.plan,args.scoring_dir))
