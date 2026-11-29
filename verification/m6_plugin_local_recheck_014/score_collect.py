"""Collect 014 formal evidence via the original 013 binding and owned wire archive."""

from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image
import traceback

from score_freeze import ROOT, verify
from fixture_freeze import read, save, pin
from fixture_score import checked
from fixture_truth import rgba
import score_packets as prior
from model_reconcile import stage as reconcile, read_wire
from model_evidence import owned_instance

LOCK=ROOT/"scoring/freeze/PRIVATE.json"
FORMAL=ROOT/"runtime/formal_001/RESULT.json"
PLAN=ROOT/"runtime/PLAN.json"
RESULTS=ROOT/"scoring/formal_001"


def validate_plan(plan, archived, fixed, public, plan_path):
    assert checked(archived["plan"])==plan_path.resolve()
    assert plan["prompt"]==public["prompt"]["text"]
    assert plan["reference"]==public["reference"] and plan["camera"]==public["camera"]
    assert plan["model"]==public["requested_model"] and plan["effort"]==public["effort"]
    assert len(plan["slots"])==len(archived["slots"])==8
    assert archived["mode"]==plan["mode"]=="edit"
    assert archived["paid_api_calls"]==0 and plan["approval_policy"]=="never" and plan["sandbox"]=="read-only"
    assert read(checked(plan["catalogs"]["A"]))==read(checked(plan["catalogs"]["B"]))
    assert plan["tool_approvals"]["A"]==plan["tool_approvals"]["B"]
    for i,(spec,row) in enumerate(zip(plan["slots"],archived["slots"],strict=True)):
        pair=i//2
        assert spec["id"]==f"s{i+1:02}" and spec["pair"]==pair+1 and spec["position"]==1+i%2
        asset=public["slots"][pair]
        assert spec["fixture_id"]==asset["id"]==fixed["case_types"][pair]["slot"]
        assert spec["input_blend"]==asset["blend"] and spec["arm"]==public["pair_orders"][pair][i%2]
        assert all(row[k]==spec[k] for k in spec)
        assert row.get("observed_turn_submissions") in (0,1,None)
        for ref in row.get("attempts",[]):
            verify(ref)
    assert archived["model_turns_submitted"]==sum(row.get("observed_turn_submissions") or 0 for row in archived["slots"])


def validate_owned_slot(actual,nominal,plan):
    if not actual.get("turn"):
        return
    arm=nominal["arm"]
    opened=actual["opened"]
    route=read(checked(actual["launcher"]))
    own=Path(__file__).resolve().parent
    expected=own/"broker014.py" if arm=="B" else own.parent/"m6_plugin_contour_evidence_013/broker.py"
    assert route["variant"]==arm and checked(route["broker"])==expected
    assert route["arm"]=="B" and actual["mode"]==route["mode"]=="edit"
    config=read(checked(route["config"]))
    assert config["arm"]=="B" and config["mode"]=="edit" and config["profile"]=="isolated"
    assert config["input_blend"]==actual["owned_input"]
    assert read(checked(opened["catalog"]))==read(checked(plan["catalogs"][arm]))
    assert set(opened["effective_approval"])==set(plan["tool_approvals"][arm])
    assert opened["account"]["planType"]=="pro"


def collect_tool_activity(attempt, truth_slot):
    wire=reconcile(attempt)
    if wire.get("status")!="replayed":
        return dict(status=wire.get("status"),calls=[], retries=[],end_state=None)
    owner=owned_instance(attempt/"server")
    requests={row["index"]:row for row in read_wire(owner)} if owner is not None else {}
    turn=read(attempt/"turn_1/TURN.json")
    items={row["item"]["id"]:row for row in turn["tools"]}
    business={row["business_index"]:row for row in prior.read(attempt/"OPERATIONS.json")["service"]["service_calls"]}
    state="initial"
    calls=[]
    last_contour_error=False
    for record in wire["tool_calls"]:
        app=items[record["item_id"]]["item"]
        request=requests.get(record.get("service_index"))
        result=(request or {}).get("reply",{}).get("result") or {}
        blocks=result.get("content") or []
        text_blocks=[b["text"] for b in blocks if b.get("type")=="text"]
        body=json.loads(text_blocks[0]) if len(text_blocks)==1 else {}
        seen=app["tool"]=="find_reference_contour"
        args=app.get("arguments")
        options=args if isinstance(args,dict) else {}
        recorded=bool(request and not result.get("isError") and record["status"]=="completed")
        image_metrics=png_metrics(blocks)
        error=response_error(app,result,body,record)
        variant=("post_apply_current" if state=="modified" else "initial_current") \
                    if seen and not options.get("evidence_ref") else "referenced" if seen else None
        if seen and options.get("include_images") and not truth_slot["changed"] and state=="initial":
            variant="normal_image_detail"
        unresolved=body.get("status")=="unknown"
        calls.append(dict(tool=app["tool"],item=app["id"],body=body,args=args,at_ns=record["client_complete_ns"],
            archive_model_status=record["status"],observed_as_native_tool=record.get("service_index") is not None,
            verified_broker_response=recorded, response_match=record.get("match"), owned_state_when_started=state,
            direction=variant, after_previous_contour_failure=bool(seen and last_contour_error), tool_error=error,
            returned_unknown=unresolved,
            broker_image_metrics=image_metrics, app_direct_image_blocks=record["app_direct_image_blocks"],
            source_text_bytes=record.get("visible_source_text_bytes"), actual_app_projection_bytes=record["actual_app_projection_bytes"],
            service_receipt=(business.get(record.get("service_index")) or {}).get("response"),
            model_provider_image_visibility=None))
        if seen:
            last_contour_error=bool(error or unresolved)
        if app["tool"]=="blender_apply" and recorded and body.get("status")=="saved_and_independently_reopened":
            state="modified"
    return dict(status="replayed", calls=calls, end_state=state,
      operations_metrics={k:wire[k] for k in ("actual_app_projection_bytes","source_text_bytes",
                 "images_emitted_by_matched_broker_results","unique_images_emitted_by_matched_broker_results",
                 "png_bytes_emitted_by_matched_broker_results","unique_png_bytes_emitted_by_matched_broker_results",
                 "native_png_bytes_known_at_provider") if k in wire})


def png_metrics(blocks):
    images=[]
    for block in blocks:
        if block.get("type")=="image":
            data=b64decode(block["data"],validate=True)
            with Image.open(BytesIO(data)) as img:
                pixels=np.array(img.convert("RGBA"))
            images.append(dict(sha256=sha256(data).hexdigest(),bytes=len(data),
                rgba_sha256=sha256(np.ascontiguousarray(pixels).tobytes()).hexdigest(),
                width=pixels.shape[1],height=pixels.shape[0]))
    return images


def response_error(app,result,body,record):
    if result.get("isError") or record["status"]!="completed":
        return body.get("error") or body.get("reason") or app.get("error") or record["status"] or "tool_error"
    if not record.get("service_index"):
        return "unbound_app_tool_item"
    return None


def prior_initial_candidate(body,*args):
    """Only the original first packet participates in 013 initial evidence logic."""
    if "recheck" in body or "crops" in body or "local_regions" in body:
        return False
    return BASE_CANDIDATE(body,*args)


BASE_CANDIDATE=prior.candidate_read


def collect_slot(plan,nominal,slot,truth,ref):
    try:
        prior.candidate_read=prior_initial_candidate
        if slot.get("receipt"):
            validate_owned_slot(read(checked(slot["receipt"])),nominal,plan)
        # The original helper checked plugin presence in B; both 014 arms expose it.
        packet=prior.case_packets(plan,{**nominal,"arm":"B"},slot,truth,ref)
        if slot.get("receipt") and packet.get("operations"):
            scope=checked(slot["receipt"]).parent
            packet["tool_activity"]=collect_tool_activity(scope,truth["slots"][nominal["fixture_id"]])
    except Exception:
        packet=dict(status="packet_validation_error",reason=traceback.format_exc(),proofs=[],streams=[])
    finally:
        prior.candidate_read=BASE_CANDIDATE
    packet.update(slot=nominal["id"],arm=nominal["arm"],fixture=nominal["fixture_id"])
    return packet


def collect(formal_path,plan_path,output):
    hidden=read(LOCK)
    verify(hidden["rules"])
    public=read(checked(hidden["public"]))
    plan=read(plan_path)
    archive=read(formal_path)
    validate_plan(plan,archive,hidden,public,plan_path)
    truth=read(checked(hidden["physical_truth"]))
    ref=rgba(checked(public["reference"]))
    out=output/"packets"
    out.mkdir(parents=True,exist_ok=False)
    results=[]
    for nominal,slot in zip(plan["slots"],archive["slots"],strict=True):
        packet=collect_slot(plan,nominal,slot,truth,ref)
        results.append(save(out/(nominal["id"]+".json"),packet))
        print(nominal["id"],packet["status"],len(packet.get("proofs",[])),flush=True)
    return save(out/"RESULT.json",dict(formal=pin(formal_path),plan=pin(plan_path),slots=results))


def preview(slot_path,plan_path):
    freeze=read(LOCK)
    verify(freeze["rules"])
    public=read(checked(freeze["public"]))
    plan=read(plan_path)
    slot=read(slot_path)
    nominal,=[entry for entry in plan["slots"] if entry["id"]==slot["id"]]
    assert all(slot[key]==value for key,value in nominal.items())
    return collect_slot(plan,nominal,slot,read(checked(freeze["physical_truth"])),rgba(checked(public["reference"])))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--formal",type=Path,default=FORMAL)
    parser.add_argument("--plan",type=Path,default=PLAN)
    parser.add_argument("--out",type=Path,default=RESULTS)
    parser.add_argument("--preview-slot",type=Path)
    opt=parser.parse_args()
    if opt.preview_slot:
        print(save(opt.out,preview(opt.preview_slot,opt.plan)))
    else:
        print(collect(opt.formal,opt.plan,opt.out))
