"""Use the ordinary 029 product to reproduce both real selected-medium baselines."""
from __future__ import annotations

import argparse
from pathlib import Path
import traceback

from run030 import (A25, BASE, CASES, OLD, OLD_MODEL_025, REPAIR, ROOT, SERVICE, SESSION,
                    STD, arm, checked, configure, need, now, pin, public_capture, put, read, select)

TOOL=SERVICE.TOOL


def call(client,leaf,mark,args,tool=TOOL):
    response=client.rpc("tools/call",{"name":tool,"arguments":args})
    result=OLD.body(response)
    clock=read(client.folder/f"{client.sequence:03}_CLOCK.json")
    put(leaf/(mark+".json"),{"request":{"tool":tool,"arguments":args},"result":result,
                            "isError":response["isError"],"clock":clock})
    return result,response


def ask(client,leaf,mark,op,**args):
    return call(client,leaf,mark,{"session_id":SESSION,"op":op,**args})


def good(pair,status):
    value,wire=pair
    need(not wire["isError"] and value["status"]==status,f"Expected {status}: {value.get('error',value.get('status'))}")
    return value


def ordinary_medium(client,leaf,reg,goal="repair_measured"):
    current=public_capture(client,reg)
    put(leaf/"SOURCE_REGION.json",current)
    bind={**BASE.scope_request(current["region_ref"],reg),"goal":goal}
    scope=good(ask(client,leaf,"BOUND","bind",**bind),"bound")
    conditions={"scope_ref":scope["scope_ref"]}
    original=good(ask(client,leaf,"ORIGINAL_MEASURE","measure",**conditions,measurement_detail="points"),"measured"
                  if goal=="repair_measured" else "target_depth_unknown")
    patch={"direction":"surface_outward"} if goal=="lift_dent" else {}
    draft=good(ask(client,leaf,"SELECTED_MEDIUM","preview",**conditions,edit=goal,strength="moderate",**patch),"previewed")
    after=good(ask(client,leaf,"SELECTED_MEDIUM_MEASURE","measure",**conditions,preview_ref=draft["preview_ref"],
                    measurement_detail="points"),"measured" if goal=="repair_measured" else "target_depth_unknown")
    need(draft["base_geometry_sha256"]==scope["base_geometry_sha256"]
         and draft["evaluated_geometry_sha256"]==after["evaluated_geometry_sha256"],"Ordinary selected basis differs")
    return {"source_region":current,"scope":scope,"original_measure":original,"preview":draft,"selected_measure":after}


def save_ordinary(client,leaf,case,mode,endpoint):
    draft=endpoint["preview"]
    verified=good(ask(client,leaf,"NATIVE_REVIEW","review",preview_ref=draft["preview_ref"]),"reviewed")
    need(STD.face025.protection(verified),"Selected draft does not satisfy contact and topology checks")
    body,render=ask(client,leaf,"ORDINARY_COMPLETE","view_preview",preview_ref=draft["preview_ref"],view_set="complete")
    media=STD.previous.publication(render,leaf/"ORDINARY_COMPLETE",draft["preview_ref"])
    operation=f"{mode}-030-{case}"
    saved=good(ask(client,leaf,"SAVE","commit",**BASE.commit_request(draft,verified,operation)),"saved")
    file=pin(Path(saved["path"]))
    need(file["sha256"]==saved["saved_sha256"],"Save file differs from source-backed receipt")
    return {**endpoint,"review":verified,"media":media,"operation_id":operation,
            "save_receipt":saved,"delivery":file,"vertices":endpoint["scope"]["vertex_count"]}


def baseline(out,case,row,gui,support,source):
    t0=now()
    leaf=out/case
    record={"case":case,"status":"failed"}
    owner=None
    try:
        configrow=arm(row)
        owner=STD.boot(leaf,configrow,source,support,gui)
        reg=read(checked(row["registration"]))
        REPAIR.prepare_owner(owner,leaf,reg["object_name"])
        cfg=configure(leaf,owner,configrow,source,support)
        untouched=BASE.probe(owner,leaf,"SOURCE_BEFORE",reg["object_name"])
        with REPAIR.r1.client(leaf/"ordinary",cfg,source["identity"]) as client:
            put(leaf/"TOOLS.json",client.rpc("tools/list",{}))
            active=ordinary_medium(client,leaf,reg)
            if case=="face":
                model=read(OLD_MODEL_025)
                have=active["preview"]
                old=model["reopen"]["verification"]["readback"]
                fields=("shape_key_coordinate_sha256","evaluated_geometry_sha256")
                need(model["status"]=="verified" and all(old[k]==have[k] for k in fields)
                     and old["base_geometry_sha256_from_zero_weight"]==have["base_geometry_sha256"],
                     "New ordinary selected Face draft differs from the 025 model")
            endpoint=save_ordinary(client,leaf,case,"selected",active)
        put(leaf/"STAGE.json",endpoint)
        pid=owner.pid
        record["gui_close"]=REPAIR.r1.closed_owner(owner)
        owner=None
        with REPAIR.r1.client(leaf/"ordinary_reopen",cfg,source["identity"]) as client:
            evidence=REPAIR.verify_after_close(client,leaf,endpoint,reg,pid)
        put(leaf/"PRODUCT_REOPEN.json",evidence)
        record.update(status="saved_verified",stage=pin(leaf/"STAGE.json"),reopen=pin(leaf/"PRODUCT_REOPEN.json"),
                      delivery=endpoint["delivery"],source_before=untouched,
                      outgoing_face_selected=pin(OLD_MODEL_025) if case=="face" else None)
    except Exception:
        record["error"]=traceback.format_exc()
        print(record["error"],flush=True)
    finally:
        if owner is not None:
            try:
                record["gui_close"]=REPAIR.r1.closed_owner(owner)
            except Exception:
                record.update(status="cleanup_failed",cleanup_error=traceback.format_exc())
        record["wall_ns"]=now()-t0
        put(leaf/"RESULT.json",record)
        print(case,record["status"],round(record["wall_ns"]/1e9,3),flush=True)
    return record


def execute(generation):
    selection=ROOT/"intake/INPUTS.json"
    manifest=read(selection)
    source=select("A").product()
    need(source["commit"]==manifest["original_product"],"Baseline product changed")
    root=ROOT/"engineering"/generation
    root.mkdir(exist_ok=False,parents=True)
    rows={k:read(checked(manifest["case_rows"][k])) for k in CASES}
    gui=BASE.load_owner()
    gui.ASSET_SHAS={row["asset"]["sha256"]:k for k,row in rows.items()}
    support=gui.prepare()
    result=[]
    for k,row in rows.items():
        outcome=baseline(root,k,row,gui,support,source)
        result.append(outcome)
        if outcome.get("gui_close",{}).get("status")!="pass":
            break
    put(root/"RESULT.json",{"cases":result,"source":pin(selection),"product":source["commit"]})


if __name__=="__main__":
    cli=argparse.ArgumentParser(__doc__)
    cli.add_argument("--generation",required=True)
    execute(cli.parse_args().generation)
