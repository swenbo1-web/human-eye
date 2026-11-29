"""Four archived requests, real App Server and owned Blender, zero model turns."""
from __future__ import annotations

import argparse
from pathlib import Path
import secrets
import traceback

from runtime014 import (BROKER, CONTRACT, CYCLE, FORMAL_013, MODE, RUNTIME, actual_catalog, check, client,
                        configure, core, ctl, load, need, now, pin, prepare_gui, public_schedule, read, save)

CASES = {"s02": ("normal", 3, "a_local_window_is_required_for_focus_images"),
         "s03": ("post_apply", 6, "contour_reference_requires_same_unedited_scene"),
         "s06": ("normal", 2, "a_local_window_is_required_for_focus_images"),
         "s07": ("post_apply", 4, "contour_reference_requires_same_unedited_scene")}
CONTOUR = "find_reference_contour"
AUDIT = load("m6_014_use_013_wire_scope", core.EVIDENCE)
exact = client.verify_numeric.__globals__["exact_service"]


def recipe(cell, manifest):
    kind, target, reason = CASES[cell]
    archived = read(FORMAL_013 / cell / "RESULT.json")
    need(archived["arm"] == "B", "Expected actual archived 013 plugin request")
    src = next(row for row in manifest["slots"] if row["id"] == archived["fixture_id"])
    op = check(archived["receipt"]).parent
    folder = AUDIT.owned_instance(op / "server") / "business"
    frames = []
    for i in range(1, target+1):
        p = folder/f"{i:03d}"
        req = read(p/"MCP_REQUEST.json")
        rr = read(p/"MCP_REPLY_META.json")
        need(req["method"] == "tools/call" and req["params"]["name"] == rr["name"], "Old request does not match reply")
        frames.append({"name": rr["name"], "args": req["params"]["arguments"], "body": rr["result"],
                       "request": pin(p/"MCP_REQUEST.json"), "reply": pin(p/"MCP_REPLY_META.json"), "error": rr["is_error"]})
    last = frames[-1]
    need(last["error"] and last["name"]==CONTOUR and last["body"]["reason"]==reason
         and (last["args"]=={} if kind=="post_apply" else set(last["args"])=={"evidence_ref","include_images"}
              and last["args"]["include_images"] is True), "Historical literal request or its denominator changed")
    return {"cell":cell,"kind":kind,"asset":src["blend"],"fixture_id":src["id"],"historical":frames,
            "old_reason":reason,"reference":manifest["reference"],"camera":manifest["camera"]}


def call(state, label, name, args):
    app, thread, rows = state
    response = client.invoke(app,thread,name,args,rows)
    latest = rows[-1]
    instance = AUDIT.owned_instance(app.folder/"server")
    endpoint, body, images, size = exact(instance,latest)
    return {"label":label,"body":body,"images":images,"text_bytes":size,"index":latest["business_index"],
            "error":bool(response.get("isError")),"reply":pin(endpoint/"MCP_REPLY_META.json"),
            "app":pin(app.folder/f"CLIENT_ACTION_{len(rows):02d}.json"),"owned_call":str(endpoint)}


def show(step):
    return {k:v for k,v in step.items() if k not in ("images","body")} | {
        "image_bytes":[len(i) for i in step["images"]],"status":step["body"].get("status"),
        "reason":step["body"].get("reason"),"version":step["body"].get("version")}


def replay(state, variant, fixture):
    edits, steps, initial = {}, [], None
    for j, use in enumerate(fixture["historical"]):
        args = dict(use["args"])
        # Only substitute opaque local reference values bound by the new session.
        for key in ("evidence_ref","proposal"):
            if key in args:
                need(args[key] in edits, "Historical opaque reference not established in new input")
                args[key] = edits[args[key]]
        step = call(state, "archived_prefix", use["name"], args)
        last = (j+1 == len(fixture["historical"]))
        if not last or variant=="A":
            need(step["error"]==use["error"], "Original recipe response class drifted")
        if last and variant=="A":
            need(step["body"]["reason"]==fixture["old_reason"] and not step["images"], "Old failure no longer reproduced literally")
        if initial is None and use["name"]==CONTOUR and not args:
            initial=step
        for key in ("evidence_ref","proposal"):
            before,after=use["body"].get(key),step["body"].get(key)
            if before and after:
                edits[before]=after
        steps.append(step)
    need(initial is not None and initial["body"].get("source"),"Original source-bound contour request absent")
    return initial,steps


def validate_local(step, *, count, status, scope):
    b=step["body"]
    need(not step["error"] and b["status"]==status and len(step["images"])==count
         and b.get("version",{}).get("scope")==scope, "New local result lacks claimed owned scope or actual image count")
    if count:
        need(b.get("local_regions") and b.get("crops"), "New local pictures have no bound regions or crop metadata")


def versions(state, variant, inp, owner):
    first, steps = replay(state,variant,inp)
    last=steps[-1]
    normal=inp["kind"]=="normal"
    extra=None
    if variant=="B":
        if normal:
            validate_local(last,count=4,status=first["body"]["status"],scope="initial_scene_snapshot")
            need(len(last["body"]["local_regions"])==2,"No actual bilateral coverage")
            same=call(state,"repeat_same_ref",CONTOUR,{"evidence_ref":first["body"]["evidence_ref"],"include_images":True})
            validate_local(same,count=4,status=last["body"]["status"],scope="initial_scene_snapshot")
            need(same["images"]==last["images"] and all(same["body"][k]==last["body"][k] for k in
                 ("version","local_regions","crops")), "Repeated reference pointed to other evidence")
            steps.append(same)
        else:
            scope="confirmed_live_local_and_independent_saved_copy"
            validate_local(last,count=0,status="current_recheck",scope=scope)
            b=last["body"]
            need(b["recheck"] and b["evidence_ref"]!=first["body"]["evidence_ref"] and not b.get("proposal")
                 and isinstance(b["version"].get("live_scene"),dict) and isinstance(b["version"].get("saved_copy"),dict),
                 "Observed current scope was not separately tied to live and independently reopened saved file")
            pictures=call(state,"latest_local_reference",CONTOUR,{"evidence_ref":b["evidence_ref"],"include_images":True})
            validate_local(pictures,count=3,status="local_recheck_evidence",scope=scope)
            need(pictures["body"]["version"]==b["version"] and pictures["body"]["evidence_context"]=="snapshot_at_the_recorded_version",
                 "New images or explicit historical reference point to the wrong version")
            steps.append(pictures)
            old=call(state,"initial_ref_after_confirmed_edit",CONTOUR,
                     {"evidence_ref":first["body"]["evidence_ref"],"include_images":True})
            if old["error"]:
                need(not old["images"] and old["body"].get("reason"),"Expired reference disclosed an image")
            else:
                need(old["body"]["version"]["scope"]=="initial_scene_snapshot" and
                     old["body"]["evidence_context"]=="snapshot_at_the_recorded_version","Old evidence was labeled current")
            steps.append(old)
            if inp["cell"]=="s03":
                extra=(b,pictures,old)
    active=AUDIT.owned_instance(state[0].folder/"server")
    commit=active/"COMMITTED.json"
    need(commit.is_file() is (not normal),"Unintended actual scene write before delivery")
    old_commit=pin(commit) if commit.is_file() else None
    final=call(state,"independent_delivery","blender_deliver",{})
    steps.append(final)
    need(final["body"]["status"]=="delivery_complete" and final["body"]["independently_reopened"] is True
         and final["body"]["edited"] is (not normal) and len(final["images"])==2,
         "Common save, independent reopen or first-class delivery failed")
    delivery=read(active/"DELIVERY.json")
    if old_commit:
        need(pin(commit)==old_commit and read(commit)["saved"]==delivery["saved"],"Recheck changed saved file ownership")
    new_proposals=list(active.glob("business/*/contour/PROPOSAL.json"))
    need(len(new_proposals)==int(not normal),"Recheck created another proposal")
    changed_camera=None
    if extra:
        b,pictures,old=extra
        changed_camera=owner.run("import bpy\nbpy.context.scene.camera.location.y += .049\nbpy.context.view_layer.update()",timeout_s=10)
        need(changed_camera["response"]["status"]=="success","Actual private camera control did not execute")
        fresh=call(state,"shifted_camera_unqualified_current",CONTOUR,{})
        need(fresh["body"].get("status")=="unknown" and not fresh["images"] and not fresh["body"].get("proposal"),
             "Changed current camera continued to consume old coordinate evidence")
        steps.append(fresh)
        for prefix, old_item in (("edited",pictures),("initial",old)):
            follow=call(state,"shifted_camera_explicit_"+prefix,CONTOUR,
                        {"evidence_ref":old_item["body"].get("evidence_ref") or
                         (b["evidence_ref"] if prefix=="edited" else first["body"]["evidence_ref"]),
                         "include_images":True})
            need(follow["error"] is old_item["error"] and follow["images"]==old_item["images"]
                 and (follow["error"] or follow["body"]["evidence_context"]=="snapshot_at_the_recorded_version")
                 and follow["body"].get("version")==old_item["body"].get("version"),"Explicit saved evidence mutated after camera shift")
            steps.append(follow)
    return {"initial":first["body"],"stages":[show(row) for row in steps],"delivery":pin(active/"DELIVERY.json"),
            "live_camera_shift_control":changed_camera,"commit":old_commit,"reopened": delivery["readback"]["geometry"],
            "native_source_metadata":delivery["readback"]["source_metadata"],
            "native_geometry_sha256":final["body"]["geometry_sha256"],"owned_saved":delivery["saved"]}


def once(path, variant, inp, gui, support):
    path.mkdir(parents=True,exist_ok=False)
    work=(path/"work").resolve()
    work.mkdir()
    owner=app=None
    calls=[]
    result={"status":"fail","variant":variant,"input":inp,"began_ns":now()}
    try:
        row={"arm":variant,"input_blend":inp["asset"]}
        owner=gui.Owned(path/"native",row["input_blend"],support,
                        {"cycle_id":CYCLE,"status":"available","token":secrets.token_hex(16)})
        result["native_ready_ns"]=now()
        result["owned"]=client.prepare_owned(owner,MODE)
        link,owned=configure(path,owner,inp,row)
        app=ctl.r1.App(path,work,link)
        opened=client.open_app(app,link,variant,MODE)
        actual_catalog(opened)
        result.update(catalog=opened["catalog"],owned_input=owned,thread=opened["thread"],client_ready_ns=now())
        st=app,opened["thread"],calls
        if inp["kind"]=="occlusion":
            obscure=call(st,"actual_occlusion",CONTOUR,{})
            need(not obscure["error"] and obscure["body"]["status"]=="unknown" and not obscure["images"]
                 and not obscure["body"].get("proposal") and "occluded" in obscure["body"]["reason"],"Actual occlusion lost its unknown")
            result["stages"]=[show(obscure)]
        else:
            result.update(versions(st,variant,inp,owner))
        result["status"]="pass"
    except Exception:
        result["error"]=traceback.format_exc()
    finally:
        if app:
            try:
                p=result["app_close"]=app.close()
                need(not p["forced"] and not p["pids"] and p["exit_code"]==0 and p["readers_joined"],"Owned App not closed")
            except Exception:
                result.update(status="fail",app_cleanup_failure=traceback.format_exc())
        if owner:
            try:
                p=result["gui_close"]=client.close_owned(owner,MODE)
                need(p["process_reaped"] and not p["released_port"]["any_listener"],"Owned Blender not closed")
            except Exception:
                result.update(status="fail",native_cleanup_failure=traceback.format_exc())
        elif (path/"native").exists():
            try:
                p=core.recovered_gui_startup(path/"native",gui,support)
                need(p,"Owned startup did not confirm native cleanup")
                result["known_reaped_startup_failure"]=p
            except Exception:
                result["native_cleanup_failure"]=traceback.format_exc()
        result["model_submissions"]=len(ctl.prior.observed_transmit(path))
        need(result["model_submissions"]==0,"Readiness crossed zero-model boundary")
        result["activity"]=[pin(p) for p in sorted(path.glob("CLIENT_ACTION_*.json"))]
        result["end_ns"]=now()
        save(path/"RESULT.json",result)
        print(inp["cell"],variant,result["status"],result.get("error") or "",flush=True)
    return result


def comparable(a,b):
    need(all(a["initial"].get(key)==b["initial"].get(key) for key in ("status","reason","focus","contact")),
         "New observation changed initial geometry/proposal facts")
    need(a["initial"]["source"]["source_sha256"]==b["initial"]["source"]["source_sha256"]
         and a["native_geometry_sha256"]==b["native_geometry_sha256"],"Same native result geometry was not reproduced")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--generation",required=True)
    p.add_argument("--reuse-original-a",type=Path)
    args=p.parse_args()
    need(args.generation.startswith("preflight_") and args.generation[10:].isdigit(),"Use fresh preflight identity")
    folder=RUNTIME/args.generation
    folder.mkdir(parents=True,exist_ok=False)
    pub,slots=public_schedule()
    cases=[recipe(key,pub) for key in CASES]
    block=pub["visibility_case"]
    cases.append({"cell":"occlusion","kind":"occlusion","asset":block["blend"],"fixture_id":block["id"],
                  "reference":pub["reference"],"camera":pub["camera"]})
    gui,support=prepare_gui([*slots,{"input_blend":block["blend"]}])
    baseline=read(args.reuse_original_a) if args.reuse_original_a else None
    start=now()
    receipts,catalogs,qualified={}, {}, []
    halted=False
    failure=None
    sent=0
    for test in cases:
        key=test["cell"]
        receipts[key]={}
        observed={}
        for variant in ("B" if key=="occlusion" else "AB"):
            if baseline and variant=="A":
                old=baseline["recipes"][key]["A"]
                recovered=check(old)
                item=read(recovered)
                link=read(recovered.parent/"LAUNCH_BINDING.json")
                need(item["status"]=="pass" and item["input"]==test and item["model_submissions"]==0
                     and link["broker"]==pin(BROKER["A"]) and item["gui_close"]["source_unchanged"]
                     and item["gui_close"]["owned_copy_unchanged"] and not item["app_close"]["pids"],
                     "Original same-identity A readiness cannot be reused")
                receipts[key][variant]=old
            else:
                path=folder/key/variant
                item=once(path,variant,test,gui,support)
                receipts[key][variant]=pin(path/"RESULT.json")
            observed[variant]=item
            sent+=item["model_submissions"]
            if item.get("catalog"):
                catalogs[variant]=item["catalog"]
            if item.get("app_cleanup_failure") or item.get("native_cleanup_failure"):
                halted=True
                break
        if key in CASES and set(observed)=={"A","B"} and all(v["status"]=="pass" for v in observed.values()):
            try:
                comparable(observed["A"],observed["B"])
                qualified.append(key)
            except Exception:
                failure=traceback.format_exc()
        if halted:
            break
    occlusion_ok=receipts.get("occlusion",{}).get("B")
    good=len(qualified)==len(CASES) and occlusion_ok and read(check(occlusion_ok))["status"]=="pass" and not halted and sent==0
    result={"status":"pass" if good else "fail","contract":CONTRACT,"model_submissions":sent,
            "archived_013_requests_reproduced":qualified,"both_app_arms":["A","B"] if good else [],
            "broker":{arm:pin(BROKER[arm]) for arm in "AB"},"recipes":receipts,"catalogs":catalogs,"pair_failure":failure,
            "source_files":[pin(Path(__file__)),pin(Path(__file__).with_name("runtime014.py"))],
            "gui_support":support,"began_ns":start,"end_ns":now(),"halted":halted,
            "reused_same_route_a":pin(args.reuse_original_a) if baseline else None}
    save(folder/"RESULT.json",result)
    print(pin(folder/"RESULT.json"),result["status"],flush=True)


if __name__=="__main__":
    main()
