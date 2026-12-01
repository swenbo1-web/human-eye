"""Exercise one reversible light half stroke via genuine Blender and MCP stdio."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import traceback

from run029 import (BASE, PRIOR, REPAIR, ROOT, SERVICE, SESSION, arm, checked, configure,
                    need, now, pin, previous, public_capture, put, read, select)
from live028 import actions

STD=previous.previous.prior
CASES=("holdout","new_config","strict","no_target","conflict","normal","external_edit","penetration","unknown_contact")
GUIDE="guide"
LIGHT={"allowed_strengths":["light"]}


def call(client,leaf,tag,tool,args):
    t0=now()
    reply=client.rpc("tools/call",{"name":tool,"arguments":args})
    body=previous.OLD.body(reply)
    clock=read(client.folder/f"{client.sequence:03}_CLOCK.json")
    receipt={"args":args,"tool":tool,"body":body,"error":reply["isError"],
             "wall_ns":now()-t0,"clock":clock}
    put(leaf/(tag+".json"),receipt)
    return receipt,reply


def request(client,leaf,tag,op,**args):
    value,_=call(client,leaf,tag,SERVICE.TOOL,{"op":op,"session_id":SESSION,**args})
    return value


def follow(client,leaf,tag,body,key):
    action=body["next_actions"][key]
    need(action["tool"]==SERVICE.TOOL and action["arguments"]["session_id"]==SESSION,
         "A published action escaped the current ordinary session")
    return call(client,leaf,tag,action["tool"],action["arguments"])


def ok(report,status):
    need(not report["error"] and report["body"]["status"]==status,
         f"Expected {report['args'].get('op')} to return {status}, got {report['body'].get('error',report['body'].get('status'))}")
    return report["body"]


def no_new_file(leaf):
    return not list((leaf/"delivery").glob("*.blend"))


def unchanged(owner,leaf,tag,reg,state):
    need(BASE.probe(owner,leaf,tag,reg["object_name"])==state and no_new_file(leaf),
         f"{tag} changed the native array, native layer or written files")


def bind(client,leaf,reg):
    measured=public_capture(client,reg)
    put(leaf/"OBSERVE.json",measured)
    actual, _=follow(client,leaf,"BIND",measured,"bind")
    return ok(actual,"bound")


def light(body):
    return next((option for option in body["strength_feasibility"]["options"] if option["strength"]=="light"),None)


def half(body):
    return body["strength_feasibility"].get("half_light")


def half_fields(**args):
    return {**args,**LIGHT,"strength":"light","edit":"repair_sparse",
            "target_completion":"allow_half","stroke_mode":"half"}


def fail_closed(action,fragment):
    need(action["error"] and fragment in action["body"].get("error",""),
         "Expected actual refusal of a different authorization or identity")


def native_media(client,leaf,tag,draft,key):
    action, reply=follow(client,leaf,tag+"_REQUEST",draft,key)
    value=ok(action,"preview_view")
    preview=draft["preview_ref"]
    need(value["preview_ref"]==preview and value["base_geometry_sha256"]==draft["base_geometry_sha256"]
         and value["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"], "View uses another draft")
    if value["view_set"]!="closeup":
        pairs=STD.previous.publication(reply,leaf/tag,preview)
    else:
        rows={"closeup_before","closeup_preview"}
        received={}
        media=reply["content"]
        dest=leaf/tag
        dest.mkdir(exist_ok=False)
        for item in value["images"]:
            data=b64decode(media[item["content_index"]]["data"],validate=True)
            need(previous.REPAIR.r1.read_dimensions(data)==[item["width"],item["height"]] and
                 sha256(data).hexdigest()==item["sha256"] and len(data)==item["bytes"],
                 "Actual close view PNG dimensions or bytes differ")
            need(item["preview_ref"]==preview and item["evaluated_geometry_sha256"]==
                 draft["base_geometry_sha256" if item["state"]=="before" else "evaluated_geometry_sha256"],
                 "Close native image source mismatch")
            file=dest/(item["role"]+".png")
            with file.open("xb") as out:
                out.write(data)
            received[item["role"]]={**item,"file":pin(file)}
        need(set(received)==rows and received["closeup_before"]["camera"]==received["closeup_preview"]["camera"],
             "Close before/after camera drift")
        pairs={"body":{k:v for k,v in value.items() if k!="images"},"images":received,
               "view_set":"closeup","payload_bytes":sum(x["bytes"] for x in received.values())}
    put(leaf/(tag+".json"),pairs)
    return pairs


def baseline_flow(client,owner,leaf,reg,first,name):
    source=bind(client,leaf,reg)
    scope={"scope_ref":source["scope_ref"],"target_id":GUIDE}
    observed=ok(request(client,leaf,"LIGHT_MEASURE","measure_sparse",**scope,**LIGHT),"measured")
    expected="budget_insufficient" if name=="holdout" else "insufficient_evidence"
    need(light(observed)["status"]==expected and half(observed) is None,"028 full light baseline drift")
    refusal=ok(request(client,leaf,"FULL_LIGHT_PREVIEW","preview",**scope,**LIGHT,strength="light",edit="repair_sparse"),
               "no_repair")
    need(refusal["wrote_shape_key"] is False,"Original refused light wrote")
    unchanged(owner,leaf,"AFTER_LIGHT_BASELINE",reg,first)
    return {"status":"original_full_refused","bound":source,"light":observed,"preview":refusal}


def control_flow(client,owner,leaf,row,reg,first,name):
    source=bind(client,leaf,reg)
    scope={"scope_ref":source["scope_ref"]}
    if name!="no_target":
        scope["target_id"]=row.get("target_id","guide")
    if name=="strict":
        q=ok(request(client,leaf,"STRICT_MEASURE","measure_sparse",**scope,**LIGHT,target_completion="full_only"),"measured")
        need(light(q)["status"]=="budget_insufficient" and half(q) is None
             and not actions(q,"preview"),"Strict single target emitted a write option")
        r=ok(request(client,leaf,"STRICT_FULL","preview",**scope,**LIGHT,strength="light",edit="repair_sparse",
                     target_completion="full_only",stroke_mode="full"),"no_repair")
        need(r["wrote_shape_key"] is False,"Strict unavailable preview wrote")
        invalid=request(client,leaf,"STRICT_HALF_REJECTED","preview",**half_fields(**scope))
        need(invalid["error"] and not actions(invalid["body"],"preview"),"Strict configured authority allowed half")
        unchanged(owner,leaf,"STRICT_STATE",reg,first)
        return {"status":"strict_refused","bound":source,"measure":q,"full":r,"half":invalid}
    result=request(client,leaf,"NEGATIVE_MEASURE","measure_sparse",**scope,**LIGHT,target_completion="allow_half")
    q=ok(result,"measured" if name=="normal" else "insufficient_evidence")
    need(not actions(q,"preview") and (half(q) is None or half(q).get("status")!="calculable"),
         "Unresolved or zero movement received a write option")
    refused=request(client,leaf,"NEGATIVE_PREVIEW","preview",**half_fields(**scope))
    need(refused["error"] or refused["body"].get("status")=="no_repair","Unqualified source was previewed")
    unchanged(owner,leaf,"NEGATIVE_STATE",reg,first)
    return {"status":"unchanged","bound":source,"measure":q,"preview":refused}


def modify_native(owner,leaf,reg):
    vertex=int(reg["source_vertices"][0])
    obj=repr(reg["object_name"])
    fragment=(f"import bpy\nmesh=bpy.context.scene.objects[{obj}].data\nv=mesh.vertices[{vertex}]\n")
    old=float(BASE.gui_qa(owner,"EXTERNAL_CHANGE",fragment+"print(float(v.co.x))\nv.co.x += .0001\nmesh.update()\nbpy.context.view_layer.update()",leaf).strip())
    return fragment+f"v.co.x={old!r}\nmesh.update()\nbpy.context.view_layer.update()\nprint('restored')"


def guided_flow(client,owner,leaf,row,reg,first,name):
    source=bind(client,leaf,reg)
    scope={"scope_ref":source["scope_ref"],"target_id":GUIDE}
    full=ok(request(client,leaf,"DEFAULT_LIGHT_MEASURE","measure_sparse",**scope,**LIGHT),"measured")
    expected="insufficient_evidence" if name=="new_config" else "budget_insufficient"
    need(light(full)["status"]==expected and half(full) is None,"Old default light semantics changed")
    explicit=ok(request(client,leaf,"EXPLICIT_FULL_ONLY_MEASURE","measure_sparse",**scope,**LIGHT,
                        target_completion="full_only"),"measured")
    need(light(explicit)["status"]==expected and half(explicit) is None
         and not any(x["arguments"].get("stroke_mode")=="half" for x in actions(explicit,"preview")),
         "Explicit full-only offered a hidden partial preview")
    report=ok(request(client,leaf,"HALF_OPTION_MEASURE","measure_sparse",**scope,**LIGHT,
                      target_completion="allow_half"),"measured")
    option=half(report)
    need(option and option["status"]=="calculable" and "preview_light_half" in report["next_actions"],
         "No explicitly approved half option")
    again=ok(request(client,leaf,"HALF_OPTION_REPEAT","measure_sparse",**scope,**LIGHT,
                     target_completion="allow_half"),"measured")
    need(half(again)["projected_shape_key_coordinate_sha256"]==option["projected_shape_key_coordinate_sha256"],
         "Repeat read drifted or changed the stroke")
    unchanged(owner,leaf,"ALL_READS_STATE",reg,first)
    if name=="external_edit":
        restore=modify_native(owner,leaf,reg)
        changed=BASE.probe(owner,leaf,"EXTERNAL_STATE",reg["object_name"])
        need(changed["evaluated"]!=first["evaluated"],"External edit did not change the native source")
        attempted,_=follow(client,leaf,"STALE_MEASURED_ACTION",report,"preview_light_half")
        fail_closed(attempted,"external_edit")
        unchanged(owner,leaf,"EXTERNAL_REFUSAL_STATE",reg,changed)
        BASE.gui_qa(owner,"RESTORE_SOURCE",restore,leaf)
        unchanged(owner,leaf,"EXTERNAL_RESTORED_STATE",reg,first)
        return {"status":"superseded_preserved","receipt":attempted}
    sent,_=follow(client,leaf,"EXPLICIT_HALF_PREVIEW",report,"preview_light_half")
    draft=ok(sent,"previewed")
    preview=draft["preview_ref"]
    need(draft["strength"]=="light" and draft["stroke_mode"]=="half"
         and draft["shape_key_coordinate_sha256"]==option["projected_shape_key_coordinate_sha256"],
         "Real write did not match the approved light-only half prediction")
    actual=BASE.probe(owner,leaf,"REAL_HALF_STATE",reg["object_name"])
    need(actual["evaluated"]!=first["evaluated"],"A successful half stroke is geometrically empty")
    same=ok(request(client,leaf,"CURRENT_DRAFT_MEASURE","measure_sparse",**scope,**LIGHT,
                    target_completion="allow_half",preview_ref=preview),"measured")
    need(same["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"],"Same draft measurement did not match")
    stale=request(client,leaf,"WRONG_LIVE_PREVIEW","measure_sparse",**scope,**LIGHT,
                  target_completion="allow_half",preview_ref="local-refine-preview:foreign-029")
    need(stale["error"] and not actions(stale["body"],"preview"),"Another draft could be measured")
    need(BASE.probe(owner,leaf,"AFTER_READ_ACTIVE",reg["object_name"])==actual,"Reading active draft changed it")

    if name in {"penetration","unknown_contact"}:
        check=ok(request(client,leaf,"PHYSICAL_REVIEW","review",preview_ref=preview),"reviewed")
        physical=check["checks"]["contact_and_face_orientation"]
        expected_status="fail" if name=="penetration" else "unknown"
        need(physical["status"]==expected_status,"Injected physical refusal did not exercise the expected endpoint")
        denied=request(client,leaf,"DENIED_COMMIT","commit",**BASE.commit_request(draft,check,"negative-contact-029"))
        need(denied["error"] and no_new_file(leaf),"A required physical failure issued a save")
        reverted=ok(request(client,leaf,"ROLLBACK","revert",preview_ref=preview),"reverted")
        need(reverted["base_evaluated_geometry_exact"],"The failed physical draft could not be reverted exactly")
        unchanged(owner,leaf,"AFTER_PHYSICAL_ROLLBACK",reg,first)
        return {"status":"physical_"+expected_status,"review":check,"result":denied}

    overview=native_media(client,leaf,"FIRST_COMPLETE_VIEW",draft,"view_complete")
    need({"target_angle_before","target_angle_preview","portrait_before","portrait_preview"} <= set(overview["images"]),
         "The real complete view excluded local or overall before/current evidence")
    close=native_media(client,leaf,"FIRST_CLOSEUP",draft,"view_closeup") if row.get("closeup_enabled") else None
    reused=native_media(client,leaf,"REPEAT_CLOSEUP" if close else "REPEAT_COMPLETE_VIEW",draft,
                        "view_closeup" if close else "view_complete")
    original_view=close or overview
    need([p["sha256"] for p in reused["images"].values()]==[p["sha256"] for p in original_view["images"].values()],
         "A repeated same-identity view did not preserve exact pixels")
    check=ok(request(client,leaf,"PHYSICAL_REVIEW","review",preview_ref=preview),"reviewed")
    need(STD.face025.protection(check),"Light half physical endpoint protection failed")
    if name=="holdout":
        # Exercise the second authorized trial from the same original base.
        reverted=ok(request(client,leaf,"REVERT_FIRST","revert",preview_ref=preview),"reverted")
        need(reverted["base_evaluated_geometry_exact"],"First draft did not revert exactly")
        unchanged(owner,leaf,"NATIVE_AFTER_REVERT",reg,first)
        fresh=ok(request(client,leaf,"MEASURE_ORIGINAL_AGAIN","measure_sparse",**scope,**LIGHT,
                         target_completion="allow_half"),"measured")
        sent,_=follow(client,leaf,"EXPLICIT_SECOND_HALF",fresh,"preview_light_half")
        replacement=ok(sent,"previewed")
        need(replacement["preview_ref"]!=preview and all(draft[k]==replacement[k] for k in (
             "base_geometry_sha256","evaluated_geometry_sha256","shape_key_coordinate_sha256")),
             "The second draft compounded or changed the half stroke")
        invalid=request(client,leaf,"THIRD_TRIAL_REFUSED","preview",**half_fields(**scope,preview_ref=replacement["preview_ref"]))
        fail_closed(invalid,"attempt_limit")
        draft=replacement
        preview=draft["preview_ref"]
        overview=native_media(client,leaf,"SELECTED_COMPLETE_VIEW",draft,"view_complete")
        close=native_media(client,leaf,"SELECTED_CLOSEUP",draft,"view_closeup")
        check=ok(request(client,leaf,"REVIEW_SELECTED","review",preview_ref=preview),"reviewed")
        need(STD.face025.protection(check),"The second half cannot be safely saved")
        same=ok(request(client,leaf,"MEASURE_SELECTED","measure_sparse",**scope,**LIGHT,
                        target_completion="allow_half",preview_ref=preview),"measured")
    commit_action=check["next_actions"]["save_if_selected"]["arguments"]
    need(commit_action["preview_ref"]==preview and commit_action["review_ref"]==check["review_ref"], "Save action belongs to another draft")
    if name=="holdout":
        action=check["next_actions"]["save_if_selected"]
        client.rpc("tools/call",{"name":action["tool"],"arguments":action["arguments"]},discard=True)
        clock=read(client.folder/f"{client.sequence:03}_CLOCK.json")
        need(clock["client_response_deliberately_discarded"],"No actual lost-response control")
        put(leaf/"UNOBSERVED_SAVE.json",{"action":action,"clock":clock})
        query=request(client,leaf,"VERIFY_SAME_IDENTITY","verify_delivery",operation_id=commit_action["operation_id"])
        real=ok(query,"verified")
        saved=real["save_receipt"]
    else:
        committed,_=follow(client,leaf,"EXPLICIT_SAVE",check,"save_if_selected")
        saved=ok(committed,"saved")
        query,_=follow(client,leaf,"VERIFY_SAME_IDENTITY",saved,"verify_saved")
        real=ok(query,"verified")
    file=pin(Path(saved["path"]))
    need(file["sha256"]==saved["saved_sha256"],"Real save bytes differ from receipt")
    need(not real["save_reapplied"] and real["save_receipt"]["saved_sha256"]==file["sha256"],
         "Same operation identity rewrote or did not verify the actual file")
    put(leaf/"FIRST_INDEPENDENT_REOPEN.json",real)
    return {"status":"saved_verified","bound":source,"permissions":explicit,"candidate_prediction":report,
            "preview":draft,"current":same,"view":overview,"closeup":close,"review":check,
            "delivery":file,"save_receipt":saved,"reopen":pin(leaf/"FIRST_INDEPENDENT_REOPEN.json"),
            "operation_id":saved["operation_id"]}


def lane(dst,name,row,side,source,gui,support,obstruction):
    leaf=dst/name
    t0=now()
    rec={"name":name,"arm":side,"status":"failed"}
    owner=None
    row=arm({**row,"arm":side,"strict_only":name=="strict"},"repair_sparse")
    if obstruction:
        row["closeup_enabled"]=False
    try:
        owner=STD.boot(leaf,row,source,support,gui)
        reg=read(checked(row["registration"]))
        REPAIR.prepare_owner(owner,leaf,reg["object_name"])
        if obstruction:
            BASE.gui_qa(owner,"PHYSICAL_CONTROL_FIXTURE",obstruction.read_text(encoding="utf8"),leaf)
        cfg=configure(leaf,owner,row,source,support)
        before=BASE.probe(owner,leaf,"NATIVE_BEFORE",reg["object_name"])
        with REPAIR.r1.client(leaf/"ordinary",cfg,source["identity"]) as client:
            put(leaf/"TOOLS.json",client.rpc("tools/list",{}))
            if side=="A":
                body=baseline_flow(client,owner,leaf,reg,before,name)
            elif name in {"strict","no_target","conflict","normal"}:
                body=control_flow(client,owner,leaf,row,reg,before,name)
            else:
                body=guided_flow(client,owner,leaf,row,reg,before,name)
        put(leaf/"STAGE.json",body)
        rec["stage"]=pin(leaf/"STAGE.json")
        rec["gui_close"]=REPAIR.r1.closed_owner(owner)
        owner=None
        rec["status"]=body["status"]
        if body["status"]=="saved_verified":
            first=read(checked(body["reopen"]))
            need(first["verification"]["process"]["pid"]!=rec["gui_close"]["pid"] and
                 first["verification"]["process"]["process_reaped"] and
                 first["verification"]["process"]["exit_code"]==0, "Saved readback shared original process")
            with REPAIR.r1.client(leaf/"ordinary_reopen",cfg,source["identity"]) as client:
                returned=ok(request(client,leaf,"POST_CLOSE_SAME_OPERATION","verify_delivery",
                           operation_id=body["operation_id"]),"verified")
                need(returned["save_receipt"]==first["save_receipt"] and
                     not returned["save_reapplied"] and pin(Path(body["delivery"]["path"]))==body["delivery"],
                     "Confirming the same operation duplicated or altered the saved file")
            rec.update(delivery=body["delivery"],reopen=body["reopen"])
    except Exception:
        rec["error"]=traceback.format_exc()
        print(rec["error"],flush=True)
    finally:
        if owner is not None:
            try:
                rec["gui_close"]=REPAIR.r1.closed_owner(owner)
            except Exception:
                rec.update(status="cleanup_failed",cleanup_error=traceback.format_exc())
        rec["wall_ns"]=now()-t0
        put(leaf/"RESULT.json",rec)
        print(side,name,rec["status"],round(rec["wall_ns"]/1e9,3),flush=True)
    return rec


def execute(side,generation,names):
    source=select(side).product()
    plan=ROOT/"intake/FROZEN.json"
    frozen=read(plan)
    product={"commit":source["commit"],"source_sha256":source["identity"]["source_sha256"]}
    need(product==frozen["products"][side],"Frozen ordinary native source drift")
    parent=ROOT/"engineering"/generation
    parent.mkdir(parents=True,exist_ok=False)
    rows={k:read(checked(frozen["case_rows"]["holdout" if k in {"strict","penetration","unknown_contact"} else k]))
          for k in names}
    gui=BASE.load_owner()
    gui.ASSET_SHAS={row["asset"]["sha256"]:name for name,row in rows.items()}
    support=gui.prepare()
    outcomes=[]
    for name,row in rows.items():
        obstruction=(ROOT/"physical_controls_001"/(name+".py")) if name in {"penetration","unknown_contact"} else None
        if obstruction:
            receipt=read(ROOT/"physical_controls_001/FROZEN.json")
            need(pin(obstruction)==receipt["generated"][name],"Physical control script changed")
        outcome=lane(parent,name,row,side,source,gui,support,obstruction)
        outcomes.append(outcome)
        if "gui_close" not in outcome or outcome["status"]=="cleanup_failed":
            break
    put(parent/"RESULT.json",{"arm":side,"product":product,"lanes":outcomes,"plan":pin(plan),"model_sessions":0})


if __name__=="__main__":
    cli=argparse.ArgumentParser(__doc__)
    cli.add_argument("--arm",choices=("A","B"),required=True)
    cli.add_argument("--generation",required=True)
    cli.add_argument("--cases",choices=CASES,nargs="+",required=True)
    args=cli.parse_args()
    execute(args.arm,args.generation,args.cases)
