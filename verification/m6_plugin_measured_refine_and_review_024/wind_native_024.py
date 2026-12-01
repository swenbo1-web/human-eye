"""Independently re-read the exact Wind files and verify their shape changes."""
from __future__ import annotations

import argparse
from pathlib import Path
import os
import subprocess
import sys
from time import perf_counter_ns

import numpy as np



HERE = Path(__file__).resolve().parent
OLD_DIR = HERE.parent / "m6_plugin_local_refine_entry_021"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")


def worker():
    sys.path.insert(0,str(OLD_DIR))
    import fixture_native
    anchor = sys.argv.index("--")
    fixture_native.ROOT = Path(sys.argv[anchor+1]).resolve(strict=True)
    fixture_native.run(sys.argv[anchor+2])


def run_child(folder, sealed, root, layer):
    folder.mkdir(parents=True,exist_ok=False)
    blender_profile=folder/"profile"
    blender_profile.mkdir()
    request=folder/"REQUEST.json"
    wind.write(request,{"input":sealed,"render":False,"exercise_key":layer})
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
    for key in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","TEMP","TMP"):
        env[key]=str(blender_profile)
    cmd=[str(BLENDER),"--background","--factory-startup","--disable-autoexec","-t","2",sealed["path"],
         "--python-exit-code","21","--python",str(Path(__file__).resolve()),"--",str(root),str(request)]
    t=perf_counter_ns()
    with (folder/"BLENDER.log").open("xb") as log:
        process=subprocess.Popen(cmd,env=env,cwd=folder,stdin=subprocess.DEVNULL,stdout=log,
                                 stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            ret=process.wait(timeout=60)
        except subprocess.TimeoutExpired:
            process.kill()
            ret=process.wait(timeout=10)
    wind.write(folder/"PROCESS.json",{"pid":process.pid,"exit_code":ret,"elapsed_ns":perf_counter_ns()-t,
        "source":sealed,"protected_source_unchanged":wind.pin(Path(sealed["path"]))==sealed,"command":cmd,
        "log":wind.pin(folder/"BLENDER.log")})
    wind.need(ret==0,"Independent Blender read failed")
    doc=wind.read(folder/"NATIVE_REOPEN.json")
    wind.need(doc["pid"]==process.pid and doc["input"]==sealed,"Incorrect independently read file")
    return doc


def matrix_facts(reg, arrays, role):
    baseline=arrays["original"]
    computed=arrays[role]
    stable=("base","native_triangles","triangle_loops","native_polygons","authored_corner_normals","matrix_world")
    invariant={k:bool(np.array_equal(baseline[k],computed[k])) for k in stable}
    wind.need(all(invariant.values()),"Authored native keys, topology or transform drifted")
    delta=(computed["points"].astype(np.float64) - baseline["points"]) @ baseline["matrix_world"][:3,:3].T
    delta*=float(reg["units_m"])*1000
    mov=np.any(delta!=0, axis=1)
    magnitude=np.linalg.norm(delta,axis=1)
    outside=~np.isin(np.arange(len(delta)),reg["transition_vertices"])
    hard={k:int(np.count_nonzero(mov[i])) for k,i in reg["hard_regions"].items()}
    wind.need(mov.any() and not any(hard.values()) and not np.any(mov & outside),"Unauthorized physical displacement")
    ids=reg["source_vertices"]
    placed=np.array(reg["barycentric"]) @ delta[ids]
    direction=np.array(reg["view_direction_outward"])
    projected=delta[mov]@direction
    wind.need((projected>0).all(),"Shape did not move outward on the known mesh")
    return {"stable_arrays":invariant,"hard_moved_points":hard,"outside_moved_points":int(np.count_nonzero(mov & outside)),
            "moved_points":int(mov.sum()),"maximum_mm":float(magnitude.max()),
            "anchor_displacement_along_registered_axis_mm":float(placed@direction),"motion_world_mm":placed.tolist(),
            "xyz_offset_largest_orthogonal_mm":float(np.linalg.norm(delta[mov]-projected[:,None]*direction,axis=1).max())}


def verify(out, prior_run):
    out.mkdir(exist_ok=False)
    started=perf_counter_ns()
    plan_path=wind.ROOT/"wind_assets_001/PLAN.json"
    plan=wind.read_plan(plan_path)
    previous=wind.read(prior_run)
    # The runner's saved candidate was produced only after its own contact/orientation guard.
    wind.need(previous["status"]=="pass","Engineering cannot present an unqualified guess")
    fixture=out/"fixture"
    fixture.mkdir()
    reg=wind.read(wind.route.repair.checked(plan["registration"]))
    wind.route.own_copy(plan["registration"],fixture/"REGISTRATION.json")
    sources={"original":plan["asset"],"old":plan["old_draft"],"new":previous["delivery"]}
    copied={k:wind.route.own_copy(v,fixture/f"{k}.blend") for k,v in sources.items()}
    layer="Human Eye · Local Lift"
    states={k:run_child(fixture/k,ref,out,None if k=="original" else layer) for k,ref in copied.items()}
    wind.need(len({r["pid"] for r in states.values()})==3
              and all(r["registered_frame"]==reg["frame"] and r["meters_per_scene_unit"]==reg["units_m"]
                      and r["saved_source_object"]==reg["object_name"] for r in states.values()), "Past and current native pose drifted")
    proof={}
    for k in ("old","new"):
        state=states[k]
        exercise=state["independent_editable_key_check"]
        wind.need(exercise["key"]==layer and exercise["reopened_initial_value"]==1.0
                  and exercise["zero_weight_geometry_sha256"]==states["original"]["evaluated_geometry_sha256"]
                  and exercise["restored_geometry_exact"],"Weight toggle does not return exactly to base and actual candidate")
        wind.need(state["scene_objects"]==states["original"]["scene_objects"],"Unrelated object changed")
        proof[k]={"exact_weight_zero_equivalent":True,"actual_editable_layer":layer}
    pins={k:wind.route.repair.checked(v["mesh_input_arrays"]) for k,v in states.items()}
    handles={k:np.load(v,allow_pickle=False) for k,v in pins.items()}
    try:
        for k in ("old","new"):
            summary=matrix_facts(reg,handles,k)
            proof[k].update(summary)
            if wanted := previous.get("chosen_peak_mm") if k=="new" else plan["previous_geometry"]["maximum_displacement_mm"]:
                wind.need(abs(wanted-summary["maximum_mm"])<1e-6,"Measured physical peak differs from serialized preview")
        diff=proof["new"]["anchor_displacement_along_registered_axis_mm"]-proof["old"]["anchor_displacement_along_registered_axis_mm"]
        wind.need(diff>0 and not np.array_equal(handles["new"]["points"],handles["old"]["points"]),
                  "New draft reuses the old selected geometry")
    finally:
        for opened in handles.values():
            opened.close()
    wind.write(out/"RESULT.json",{"status":"pass","sources":sources,"plan":wind.pin(plan_path),
        "processing":{k:wind.pin(fixture/k/"PROCESS.json") for k in states},
        "native_proof":{k:wind.pin(fixture/k/"NATIVE_REOPEN.json") for k in states},"proof":proof,
        "actual_new_minus_old_anchor_lift_mm":diff,"known_target_depth":False,"elapsed_ns":perf_counter_ns()-started})


if __name__ == "__main__":
    if "--" in sys.argv:
        worker()
    else:
        import wind024 as wind
        cli=argparse.ArgumentParser(description=__doc__)
        cli.add_argument("out",type=Path)
        cli.add_argument("result",type=Path)
        args=cli.parse_args()
        verify(args.out.resolve(),args.result.resolve())
