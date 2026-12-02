"""Freeze and independently reopen the actual repair photographs for 035."""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
import types

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_last_stroke_review_031"))
import reopened_views031 as archive

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-NEIGHBOR-APPEARANCE-035")
PRIOR=ROOT.with_name("M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034")
PRIOR_032=ROOT.with_name("M6-PLUGIN-REFINE-CENTER-TRANSITION-032")
PRIOR_033=ROOT.with_name("M6-PLUGIN-REFINE-POINT-VISIBILITY-033")
HISTORICAL_025=ROOT.with_name("M6-PLUGIN-REFINE-VISIBLE-CHANGE-025")
DESIGN="beec38305bc4c120812edb277fb3c251442e52f7"
CONTRACT=DESIGN+":docs/M6_PLUGIN_REFINE_NEIGHBOR_APPEARANCE_035_TASK.md"
BASELINE="3d875ca9d9770b0235b04b23403e62dedebc9de3"
PRODUCT="777585174c472f96b1c3aa6bce36dd1b7433e851"
PLAN_REVIEW="verification/m6_after_stroke_visibility_034_review/PICTURE_READBACK.json"
CASES=("face","richie")
VIEWS=("front","target_angle","portrait")
SUBPIXELS=((.5,.5),(.05,.05),(.95,.05),(.05,.95),(.95,.95))
FREEZE=ROOT/"intake/FROZEN.json"
read,write,pin,checked,need=archive.read,archive.write,archive.pin,archive.checked,archive.need


def fixture_case(family):
    slot=PRIOR/"engineering/candidate_001"/(family+"_open")
    body=read(slot/"PRODUCT_REOPEN.json")
    saved=body["save_receipt"]
    verified=body["verification"]["readback"]
    settings=slot/"LIVE_CENTER_TRANSITION_032.json"
    cfg=read(settings)["local_refine"]
    complete=archive.photo_bundle(slot/"COMPLETE.json","complete",saved)
    body_path=pin(slot/"COMPLETE_WIRE.json")
    raw=read(checked(body_path))
    need(raw["isError"] is False and raw["result"]["preview_ref"]==saved["preview_ref"]
         and raw["result"]["evaluated_geometry_sha256"]==saved["evaluated_geometry_sha256"]
         and all(verified["checks"].values()) and body["saved_file_unchanged"],"Prior real client or save custody lost")
    current=pin(saved["path"])
    need(current["sha256"]==saved["saved_sha256"],"034 saved mesh changed")
    prior_pins={}
    for label,folder in (("034_stock",PRIOR/"engineering/stock_002"/(family+"_open")),
                         ("033_candidate",PRIOR_033/"engineering/candidate_verified"/(family+"_open"))):
        old=read(folder/"COMPLETE.json")
        for role,row in complete["images"].items():
            old_row=old["images"][role]
            checked(old_row["file"])
            need(old_row["sha256"]==row["sha256"] and old_row["camera"]==row["camera"],
                 "Ordinary repeated original render identity changed")
        prior_pins[label]=pin(folder/"COMPLETE.json")
    frozen_031=read(PRIOR_032/"scoring"/(family+"_candidate_visual")/"accepted/REQUEST.json")
    product=read(PRIOR/"candidate/PRODUCT.json")["product"]
    need(product["commit"]==PRODUCT,"Wrong validated product source")
    modules={name:pin(PRIOR/"candidate/src/human_eye_plugin"/name) for name in archive.SOURCE_FILES}
    selected, stroke=archive.inverse_state(saved["object"],saved,cfg["registration"])
    job={**frozen_031, "case":family,"delivery":current,"actual_delivery_verification":pin(slot/"PRODUCT_REOPEN.json"),
         "object":saved["object"],"accepted_layer":selected,"stroke_layer":stroke,"worker":pin(archive.__file__),
         "actual_preview_ref":saved["preview_ref"],"actual_saved_host_pid":saved["saved_host_pid"],
         "actual_product_reopen_pid":verified["pid"],"actual_appearance_sha256":complete["body"]["render_appearance_sha256"],
         "actual_geometry_sha256":{"source":saved["base_geometry_sha256"],"accepted":saved["selected_geometry_sha256"],
                                   "preview":saved["evaluated_geometry_sha256"]},
         "published":complete["images"],"published_sampling":{"target_angle":complete["body"]["regional_sampling"]},
         "roles":list(VIEWS), "product_modules":modules}
    for row in job["assets030"].values():
        checked(row)
    names={"source":"ORIGINAL_NATIVE","accepted":"SELECTED_MEDIUM","preview":"ACTUAL_TRIAL"}
    arrays={state:pin(slot/(label+"_ARRAYS.npz")) for state,label in names.items()}
    return {"family":family,"receipts":{"view":body_path,"view_publication":complete["pin"],
              "save_verification":pin(slot/"PRODUCT_REOPEN.json"),"geometry_tool_result":pin(slot/"READ_DETECTION_POINTS.json"),
              "old_repeated_picture_hashes":prior_pins},"reference":cfg["measurement"]["reference"],
            "fixed_scope":cfg["center_permission"]["vertices"],"hard_regions":cfg["registration"]["hard_regions"],
            "settings":pin(settings),"native_original_medium_and_trial":arrays,"render_job":job}


def freeze():
    cases={name:fixture_case(name) for name in CASES}
    intake=FREEZE.parent
    intake.mkdir(parents=True,exist_ok=False)
    control=HISTORICAL_025/"runtime/formal_audit_001"
    audit=read(control/"AUDIT.json")
    rows={}
    for slot in ("s03","s04"):
        images_dir=control/slot/"view_01"
        rows[slot]={"before":pin(images_dir/"front_before.png"),"after":pin(images_dir/"front_preview.png")}
    path=intake/"PLANNING_034_PICTURE_READBACK.json"
    with path.open("xb") as out:
        out.write(subprocess.check_output(["git","show",DESIGN+":"+PLAN_REVIEW],cwd=HERE.parents[1]))
    design=subprocess.check_output(["git","rev-parse",CONTRACT],cwd=HERE.parents[1],text=True).strip()
    need(design=="864470cf1094afd0643e8ccff2ad2090e1eed2ea","Planning contract byte identity changed")
    write(FREEZE,{"contract":CONTRACT,"contract_blob":design,"product":PRODUCT,"families":cases,
                  "planning_picture_counts":pin(path),"historical_zero_geometry":{"audit":pin(control/"AUDIT.json"),
                    "slots":rows},
                  "screening":[1,2,4,8],"strict_reminder":{"threshold_8bit":4,"block_shape":[3,3],
                    "less_or_equal_to_max_per_pixel_repeat_is_noise":True,"camera":"fixed_original_native_resolution"},
                  "product_inspection_scope":"Faces incident to authorized native points plus one shared-edge ring; ROI is the union of their pre/post pixel bounding rectangles. All frame pixels >=4 are also traced separately for legacy replication.",
                  "native_visibility":{"samples":SUBPIXELS,"same_triangle_both_endpoints":True,
                                        "scene_bvh_alignment_m":0.000002}})


def triangles_at_scope(faces, allowed):
    primary=np.flatnonzero(np.isin(faces,allowed).any(axis=1))
    sides=np.sort(np.stack((faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]),axis=1),axis=2)
    seeds=set(map(tuple,sides[primary].reshape(-1,2)))
    return np.flatnonzero([any(tuple(edge) in seeds for edge in group) for group in sides])


def footprint(world, faces, ids, camera, height, width):
    transform=np.asarray(camera["world_camera"])
    right,up,back=transform[:3,:3].T
    need(np.allclose(transform[:3,:3].T@transform[:3,:3],np.eye(3),atol=2e-6),"Non-orthonormal registered camera")
    w,h=camera["full_resolution"]
    need(w==h,"Frozen orthographic renderer assumes a square source")
    ox,oy=(camera["crop"] or (0,0))[:2]
    q=world-transform[:3,3]
    xy=(np.column_stack((q@right,-q@up))/camera["scale"]+.5)*w-[ox,oy]
    bounds=xy[faces[ids]]
    low=np.maximum(0,np.floor(bounds.min(axis=1)).astype(int))
    high=np.minimum([width,height],np.ceil(bounds.max(axis=1)).astype(int)+1)
    mask=np.zeros((height,width),dtype=bool)
    for (x0,y0),(x1,y1) in zip(low,high,strict=True):
        if x1>x0 and y1>y0:
            mask[y0:y1,x0:x1]=True
    return mask


def rgb(path):
    from PIL import Image
    with Image.open(path) as picture:
        return np.asarray(picture.convert("RGB"))


def mapping_inputs(row, out):
    t0=perf_counter_ns()
    with np.load(checked(row["native_original_medium_and_trial"]["accepted"]),allow_pickle=False) as medium, \
         np.load(checked(row["native_original_medium_and_trial"]["preview"]),allow_pickle=False) as trial:
        faces=medium["triangles"]
        need(np.array_equal(faces,trial["triangles"]),"Native topology changed across repair")
        roi=triangles_at_scope(faces,row["fixed_scope"])
        for role in VIEWS:
            before,after=(row["render_job"]["published"][role+"_"+state] for state in ("before","preview"))
            camera=before["camera"]
            rasters=[rgb(checked(receipt["file"])) for receipt in (before,after)]
            height,width=rasters[0].shape[:2]
            domain=footprint(medium["world"],faces,roi,camera,height,width) | footprint(
                        trial["world"],faces,roi,camera,height,width)
            difference=np.max(np.abs(rasters[0].astype(np.int16)-rasters[1].astype(np.int16)),axis=2)
            y,x=np.where(domain | (difference>=4))
            np.savez_compressed(out/(role+"_INPUTS.npz"),xy=np.column_stack((x,y)).astype(np.int32),
                                roi_mask=domain,roi_faces=np.isin(np.arange(len(faces)),roi))
    return {"mapping_input_wall_ns":perf_counter_ns()-t0,
            "map_inputs":{role:pin(out/(role+"_INPUTS.npz")) for role in VIEWS}}


def native_map_worker(path):
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    job=read(path)
    work_start=perf_counter_ns()
    row=job["frozen_row"]
    module_dir=checked(job["product_modules"]["local_refine_native.py"]).parent
    package=types.ModuleType("_m6_035_reopened_native")
    package.__path__=[str(module_dir)]
    sys.modules[package.__name__]=package
    native=importlib.import_module(package.__name__+".local_refine_native")
    source=bpy.context.scene
    saved_file=checked(job["delivery"])
    subject=source.objects[job["object"]]
    need(bpy.app.background and saved_file==Path(bpy.data.filepath).resolve(),"Incorrect independent Blender source")
    need([o.name for o in source.objects if o.type=="MESH" and not o.hide_render]==[subject.name],
         "Unknown competing rendered scene surface")
    key_blocks=subject.data.shape_keys.key_blocks
    medium_key,stroke_key=(key_blocks[name] for name in (job["accepted_layer"],job["stroke_layer"]))
    units=read(checked(row["settings"]))["local_refine"]["registration"]["units_m"]
    hits={}
    reports={}
    for label,weights in (("source",(0,0)),("accepted",(1,0)),("preview",(1,1))):
        started=perf_counter_ns()
        medium_key.value,stroke_key.value=weights
        bpy.context.view_layer.update()
        mesh=native.mesh_read(subject)
        with np.load(checked(row["native_original_medium_and_trial"][label]),allow_pickle=False) as arrays:
            pairs=(("world",mesh.world),("evaluated",mesh.points),("source",mesh.base),("matrix",mesh.matrix),
                   ("triangles",mesh.faces),("loops",mesh.loops),("polygons",mesh.polygons))
            need(all(raw.dtype==arrays[k].dtype and raw.shape==arrays[k].shape and raw.tobytes()==arrays[k].tobytes()
                     for k,raw in pairs),"Actual reopened native geometry drift")
        need(mesh.geometry()==job["actual_geometry_sha256"][label],"Actual reopened geometry hash differs")
        reports[label]={"verified_whole_native_arrays":True,"geometry_sha256":mesh.geometry(),
                        "native_read_wall_ns":perf_counter_ns()-started}
        if label=="source":
            continue
        dg=bpy.context.evaluated_depsgraph_get()
        tree=BVHTree.FromPolygons(mesh.world.tolist(),mesh.faces.tolist(),all_triangles=True)
        hits[label]={}
        ray_start=perf_counter_ns()
        for role in VIEWS:
            with np.load(checked(job["map_inputs"][role]),allow_pickle=False) as record:
                xy=record["xy"]
            camera=job["published"][role+"_before"]["camera"]
            m=np.asarray(camera["world_camera"])
            right,up,back=m[:3,:3].T
            width,height=camera["full_resolution"]
            ox,oy=(camera["crop"] or (0,0))[:2]
            screen=((xy[:,None,:]+[ox,oy]+np.asarray(SUBPIXELS)[None,:,:])/[width,height]-.5)*camera["scale"]
            origins=m[:3,3]+screen[:,:,0,None]*right-screen[:,:,1,None]*up
            direction=Vector(-back)
            out=np.full((len(xy),len(SUBPIXELS)),-1,dtype=np.int32)
            for index, block in enumerate(origins):
                for sample, start in enumerate(block):
                    origin=Vector(start)
                    hit,point,_,polygon,owner,_=source.ray_cast(dg,origin,direction)
                    location,_,triangle,_=tree.ray_cast(origin,direction)
                    if (hit and owner.original==subject and triangle is not None
                            and mesh.polygons[triangle]==polygon and (location-point).length*units<=.000002):
                        out[index,sample]=triangle
            hits[label][role]=out
        reports[label]["mapped_rays_wall_ns"]=perf_counter_ns()-ray_start
    maps={}
    for role in VIEWS:
        with np.load(checked(job["map_inputs"][role]),allow_pickle=False) as request:
            destination=path.parent/(role+"_MAP.npz")
            np.savez_compressed(destination,xy=request["xy"],roi_mask=request["roi_mask"],roi_faces=request["roi_faces"],
                                before_hits=hits["accepted"][role],after_hits=hits["preview"][role])
            maps[role]={"map":pin(destination),"actual_total_native_rays":10*len(request["xy"])}
    checked(job["delivery"])
    write(path.parent/"REOPEN.json",{"pid":__import__("os").getpid(),"state":job["state"],"case":row["family"],
              "maps":maps,"states":reports,"whole_wall_ns":perf_counter_ns()-work_start})


def capture(generation):
    plan=read(FREEZE)
    out=ROOT/"captures"/generation
    out.mkdir(exist_ok=False,parents=True)
    for name in CASES:
        row=plan["families"][name]
        family=out/name
        family.mkdir()
        jobs=row["render_job"]
        repeats={}
        for state,label in (("accepted","before"),("preview","after")):
            observed, process=archive.launch(jobs,state,family/("repeat_"+label),archive.BLENDER,100)
            repeats[label]={"worker":pin(family/("repeat_"+label)/"REOPEN.json"),"wall_ns":process["total_ns"],
                            "views":observed["views"]}
        prepared=mapping_inputs(row,family)
        mapped, process=archive.launch({**jobs,"worker":pin(__file__),"frozen_row":row,**prepared},
                                       "mapping",family/"maps",archive.BLENDER,120)
        write(family/"RESULT.json",{"family":name,"intake":pin(FREEZE),"repeats":repeats,"maps":mapped["maps"],
                                    "native_mapping":pin(family/"maps/REOPEN.json"),"cost":{
                                     "prepare_inputs_wall_ns":prepared["mapping_input_wall_ns"],
                                     "mapping_process_wall_ns":process["total_ns"]}})
        print(name, "read-only repeat and mapping complete", flush=True)
    write(out/"RESULT.json",{"capture_generation":generation,"intake":pin(FREEZE),
                         "families":{name:pin(out/name/"RESULT.json") for name in CASES}})


if __name__=="__main__":
    if "--" in sys.argv:
        request,=sys.argv[sys.argv.index("--")+1:]
        native_map_worker(Path(request).resolve(strict=True))
    else:
        parser=argparse.ArgumentParser(description=__doc__)
        parser.add_argument("action",choices=("freeze","capture"))
        parser.add_argument("--generation",default="ordinary_001")
        args=parser.parse_args()
        freeze() if args.action=="freeze" else capture(args.generation)
