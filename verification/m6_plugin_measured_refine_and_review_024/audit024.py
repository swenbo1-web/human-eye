"""Join 024 actual method receipts, native PNGs, model events and selected files."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns
import traceback

import run024 as run
import audit023 as common


def loads(path):
    with path.open("rb") as stream:
        for line in stream:
            yield json.loads(line)


def admitted(leaf, receipt):
    clock=run.read(run.checked(receipt["budget"]))
    return common.responses(leaf,clock,receipt["app_close"])


def facts(outbound, turn):
    posted=turn["posted_ns"]
    details=[]
    for entry in outbound:
        args=entry["args"]
        reply=entry["provider_reply"]
        stage={"op":args["op"],"arguments":args,"reply_bytes":entry["wire_rx_bytes"],"relay_cleanup":entry["cleanup"]}
        if reply:
            result=run.body(reply)
            stage.update(status=result.get("status"),error=reply.get("isError",False),
                         source_scope=result.get("scope_ref"),preview=result.get("preview_ref"),
                         reason=result.get("reason",result.get("error")),body={k:v for k,v in result.items() if k!="images"})
        t=entry["clock"]["wire_returned_ns"]
        if t is not None and posted is not None:
            stage["provider_back_ms"]=(t-posted)/1e6
        details.append(stage)
    return details


def attachments(leaf, expected):
    if not expected:
        return []
    prompt=run.read(leaf/"turn_1/PROMPT.json")
    copies=[Path(r["path"]) for r in prompt["input"] if r["type"]=="localImage"]
    run.need(len(copies)==len(expected) and all(run.pin(p)["sha256"]==q["sha256"] for p,q in zip(copies,expected,strict=True)),
             "Old Wind images changed before submission")
    frames=[]
    wanted={r["sha256"] for r in expected}
    for frame in loads(leaf/"app_protocol/RX.jsonl"):
        if frame.get("method")!="rawResponseItem/completed":
            continue
        body=frame["params"]["item"]
        if body.get("type")!="message" or body.get("role")!="user":
            continue
        for item in body.get("content",[]):
            if item.get("type")!="input_image":
                continue
            url=item.get("image_url","")
            if not url.startswith("data:image/png;base64,"):
                continue
            data=b64decode(url.split(",",1)[1],validate=True)
            key=sha256(data).hexdigest()
            frames.append({"sha256":key,"exact_expected":key in wanted,"bytes":len(data)})
    return frames


def slot(row, spec, dest):
    destination=dest/row["id"]
    exact=run.checked(row["receipt"])
    leaf=exact.parent
    r=run.read(exact)
    if not r.get("turns"):
        return {"model_post_count":r["observed_turn_submissions"],"terminal":r["status"]}
    turn=run.read(run.checked(r["turns"][0]))
    analysis=common.audit_slot(exact,destination)
    details=facts(admitted(leaf,r),turn)
    images=analysis.get("actual_calls",[])
    if row.get("delivery"):
        chosen=run.read(run.checked(row["delivery"]))
        if chosen.get("status")=="verified":
            reading=chosen["reopen"]["verification"]["readback"]
            same_images=[]
            for x in images:
                if x.get("model_content") is None:
                    continue
                for pic in x["pictures"].values():
                    if pic["state"]=="preview" and pic["evaluated_geometry_sha256"]==reading["evaluated_geometry_sha256"]:
                        same_images.append((x["model_evidence_ms"],pic["role"],pic["file"]))
            chosen["matching_model_images"]=same_images
        analysis["actual_delivery"]=chosen
    analysis["product_calls"]=details
    analysis["initial_reference_images"]=attachments(leaf,spec.get("initial_images",[]))
    analysis["actual_action_count"]={op:sum(x["op"]==op for x in details) for op in ("preview","review","revert","commit","verify_delivery")}
    return analysis


def audit(batch, plan, dest):
    data, spec=run.read(batch),run.read(plan)
    items={r["id"]:r for r in spec["formal"]}
    dest.mkdir(exist_ok=False)
    t0=perf_counter_ns()
    reports=[]
    for row in data["slots"]:
        if not row.get("receipt"):
            reports.append({**row,"audit":None})
            continue
        try:
            item=slot(row,items[row["id"]],dest)
        except (OSError,ValueError,RuntimeError,KeyError,AssertionError):
            item={"status":"audit_failure","error":traceback.format_exc()}
        reports.append({**row,"audit":item})
    visions=[]
    for item in reports:
        row=item.get("audit") or {}
        visions.append({"id":item["id"],"status":item["status"],
                         "visible":row.get("decision_stream"),
                         "first_supported_received_ms":row.get("images_first_received_ms"),
                         "records":row.get("product_calls"),"selected":row.get("actual_delivery")})
    run.put(dest/"VISIBLE_READING.json",visions)
    run.put(dest/"AUDIT.json",{"batch":run.pin(batch),"plan":run.pin(plan),"rows":reports,
                              "visible_reading":run.pin(dest/"VISIBLE_READING.json"),
                              "elapsed_ns":perf_counter_ns()-t0})


if __name__=="__main__":
    run.bind_helpers()
    run.service.role_frames=run.checked_visual
    parser=argparse.ArgumentParser()
    parser.add_argument("batch",type=Path)
    parser.add_argument("plan",type=Path)
    parser.add_argument("out",type=Path)
    a=parser.parse_args()
    audit(a.batch,a.plan,a.out)
