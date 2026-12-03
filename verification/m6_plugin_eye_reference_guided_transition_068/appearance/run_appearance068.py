"""Create an exact read-only Wind eye appearance factorial with original native camera receipts."""

from hashlib import file_digest
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
from time import perf_counter_ns as now

import numpy as np


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
PROJECT = VERIFY.parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068/appearance")
R067 = ROOT.parents[1]/"M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067"/"vision"
BASE_REG = ROOT.parents[1]/"M6-PLUGIN-DENT-REPAIR-022"/"fixture_wind"/"REGISTRATION.json"
REVIEW = "d964a77e3c:verification/m6_eye_damage_067_review/HISTORY.json"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
FACTORS = {"original":("v21","v21",False,False), "g21_n21":("v21","v21",True,True),
           "g21_n22":("v21","v22",True,False), "g22_n21":("v22","v21",True,True),
           "g22_n22":("v22","v22",True,False), "repeat_g21_n21":("v21","v21",True,False)}


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path":str(path), "sha256":file_digest(stream,"sha256").hexdigest(), "bytes":path.stat().st_size}


def put(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as out:
        json.dump(value,out,ensure_ascii=False,indent=2,allow_nan=False)


def run_worker(folder, source, job):
    folder.mkdir(parents=True,exist_ok=False)
    origin = Path(source["file"])
    source_pin = pin(origin)
    assert source_pin["sha256"] == source["file_sha256"]
    local = folder/"input.blend"
    shutil.copyfile(origin,local)
    assert pin(local)["sha256"] == source_pin["sha256"]
    config = folder/"JOB.json"
    put(config,{**job,"out":str(folder),"source_sha":source_pin["sha256"],"object":source["object"]})
    command = [str(BLENDER),"-b","--factory-startup","--disable-autoexec","-t","2",str(local),
               "--python-exit-code","1","--python",str(HERE/"native_appearance068.py"),"--",str(config)]
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
    profile = folder/"isolated_profile"
    profile.mkdir()
    env["BLENDER_USER_RESOURCES"] = str(profile)
    start = now()
    with (folder/"BLENDER.log").open("xb") as stdout:
        with subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=stdout,stderr=subprocess.STDOUT,cwd=folder,
                              env=env,creationflags=subprocess.CREATE_NO_WINDOW) as child:
            put(folder/"SPAWN.json",{"pid":child.pid,"argv":command})
            try:
                code = child.wait(timeout=210)
            except subprocess.TimeoutExpired:
                child.kill()
                code = child.wait(timeout=10)
    intact = pin(origin) == source_pin and pin(local)["sha256"] == source_pin["sha256"]
    finished = {"pid":child.pid, "exit":code, "wall_ns": now()-start, "source_files_unchanged":intact,
                "actual":pin(folder/("NATIVE.json" if job["stage"]=="snapshot" else "ACTUAL.json")) if code==0 else None}
    put(folder/"CLOSED.json",finished)
    print(folder.name, code, round(finished["wall_ns"]/1e9,3), flush=True)
    return finished


def pixels(world, views, size):
    camera = np.asarray(views["matrix"],dtype=float)
    return (np.asarray(world)-camera[:3,3]) @ camera[:3,:2] * np.array([1,-1]) * size / views["scale"] + size/2


def freeze(snapshot, actual, model, reg):
    size = actual["images"]["front"]["width"]
    assert size == actual["images"]["front"]["height"] == 1440 and actual["views"]["front"]["scale"] == .112
    points = model["independent_actual_model_points"]
    single = next(iter(points.values()))[0]
    model_point = single["actual_native_source"]
    assert model_point["native_triangle"]==49682 and reg["source_triangle"]==50570
    assert model_point["world"] and reg["point_world"]
    T = {"registered":(reg["source_triangle"],reg["barycentric"],reg["point_world"]),
         "protected_model":(model_point["native_triangle"],model_point["barycentric"],model_point["world"])}
    lid = reg["hard_regions"]["lower_lid"]
    view_table = actual["views"]
    box, = [item["px"] for item in model["first"]["boxes"]]
    masks = {"model_box": box, "scope_halo_px":64,"skin_slots":[0,4]}
    world = snapshot["coords"] @ snapshot["matrix"][:3,:3].T + snapshot["matrix"][:3,3]
    front_xy = pixels(world,view_table["front"],size)
    lower,upper=np.asarray(box[:2]),np.asarray(box[2:])
    crop=((front_xy>=lower-16)&(front_xy<=upper+16)).all(axis=1)
    near_depth=(np.abs(world[:,0]-float(T["registered"][2][0]))<=.021)
    traced=world[crop & near_depth]
    assert len(traced) > 70
    analyses={}
    for name,spec in view_table.items():
        all_points=pixels(np.vstack([traced,*[value[2] for value in T.values()]]),spec,size)
        overlap=np.concatenate([np.floor(all_points.min(axis=0))-13,np.ceil(all_points.max(axis=0))+13]).astype(int)
        analyses[name]=np.clip(overlap,0,size).tolist()
    return {**masks,"analysis_boxes":analyses, "size":size,"views":view_table,
            "anchors":{name:{"triangle":item[0],"barycentric":item[1],"original_world":item[2],"lid_ids":lid}
                       for name,item in T.items()},
            "transition_ids":reg["transition_vertices"],"lid_ids":lid,"contralateral_ids":reg["hard_regions"]["contralateral_eye"],
            "scope_definition":"actual front model box expanded 64 native pixels, visible skin materials 0 and 4 only. "
            "Geometry in diagnostic field excludes any vertices incident on a non-skin material. Other material, texture, UV, color "
            "attributes, camera, lamps and non-target vertices held at V21. Normal replacements use actual V22 loop vectors within same scope. "
            "This is a diagnostic influence window including protected skin only in memory, not licensed editable support.",
            "render048":str(VERIFY/"m6_plugin_refine_opposite_eye_048"/"render048.py"),
            "studio048":str(VERIFY/"m6_plugin_fengchi_native_refine_016"/"render_common.py")}


def run(generation):
    destination=ROOT/generation
    destination.mkdir(parents=True,exist_ok=False)
    history=json.loads(subprocess.check_output(["git","show",REVIEW],cwd=PROJECT))
    models={"v21":history["bench_v21"],"v22":history["refined_v22"]}
    state={}
    with ThreadPoolExecutor(max_workers=2) as pool:
        submitted={key:pool.submit(run_worker,destination/("read_"+key),source,{"stage":"snapshot"})
                   for key,source in models.items()}
        state={key:promise.result() for key,promise in submitted.items()}
    if not all(receipt["exit"]==0 and receipt["source_files_unchanged"] for receipt in state.values()):
        raise RuntimeError("Input source native snapshots did not close cleanly")
    source_receipt=R067/"rasters/near_001/s01/RENDER.json"
    model_receipt=R067/"private_score/ACTUAL_067.json"
    actual=read(source_receipt)
    assert actual["input"]["sha256"]==models["v21"]["file_sha256"]
    a=destination/"read_v21"/"NATIVE.npz"
    b=destination/"read_v22"/"NATIVE.npz"
    with np.load(a,allow_pickle=False) as data:
        recipe=freeze(data,actual,read(model_receipt)["cases"]["s01"],read(BASE_REG))
    freeze_file=destination/"FROZEN.json"
    put(freeze_file,{"native_inputs":state,"ordinary_camera_receipt":pin(source_receipt),"model_point_receipt":pin(model_receipt),
                    "license_registration":pin(BASE_REG),"factor_plan":FACTORS,"recipe":recipe,
                    "pixel_delta_threshold":{"floor_dn":3,"max_stat_without_native_support":"report_unknown",
                                             "measured_from_repeated_same_state":"p99+1 floor for each aperture"},
                    "grid_counts_include_only":"geometric first layer; shader alpha is not inferred by the native ray",
                    "closed_at_ns":now()})
    results={}
    # One render at a time keeps the true EEVEE rig and GPU state comparable.
    for name,(geom,normal,controlled,maps) in FACTORS.items():
        results[name]=run_worker(destination/name,models["v21"],{**recipe,"stage":"render","v21":str(a),"v22":str(b),
                                 "geometry":geom,"normals":normal,"controlled":controlled,"need_maps":maps})
    put(destination/"SUMMARY.json",{"frozen":pin(freeze_file),"closed":results,"model_calls":0,"asset_saves":0,"all_processes_reaped":True})
    return all(row["exit"]==0 and row["source_files_unchanged"] for row in results.values())


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("generation")
    a=p.parse_args()
    raise SystemExit(0 if run(a.generation) else 1)
