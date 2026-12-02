"""Qualify the actual App transport and run up to two independent model reads."""
from __future__ import annotations

import argparse
from pathlib import Path
import traceback
from unittest.mock import patch

import run032 as run
import live032 as live
import formal030 as scaffold

ROOT, TOOL = run.ROOT, run.SERVICE.TOOL
BASE, REPAIR, SERVICE = run.BASE,run.REPAIR,run.SERVICE
read,put,pin,need,checked,now=run.read,run.put,run.pin,run.need,run.checked,run.now
legacy = scaffold.prior


def destination(generation):
    need(generation.isascii() and generation.replace("_","").isalnum(),"Private generation name is invalid")
    out=ROOT/"runtime"/generation
    out.mkdir(parents=True,exist_ok=False)
    return out


def action(row,op,**args):
    return {"server":SERVICE.SERVER,"tool":TOOL,"args":{"session_id":row["session"],"op":op,**args}}


def route(leaf,work,owner,row,source,config,tools):
    ledger=SERVICE.SETUP.new(leaf/"BUDGET.sqlite",row["id"],SERVICE.SETUP.CAP)
    directory=leaf/"service_wire"
    directory.mkdir()
    location=leaf/"SERVICE_WIRE.json"
    put(location,{"server":SERVICE.SERVER,"root":str(directory),"ledger":str(ledger),"cwd":str(run.SOURCE),
                  "downstream":[str(SERVICE.PYTHON),"-B","-X","utf8","-m","human_eye_plugin.production_server",
                                "--config",str(config)],
                  "environment":{key:"1" for key in ("OMP_NUM_THREADS","MKL_NUM_THREADS",
                                                     "OPENBLAS_NUM_THREADS","NUMEXPR_NUM_THREADS")}})
    binding=leaf/"LAUNCH_BINDING.json"
    put(binding,{"routes":{SERVICE.SERVER:SERVICE.PREVIOUS.command(work,location,tools)},
                 "ordinary":source,"scope":str(owner.workspace),"config":pin(config)})
    return binding,ledger


def configure(leaf,work,owner,row,source,unused):
    reg=read(checked(row["registration"]))
    REPAIR.prepare_owner(owner,leaf,reg["object_name"])
    if row.get("history"):
        original=read(run.OLD.config(leaf,owner,row,source,configure.support))
        editor=original["local_refine"]
        editor.pop("reopen",None)
        editor.update(center_permission=row["center_permission"],historical_transition=row["history"])
        cfg=leaf/"LIVE_HISTORICAL_REVIEW_032.json"
        put(cfg,original)
        context={"session_id":row["session"],"preview_ref":"current"}
        selected_data={"history":row["history"]}
        allowed=(TOOL,)
        with REPAIR.r1.client(leaf/"initial_ordinary",cfg,source["identity"]) as client:
            put(leaf/"PRODUCTION_TOOL_LIST.json",client.rpc("tools/list",{}))
    else:
        cfg=run.configure(leaf,owner,row,source,configure.support)
        with REPAIR.r1.client(leaf/"initial_ordinary",cfg,source["identity"]) as client:
            put(leaf/"PRODUCTION_TOOL_LIST.json",client.rpc("tools/list",{}))
            selected_data=live.medium(client,leaf,row,reg)
        context={"session_id":row["session"],**live.parameters(selected_data,row)}
        allowed=legacy.TOOLS
    snapshot=BASE.probe(owner,leaf,"START_NATIVE",reg["object_name"])
    put(leaf/"REGISTERED_SELECTED.json",{"selected":selected_data,"context":context,"native":snapshot})
    legacy.base.OBSERVATIONS[leaf]=owner,reg["object_name"],snapshot
    return route(leaf,work,owner,row,source,cfg,allowed)


def turn(app,thread,leaf,number,prompt,deadline,allowed):
    context=read(leaf/"REGISTERED_SELECTED.json")["context"]
    called="\n\n本会话已登记引用 " + "，".join(str(k)+"="+str(v) for k,v in context.items())+"。"
    return legacy.turn(app,thread,leaf,number,prompt+called,deadline,allowed)


def setup(rows,source):
    gui,support,spec=SERVICE.app_setup([row["asset"] for row in rows],source,raw=True)
    SERVICE.APP.configure,SERVICE.APP.run=configure,turn
    configure.support=support
    return gui,support,spec


def typed_action(row,packet,name):
    request=packet["next_actions"][name]
    need(request["tool"]==TOOL and request["arguments"]["session_id"]==row["session"],
         "Offered action no longer belongs to this draft")
    return {"server":SERVICE.SERVER,"tool":TOOL,"args":request["arguments"]}


def probes(leaf,row):
    context=read(leaf/"REGISTERED_SELECTED.json")["context"]
    if row.get("history"):
        yield action(row,"view_preview",preview_ref="current",view_set="complete")
        legacy.response(leaf,1,"preview_view")
        yield action(row,"review",preview_ref="current",detection_detail="points")
        legacy.response(leaf,2,"reviewed")
        legacy.base.end_native(leaf)
        return
    arguments={k:v for k,v in context.items() if k!="session_id"}
    offset=0
    if row["case"]=="face":
        yield action(row,"measure_transition",**arguments,completion="every_inner_half")
        strict=legacy.response(leaf,1,"measured")
        need("preview_transition" not in strict.get("next_actions",{}),"Strict request unexpectedly got a trial")
        yield action(row,"preview_transition",**arguments,completion="every_inner_half")
        denial=legacy.response(leaf,2,"no_repair")
        need(denial["wrote_shape_key"] is False,"Strict impossible plan mutated the draft")
        offset=2
    yield action(row,"measure_transition",**arguments,completion="center_and_transition")
    measured=legacy.response(leaf,offset+1,"measured")
    yield typed_action(row,measured,"preview_transition")
    draft=legacy.response(leaf,offset+2,"previewed")
    live.check_detected(draft)
    for view in row["view_sets"]:
        yield action(row,"view_preview",preview_ref=draft["preview_ref"],view_set=view)
    yield action(row,"review",preview_ref=draft["preview_ref"],detection_detail="points")
    yield action(row,"revert",preview_ref=draft["preview_ref"])
    legacy.base.end_native(leaf)


def image_receipt(leaf,index,view,before,actual,output=None):
    wire=legacy.read_action(leaf,index)["reply"]
    result=legacy.publication(wire,(output or leaf)/("APP_"+view))
    body=result["body"]
    need(body["base_geometry_sha256"]==before and body["evaluated_geometry_sha256"]==actual,
         "Actual App saw another geometrical state")
    return result


def qualify_one(leaf,row,outcome,grade=None,output=None):
    need(outcome["status"]=="pass" and outcome["observed_turn_submissions"]==0
         and not SERVICE.unusable(outcome),"No-model App did not finish under known custody")
    tool_catalog=read(checked(outcome["opened"]["catalog"]))
    true_catalog={item["name"]:item for item in read(leaf/"PRODUCTION_TOOL_LIST.json")["tools"]}
    keys=tool_catalog[SERVICE.SERVER]
    expected=set((TOOL,) if row.get("history") else legacy.TOOLS)
    need(set(keys)==expected and all(all(keys[key][f]==true_catalog[key][f]
            for f in ("name","description","inputSchema")) for key in keys),
         "Visible MCP and ordinary production tools are not the same")
    capture=read(leaf/"NATIVE_STATE_PROOF.json")
    need(capture["unchanged"] and not capture["deliveries"],"No-model App trial wrote or failed to restore")
    if row.get("history"):
        need(set(keys[TOOL]["inputSchema"]["properties"]["op"]["enum"])=={"view_preview","review","measure"},
             "Independent reviewer acquired edit operations")
        record=legacy.response(leaf,2,"reviewed")
        detect=record["transition_detection"]
        frozen=row["history"]
        pictures=image_receipt(leaf,1,"complete",row["center_permission"]["selected_geometry_sha256"],
                               frozen["evaluated_geometry_sha256"],output)
        binding=detect["binding"]
        need(binding["historical_trial"]=={**frozen,"is_current_live_draft":False}
             and binding["phase"]=="historical_trial_not_live_activation" and detect["writes"]==0,
             "Historical read did not authenticate the prior actual preview")
        views={"complete":pictures}
    else:
        offset=2 if row["case"]=="face" else 0
        draft=legacy.response(leaf,offset+2,"previewed")
        detected=live.check_detected(draft)
        need(detected["binding"]["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"]
             and detected["coordinate_checks"]["status"]=="pass","First App trial did not disclose protection")
        views={view:image_receipt(leaf,index,view,draft["comparison_before_geometry_sha256"],
                                 draft["evaluated_geometry_sha256"])
               for index,view in enumerate(row["view_sets"],offset+3)}
        need(all({role:p["sha256"] for role,p in photo["images"].items()}==grade["view_hashes"][view]
                 for view,photo in views.items()),"Actual App PNGs differ from the real ordinary trial")
    return {"status":"pass","views":views,"receipt":pin(leaf/"RESULT.json"),
            "catalog":outcome["opened"]["catalog"],"native_state":pin(leaf/"NATIVE_STATE_PROOF.json")}


def qualification(generation,engine):
    science=read(engine)
    source=run.select("B").product()
    rows=[run.row(name) for name in run.CASES if science["cases"].get(name,{}).get("status")=="pass"]
    need(rows and science["controls_pass"] and science["candidate"]==run.product_pin("B"),
         "No ordinary cases with their required scope and protection controls")
    started=now()
    root=destination(generation)
    guide,support,spec=setup(rows,source)
    statuses={}
    for row in rows:
        leaf=root/row["case"]
        outcome=SERVICE.app_attempt(leaf,row,spec,guide,support,probes(leaf,row))
        try:
            statuses[row["case"]]=qualify_one(leaf,row,outcome,science["cases"][row["case"]])
        except Exception:
            statuses[row["case"]]={"status":"failed","failure":traceback.format_exc(),"receipt":pin(leaf/"RESULT.json")}
        if SERVICE.unusable(outcome):
            break
    put(root/"RESULT.json",{"candidate":run.product_pin("B"),"engine":pin(engine),
                            "results":statuses,"wall_ns":now()-started})


def editor(generation,preflight):
    source=run.select("B").product()
    gate=read(preflight)
    verdict=gate["results"]["face"]
    current=ROOT/"ENGINEERING_RESULT_002.json"
    confirmed=read(current)
    initial=read(checked(gate["engine"]))
    need(verdict["status"]=="pass" and gate["candidate"]==run.product_pin("B"),
         "Face editor has no actual-draft zero-model qualification")
    need(confirmed["controls_pass"] and confirmed["candidate"]==initial["candidate"]
         and confirmed["cases"]["face"]["view_hashes"]==initial["cases"]["face"]["view_hashes"]
         and confirmed["cases"]["face"]["status"]=="pass","Independent same-data outside-motion proof is incomplete")
    root=destination(generation)
    put(root.parent/"EDITOR_CLAIM.json",{"preflight":pin(preflight),"authority":pin(run.AUTHORITY),
                                         "actual_protection_evidence":pin(current),"generation":str(root)})
    row=run.row("face")
    gui,support,spec=setup([row],source)
    leaf=root/"face"
    result=SERVICE.app_attempt(leaf,row,{**spec,"catalogs":{"B":verdict["catalog"]}},gui,support)
    if not SERVICE.unusable(result):
        try:
            final=run.OLD.verify_saved(leaf,row,result,source)
        except Exception:
            final={"status":"verification_failed","failure":traceback.format_exc()}
        put(leaf/"ACTUAL_DELIVERY.json",final)
    put(root/"RESULT.json",{"slot":pin(leaf/"RESULT.json"),"candidate":run.product_pin("B"),
                            "model_sessions":result["observed_turn_submissions"],
                            "custody_unknown":SERVICE.unusable(result)})


def historical_input(leaf, selected, preview, view):
    root=(leaf/"delivery/.local_refine_views").resolve(strict=True)
    work=view["body"]["work"]
    identity=work["worker"]["snapshot_sha256"]
    candidates=[p for p in root.rglob("render_snapshot.blend") if pin(p)["sha256"]==identity]
    need(len(candidates)==1,"Current native render receipt does not identify exactly one actual trial snapshot")
    trial=candidates[0]
    old=trial.parent.parent/"before/render_snapshot.blend"
    need(old.is_file() and root in old.parents and old!=trial and
         view["body"]["evaluated_geometry_sha256"]==preview["evaluated_geometry_sha256"] and
         view["body"]["base_geometry_sha256"]==selected["evaluated_geometry_sha256"] and
         view["body"]["preview_ref"]==preview["preview_ref"],"Archive is not the two owned endpoints of this draft")
    return {"asset":pin(trial),"before":pin(old),
            "history":{"selected_preview_ref":selected["preview_ref"],"preview_ref":preview["preview_ref"],
                       "evaluated_geometry_sha256":preview["evaluated_geometry_sha256"]},
            "selected_geometry_sha256":selected["evaluated_geometry_sha256"],
            "camera":view["body"]["camera_registration_sha256"],"appearance":view["body"]["render_appearance_sha256"],
            "publisher":{role:picture["sha256"] for role,picture in view["images"].items()}}


def history_from_engineering(leaf):
    saved=read(leaf/"STAGE.json")
    need(read(leaf/"RESULT.json")["status"]=="saved_verified","No qualified actual engineering endpoint")
    return historical_input(leaf,saved["source_medium"],saved["preview"],saved["views"]["complete"])


def history_row(archive):
    row=run.row("face")
    row.pop("limits")
    row.pop("goal")
    row.update(id="face_review",asset=archive["asset"],before=archive["before"],history=archive["history"],
               visual=row["regional_visual"],session=run.ARCHIVE_SESSION,prompt=run.REVIEW_PROMPT)
    need(row["center_permission"]["selected_geometry_sha256"]==archive["selected_geometry_sha256"],
         "Historical selected geometry has no current 032 permission binding")
    return row


def qualify_history(generation, archive):
    row=history_row(archive)
    source=run.select("B").product()
    root=destination(generation)
    put(root/"HISTORICAL_INPUTS.json",archive)
    guide,support,spec=setup([row],source)
    leaf=root/"face"
    outcome=SERVICE.app_attempt(leaf,row,spec,guide,support,probes(leaf,row))
    try:
        proof=qualify_one(leaf,row,outcome)
        verify_history_photos(proof,archive)
    except Exception:
        proof={"status":"failed","failure":traceback.format_exc(),"receipt":pin(leaf/"RESULT.json")}
    put(root/"RESULT.json",{"proof":proof,"history":pin(root/"HISTORICAL_INPUTS.json"),
                            "candidate":run.product_pin("B")})
    return proof


def verify_history_photos(proof,archive):
    photo=proof["views"]["complete"]
    need(photo["body"]["camera_registration_sha256"]==archive["camera"]
         and photo["body"]["render_appearance_sha256"]==archive["appearance"]
         and {role:item["sha256"] for role,item in photo["images"].items()}==archive["publisher"],
         "Archive renders or camera metadata do not depict the actual trial")


def reconcile_history(generation,old_root):
    run.select("B")
    recorded=read(old_root/"RESULT.json")
    need(recorded["candidate"]==run.product_pin("B") and recorded["proof"]["status"]=="failed",
         "No previous read-only proof to reconcile")
    history=read(checked(recorded["history"]))
    output=destination(generation)
    leaf=old_root/"face"
    proof=qualify_one(leaf,history_row(history),read(leaf/"RESULT.json"),output=output)
    verify_history_photos(proof,history)
    put(output/"RESULT.json",{"proof":proof,"history":recorded["history"],
                              "candidate":run.product_pin("B"),"original_result":pin(old_root/"RESULT.json"),
                              "replayed_actual_client":False,"new_model_turns":0})


def audit(generation,slot):
    run.select("B")
    receipt=read(slot)
    output=destination(generation)
    leaf=slot.parent
    if receipt["observed_turn_submissions"]!=1:
        put(output/"AUDIT.json",{"slot":pin(slot),"status":"no_confirmed_model_turn"})
        return
    turn_record,=(read(checked(pinref)) for pinref in receipt["turns"])
    with patch.object(legacy.base.audit023,"responses",legacy.base.relay), patch.object(
            SERVICE,"role_frames",legacy.publication):
        details=legacy.base.audit023.audit_slot(slot,output/"face")
    details["calls"]=legacy.base.actions(leaf,receipt,turn_record)
    details["settled_usage"]=legacy.prev.last_turn_usage(leaf,receipt,turn_record)
    details["cost"]=legacy.prev.costs(leaf,receipt,turn_record,details)
    drafts=[call for call in details["calls"] if call["op"]=="preview_transition" and call["status"]=="previewed"]
    active=read(leaf/"REGISTERED_SELECTED.json")
    if len(drafts)==1:
        draft=drafts[0]["body"]
        details["actual_trial"]=draft
        view_instances=[x for x in details["actual_calls"] if x.get("view_set")=="complete"
                        and x["arguments"]["preview_ref"]==draft["preview_ref"] and
                        x.get("model_evidence_ms") is not None]
        if view_instances:
            raw_rows=legacy.base.relay(leaf,read(checked(receipt["budget"])),receipt["app_close"])
            for call in raw_rows:
                if (call["args"].get("op")=="view_preview" and call["args"].get("preview_ref")==draft["preview_ref"]
                        and call["provider_reply"] and not call["provider_reply"]["isError"]):
                    reply=run.OLD.body(call["provider_reply"])
                    if reply["view_set"]=="complete" and reply["work"]["worker"] is not None:
                        bundle=legacy.publication(call["provider_reply"],output/"editor_complete",draft["preview_ref"])
                        if not any({n:v["sha256"] for n,v in x["pictures"].items()}==
                                   {n:v["sha256"] for n,v in bundle["images"].items()} for x in view_instances):
                            continue
                        archive=historical_input(leaf,active["selected"]["preview"],draft,bundle)
                        put(output/"MODEL_HISTORY.json",archive)
                        break
    put(output/"AUDIT.json",{"slot":pin(slot),"status":"pass","details":details,
                            "same_model_history":pin(output/"MODEL_HISTORY.json")
                            if (output/"MODEL_HISTORY.json").exists() else None})


def reviewer(generation,preflight):
    source=run.select("B").product()
    prepared=read(preflight)
    prior=prepared["proof"]
    history=read(checked(prepared["history"]))
    need(prior["status"]=="pass" and prepared["candidate"]==run.product_pin("B")
         and "runtime" in checked(prepared["history"]).parts,
         "Independent second turn needs already qualified same-draft historical review")
    root=destination(generation)
    put(root.parent/"REVIEWER_CLAIM.json",{"preflight":pin(preflight),"authority":pin(run.AUTHORITY),
                                         "generation":str(root)})
    row=history_row(history)
    gui,support,spec=setup([row],source)
    leaf=root/"face"
    result=SERVICE.app_attempt(leaf,row,{**spec,"catalogs":{"B":prior["catalog"]}},gui,support)
    put(root/"RESULT.json",{"model_sessions":result["observed_turn_submissions"],"slot":pin(leaf/"RESULT.json"),
                            "history":prepared["history"],"custody_unknown":SERVICE.unusable(result)})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=("qualify","editor","history-engineering","history-model","reconcile-history",
                                     "reviewer","audit"))
    cli.add_argument("artifact",type=Path)
    cli.add_argument("--generation",required=True)
    args=cli.parse_args()
    if args.mode=="qualify":
        qualification(args.generation,args.artifact)
    elif args.mode=="editor":
        editor(args.generation,args.artifact)
    elif args.mode=="history-engineering":
        qualify_history(args.generation,history_from_engineering(args.artifact))
    elif args.mode=="history-model":
        need(args.artifact.name=="MODEL_HISTORY.json","Use the bound editor model snapshot")
        qualify_history(args.generation,read(args.artifact))
    elif args.mode=="reconcile-history":
        reconcile_history(args.generation,args.artifact)
    elif args.mode=="reviewer":
        reviewer(args.generation,args.artifact)
    else:
        audit(args.generation,args.artifact)
