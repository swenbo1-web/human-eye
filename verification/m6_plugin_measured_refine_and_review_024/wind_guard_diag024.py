"""Replay consumed 024 Wind arguments with pinned source and read-only scope diagnostics."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import secrets
import shutil
import time
import traceback

import run024 as run


ROOT = run.ROOT
ACTUAL = ROOT/"runtime/formal_001/wind"
PREVIEW = {"op":"preview","edit":"lift_dent","direction":"surface_outward"}
run.bind_helpers()


def controls(folder):
    details = []
    trace = run.read(ACTUAL/"BUDGET.json")["requests"]
    for item in trace:
        wire = ACTUAL/"service_wire"/str(item["wrapper_pid"])/"IN.jsonl"
        frame = next(req for line in wire.open("rb")
            if str((req:=json.loads(line)).get("id"))==item["request_id"] and req.get("method")=="tools/call")
        args = frame["params"]["arguments"]
        details.append({"pinned_wire":run.pin(wire),"arguments":args,"send_ns":item["wire_sent_ns"],
                        "receive_ns":item["wire_returned_ns"]})
    run.put(folder/"PINNED_ORIGINAL_SEQUENCE.json",details)
    return details


def install_trace(owner, folder):
    target = str(folder/"DEPGRAPH.jsonl")
    msg = (
        "import bpy, json, time\n"
        "trace_file = " + repr(target) + "\n"
        "def _diagnose_024_wind(scene, graph):\n"
        "    scope = bpy.app.driver_namespace.get('_human_eye_local_refine_v1', {}).get('scope')\n"
        "    updates = list(graph.updates)\n"
        "    if not updates: return\n"
        "    facts={'at_ns':time.perf_counter_ns(),'scene':scene.name,'same_scope_scene': bool(scope and str(scene.session_uid)==scope['frame'][0]),"
        "'dirty': None if scope is None else scope['dirty'], 'writing':None if scope is None else scope['writing'],"
        "'active':None if scope is None else scope['active'],"
        "'updates':[{'name':x.id.name,'type':x.id.bl_rna.identifier,'geometry':x.is_updated_geometry,"
        "'transform':x.is_updated_transform,'shading':x.is_updated_shading} for x in updates]}\n"
        "    with open(trace_file,'a',encoding='utf-8') as f: f.write(json.dumps(facts,ensure_ascii=False)+'\\n')\n"
        "bpy.app.handlers.depsgraph_update_post.append(_diagnose_024_wind)\n"
        "print('trace installed')\n")
    run.service.BASE.gui_qa(owner,"TRACE_REGISTRATION",msg,folder)


def state_snapshot(owner, folder, label):
    command = """import bpy,sys,json,time
s=bpy.app.driver_namespace['_human_eye_local_refine_v1']['scope']
n=next(v for k,v in sys.modules.items() if k.endswith('.local_refine_native') and hasattr(v,'verify_unchanged_context'))
o=bpy.context.scene.objects[s['obj_name']]
column={'at_ns':time.perf_counter_ns(),'dirty_before_mesh':s['dirty'],
        'active':s['active'],'writing':s['writing'],'geometry_expected':s['original'].geometry() if s['active'] is None else s['evaluated']}
v=n.mesh_read(o)
omit=tuple(x for x in (s['key'].name if s['key'] else None,s.get('basis_name') if s['basis_owned'] else None) if x)
columns={'frame_same':n.frame_identity(bpy.context.scene)==s['frame'],'manifest_same':n.scene_manifest(bpy.context.scene)==s['manifest'],
         'key_list_same':n.key_state(o,omit)==s['keys'],'active_index_same':o.active_shape_key_index==s['active_index_before'],
         'native_geometry':v.geometry(),'native_geometry_same':v.geometry()==column['geometry_expected'],'dirty':s['dirty']}
print('STATE='+json.dumps({**column,**columns}))
"""
    reply = run.service.BASE.gui_qa(owner,label+"_RAW",command,folder)
    matched = next(x[6:] for x in reply.splitlines() if x.startswith("STATE="))
    run.put(folder/(label+".json"),json.loads(matched))


def main(generation, full, repair=False):
    folder = ROOT/generation
    folder.mkdir(exist_ok=False)
    target = run.read(ROOT/"wind_assets_001/PLAN.json")
    steps = controls(folder)
    cfg_raw = run.read(ACTUAL/"ARMED_SERVICE.json")["local_refine"]
    target.update(session=cfg_raw["session_id"],limits=cfg_raw["trial_limits"],goal="lift_dent")
    run.set_session(target["session"])
    product = run.service.product()
    run.need(product["commit"].startswith("e35793546"), "Wind diagnostic requires the original committed product")
    if repair:
        original = run.SOURCE
        fixed = folder/"repaired_src"
        shutil.copytree(original,fixed,ignore=shutil.ignore_patterns("__pycache__"))
        repo = Path(__file__).resolve().parents[2]
        overlay = {}
        for name in ("local_refine_visual.py","local_refine_impact.py"):
            rel = "human_eye_plugin/"+name
            incoming = repo/rel
            shutil.copyfile(incoming,fixed/rel)
            overlay[rel] = {"original":run.pin(original/rel),"repaired":run.pin(fixed/rel)}
        run.SOURCE = fixed
        run.bind_helpers()
        run.set_session(target["session"])
        product = {**product, "identity":run.service.BASE.get_identity(), "overlay":overlay}
    run.put(folder/"PRODUCT_BINDING.json",product)
    support_gui=run.service.BASE.load_owner()
    support_gui.ASSET_SHAS = {target["asset"]["sha256"]:"wind-replay"}
    support = support_gui.prepare()
    owner = None
    result={"status":"failed","records":[],"full_original_timing":full,"model_turns":0}
    try:
        owner = support_gui.Owned(folder/"native",target["asset"],support,
            {"cycle_id":ROOT.name,"status":"available","token":secrets.token_hex(16)})
        reg = run.read(run.checked(target["registration"]))
        run.service.repair.prepare_owner(owner,folder,reg["object_name"])
        config = run.config(folder,owner,target,product,support)
        with run.service.repair.r1.client(folder/"initial_ordinary",config,product["identity"]) as first:
            bound = run.scope(first,target,reg)["bound"]
        state_snapshot(owner,folder,"00_BOUND")
        install_trace(owner,folder)
        with run.service.repair.r1.client(folder/"replay_ordinary",config,product["identity"]) as ordinary:
            current = None
            for idx, entry in enumerate(steps):
                args = dict(entry["arguments"])
                if "scope_ref" in args:
                    args["scope_ref"] = bound["scope_ref"]
                if "preview_ref" in args:
                    args["preview_ref"] = current
                if idx:
                    elapsed_ns = entry["send_ns"] - steps[idx-1]["receive_ns"]
                    if full or idx in (4,5,6):
                        time.sleep(max(0,elapsed_ns)/1e9)
                elif full:
                    time.sleep(47.64)
                if idx in (4,5,6):
                    state_snapshot(owner,folder,f"{idx:02}_BEFORE")
                t = run.now()
                rx = ordinary.rpc("tools/call",{"name":run.service.TOOL,"arguments":args})
                eye = run.body(rx)
                summary = {k:eye.get(k) for k in ("status","error","preview_ref","evaluated_geometry_sha256","checks")}
                summary.pop("checks",None)
                if eye.get("status") == "previewed":
                    current=eye["preview_ref"]
                result["records"].append({"args":args,"response":summary,"mcp_error":rx["isError"],
                                          "elapsed_ns":run.now()-t,"images":len(rx["content"])-1})
                run.put(folder/f"{idx:02}_CALL.json",result["records"][-1])
                if idx>=3:
                    state_snapshot(owner,folder,f"{idx:02}_AFTER")
            if repair:
                records = result["records"]
                run.need(all(not r["mcp_error"] for r in records[3:]), "Repaired replay still refused a valid call")
                run.need(records[4]["images"]==6 and records[5]["images"]==2
                         and all(not run.read(folder/f"{i:02}_AFTER.json")["dirty"] for i in range(3,9)),
                         "Impact view changed native guards or lost its PNG pair")
                wider = ordinary.rpc("tools/call",{"name":run.service.TOOL,"arguments":{
                    "op":"view_preview","session_id":target["session"],"preview_ref":current,"view_set":"complete"}})
                run.need(not wider["isError"], "The replacement stroke was not viewable")
                reviewed = run.service.BASE.edit(ordinary,"review",preview_ref=current)
                run.need(reviewed["checks"]["status"]=="pass","Moderate replacement did not pass native review")
                full_reply = next(row["result"] for line in (ordinary.folder/"RX.jsonl").open("rb")
                    if "result" in (row:=json.loads(line)) and row["result"].get("content") and
                    run.body(row["result"]).get("preview_ref")==current and run.body(row["result"])["status"]=="previewed")
                preview = run.body(full_reply)
                operation = "wind-guard-diagnostic-024"
                save = run.service.BASE.edit(ordinary,"commit",**run.service.BASE.commit_request(preview,reviewed,operation))
                artifact = run.pin(Path(save["path"]))
                run.need(artifact["sha256"]==save["saved_sha256"],"Saved replacement mismatched current preview")
                run.put(folder/"MODERATE_SAVE.json",{"delivery":artifact,"receipt":save,"preview":preview})
                run.service.BASE.gui_qa(owner,"INTENTIONAL_EXTERNAL_EDIT",
                    "import bpy\no=bpy.context.scene.objects[" + repr(reg["object_name"]) + "]\n"
                     "o['diagnostic_external_change']=True\nbpy.context.view_layer.update()\nprint('made_private_external_edit')\n",folder)
                denied = ordinary.rpc("tools/call",{"name":run.service.TOOL,"arguments":{
                    "op":"review","session_id":target["session"],"preview_ref":current}})
                run.need(denied["isError"] and "external_edit" in str(run.body(denied)),
                         "An actual external edit was not rejected")
                state_snapshot(owner,folder,"AFTER_EXTERNAL_EDIT")
                run.put(folder/"EXTERNAL_REFUSAL.json",run.body(denied))
        owner_pid=owner.pid
        result["owner_close"]=run.service.repair.r1.closed_owner(owner)
        owner=None
        if repair:
            with run.service.repair.r1.client(folder/"ordinary_reopen",config,product["identity"]) as post:
                proof = run.service.repair.verify_after_close(post,folder,{"operation_id":operation,"save_receipt":save,
                    "preview":preview,"delivery":artifact,"vertices":bound["vertex_count"]},reg,owner_pid)
            result.update(reopened=run.pin(folder/"VERIFICATION_FIRST.json"),delivery=artifact,
                          reopen_pid=proof["verification"]["process"]["pid"],external_guard="verified")
        result["status"]="completed"
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        if owner:
            result["owner_close"]=run.service.repair.r1.closed_owner(owner)
        run.put(folder/"RESULT.json",result)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--full",action="store_true")
    cli.add_argument("--repair",action="store_true")
    opts=cli.parse_args()
    main(opts.generation,opts.full,opts.repair)
