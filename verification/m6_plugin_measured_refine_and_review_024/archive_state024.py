"""A real same-token substitution control. The separate QA edit stays in memory."""
from __future__ import annotations

import secrets
import traceback

import run024 as run


def run_check():
    run.bind_helpers()
    dst=run.ROOT/"runtime/archive_state_change_001"
    dst.mkdir(parents=True,exist_ok=False)
    t0=run.now()
    plan=run.read(run.ROOT/"intake/FROZEN_PLAN.json")
    row=next(r for r in plan["replay"] if r["id"]=="known_over")
    source=run.service.product()
    gui=run.service.BASE.load_owner()
    gui.ASSET_SHAS={row["asset"]["sha256"]:"state_check"}
    support=gui.prepare()
    owner=None
    status={"status":"fail","product":source["commit"],"model_sessions":0}
    try:
        owner=gui.Owned(dst/"native",row["asset"],support,
                        {"cycle_id":run.ROOT.name,"status":"available","token":secrets.token_hex(16)})
        reg=run.read(run.checked(row["registration"]))
        target=reg["object_name"]
        run.service.repair.prepare_owner(owner,dst,target)
        cfg=run.config(dst,owner,row,source,support)
        base=run.service.BASE
        initial=base.probe(owner,dst,"ORIGINAL",target)
        with run.service.repair.r1.client(dst/"ordinary",cfg,source["identity"]) as rpc:
            image,reply=run.service.repair.r1.raw_call(rpc,"view_preview",preview_ref="current")
            run.need(not reply["isError"],"Cannot bind archived source")
            step=image["next_requests"]["measure"]

            def measure(mark):
                response=rpc.rpc("tools/call",{"name":run.service.TOOL,"arguments":step})
                run.put(dst/f"{mark}.json",{"request":step,"business":run.body(response),"client_error":response["isError"]})
                return response

            clean=measure("CURRENT")
            run.need(not clean["isError"] and run.body(clean)["status"]=="measured","Live source measure failed")
            change=(f"import bpy\no=bpy.context.scene.objects[{target!r}]\np=o.data.vertices[0]\n"
                    "bpy.app.driver_namespace['_qa240_original']=p.co.copy()\np.co.x+=.000125\n"
                    "o.data.update()\nbpy.context.view_layer.update()\nprint(p.index)\n")
            base.gui_qa(owner,"EXTERNAL_MEMORY_EDIT",change,dst)
            altered=base.probe(owner,dst,"DIFFERENT_GEOMETRY",target)
            run.need(altered["evaluated"]!=initial["evaluated"],"QA sample did not produce a distinct draft")
            rejected=measure("SAME_TOKEN_DIFFERENT_DRAFT")
            run.need(rejected["isError"] and "saved_review_state_changed" in str(run.body(rejected)),
                     "Authentic old capability measured a different draft")
            restore=(f"import bpy\no=bpy.context.scene.objects[{target!r}]\n"
                     "o.data.vertices[0].co=bpy.app.driver_namespace.pop('_qa240_original')\n"
                     "o.data.update()\nbpy.context.view_layer.update()\nprint(o.name)\n")
            base.gui_qa(owner,"RESTORE_EXTERNAL_EDIT",restore,dst)
            again=measure("SAME_GEOMETRY_RESTORED")
            run.need(not again["isError"] and run.body(again)==run.body(clean)
                     and base.probe(owner,dst,"RESTORED",target)==initial,"Restore did not re-establish original draft")
        run.need(not list((dst/"delivery").glob("*.blend")),"Archive wrote a new .blend")
        status.update(status="pass", distinct_in_memory_pose=True, identical_after_restore=True,
                      native_save_count=0)
    except Exception:
        status["error"]=traceback.format_exc()
        print(status["error"],flush=True)
    finally:
        if owner is not None:
            try:
                status["owner_close"]=run.service.repair.r1.closed_owner(owner)
            except Exception:
                status.update(status="fail_custody",cleanup_error=traceback.format_exc())
        status["elapsed_ns"]=run.now()-t0
        run.put(dst/"RESULT.json",status)
    print(status["status"],flush=True)


if __name__=="__main__":
    run_check()
