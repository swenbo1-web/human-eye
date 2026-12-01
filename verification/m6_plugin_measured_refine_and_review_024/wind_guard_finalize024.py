"""Close the repaired Wind replay and test real external edits on an active scope."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import secrets
import traceback

import run024 as run


ROOT = run.ROOT
STAGE = ROOT/"wind_guard_diag_002"
SOURCE = STAGE/"repaired_src"


def target():
    pinned = run.read(ROOT/"wind_assets_001/PLAN.json")
    cfg = run.read(STAGE/"ARMED_SERVICE.json")["local_refine"]
    return {**pinned, "session":cfg["session_id"], "limits":cfg["trial_limits"], "goal":"lift_dent"}


def prepare():
    run.SOURCE = SOURCE
    run.bind_helpers()
    case = target()
    run.set_session(case["session"])
    stamp = run.read(STAGE/"PRODUCT_BINDING.json")
    source = {"identity":run.service.BASE.get_identity(),"commit":stamp["commit"],"overlay":stamp["overlay"]}
    run.need(source["identity"]==stamp["identity"],"Repaired Wind bytes changed")
    reg = run.read(run.checked(case["registration"]))
    return case,reg,source


def reopen(out):
    _,reg,source = prepare()
    selected = run.read(STAGE/"MODERATE_SAVE.json")
    proof = run.read(STAGE/"RESULT.json")
    pre = selected["receipt"]
    repeated_file = run.pin(Path(selected["delivery"]["path"]))
    run.need(proof["owner_close"]["status"]=="pass" and repeated_file==selected["delivery"],
             "Previously saved file or owner closure changed")
    original_pid = pre["saved_host_pid"]
    bound = run.read(STAGE/"00_BOUND.json")
    pin = run.pin(STAGE/"PINNED_ORIGINAL_SEQUENCE.json")
    cfg = STAGE/"ARMED_SERVICE.json"
    with run.service.repair.r1.client(out/"ordinary_reopen",cfg,source["identity"]) as post:
        preview = selected["preview"]
        # Native original geometry guard binds vertex count to the same earlier production request.
        reg_original = run.read(ROOT/"wind_assets_001/PLAN.json")
        q = ROOT/"runtime/formal_001/wind/REGISTERED_SCOPE.json"
        recorded_count = run.read(q)["bound"]["vertex_count"]
        result = run.service.repair.verify_after_close(post,out,{"operation_id":pre["operation_id"],
            "save_receipt":pre,"preview":preview,"delivery":repeated_file,"vertices":recorded_count},reg,original_pid)
    run.put(out/"RESULT.json",{"status":"verified","actual_delivery":repeated_file,
        "active_preview":pre["preview_ref"],"verification":run.pin(out/"VERIFICATION_FIRST.json"),
        "original_pid":original_pid,"reopen_pid":result["verification"]["process"]["pid"],
        "source_binding":source,"prior_recipe":pin,
        "original_baseline_geometry":bound["geometry_expected"],"model_sessions":0})


def external(out):
    case,reg,source = prepare()
    gui=run.service.BASE.load_owner()
    gui.ASSET_SHAS={case["asset"]["sha256"]:"wind-external-edit-control"}
    support=gui.prepare()
    owner=None
    result={"status":"fail","model_sessions":0}
    try:
        owner=gui.Owned(out/"native",case["asset"],support,{
              "cycle_id":ROOT.name,"status":"available","token":secrets.token_hex(16)})
        run.service.repair.prepare_owner(owner,out,reg["object_name"])
        cfg=run.config(out,owner,case,source,support)
        with run.service.repair.r1.client(out/"ordinary",cfg,source["identity"]) as rpc:
            bound=run.scope(rpc,case,reg)["bound"]
            draft=run.service.BASE.preview(rpc,bound,"light")
            ready=run.service.BASE.edit(rpc,"review",preview_ref=draft["preview_ref"])
            run.need(ready["checks"]["status"]=="pass","Precondition not physically qualified")
            code=(
              "import bpy,json\n"
              f"o=bpy.context.scene.objects[{reg['object_name']!r}]\n"
              "before=list(o.location)\n"
              "o.location.z+=0.0001\n"
              "bpy.context.view_layer.update()\n"
              "print('EDIT='+json.dumps({'before':before,'after':list(o.location)}))\n")
            raw=run.service.BASE.gui_qa(owner,"EXTERNAL_EDIT",code,out)
            vertices = json.loads(next((x[5:] for x in raw.splitlines() if x.startswith("EDIT="))))
            run.need(vertices["after"][2]>vertices["before"][2],"True external transform not applied")
            refused = {}
            for op,args in (
                    ("review",{"preview_ref":draft["preview_ref"]}),
                    ("commit",run.service.BASE.commit_request(draft,ready,"refuse-external-024"))):
                reply=rpc.rpc("tools/call",{"name":run.service.TOOL,"arguments":{
                    "op":op,"session_id":case["session"],**args}})
                refused[op]=run.body(reply)
                run.need(reply["isError"] and "external_edit" in str(refused[op]),
                         f"Actual external native scene change did not fail closed before {op}")
            run.need(not list((out/"delivery").glob("*.blend")),"Foreign edit reached disk")
            result.update(status="pass",actual_transform=vertices,refusals=refused,
                          already_reviewed_draft=draft["preview_ref"],source_binding=source)
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        if owner is not None:
            result["owner_close"]=run.service.repair.r1.closed_owner(owner)
        run.put(out/"RESULT.json",result)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=("reopen","external"))
    cli.add_argument("generation")
    opts=cli.parse_args()
    out=ROOT/opts.generation
    out.mkdir(exist_ok=False)
    (reopen if opts.mode=="reopen" else external)(out)
