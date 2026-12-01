"""Exercise 028 through Blender and the ordinary stdio tools."""
from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path
import traceback

from run028 import (ROOT, PRIOR, SESSION, OBSERVE, SERVICE, REPAIR, BASE, previous, prior,
                    arm, checked, configure, need, now, pin, public_capture, put, read, select)

CASES=("holdout","new_config","no_target","conflict","light_only","external_edit")
GUIDE="guide"


def ask(client,leaf,tag,tool,args):
    before=now()
    envelope=client.rpc("tools/call",{"name":tool,"arguments":args})
    value=previous.OLD.body(envelope)
    clock=read(client.folder/f"{client.sequence:03}_CLOCK.json")
    rec={"tool":tool,"args":args,"body":value,"error":envelope["isError"],
         "wall_ns":now()-before,"clock":clock}
    put(leaf/(tag+".json"),rec)
    return rec


def native(client,leaf,tag,op,**values):
    return ask(client,leaf,tag,SERVICE.TOOL,{"op":op,"session_id":SESSION,**values})


def ok(value,status):
    need(not value["error"] and value["body"]["status"]==status,
         f"Expected {status} from {value['args'].get('op')}, got {value['body'].get('error',value['body'].get('status'))}")
    return value["body"]


def actions(record,op):
    value=record.get("next_actions",{})
    all_actions=value.values() if isinstance(value,dict) else value
    return [part for part in all_actions if isinstance(part,dict) and part.get("tool")==SERVICE.TOOL
            and part.get("arguments",{}).get("op")==op]


def follow(client,leaf,tag,value,operation,predicate=lambda _:True):
    matches=[item for item in actions(value,operation) if predicate(item["arguments"])]
    need(len(matches)==1,f"No unique actual next action for {operation}")
    action,=matches
    return ask(client,leaf,tag,action["tool"],action["arguments"])


def archival_case(name):
    return name if name in {"holdout","new_config","no_target"} else "holdout"


def source_proof(reg, region):
    return {"source_triangle_indices":region.get("source_triangle_indices"),
            "object_name":reg["object_name"],"region_id":region.get("region_id")}


def replay_bind(client,leaf,capture,reg,name,side,rows):
    """Replay each observed request shape. Rebind only the exact present source reference."""
    hits=[]
    addresses=capture["region_ref"]
    legitimate={**BASE.scope_request(addresses,reg),"goal":"repair_sparse","op":"bind","session_id":SESSION}
    binding=None
    for number,original in enumerate(rows,1):
        archived=original["parameters"]
        actual=deepcopy(archived)
        if actual.get("session_id")=="local-refine-027":
            actual["session_id"]=SESSION
        saved_region=archived.get("region_ref")
        if type(saved_region) is dict and saved_region.get("source_triangle_indices")==[reg["source_triangle"]]:
            actual["region_ref"]=addresses
            if archived.get("evidence_ref")==saved_region.get("region_id"):
                actual["evidence_ref"]=addresses["region_id"]
        outcome=ask(client,leaf,f"BIND_OLD_{number:02d}",SERVICE.TOOL,actual)
        need(outcome["error"]==original["error"],"Archived request changed its native validation disposition")
        field_errors=set(legitimate)-set(actual),set(actual)-set(legitimate)
        if side=="B" and (any(field_errors) and outcome["error"]):
            details=outcome["body"]
            expected_missing=field_errors[0]-{"session_id"}
            expected_extra=field_errors[1]
            if details.get("error")=="local_refine_operation_arguments_invalid":
                need(set(details["missing_fields"])==expected_missing and
                     set(details["unexpected_fields"])==expected_extra,"Incorrect named bind field diagnosis")
        if number==1 and name in {"holdout","new_config"}:
            need(actual.get("target_id")==GUIDE,"Archived first failure was not the exact ambiguous field")
            rejected=outcome["body"]
            if side=="B":
                correction=[x["arguments"] for x in actions(rejected,"bind")]
                need(correction==[legitimate],"Returned first-bind request changed source, intent or fields")
                fixed=follow(client,leaf,"ARCHIVED_BIND_LEGAL_FOLLOW",rejected,"bind")
            else:
                need(not actions(rejected,"bind"),"A unexpectedly received product guidance")
                fixed=ask(client,leaf,"ARCHIVED_BIND_LEGAL_FOLLOW",SERVICE.TOOL,legitimate)
            binding=ok(fixed,"bound")
        elif not outcome["error"]:
            binding=outcome["body"]
        hits.append({"old_call_number":number,"old":original["response"].get("error",original["response"].get("status")),
                     "current":outcome["body"].get("error",outcome["body"].get("status")),
                     "repinned":actual.get("region_ref")==addresses,
                     "receipt":pin(leaf/f"BIND_OLD_{number:02d}.json")})
    put(leaf/"ARCHIVED_BIND_REPLAY.json",{"results":hits,"binding":source_proof(reg,addresses)})
    return binding


def source_controls(client,leaf,capture,reg):
    current=capture["region_ref"]
    common={**BASE.scope_request(current,reg),"goal":"repair_sparse","op":"bind","session_id":SESSION,
            "target_id":GUIDE}
    triangle=reg["source_triangle"]
    name=reg["object_name"]
    base_region={"object":{"name":name}}
    wrong=public_capture(client,reg,region={**base_region,"source_triangle_indices":[triangle-1]})
    broad=public_capture(client,reg,region={**base_region,"source_triangle_indices":[triangle-1,triangle]})
    put(leaf/"WRONG_SURFACE_OBSERVE.json",wrong)
    put(leaf/"BROAD_SURFACE_OBSERVE.json",broad)
    read_only=public_capture(client,reg,session="read-only-028")
    put(leaf/"READ_ONLY_SESSION_OBSERVE.json",read_only)
    need(all(not actions(row,"bind") for row in (wrong,broad,read_only)),
         "An unregistered source, wider face set or read-only session received bind authority")
    other=ask(client,leaf,"OTHER_OBJECT_OBSERVE",OBSERVE,{"session_id":SESSION,"response_detail":"full",
              "query":{"mode":"source_region","region":{"object":{"name":name+"-not-the-registered-object"},
                       "source_triangle_indices":[triangle]},
                       "reference":{"name":name},"requested_facts":["surface_proximity"]},"include_image":False})
    need(other["error"] and not actions(other["body"],"bind"),"Other object selector received bind authority")
    variants={
        "CROSS_SESSION":{**common,"session_id":"other-028-session"},
        "IMAGE_IS_NOT_GEOMETRY":{**common,"region_ref":"image://local/028/frame"},
        "WRONG_FACE":{**common,"region_ref":wrong["region_ref"],"evidence_ref":wrong["region_ref"]["region_id"]},
        "BROAD_FACE":{**common,"region_ref":broad["region_ref"],"evidence_ref":broad["region_ref"]["region_id"]},
    }
    for name,args in variants.items():
        outcome=ask(client,leaf,name,SERVICE.TOOL,args)
        need(outcome["error"] and not actions(outcome["body"],"bind"),f"Unqualified {name} was offered a complete bind request")


def options(value):
    detail=value["strength_feasibility"]
    return {row["strength"]:row for row in detail["options"]}


def first_measure(client,leaf,bound,target,side,**limits):
    wanted={"scope_ref":bound["scope_ref"],**limits}
    if target is not None:
        wanted["target_id"]=target
    if side=="B" and not limits:
        match=[x["arguments"] for x in actions(bound,"measure_sparse")
               if x["arguments"].get("target_id")==target]
        need(len(match)==1 and all(match[0].get(k)==v for k,v in wanted.items()),"Bound receipt lacks exact legal measure")
        return follow(client,leaf,"MEASURE_1",bound,"measure_sparse",lambda a:a.get("target_id")==target)
    return native(client,leaf,"MEASURE_1","measure_sparse",**wanted)


def known_archived_endpoint(name):
    return read(PRIOR/"engineering/live_002"/name/"STAGE.json")["preview"]


def assert_original(owner,leaf,reg,first,tag):
    need(BASE.probe(owner,leaf,tag,reg["object_name"])==first
         and not list((leaf/"delivery").glob("*.blend")), "Unexpected write or native geometry change")


def run_flow(client,owner,leaf,row,reg,before,name,side,history):
    capture=public_capture(client,reg)
    put(leaf/"OBSERVE.json",capture)
    current=capture["region_ref"]
    expected={**BASE.scope_request(current,reg),"op":"bind","session_id":SESSION,"goal":"repair_sparse"}
    if side=="B":
        same=[x["arguments"] for x in actions(capture,"bind")]
        need(same==[expected],"Current correct source did not offer a single exact binding")
    else:
        need(not actions(capture,"bind"),"A observation contains guidance")
    if name=="holdout" and side=="B":
        source_controls(client,leaf,capture,reg)
        capture=public_capture(client,reg)
        put(leaf/"CURRENT_AFTER_SOURCE_CONTROLS.json",capture)
        current=capture["region_ref"]
        expected={**BASE.scope_request(current,reg),"op":"bind","session_id":SESSION,"goal":"repair_sparse"}
    if name in history:
        binding=replay_bind(client,leaf,capture,reg,name,side,history[name])
    else:
        binding=None
    if binding is None:
        if side=="B":
            bound=follow(client,leaf,"BOUND_ORIGINAL",capture,"bind")
        else:
            bound=ask(client,leaf,"BOUND_ORIGINAL",SERVICE.TOOL,expected)
        binding=ok(bound,"bound")
    scope=binding["scope_ref"]
    target=row.get("target_id")
    params={"scope_ref":scope,"edit":"repair_sparse"}
    requested={"allowed_strengths":["light"]} if name=="light_only" else {}
    if target is not None:
        params["target_id"]=target
    reading=first_measure(client,leaf,binding,target,side,**requested)
    assert_original(owner,leaf,reg,before,"AFTER_FIRST_MEASURE")
    if name in {"no_target","conflict"}:
        status=reading["body"]["status"]
        need(not reading["error"] and status=="insufficient_evidence" and not actions(reading["body"],"preview"),
             "Unresolved input was offered a write")
        return {"status":"original_preserved","scope":binding,"initial":reading["body"]}
    readback=ok(reading,"measured")
    if name=="light_only":
        constraint=options(readback)
        need(list(constraint)==["light"] and constraint["light"]["status"]=="budget_insufficient"
             and not actions(readback,"preview"),"Narrow authorization did not exclude the moderate option")
        refused=native(client,leaf,"NARROWED_MODERATE","preview",**params,strength="moderate",**requested)
        need(refused["error"] and not actions(refused["body"],"preview"),"Explicitly unapproved moderate preview ran")
        assert_original(owner,leaf,reg,before,"AFTER_NARROWED_REFUSAL")
        return {"status":"narrowed_preserved","scope":binding,"initial":readback}
    if name=="external_edit":
        vertex=int(reg["source_vertices"][0])
        subject=repr(reg["object_name"])
        header=(f"import bpy\n"
                f"mesh=bpy.context.scene.objects[{subject}].data\n"
                f"vertex=mesh.vertices[{vertex}]\n")
        original=float(BASE.gui_qa(owner,"EXTERNAL_CHANGE",header+
                 "print(float(vertex.co.x))\nvertex.co.x += 0.0001\nmesh.update()\n"
                 "bpy.context.view_layer.update()",leaf).strip())
        changed=BASE.probe(owner,leaf,"EXTERNALLY_CHANGED_STATE",reg["object_name"])
        need(changed["evaluated"]!=before["evaluated"],"The externally modified native array was unchanged")
        stale=follow(client,leaf,"STALE_PREVIEW_ACTION",readback,"preview",lambda a:a["strength"]=="moderate")
        need(stale["error"] and "external_edit" in stale["body"].get("error",""),"Stale proposal wrote against external change")
        fresh=public_capture(client,reg)
        put(leaf/"OBSERVE_NEW_REVISION.json",fresh)
        need(fresh["region_ref"]!=current,"Source edit must yield a different live region")
        archived=native(client,leaf,"STALE_BIND_RECOVERY","bind",**{k:v for k,v in expected.items() if k not in {"op","session_id"}},
                        target_id=GUIDE)
        need(archived["error"] and not actions(archived["body"],"bind"),"Old source advice survived a superseding observation")
        need(BASE.probe(owner,leaf,"REJECTED_STATE",reg["object_name"])==changed,
             "Rejected edit changed the externally edited mesh or created a live key")
        BASE.gui_qa(owner,"RESTORE_CONTROL",header+
            f"vertex.co.x = {original!r}\nmesh.update()\nbpy.context.view_layer.update()\nprint('restored')",leaf)
        assert_original(owner,leaf,reg,before,"AFTER_EXTERNAL_REFUSAL")
        return {"status":"superseded_preserved","scope":binding,"initial":readback}
    if side=="B":
        predicted=options(readback)
        need(predicted["moderate"]["status"]=="calculable","The archived moderate stage must be calculable")
        if name=="holdout":
            need(predicted["light"]["status"]=="budget_insufficient"
                 and not any(x["arguments"].get("strength")=="light" for x in actions(readback,"preview")),
                 "Known light constraint lacks exact safe proof")
        again=native(client,leaf,"MEASURE_REPEAT","measure_sparse",scope_ref=scope,target_id=target)
        need(options(ok(again,"measured"))["moderate"]["projected_shape_key_coordinate_sha256"]==
             predicted["moderate"]["projected_shape_key_coordinate_sha256"],"Read-only repeats changed the proposed stroke")
        assert_original(owner,leaf,reg,before,"AFTER_REPEAT")
    else:
        predicted=None
    if name=="holdout":
        light=native(client,leaf,"EXPLICIT_LIGHT","preview",**params,strength="light")
        light_result=ok(light,"no_repair")
        need(light_result["wrote_shape_key"] is False,"Original lightweight refusal wrote geometry")
        assert_original(owner,leaf,reg,before,"AFTER_LIGHT_REFUSAL")
    if side=="B":
        proposed=follow(client,leaf,"EXPLICIT_MODERATE",readback,"preview",lambda a:a["strength"]=="moderate")
    else:
        proposed=native(client,leaf,"EXPLICIT_MODERATE","preview",**params,strength="moderate")
    draft=ok(proposed,"previewed")
    selected=draft["preview_ref"]
    original=known_archived_endpoint(name)
    for key in ("base_geometry_sha256","evaluated_geometry_sha256","shape_key_coordinate_sha256"):
        need(draft[key]==original[key],"028 changed 027's real geometry digest: "+key)
    if side=="B":
        guess=predicted["moderate"]
        need(guess["projected_shape_key_coordinate_sha256"]==draft["shape_key_coordinate_sha256"],
             "Projected float32 key is not exactly the written key")
        # The generic QA probe hashes only the bytes. The product includes
        # the native dtype and matrix shape in this specific receipt field.
        subject=repr(reg["object_name"])
        actual=BASE.gui_qa(owner,"TYPED_ACTUAL_MODERATE",(
            "import bpy,json,numpy as np,hashlib\n"
            f"o=bpy.context.scene.objects[{subject}].evaluated_get(bpy.context.evaluated_depsgraph_get())\n"
            "m=o.to_mesh()\n"
            "try:\n"
            "    a=np.empty((len(m.vertices),3),np.float32)\n"
            "    m.vertices.foreach_get('co',a.ravel())\n"
            "    h=hashlib.sha256(repr((a.dtype.str,a.shape)).encode('ascii')+a.tobytes()).hexdigest()\n"
            "    print(json.dumps({'shape':list(a.shape),'typed_sha256':h}))\n"
            "finally: o.to_mesh_clear()"),leaf)
        coordinates=json.loads(actual)
        need(coordinates["typed_sha256"]==guess["projected_evaluated_coordinates_sha256"],
             "Projected typed coordinates differ from ordinary Blender")
        measured=follow(client,leaf,"MEASURE_CURRENT",draft,"measure_sparse",lambda a:a.get("target_id")==target)
        req=[x for x in actions(draft,"view_preview") if x["arguments"].get("preview_ref")==selected]
        need(req,"Current native preview did not offer an actual review image request")
        view_args=req[0]["arguments"]
        need(view_args.get("view_set") in (None,"complete","detail"),"View action missing registered image mode")
    else:
        measured=native(client,leaf,"MEASURE_CURRENT","measure_sparse",scope_ref=scope,
                        target_id=target,preview_ref=selected)
        view_args={"preview_ref":selected,"view_set":"complete"}
    current=ok(measured,"measured")
    need(current["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"],"Measurement used another preview")
    expired=native(client,leaf,"EXPIRED_DRAFT_READ","measure_sparse",scope_ref=scope,
                   target_id=target,preview_ref="local-refine-preview:foreign")
    need(expired["error"] and not actions(expired["body"],"preview"),"Stale draft offered a new preview")
    if name=="holdout":
        third=native(client,leaf,"THIRD_TRIAL","preview",**params,preview_ref=selected,strength="moderate")
        need(third["error"] and "attempt_limit" in third["body"].get("error",""),"Read did not preserve exactly two real trials")
    view_req={"preview_ref":selected,"session_id":SESSION,"op":"view_preview",**view_args}
    media=client.rpc("tools/call",{"name":SERVICE.TOOL,"arguments":view_req})
    view=prior.previous.publication(media,leaf/"ACTUAL_VIEW",selected)
    put(leaf/"ACTUAL_VIEW_REQUEST.json",{"args":view_req,"published":view})
    need({"target_angle_before","target_angle_preview"} <= set(view["images"]),
         "Real high resolution local pair missing")
    if view["view_set"]!="complete":
        full=prior.ordinary_view(client,leaf,selected,"COMPLETE_VIEW",view_set="complete")
    else:
        full=view
    verdict=ok(native(client,leaf,"REVIEW_CURRENT","review",preview_ref=selected),"reviewed")
    need(prior.face025.protection(verdict),"Original endpoint geometric protection no longer passes")
    operation="engineering-028-"+name.replace("_","-")
    saved=ok(native(client,leaf,"SAVE_CURRENT","commit",**BASE.commit_request(draft,verdict,operation)),"saved")
    delivery=pin(Path(saved["path"]))
    need(saved["saved_sha256"]==delivery["sha256"],"Saved file does not match current preview")
    return {"status":"saved","scope":binding,"initial":readback,"preview":draft,"view":full,
            "current":current,"review":verdict,"operation_id":operation,"vertices":binding["vertex_count"],
            "delivery":delivery,"save_receipt":saved}


def lane(parent,name,row,side,source,gui,support,history):
    leaf=parent/name
    started=now()
    owner=None
    result={"name":name,"arm":side,"status":"failed"}
    row=arm({**row,"arm":side},"repair_sparse")
    try:
        owner=prior.boot(leaf,row,source,support,gui)
        reg=read(checked(row["registration"]))
        REPAIR.prepare_owner(owner,leaf,reg["object_name"])
        cfg=configure(leaf,owner,row,source,support)
        first=BASE.probe(owner,leaf,"NATIVE_BEFORE",reg["object_name"])
        with REPAIR.r1.client(leaf/"ordinary",cfg,source["identity"]) as client:
            put(leaf/"TOOLS.json",client.rpc("tools/list",{}))
            state=run_flow(client,owner,leaf,row,reg,first,name,side,history)
        put(leaf/"STAGE.json",state)
        result["stage"]=pin(leaf/"STAGE.json")
        pid=owner.pid
        result["gui_close"]=REPAIR.r1.closed_owner(owner)
        owner=None
        if state["status"]=="saved":
            with REPAIR.r1.client(leaf/"ordinary_reopen",cfg,source["identity"]) as client:
                core={k:v for k,v in state["save_receipt"].items() if k not in {"guided_refine","next_actions"}}
                verified=REPAIR.verify_after_close(client,leaf,{**state,"save_receipt":core},reg,pid)
            put(leaf/"PRODUCT_REOPEN.json",verified)
            result.update(status="saved_verified",reopen=pin(leaf/"PRODUCT_REOPEN.json"),delivery=state["delivery"])
        else:
            result["status"]=state["status"]
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        if owner is not None:
            try:
                result["gui_close"]=REPAIR.r1.closed_owner(owner)
            except Exception:
                result.update(status="cleanup_failed",cleanup_error=traceback.format_exc())
        result["wall_ns"]=now()-started
        put(leaf/"RESULT.json",result)
        print(side,name,result["status"],round(result["wall_ns"]/1e9,3),flush=True)
    return result


def execute(side,generation,cases):
    select(side)
    source=SERVICE.product()
    plan=ROOT/"intake/FROZEN.json"
    expected=read(plan)["products"][side]
    need(source["commit"]==expected["commit"] and source["identity"]["source_sha256"]==expected["source_sha256"],
         "Engineering lane product changed")
    root=ROOT/"engineering"/generation
    root.mkdir(exist_ok=False,parents=True)
    rows={name:read(ROOT/"intake"/(("holdout" if name=="light_only" else name)+".json")) for name in cases}
    gui=BASE.load_owner()
    gui.ASSET_SHAS={row["asset"]["sha256"]:key for key,row in rows.items()}
    support=gui.prepare()
    history=read(ROOT/"intake/BIND_027.json")["calls"]
    outcomes=[]
    for name,row in rows.items():
        result=lane(root,name,row,side,source,gui,support,history)
        outcomes.append(result)
        if "gui_close" not in result or result["status"]=="cleanup_failed":
            break
    put(root/"RESULT.json",{"arm":side,"product":expected,"plan":pin(plan),"lanes":outcomes,"model_sessions":0})


if __name__=="__main__":
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument("--arm",choices=("A","B"),required=True)
    parser.add_argument("--generation",required=True)
    parser.add_argument("--cases",choices=CASES,nargs="+")
    args=parser.parse_args()
    execute(args.arm,args.generation,args.cases or CASES)
