"""Use the production ordinary service from actual freeze-085 captures."""
import argparse
from pathlib import Path
from time import perf_counter_ns
import traceback

from prepare085 import A_PRODUCT,BOOK,EXACT,GALLERY,ROOT,ensure,host,inherited,pin,put,read,staged

from candidate081 import fail, held_wind, preview_finish, prepare_args
from check079 import invoke, follow

TOOL=inherited.TOOL
prior=inherited.prior


def select_exact(rpc,leaf,session):
    archived=read(EXACT)
    first=None
    for rpc_id in ("6","7"):
        tag="ORIGINAL_REGION_"+rpc_id
        result=invoke(rpc,leaf,tag,archived["requests"][rpc_id])
        raw=read(leaf/(tag+".json"))
        ensure(result["status"]=="regional_reference_compared" and
               [img["sha256"] for img in raw["images"]]==archived["original_photo_hashes"][rpc_id] and
               not result.get("writes",0) and not result.get("geometry_edit_authorized",False),result)
        if first is None:
            first=result
        else:
            return first,result


def remembered_explicit(rpc,leaf,session,first,second,owner,subject,before):
    archived=read(EXACT)
    suggested=first["next_actions"]["inspect_changed_target_material_point"]["prepare_trial_if_selected"]
    explicit=archived["same_explicit_trial_argument"]
    ensure({**suggested["arguments"],"strength":suggested["choose_strength"][0]}==explicit,suggested)
    ensure(host.base.probe(owner,leaf,"NATIVE_AFTER_FIRST_THEN_SECOND_REGION",subject)==before,
           "Two read-only candidates moved or wrote skin")
    measured=invoke(rpc,leaf,"ACTUAL_ENGINEERING_73271_EXACT_COMPARE",archived["requests"]["10"])
    ensure(measured["status"]=="reference_compared" and measured["transfer"]=="supported" and measured["writes"]==0 and
           measured["target"]["triangle"]==measured["reference"]["triangle"]==73271 and
           measured["next_actions"]["prepare_with_confirmed_strength"][0]["arguments"]==explicit,measured)
    selected=follow(rpc,leaf,"ACTUAL_73271_LOCATE",measured["next_actions"]["locate"])
    source=follow(rpc,leaf,"ACTUAL_73271_SOURCE_REGION",selected["next_read"])
    legal=source["next_actions"]["bind_reconstruct_eye"]["arguments"]
    bad=archived["requests"]["13"]
    ensure(legal["protect"]==read(BOOK)["engineering_only"]["native_hard_groups"] and
           bad["protect"]==[*legal["protect"],"other_skin"],legal)
    erroneous={**bad,"region_ref":legal["region_ref"],"evidence_ref":legal["evidence_ref"]}
    rejected=fail(rpc,leaf,"ACTUAL_HISTORICAL_ERROR_WITH_FRESH_PERMISSION",erroneous,"hard_features")
    ensure(host.base.probe(owner,leaf,"NATIVE_AFTER_BIND_REJECTION_BEFORE_TRIAL",subject)==before,
           "Wrong historical binding changed current skin")
    prepared=invoke(rpc,leaf,"EXPLICIT_APPROVED_PREPARATION",explicit,expect_error=None)
    if prepared.get("status")!="prepared":
        return {"eligibility":"native_preparation_rejected","real_original_binding_error":rejected,"actual":prepared}
    ensure(prepared["writes"]==0 and prepared["moved_vertex_count"]==0 and prepared["trial_attempts_remaining"]==1 and
           all(measured[role]["barycentric"]==prepared["selection"][role]["barycentric"]
               and measured[role]["world"]==prepared["selection"][role]["world"] for role in ("target","reference")),prepared)
    put(leaf/"ACTUAL_73271_PREPARED_STAGE.json",{"selected":prepared["selection"],
        "assessment":prepared["assessment"],"comparison":pin(leaf/"ACTUAL_ENGINEERING_73271_EXACT_COMPARE.json")})
    result=preview_finish(rpc,leaf,session,owner,subject,before,explicit,prepared,True)
    return {"eligibility":"actual_preview_and_verified_save","real_original_binding_error":rejected,**result}


def cycle(generation,arm,lane,product):
    began=perf_counter_ns()
    staged()
    bundle=read(product)
    runtime,source=bundle["product"]["identity"],Path(bundle["path"])
    case="wind" if lane=="wind" else "artec"
    gallery=GALLERY
    if lane in ("far_only","normal"):
        gallery=fixture_for_control(lane)
    prior.ROOT,prior.GALLERY=ROOT,gallery
    host.ROOT=prior.prior.retained.ROOT=ROOT
    host.set_source(source)
    ensure(host.older.verify_product(bundle["product"]["commit"])==bundle["product"],"Product identity changed")
    sources=read(gallery)["cases"][case]["sources"]
    original=sources["current"]["source"]
    leaf=ROOT/"engineering"/generation/(arm+"_"+lane)
    leaf.mkdir(parents=True,exist_ok=False)
    receipt={"status":"started","arm":arm,"lane":lane,"current":original,"product":pin(product)}
    owner=None
    try:
        launcher=host.base.load_owner()
        launcher.ASSET_SHAS={original["sha256"]:"observation-to-trial-"+case}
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
        if case=="artec":
            effective["local_refine"]["guided_reference"]["continuation_actions"]=True
        if arm=="B":
            effective["local_refine"]["guided_reference"]["observation_to_trial"]=True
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
                first,second=select_exact(rpc,leaf,session)
                outcome=remembered_explicit(rpc,leaf,session,first,second,owner,subject,before)
            else:
                from candidate085 import exercise
                outcome=exercise(rpc,leaf,session,owner,subject,before,sources,lane)
            receipt["engineering"]=outcome
            observed=host.base.probe(owner,leaf,"SOURCE_AFTER",subject)
            ensure(observed==outcome.get("live_native",before),"Ordinary case left unaccounted geometry")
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


def fixture_for_control(lane):
    original=ROOT.parent/"M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084"/"controlled"/lane/"GALLERY.json"
    destination=ROOT/"fixture"/("GALLERY_"+lane+".json")
    if not destination.exists():
        with destination.open("xb") as fp:
            fp.write(original.read_bytes())
    ensure(destination.read_bytes()==original.read_bytes(),"Control gallery changed from sealed source")
    return destination


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--arm",choices=("A","B"),default="A")
    parser.add_argument("--lane",choices=("main","wind","far_only","normal","preservation"),default="main")
    parser.add_argument("--product",type=Path,default=A_PRODUCT)
    opts=parser.parse_args()
    raise SystemExit(0 if cycle(opts.generation,opts.arm,opts.lane,opts.product) else 1)
