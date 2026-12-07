"""Qualification through the fixed production stdio and isolated Blender host."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

from stage092 import A, FIXTURE, INDEX, PAST, PRODUCT, ROOT, VERIFY, ensure, exact, pin, put, read

sys.path.insert(0,str(VERIFY/"m6_plugin_subdivided_skin_visibility_090/engineering"))
import check090 as old

from candidate081 import native_arrays
from candidate086 import actual_save,actual_revert
from candidate088 import verify_review_images
from check079 import follow,invoke

host=old.host
TOOL="human_eye_local_refine"
PRESERVE=["lower_lid","contralateral_eye","other_skin"]
SURFACE_TARGET_SEED=PAST/"consumer/lee_perry_smith/app_pre_001/ARMED.json"


def visual_spec(registration):
    def view(camera):
        mat=camera["world_camera"]
        return {"position":[r[3] for r in mat[:3]],"up":[r[1] for r in mat[:3]],
            "back":[r[2] for r in mat[:3]],"target":[0.,0.,0.],"scale":camera["scale"],"crop":None}
    cams=registration["observation"]["cameras"]
    return {"size":1440,"coarse_current_scene":True,"neutral_studio":True,
            "views":{"front":view(cams["front"]),"portrait":view(cams["front"]),"target_angle":view(cams["oblique"])}}


def case_sources(lane, record):
    gallery=read(exact(record["galleries"][lane]))
    return gallery["cases"]["artec"]["sources"]


def stage_config(leaf,owner,support,record,package,lane,tag,registered_case):
    source=case_sources(lane,record)["current"]
    out=leaf/"delivery"
    out.mkdir()
    session="m6-reference-"+tag
    active={"workspace":str(ROOT),"input_blend":str(owner.workspace/"input.blend"),
            "input_sha256":source["source"]["sha256"],"output_root":str(out),"registration":{},"session_id":session}
    obs=record["public_registration"]["observation"]
    if lane=="opposite":
        seed=read(SURFACE_TARGET_SEED)["local_refine"]["surface_target"]
        active["surface_target"]={**seed,"observation":obs,**record["public_registration"]["chart"]}
    else:
        index=record["galleries"][lane]
        if registered_case!="artec":
            registered=read(exact(index))["cases"]["artec"]
            index=put(leaf/"REGISTERED_GALLERY.json",{"cases":{registered_case:registered}})
        active["guided_reference"]={"manifest":index,"case":registered_case,"allow_selection":True}
        if lane=="same_side" and record["eligible_for_configured_write_trial"]:
            active.update(expression_repair=record["public_permit"],visual=visual_spec(record["public_registration"]),
                         trial_limits={"strengths":["moderate"],"attempts":1},
                         reopen={"blender_path":support["blender"]["path"],"blender_sha256":support["blender"]["sha256"]})
            active["guided_reference"].update(observation_to_trial=True,reviewed_draft_decision=True)
        else:
            active["same_side_review"]={"observation":obs,"mode":"same_topology","history":record["history_solver"],
                "fit":[],"held":[],"evaluate":[],"repeat_mm":.021,"pose_hint":"same_pose"}
    identity=package["product"]["identity"]
    file=leaf/"ARMED_EFFECTIVE.json"
    put(file,{"schema_version":"1.0","enabled":True,"observe_on_prompt":False,"project_root":package["path"],
              "state_file":str(leaf/"STATE.json"),"audit_file":str(leaf/"AUDIT.jsonl"),"quad_size":128,"max_sessions":4,
              "request_budget_s":110.,"expected_identity":{"source_sha256":identity["source_sha256"]},
              "blender":{"host":owner.host,"port":owner.port,"timeout_s":105.},"local_refine":active})
    return file,session


def point(lane,record,session,*,feature="horizontal_relief"):
    sources=case_sources(lane,record)
    aid="a" if lane=="same_side" else "c"
    return {"op":"compare_reference","session_id":session,"feature":feature,"preserve":PRESERVE,
            "target":{"image_ref":sources["current"]["views"]["front"]["image_ref"],"pixel":record["points"][aid]["pixel"]},
            "reference":{"image_ref":sources["historical"]["views"]["front"]["image_ref"],"pixel":record["points"]["b"]["pixel"]}}


def fresh_region(lane,record,session,*,both_current=False):
    args=point(lane,record,session)
    args["measurement_detail"]="points"
    args["include_originals"]=True
    for key in ("target","reference"):
        x,y=(round(x) for x in args[key].pop("pixel"))
        if key=="reference" and both_current:
            x=1440-x
            args[key]["image_ref"]=args["target"]["image_ref"]
        args[key]["box"]={"x1":x-54,"x2":x+54,"y1":y-34,"y2":y+35}
    return args


def verify_no_write(body):
    ensure(not body.get("writes",0) and not body.get("geometry_edit_authorized",False)
           and body.get("status") not in {"previewed","verified","saved"},"Read query crossed into writes")


def real_foreground(rpc,leaf,owner,subject,prepared_request,world):
    host.base.gui_qa(owner,"ADD_PRIVATE_FOREGROUND",f"""import bpy
point={world!r}
mesh=bpy.data.meshes.new('Temporary verification face')
x,y,z=point
mesh.from_pydata([(x-.00020,y-.00020,z+.001),(x+.00020,y-.00020,z+.001),
                  (x+.00020,y+.00020,z+.001),(x-.00020,y+.00020,z+.001)],[],[(0,1,2,3)])
mesh.update()
obj=bpy.data.objects.new('Temporary verification foreground',mesh)
bpy.context.scene.collection.objects.link(obj)
bpy.context.view_layer.update()
print(obj.name)
""",leaf)
    try:
        reply=invoke(rpc,leaf,"FOREGROUND_PREPARATION_REFUSED",prepared_request,expect_error=None)
        verify_no_write(reply)
        ensure(reply.get("status")!="prepared","Physically blocked target unexpectedly got a trial")
        return pin(leaf/"FOREGROUND_PREPARATION_REFUSED.json")
    finally:
        host.base.gui_qa(owner,"REMOVE_PRIVATE_FOREGROUND","""import bpy
obj=bpy.data.objects['Temporary verification foreground']
mesh=obj.data
bpy.data.objects.remove(obj,do_unlink=True)
bpy.data.meshes.remove(mesh)
bpy.context.view_layer.update()
print('removed')
""",leaf)


def drive(rpc,owner,leaf,session,record,lane,before,mode,result):
    listing=rpc.rpc("tools/list",{})["tools"]
    put(leaf/"TOOLS.json",listing)
    schema=next(item["inputSchema"] for item in listing if item["name"]==TOOL)
    ensure(len(listing)==7,"Actual ordinary tool list differs")
    result["catalogue"]=pin(leaf/"TOOLS.json")
    if lane=="opposite":
        args={"op":"assess_surface_target","session_id":session,"pictures":"overview","detail":"sections"}
        read_back=invoke(rpc,leaf,"ACTUAL_OPPOSITE_DESCRIPTOR",args,expect_error=None)
        verify_no_write(read_back)
        ensure(read_back["status"]=="assessed" and read_back["writes"]==0,read_back)
        bad=invoke(rpc,leaf,"NO_OPPOSITE_WRITE_PERMIT",
            {"op":"preview","session_id":session,"scope_ref":"not-issued","edit":"reconstruct_eye","strength":"moderate"},
            expect_error=True)
        result.update(status="readonly_assessed",ordinary_query=pin(leaf/"ACTUAL_OPPOSITE_DESCRIPTOR.json"),
                      refusal=pin(leaf/"NO_OPPOSITE_WRITE_PERMIT.json"))
        return
    sources=case_sources(lane,record)
    gallery_refs=[sources["current"]["views"][name]["image_ref"] for name in ("front","oblique")]
    gallery_refs.append(sources["historical"]["views"]["front"]["image_ref"])
    gallery=invoke(rpc,leaf,"ACTUAL_SOURCE_GALLERY",{"op":"reference_gallery","session_id":session,"image_refs":gallery_refs})
    verify_no_write(gallery)
    region=invoke(rpc,leaf,"ACTUAL_BOX_IN_REGISTERED_SOURCES",fresh_region(lane,record,session),expect_error=None)
    verify_no_write(region)
    picked=point(lane,record,session)
    effect=invoke(rpc,leaf,"ACTUAL_EXACT_REGISTERED_POINTS",picked,expect_error=None)
    verify_no_write(effect)
    cheek=invoke(rpc,leaf,"ACTUAL_CHEEKWARD_REGISTRATION",point(lane,record,session,feature="cheekward_slope"),
                 expect_error=None)
    verify_no_write(cheek)
    result.update(gallery_response=pin(leaf/"ACTUAL_SOURCE_GALLERY.json"),
         ordinary_query=pin(leaf/"ACTUAL_BOX_IN_REGISTERED_SOURCES.json"),exact_query=pin(leaf/"ACTUAL_EXACT_REGISTERED_POINTS.json"),
         orthogonal_query=pin(leaf/"ACTUAL_CHEEKWARD_REGISTRATION.json"))
    if lane=="light":
        ensure(effect.get("transfer")!="supported" and cheek.get("transfer")!="supported",
               "Same-shape relight granted a geometry direction")
        bad=invoke(rpc,leaf,"NO_RELIT_WRITE_PERMIT",{**picked,"op":"prepare_reference_trial","strength":"moderate"},
                   expect_error=True)
        result.update(status="readonly_assessed",refusal=pin(leaf/"NO_RELIT_WRITE_PERMIT.json"))
        return
    # Against a different side of the current file the old same-side permit is not authority.
    opposite=invoke(rpc,leaf,"ACTUAL_CURRENT_ONLY_OTHER_SIDE_BOX",fresh_region(lane,record,session,both_current=True),
                    expect_error=None)
    verify_no_write(opposite)
    result["current_side_comparison"]=pin(leaf/"ACTUAL_CURRENT_ONLY_OTHER_SIDE_BOX.json")
    if mode=="read" or not record["eligible_for_configured_write_trial"]:
        result["status"]="readonly_assessed"
        return
    subject=sources["current"]["object_name"]
    preparation={**picked,"op":"prepare_reference_trial","strength":"moderate"}
    if mode=="guards":
        bad=invoke(rpc,leaf,"WRONG_PRIVATE_SESSION",
                   {**preparation,"session_id":"not-this-scope"},expect_error=True)
        verify_no_write(bad)
        host.base.gui_qa(owner,"REAL_EXTERNAL_TRANSFORM",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
bpy.app.driver_namespace["091_native_held_pos"]=obj.location.copy()
obj.location.z+=.00025
bpy.context.view_layer.update()
print(tuple(obj.location))
""",leaf)
        try:
            expired=invoke(rpc,leaf,"TRUE_CHANGED_GEOMETRY_REFUSES_OLD_SELECTION",preparation,expect_error=None)
            verify_no_write(expired)
            ensure(expired.get("status")!="prepared","Actual external geometry still received write continuation")
        finally:
            host.base.gui_qa(owner,"RESTORE_OWNED_EXTERNAL_TRANSFORM",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
obj.location=bpy.app.driver_namespace.pop("091_native_held_pos")
bpy.context.view_layer.update()
print(tuple(obj.location))
""",leaf)
        covered=real_foreground(rpc,leaf,owner,subject,preparation,record["points"]["a"]["world"])
        result.update(status="real_guards_held",stale=pin(leaf/"TRUE_CHANGED_GEOMETRY_REFUSES_OLD_SELECTION.json"),
                      actual_foreground=covered)
        return
    prepared=invoke(rpc,leaf,"GENUINE_MEDIUM_PREPARATION",preparation,expect_error=None)
    result["preparation"]=pin(leaf/"GENUINE_MEDIUM_PREPARATION.json")
    verify_no_write(prepared)
    if prepared.get("status")!="prepared":
        result.update(status="ordinary_trial_refused",reason=prepared.get("reason",prepared.get("error")))
        return
    ensure(prepared["trial_attempts_remaining"]==1,prepared)
    native_arrays(leaf,owner,subject,"ACTUAL_NATIVE_BEFORE")
    preview=follow(rpc,leaf,"ORDINARY_MEDIUM_PREVIEW",prepared["next_actions"]["preview"],expect_error=None)
    result["preview"]=pin(leaf/"ORDINARY_MEDIUM_PREVIEW.json")
    if preview.get("status")!="previewed":
        native_arrays(leaf,owner,subject,"REFUSED_PREVIEW_RESTORED")
        result.update(status="ordinary_trial_refused",reason=preview.get("reason",preview.get("error")))
        return
    active=host.base.probe(owner,leaf,"ACTUAL_ACTIVE_MEDIUM",subject)
    native_arrays(leaf,owner,subject,"ACTUAL_NATIVE_PREVIEW")
    ref=preview["preview_ref"]
    pictures=invoke(rpc,leaf,"SAME_DRAFT_NEUTRAL_ORIGINALS",
                    {"op":"view_preview","session_id":session,"preview_ref":ref,"view_set":"decision"})
    photo=verify_review_images(leaf,pictures,ref)
    review=invoke(rpc,leaf,"ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION",
                  {"op":"review","session_id":session,"preview_ref":ref})
    visible_trial=preview.get("deformation_visibility",{})
    matches=review["checks"]["status"]=="pass" and visible_trial.get("status")=="clear"
    keep=matches and mode=="save"
    closure=(actual_save if keep else actual_revert)(rpc,leaf,session,owner,subject,before,active,preview,pictures["reviewed_draft"])
    result.update(status="trial_saved" if keep else "trial_reverted",images=photo,
                  physical_checks_passed=matches,**closure)


def run(generation,lane,product,kind,registered):
    started=perf_counter_ns()
    record=read(INDEX)
    package=read(product)
    host.ROOT=ROOT
    host.set_source(Path(package["path"]))
    ensure(host.older.verify_product(package["product"]["commit"])==package["product"],"Wrong product source identity")
    original=case_sources(lane,record)["current"]["source"]
    leaf=ROOT/"engineering"/generation/lane
    leaf.mkdir(parents=True,exist_ok=False)
    result={"status":"opening","lane":lane,"mode":kind,"input":original,"product":pin(product),
            "gallery":record["galleries"][lane],"registration_case_key":registered}
    owner=None
    try:
        launcher=host.base.load_owner()
        launcher.ASSET_SHAS={original["sha256"]:"Private scene "+lane}
        support=launcher.prepare()
        owner=launcher.Owned(leaf/"native",original,support,{"cycle_id":ROOT.name,"status":"available","token":generation})
        subject=record["public_registration"]["observation"]["object_name"]
        host.base.gui_qa(owner,"SCENE_ADMISSION","import bpy\nbpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(bpy.context.scene.frame_current)\n",leaf)
        config,session=stage_config(leaf,owner,support,record,package,lane,generation+"-"+lane.replace("_","-"),registered)
        result["actual_config"]=pin(config)
        before=host.base.probe(owner,leaf,"SOURCE_BEFORE",subject)
        result["host_ready_ns"]=perf_counter_ns()-started
        with host.r1.client(leaf/"stdio",config,package["product"]["identity"]) as rpc:
            result["client_ready_ns"]=perf_counter_ns()-started
            drive(rpc,owner,leaf,session,record,lane,before,kind,result)
            after=host.base.probe(owner,leaf,"SOURCE_AFTER",subject)
            ensure(after==result.get("live_native",before),"Undeclared native movement")
    except Exception:
        result.update(status="driver_or_scope_refusal",error=traceback.format_exc())
    finally:
        if owner is not None:
            result["closed"]=host.r1.closed_owner(owner)
        result["source_unchanged"]=pin(original["path"])==original
        result["wall_ns"]=perf_counter_ns()-started
        put(leaf/"RESULT.json",result)
    print(lane,result["status"],round(result["wall_ns"]/1e9,3),flush=True)


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--lane",action="append",required=True,choices=("same_side","opposite","light"))
    cli.add_argument("--product",type=Path,default=PRODUCT)
    cli.add_argument("--mode",choices=("read","guards","revert","save"),default="save")
    cli.add_argument("--key",default="artec",choices=("artec","registered"))
    opt=cli.parse_args()
    for lane in opt.lane:
        run(opt.generation,lane,opt.product,opt.mode,opt.key)
