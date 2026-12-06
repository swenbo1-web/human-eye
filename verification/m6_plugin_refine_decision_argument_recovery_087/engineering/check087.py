"""Exercise an actual selected trial and the draft decision through stdio and Blender."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns
import traceback

from prepare087 import A_PRODUCT, GALLERY, ROOT, ensure, host, inherited, pin, put, read, stage

TOOL=inherited.TOOL
prior=inherited.prior


def cycle(generation,arm,lane,product,other=None):
    began=perf_counter_ns()
    stage()
    bundle=read(product)
    runtime,source=bundle["product"]["identity"],Path(bundle["path"])
    case="wind" if lane=="wind" else "artec"
    prior.ROOT,prior.GALLERY=ROOT,GALLERY
    host.ROOT=prior.prior.retained.ROOT=ROOT
    host.set_source(source)
    ensure(host.older.verify_product(bundle["product"]["commit"])==bundle["product"],bundle["product"]["commit"])
    sources=read(GALLERY)["cases"][case]["sources"]
    original=sources["current"]["source"]
    leaf=ROOT/"engineering"/generation/(arm+"_"+lane)
    leaf.mkdir(parents=True,exist_ok=False)
    receipt={"status":"started","arm":arm,"lane":lane,"current":original,"product":pin(product)}
    owner=None
    try:
        launcher=host.base.load_owner()
        launcher.ASSET_SHAS={original["sha256"]:"decision-argument-recovery-"+case}
        owner=launcher.Owned(leaf/"native",original,launcher.prepare(),
                             {"cycle_id":ROOT.name,"status":"available","token":generation})
        subject=sources["current"]["object_name"]
        host.base.gui_qa(owner,"SCENE_ADMISSION",f"""import bpy
bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
obj=bpy.context.scene.objects[{subject!r}]
if obj.mode=='SCULPT' and bpy.context.view_layer.objects.active==obj:
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.update()
print(obj.mode)
""",leaf)
        config,session=prior.settings(leaf,runtime,owner,case,"B",source)
        effective=read(config)
        effective["local_refine"]["input_sha256"]=original["sha256"]
        guided=effective["local_refine"]["guided_reference"]
        if case=="artec":
            guided["continuation_actions"]=True
        guided["observation_to_trial"]=True
        guided["reviewed_draft_decision"]=True
        config=leaf/"ARMED_EFFECTIVE.json"
        put(config,effective)
        before=host.base.probe(owner,leaf,"SOURCE_BEFORE",subject)
        receipt["host_ready_ns"]=perf_counter_ns()-began
        with host.r1.client(leaf/"stdio",config,runtime) as rpc:
            listing=rpc.rpc("tools/list",{})["tools"]
            put(leaf/"TOOLS.json",listing)
            ensure(len(listing)==7 and any(tool["name"]==TOOL for tool in listing),listing)
            receipt["stdio_ready_ns"]=perf_counter_ns()-began
            from candidate087 import exercise
            outcome=exercise(rpc,leaf,session,owner,subject,before,sources,arm,lane,other)
            receipt["engineering"]=outcome
            observed=host.base.probe(owner,leaf,"SOURCE_AFTER",subject)
            ensure(observed==outcome.get("live_native",before),"Unexpected actual Blender state after decision")
        receipt["status"]="passed"
    except Exception:
        receipt.update(status="failed",error=traceback.format_exc())
    finally:
        if owner is not None:
            receipt["closed"]=host.r1.closed_owner(owner)
        receipt["wall_ns"]=perf_counter_ns()-began
        receipt["source_unchanged"]=pin(original["path"])==original
        put(leaf/"RESULT.json",receipt)
    print(leaf,receipt["status"],receipt["wall_ns"]/1e9,flush=True)
    return receipt["status"]=="passed"


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--arm",choices=("A","B"),default="A")
    parser.add_argument("--lane",choices=("73271","73260","wind","safety","external","legacy"),default="73271")
    parser.add_argument("--product",type=Path,default=A_PRODUCT)
    parser.add_argument("--other", type=Path)
    opts=parser.parse_args()
    raise SystemExit(0 if cycle(opts.generation,opts.arm,opts.lane,opts.product,opts.other) else 1)
