"""Test explicit visual choice and three-state saved files via ordinary stdio."""
from __future__ import annotations

import argparse
from pathlib import Path
import traceback

import run031 as run
import baseline030 as before
import live030 as prior

TOOL, ROOT, SESSION = run.SERVICE.TOOL, run.ROOT, run.SESSION
BASE, REPAIR, STD = run.BASE, run.REPAIR, run.STD
checked, need, now, pin, put, read = run.checked, run.need, run.now, run.pin, run.put, run.read
ROLES = {
    "complete": {"front_before","front_preview","target_angle_before","target_angle_preview",
                 "portrait_before","portrait_preview"},
    "closeup": {"closeup_before","closeup_preview"},
}


def call(client, leaf, tag, args):
    return before.call(client, leaf, tag, args, tool=TOOL)


def ask(client, leaf, tag, op, **args):
    return call(client, leaf, tag, {"session_id":SESSION,"op":op,**args})


def ok(pair, status):
    return before.good(pair, status)


def from_action(response, key, op):
    action = response["next_actions"][key]
    need(action["tool"] == TOOL and action["arguments"]["session_id"] == SESSION
         and action["arguments"]["op"] == op, "Returned action escaped the normal tool or session")
    return action["arguments"]


def ordinary_medium(client, leaf, row, reg):
    before.SESSION = SESSION
    active = before.ordinary_medium(client, leaf, reg)
    expected=row["expected"]["accepted_preview"]
    need(all(active["preview"][key] == value for key,value in expected.items()),
         "Selected medium differs from the previously accepted native draft")
    return active


def start_draft(client, leaf, row, reg):
    active=ordinary_medium(client, leaf, row, reg)
    bound={"scope_ref":active["scope"]["scope_ref"],"preview_ref":active["preview"]["preview_ref"]}
    result=ok(ask(client, leaf, "PERIPHERY_MEASURE", "measure_periphery",
                  **bound, permission_id=row["permission"]["permission_id"]), "measured")
    need(result["periphery"]["status"]=="proposed", "Historical regional trial is no longer calculable")
    draft=ok(call(client, leaf, "REGIONAL_PREVIEW", from_action(result,"preview_periphery","preview_periphery")),
             "previewed")
    frozen=row["expected"]["final_digests"]
    need(draft["evaluated_geometry_sha256"]==frozen["evaluated_geometry_sha256"]
         and draft["shape_key_coordinate_sha256"]==frozen["shape_key_coordinate_sha256"]
         and draft["comparison_before_geometry_sha256"]==active["preview"]["evaluated_geometry_sha256"]
         and draft["contact_incremental"]["status"]==draft["contact_cumulative"]["status"]=="pass",
         "Real trial geometry, selected basis or physical review changed")
    return active,draft


def publication(leaf, label, pair, draft, view, row):
    result=ok(pair,"preview_view")
    proof=STD.previous.publication(pair[1],leaf/label,draft["preview_ref"])
    need(set(proof["images"])==ROLES[view] and result["view_set"]==view and
         result["base_geometry_sha256"]==draft["comparison_before_geometry_sha256"] and
         result["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"],
         "Current PNG packet does not describe the two actual endpoints")
    expected=read(checked(row["expected"]["previous_images"][view]))
    for role,image in proof["images"].items():
        need(pin(checked(image["file"]))==image["file"] and image["camera"]==expected["images"][role]["camera"],
             "Native PNG bytes or camera differ from the frozen registered view")
    sampling=result.get("closeup_sampling" if view=="closeup" else "regional_sampling")
    need(sampling and any(m["before"]["native_source_ray"]==m["preview"]["native_source_ray"]=="same_open_triangle"
                          for m in sampling["marks"]), "No current open-triangle image sampling receipt")
    put(leaf/(label+".json"),proof)
    return proof


def photographed(client, leaf, label, draft, view, row, action=None):
    args=action or {"session_id":SESSION,"op":"view_preview","preview_ref":draft["preview_ref"],"view_set":view}
    need(args.get("preview_ref")==draft["preview_ref"] and args.get("view_set")==view,
         "Returned view request does not point to the missing pictures")
    return publication(leaf,label,call(client,leaf,label+"_WIRE",args),draft,view,row)


def proof_no_write(leaf):
    need(not list((leaf/"delivery").glob("lift-*.blend"))
         and not list((leaf/"delivery").glob("lift-*.json")), "An unselected or unqualified draft was written")


def pending(client, leaf, tag, arguments, missing):
    body, reply=pair=call(client,leaf,tag,arguments)
    ok(pair,"awaiting_visual_review")
    need(body.get("saved") is False and body["preview_ref"]==arguments["preview_ref"]
         and len(reply["content"])==1,"Pending saving did not state that no delivery was written")
    proof_no_write(leaf)
    actions={view:from_action(body,"view_"+view,"view_preview") for view in missing}
    for view in ROLES.keys()-set(missing):
        need("view_"+view not in body["next_actions"], "Gate requested already delivered pictures again")
    return actions


def commit_args(draft, review, operation):
    return {"session_id":SESSION,"op":"commit",**BASE.commit_request(draft,review,operation)}


def flow(client, leaf, owner, row, reg, variant):
    name=row["case"]
    if variant=="legacy":
        active=ordinary_medium(client,leaf,row,reg)
        draft=active["preview"]
        reviewed=ok(ask(client,leaf,"LEGACY_REVIEW","review",preview_ref=draft["preview_ref"]),"reviewed")
        need(STD.face025.protection(reviewed),"Ordinary medium physical review failed")
        operation="ordinary-single-key-031"
        saved=ok(call(client,leaf,"LEGACY_SAVE_WITHOUT_IMAGES",commit_args(draft,reviewed,operation)),"saved")
        need("last_stroke" not in saved,"Review setting changed ordinary unrelated single-key delivery")
        return {"status":"saved","preview":draft,"operation_id":operation,"save":saved,"views":{}}
    active,draft=start_draft(client,leaf,row,reg)
    reviewed=ok(ask(client,leaf,"REGIONAL_REVIEW","review",preview_ref=draft["preview_ref"]),"reviewed")
    need(STD.face025.protection(reviewed),"Real regional safety review failed")
    operation="regional-"+name+"-"+variant+"-031"
    arguments=commit_args(draft,reviewed,operation)
    views={}
    if name=="richie":
        views["complete"]=photographed(client,leaf,"COMPLETE",draft,"complete",row)
    missing=[view for view in row["required_views"] if view not in views]
    actions=pending(client,leaf,"DIRECT_COMMIT_WITHOUT_REQUIRED_PHOTOS",arguments,missing)
    # A different or stale preview is a real ordinary read failure. It must not mark photos delivered.
    wrong=ask(client,leaf,"MISMATCHED_IMAGE_LOOKUP","view_preview",preview_ref=active["preview"]["preview_ref"],
              view_set=missing[0])
    prior.refused(wrong,"preview_reference_expired")
    repeated=pending(client,leaf,"PENDING_AFTER_FAILED_VIEW",arguments,missing)
    need(repeated==actions,"Failed or different-source photo unexpectedly changed gate evidence")
    for view,action in actions.items():
        label="COMPLETE" if view=="complete" else "CLOSEUP"
        views[view]=photographed(client,leaf,label,draft,view,row,action=action)
    proof_no_write(leaf)
    emphasize=missing[-1]
    reused=photographed(client,leaf,"REPEAT_VIEW",draft,emphasize,row)
    fresh=views[emphasize]
    need({k:v["sha256"] for k,v in reused["images"].items()}==
         {k:v["sha256"] for k,v in fresh["images"].items()} and
         reused["body"]["work"]["preview_renders_this_request"]==0 and
         reused["body"]["work"]["baseline_renders_this_request"]==0,
         "Repeated ordinary view re-rendered or returned different pixels")
    native=BASE.probe(owner,leaf,"LIVE_DRAFT_BEFORE_SELECTION",reg["object_name"])
    if variant=="external":
        prior.externally_edit(owner,leaf,reg)
        changed=BASE.probe(owner,leaf,"EXTERNAL_CHANGE",reg["object_name"])
        need(changed!=native,"Controlled external edit was empty")
        prior.refused(call(client,leaf,"COMMIT_AFTER_EXTERNAL_EDIT",arguments),"external_edit")
        need(BASE.probe(owner,leaf,"EXTERNAL_EDIT_RETAINED",reg["object_name"])==changed,
             "Rejected save rewrote the independently edited native scene")
        proof_no_write(leaf)
        return {"status":"external_edit_refused","preview":draft}
    if variant=="revert":
        restored=ok(ask(client,leaf,"EXPLICIT_REVERT","revert",preview_ref=draft["preview_ref"]),"reverted")
        prior.refused(call(client,leaf,"STALE_AFTER_REVERT",arguments),"preview_reference_expired")
        need(restored["restored_selected_preview_ref"]==active["preview"]["preview_ref"] and
             restored["shape_key_coordinate_sha256"]==active["preview"]["shape_key_coordinate_sha256"],
             "A stale pictured draft survived native rollback")
        proof_no_write(leaf)
        return {"status":"reverted_stale_save_refused","preview":draft,"restored":restored}
    put(leaf/"RESAVE_EXACT.json",arguments)
    if name=="face":
        client.rpc("tools/call",{"name":TOOL,"arguments":arguments}, discard=True)
        clock=read(client.folder/f"{client.sequence:03}_CLOCK.json")
        need(clock["client_response_deliberately_discarded"],"The first actual save reply was not lost deliberately")
        put(leaf/"DROPPED_REPLY.json",{"arguments":arguments,"clock":clock})
        saved=None
    else:
        saved=ok(call(client,leaf,"EXPLICIT_RESELECT_AFTER_IMAGES",arguments),"saved")
    need(BASE.probe(owner,leaf,"LIVE_DRAFT_AFTER_SAVE",reg["object_name"])==native,
         "Transforming the saved copy modified the live retained keys or coordinates")
    return {"status":"saved","operation_id":operation,"preview":draft,"review":reviewed,
            "source_medium":active["preview"],"save":saved,"views":views}


def verify(client, leaf, stage, owner_pid, name, variant):
    returned=ok(ask(client,leaf,"PRODUCT_VERIFY_REOPEN","verify_delivery",
                   operation_id=stage["operation_id"]),"verified")
    saved=returned["save_receipt"]
    native,process=(returned["verification"][k] for k in ("readback","process"))
    expected=stage["preview"]
    need(saved==prior.native_save_receipt(stage["save"]) and returned["verified"] and
         returned["save_reapplied"] is False and not returned["verification_cache_hit"] and
         saved["saved_sha256"]==pin(Path(saved["path"]))["sha256"] and
         native["pid"]==process["pid"]!=owner_pid and process["process_reaped"] and
         process["private_profile_removed"] and all(native["checks"].values()) and
         native["evaluated_geometry_sha256"]==expected["evaluated_geometry_sha256"] and
         native["shape_key_coordinate_sha256"]==expected["shape_key_coordinate_sha256"] and
         native["base_geometry_sha256_from_zero_weight"]==expected["base_geometry_sha256"],
         "Independent ordinary verification and owned process or file mismatch")
    if variant!="legacy":
        keys=saved["last_stroke"]
        need(keys["accepted_layer"]!=keys["stroke_layer"] and
             keys["accepted_shape_key_coordinate_sha256"]==stage["source_medium"]["shape_key_coordinate_sha256"],
             "Saved file does not distinguish the two real drafts")
    put(leaf/"PRODUCT_REOPEN.json", returned)
    return pin(leaf/"PRODUCT_REOPEN.json")


def experiment(root, name, variant, gui, support, source):
    began=now()
    leaf=root/(name if variant=="positive" else name+"_"+variant)
    row=run.row(name)
    owner=None
    result={"case":name,"variant":variant,"status":"failed"}
    try:
        owner=STD.boot(leaf,row,source,support,gui)
        reg=read(checked(row["registration"]))
        REPAIR.prepare_owner(owner,leaf,reg["object_name"])
        cfg=run.configure(leaf,owner,row,source,support)
        with REPAIR.r1.client(leaf/"ordinary",cfg,source["identity"]) as client:
            put(leaf/"TOOLS.json",client.rpc("tools/list",{}))
            stage=flow(client,leaf,owner,row,reg,variant)
        if stage["status"]=="saved" and stage["save"] is None:
            files=list((leaf/"delivery").glob("*.blend"))
            need(len(files)==1,"Lost ack did not write exactly one owned delivery")
            pinned=pin(files[0])
            modified=files[0].stat().st_mtime_ns
            views={item.relative_to(leaf).as_posix():pin(item)["sha256"] for item in
                   (leaf/"delivery/.local_refine_views").rglob("*.png")}
            with REPAIR.r1.client(leaf/"fresh_retry",cfg,source["identity"]) as retry:
                saved=ok(call(retry,leaf,"RECOVER_SAME_SAVED_OPERATION",read(leaf/"RESAVE_EXACT.json")),"saved")
            need(Path(saved["path"])==files[0] and pin(files[0])==pinned and files[0].stat().st_mtime_ns==modified and
                 views=={item.relative_to(leaf).as_posix():pin(item)["sha256"] for item in
                         (leaf/"delivery/.local_refine_views").rglob("*.png")} and
                 len(list((leaf/"delivery").glob("*.blend")))==1,
                 "New-client exact recovery rewrote, re-rendered, or changed the file")
            stage["save"]=saved
        put(leaf/"STAGE.json",stage)
        owner_pid=owner.pid
        result["gui_close"]=REPAIR.r1.closed_owner(owner)
        owner=None
        need(result["gui_close"]["status"]=="pass","Owned normal Blender did not shut down")
        result.update(status=stage["status"],stage=pin(leaf/"STAGE.json"))
        if stage["status"]=="saved":
            with REPAIR.r1.client(leaf/"ordinary_reopen",cfg,source["identity"]) as client:
                attachment=verify(client,leaf,stage,owner_pid,name,variant)
            result.update(status="saved_verified",reopen=attachment,delivery=pin(Path(stage["save"]["path"])))
    except Exception:
        result.update(status="failed",error=traceback.format_exc())
        print(result["error"],flush=True)
    finally:
        if owner is not None:
            try:
                result["gui_close"]=REPAIR.r1.closed_owner(owner)
            except Exception:
                result.update(status="cleanup_failed",cleanup_error=traceback.format_exc())
        leaf.mkdir(parents=True,exist_ok=True)
        result["wall_ns"]=now()-began
        put(leaf/"RESULT.json",result)
        print(name,variant,result["status"],round(result["wall_ns"]/1e9,3),flush=True)
    return result


def execute(generation, targets):
    source=run.select("B").product()
    root=ROOT/"engineering"/generation
    root.mkdir(parents=True,exist_ok=False)
    gui=BASE.load_owner()
    gui.ASSET_SHAS={run.row(name)["asset"]["sha256"]:name for name in run.CASES}
    support=gui.prepare()
    results=[]
    for item in targets:
        name, _, variant = item.partition(":")
        result=experiment(root,name,variant or "positive",gui,support,source)
        results.append(result)
        if result.get("gui_close",{}).get("status")!="pass":
            break
    put(root/"RESULT.json",{"product":run.product_pin("B"),"inputs":pin(run.INPUTS),"cases":results})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation",required=True)
    parser.add_argument("targets", nargs="+",
                        choices=(*run.CASES,"face:legacy","face:external","face:revert"))
    args=parser.parse_args()
    execute(args.generation,args.targets)
