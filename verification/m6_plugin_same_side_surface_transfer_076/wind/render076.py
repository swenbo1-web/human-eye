"""Reopen native references, render both fixed old camera views, and confirm old actual first hits."""
from pathlib import Path
import os
import sys
from time import perf_counter_ns

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from wind076 import BLENDER, HERE, RAW, _run_blender, load, receipt, write


def worker(job_path,directory):
    import bpy
    from mathutils import Vector
    from native037 import _mesh_data, _rows

    started=perf_counter_ns()
    job=load(job_path)
    if receipt(bpy.data.filepath)!=job["source"]:
        raise ValueError("Reopened an unexpected source")
    sys.path[:0]=[str(HERE.parents[1]/"m6_plugin_fengchi_native_refine_016")]
    import render_common as style
    scene=bpy.context.scene
    obj=scene.objects[job["object"]]
    deps=bpy.context.evaluated_depsgraph_get()
    resolved=obj.evaluated_get(deps)
    mesh=resolved.data
    actual=_mesh_data(mesh,np.asarray(resolved.matrix_world,dtype=float))
    with np.load(job["arrays"]["path"],allow_pickle=False) as expected:
        keys=("world","triangles","polygons","triangle_loops","matrix")
        equal=all(np.array_equal(actual[key],expected[key]) for key in keys)
        uv=(_rows(mesh.uv_layers[0].uv,"vector",2,np.float32))
        identical_uv=np.array_equal(uv,expected["uv" if job["historical"] else "uv_0"])
    if not equal or not identical_uv:
        raise ValueError("Independent reopened native geometry or UV coordinates differ")
    rays=[]
    for label,path in job["physical_ray_samples"].items():
        for i,witness in enumerate(path):
            for role in ("front","target_angle"):
                camera=np.asarray(job["registered_camera"][role]["world_camera"])
                p=np.asarray(witness["world"])
                back=camera[:3,2]
                distance=(camera[:3,3]-p)@back
                center=p+distance*back
                hit,value,_normal,poly,owner,_=scene.ray_cast(deps,Vector(center),Vector(-back),distance=distance+.02)
                same=bool(hit and owner.original==obj and poly==witness["polygon"])
                gap=float(np.linalg.norm(np.asarray(value)-p)*1000.) if hit else None
                rays.append({"line":label,"position_index":i,"view":role,"source_polygon":witness["polygon"],
                             "actual_polygon":int(poly),"verified":same and gap<=.002,"error_mm":gap})
    style.SIZE=1440
    takes={}
    with style.studio() as (studio,camera):
        studio.collection.objects.link(obj)
        studio.frame_set(scene.frame_current,subframe=scene.frame_subframe)
        for role in ("front","target_angle"):
            output=directory/(role+".png")
            row=style.render_view(studio,camera,role,"neutral",output)
            expected=job["registered_camera"][role]
            if row["scale"]!=expected["scale"] or not np.array_equal(row["world_camera"],expected["world_camera"]):
                raise ValueError("Comparison image changed the frozen camera or scale")
            takes[role]={**row,"file":receipt(output)}
    if receipt(bpy.data.filepath)!=job["source"]:
        raise ValueError("Read-only image rendering changed source bytes")
    write(directory/"RENDERED.json",{"pid":os.getpid(),"native_loop_position_uv_exact":equal and identical_uv,
        "source":job["source"],"views":takes,"actual_source_rays":rays,"verified_rays":sum(r["verified"] for r in rays),
        "maximum_matching_error_mm":max((r["error_mm"] for r in rays if r["verified"]),default=None),
        "workbench_neutral_same_scale_and_optics":True,"writes_to_source":0,"wall_ns":perf_counter_ns()-started})


def shoot(generation):
    root=RAW/generation
    root.mkdir(exist_ok=False)
    old=load(RAW/"construct_001/SOURCES.json")
    freeze=load(RAW/"FROZEN.json")["sources"]
    assessment=load(RAW/"analysis_001/RESULTS.json")
    report={}
    for k,f,native in ((True,old["historical_reconstruction"],old["native_archive"]),
                       (False,old["source"],old["native_current"])):
        stage="historical" if k else "current"
        child=root/stage
        child.mkdir()
        rays=({name:[r["front"] for r in line["historical"]["projected_points"] if r["proof"]=="same_native_polygon"]
              for name,line in assessment["section"].items()} if k else {})
        job={"source":f,"historical":k,"arrays":native,"object":old["current_object"],
             "registered_camera":load(freeze["camera"]["path"]),"physical_ray_samples":rays}
        process=_run_blender(BLENDER,job,child,100,worker=HERE/"render076.py",required_result="RENDERED.json")
        report[stage]={"receipt":receipt(child/"RENDERED.json"),"closed":process}
    write(root/"RESULT.json",report)


if __name__=="__main__":
    if "--" in sys.argv:
        worker(*map(Path,sys.argv[sys.argv.index("--")+1:]))
    else:
        shoot(sys.argv[1] if len(sys.argv)>1 else "render_001")
