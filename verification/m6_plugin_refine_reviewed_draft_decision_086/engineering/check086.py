"""Exercise an actual selected trial and the draft decision through stdio and Blender."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns
import traceback

from prepare086 import A_PRODUCT,BOOK,EXACT,GALLERY,ROOT,ensure,host,inherited,pin,put,read,stage
from candidate081 import native_arrays,preview_finish,prepare,score_trial,held_wind
from check079 import invoke,follow
from check082 import load_originals

TOOL=inherited.TOOL
prior=inherited.prior


def seed(rpc,leaf,session,sources):
    load_originals(rpc,leaf,session,sources,("front",))
    locked=read(EXACT)["same_explicit_trial_argument"]
    ready=prepare(rpc,leaf,"ACTUAL_MODERATE_73271_PREPARATION",locked)
    ensure(ready["selection"]["target"]["triangle"]==ready["selection"]["reference"]["triangle"]==73271,ready)
    return locked,ready


def baseline(rpc,leaf,session,owner,subject,before,sources,lane):
    locked,ready=seed(rpc,leaf,session,sources)
    result=preview_finish(rpc,leaf,session,owner,subject,before,locked,ready,lane=="save")
    payload=read(leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json")
    roles=read(BOOK)["requested_picture_roles"]
    data={row["role"]:row["sha256"] for row in payload["value"]["images"]}
    shared={row["role"]:row["path"] for row in payload["value"]["originals_delivery"]["files"]}
    ensure(payload["image_count"]==8 and len(set(data.values()))==6 and set(roles)<=data.keys() and
           not (set(roles)-shared.keys())-{"portrait_before"} and "portrait_before" not in shared,
           (data,shared))
    return {**result,"draft_wire_required_roles":{role:data[role] for role in roles},
            "ordinary_user_openable_roles":list(shared),"missing_openable_roles":["portrait_before"]}


def cycle(generation,arm,lane,product):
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
        launcher.ASSET_SHAS={original["sha256"]:"reviewed-draft-decision-"+case}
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
        if arm=="B":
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
            if arm=="A":
                outcome=baseline(rpc,leaf,session,owner,subject,before,sources,lane)
            else:
                from candidate086 import exercise
                outcome=exercise(rpc,leaf,session,owner,subject,before,sources,lane)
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
    parser.add_argument("--lane",choices=("save","revert","wind","reopen_failed","external"),default="save")
    parser.add_argument("--product",type=Path,default=A_PRODUCT)
    opts=parser.parse_args()
    raise SystemExit(0 if cycle(opts.generation,opts.arm,opts.lane,opts.product) else 1)
