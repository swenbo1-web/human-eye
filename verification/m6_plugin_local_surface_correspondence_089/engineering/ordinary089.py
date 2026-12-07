"""Exercise fixed local correspondence inputs through normal production stdio."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

from fixture089 import BOOK, ROOT, STOCK, VERIFY, ensure, exact, pin, put, read

sys.path.insert(0, str(VERIFY / "m6_plugin_refine_reference_shape_intent_088/engineering"))
from prepare088 import host, prior
from check079 import invoke


PAIR_INDEX = ROOT / "gallery/dev_002/PAIR_INDEX.json"
OLD = ROOT.parent / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076"
TOOL = "human_eye_local_refine"
WIND_BOXES = ({"x1":735,"y1":790,"x2":850,"y2":865},{"x1":690,"y1":770,"x2":830,"y2":845})
PLANE_BOX = {"x1":510,"y1":510,"x2":930,"y2":930}
PRESERVE = ("lower_lid","contralateral_eye","other_skin")
MODE = "reindexed_intact_faces_or_interior_fans"


def configure(leaf, owner, product_source, identity, gallery, case, arm, history=None, continuity=False,
              plane_observation=None):
    gallery_path = exact(gallery) if isinstance(gallery, dict) else Path(gallery)
    specimen = read(gallery_path)["cases"][case]["sources"]
    current, historical = specimen["current"], specimen["historical"]
    recipe_name = ("p/c02/continuous/ARMED.json" if case == "artec" else
                   "consumer/wind/app_pre_001/ARMED.json")
    recipe = read(OLD/recipe_name)
    local = recipe["local_refine"]
    out = leaf/"delivery"
    out.mkdir()
    local.update(workspace=str(ROOT),input_blend=str(owner.workspace/"input.blend"),
                 input_sha256=current["source"]["sha256"],output_root=str(out),registration={},
                 guided_reference={"manifest":pin(gallery_path),"case":case,"allow_selection":True,
                                   "observation_to_trial":True,"reviewed_draft_decision":True})
    if case == "artec":
        ensure(history is not None,"No independently evaluated historical source for ordinary solver registration")
        exact(history)
        expression = local["expression_repair"]
        expression["references"] = [{"name":"Actual registered historical geometry","path":history["path"],
                                     "bytes":history["bytes"],"sha256":history["sha256"]}]
        actual_authority = expression["same_side_history"]
        actual_authority["historical_blend_sha256"] = historical["source"]["sha256"]
        if arm == "B" and continuity:
            actual_authority["material_continuity"] = MODE
        local["visual"]["neutral_studio"] = True
        local["guided_reference"]["continuation_actions"] = True
    if plane_observation is not None:
        ensure(case=="wind" and history is not None and not continuity, "Plane control must be read-only")
        local["same_side_review"]={"observation":plane_observation, "mode":"same_topology", "history":history,
            "fit":[], "held":[], "evaluate":[], "repeat_mm":.021, "pose_hint":"same_pose"}
    settings = {**recipe,"project_root":str(product_source),"state_file":str(leaf/"STATE.json"),
              "audit_file":str(leaf/"AUDIT.jsonl"),"blender":{**recipe["blender"],"host":owner.host,"port":owner.port},
              "expected_identity":{"source_sha256":identity["source_sha256"]},"local_refine":local}
    config=leaf/"ARMED_EFFECTIVE.json"
    put(config,settings)
    return config,local["session_id"]


def region(session, boxes, *, view="front", feature="horizontal_relief", include_originals=True):
    return {"op":"compare_reference","session_id":session,
            "target":{"source":"current","view":view,"box":boxes[0]},
            "reference":{"source":"historical","view":view,"box":boxes[1]},
            "feature":feature,"preserve":list(PRESERVE),"measurement_detail":"points","include_originals":include_originals}


def invoke_region(rpc,leaf,name,request,sources,role):
    body=invoke(rpc,leaf,name,request)
    ensure(body["status"]=="regional_reference_compared" and not body["writes"] and not body["geometry_edit_authorized"],body)
    limit=read(leaf/(name+".json"))
    matched=[]
    for original in body["originals"]:
        view=sources[original["source"]]["views"][role]
        ensure(original["sha256"]==view["file"]["sha256"] and original["image_ref"]==view["image_ref"],original)
        if original["content_index"] is not None:
            matched.append(view["file"]["sha256"])
    ensure(matched==[part["sha256"] for part in limit["images"]], limit["images"])
    return body


def regions(rpc,leaf,session,sources,lane,arm,continuity):
    if lane=="wind":
        boxes={"changed":WIND_BOXES}
        view,feature="oblique","cheekward_slope"
    elif lane=="plane":
        boxes={"changed":(PLANE_BOX,PLANE_BOX)}
        view,feature="front","horizontal_relief"
    else:
        frozen=read(BOOK)["planning_source_probe"]["public_front_boxes"]
        boxes={key:(box,box) for key,box in frozen.items()}
        view,feature="front","horizontal_relief"
    summaries={}
    for label,pair in boxes.items():
        args=region(session,pair,view=view,feature=feature,include_originals=label=="changed")
        tag="ORDINARY_"+label.upper()
        body=invoke_region(rpc,leaf,tag,args,sources,view)
        coverage={role:body[role]["coverage"] for role in ("target","reference")}
        summaries[label]={"receipt":pin(leaf/(tag+".json")),"coverage":coverage,
             "restoration":body["repair_direction"],"work":body["regional_work"],
             "same_location_history":{role:body[role]["same_location_history"] for role in coverage}}
        for role,data in coverage.items():
            ensure(data["attempted"]==81,data)
            identity=summaries[label]["same_location_history"][role]
            if lane in ("wind","plane") or (continuity and arm=="A"):
                ensure(data["paired_same_material_location"]==0 and body["repair_direction"]["status"]=="unknown" and
                       identity["correspondence_missing_reason"] is not None,body)
                if continuity and arm=="A":
                    ensure(identity["correspondence_missing_reason"]=="ordered_native_surface_differs_no_material_map",
                           identity)
            if continuity and arm=="B":
                material_points=body[role].get("material_points")
                ensure(material_points is not None and len(material_points)==81 and
                       sum(item["status"]=="matched" for item in material_points)==data["paired_same_material_location"] and
                       all(item["native_endpoint_error_mm"]<=.008 for item in material_points if item["status"]=="matched"),
                       (role,data,body.get("material_index_work")))
            if lane=="same_index":
                ensure(data["paired_same_material_location"] >= 64,coverage)
            if label=="normal" and data["paired_same_material_location"]:
                ensure(identity["inward"]==identity["outward"]==0,identity)
        if lane in ("wind","plane"):
            ensure(not body["observation_to_trial"]["candidates"],body["observation_to_trial"])
    return summaries


def exercise(generation,arm,lane,product,entry,trial,controls,legacy=False):
    began=perf_counter_ns()
    packet=read(product)
    runtime,source=packet["product"]["identity"],Path(packet["path"])
    gallery=entry["gallery"]
    case=entry["case"]
    sources=read(exact(gallery))["cases"][case]["sources"]
    base=sources["current"]["source"]
    exact(base)
    host.ROOT=prior.prior.retained.ROOT=ROOT
    host.set_source(source)
    ensure(host.older.verify_product(packet["product"]["commit"])==packet["product"],"Wrong source export")
    leaf=ROOT/"engineering"/generation/(arm+"_"+lane)
    leaf.mkdir(parents=True,exist_ok=False)
    record={"status":"started","arm":arm,"lane":lane,"current":base,"product":pin(product),"gallery":gallery}
    owner=None
    try:
        launcher=host.base.load_owner()
        launcher.ASSET_SHAS={base["sha256"]:"M6 089 private "+lane}
        owner=launcher.Owned(leaf/"native",base,launcher.prepare(),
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
        history=entry.get("history_solver")
        continuity=entry.get("continuity_from_builder",False)
        config,session=configure(leaf,owner,source,runtime,gallery,case,arm,history,continuity,entry.get("observation"))
        before=host.base.probe(owner,leaf,"SOURCE_BEFORE",subject)
        record["host_ready_ns"]=perf_counter_ns()-began
        with host.r1.client(leaf/"stdio",config,runtime) as rpc:
            listing=rpc.rpc("tools/list",{})["tools"]
            put(leaf/"TOOLS.json",listing)
            ordinary_tool=next(tool for tool in listing if tool["name"]==TOOL)
            ensure(len(listing)==7 and "compare_reference" in ordinary_tool["inputSchema"]["properties"]["op"]["enum"],
                   "Ordinary comparison is not in the real seven-tool catalogue")
            record["client_ready_ns"]=perf_counter_ns()-began
            record["ordinary"]=regions(rpc,leaf,session,sources,lane,arm,continuity)
            if trial or controls:
                from trial089 import more
                record["trial_or_controls"]=more(rpc,leaf,owner,subject,before,session,sources,lane,entry,trial,controls,legacy)
            after=host.base.probe(owner,leaf,"SOURCE_AFTER",subject)
            expected=before
            if trial=="save":
                expected=record["trial_or_controls"].get("live_native",before)
            ensure(after==expected,"An unaccounted edit changed the private scene")
        record["status"]="passed" if not trial or record["trial_or_controls"]["score_gate_passed"] else "physics_or_effect_gate_failed"
    except Exception:
        record.update(status="failed",error=traceback.format_exc())
    finally:
        if owner is not None:
            record["closed"]=host.r1.closed_owner(owner)
        record["wall_ns"]=perf_counter_ns()-began
        record["source_unchanged"]=pin(base["path"])==base
        put(leaf/"RESULT.json",record)
    print(leaf,record["status"],record["wall_ns"]/1e9,flush=True)
    return record["status"]=="passed"


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--arm",choices=("A","B"),default="A")
    cli.add_argument("--lane",action="append",required=True)
    cli.add_argument("--product",type=Path,default=STOCK)
    cli.add_argument("--pairs",type=Path,default=PAIR_INDEX)
    cli.add_argument("--trial",choices=("revert","save"))
    cli.add_argument("--controls",action="store_true")
    cli.add_argument("--legacy-material-point",action="store_true")
    opt=cli.parse_args()
    entries=read(opt.pairs)["pairs"]
    passed=[exercise(opt.generation,opt.arm,lane,opt.product,entries[lane],opt.trial,opt.controls,opt.legacy_material_point)
            for lane in opt.lane]
    raise SystemExit(0 if all(passed) else 1)
