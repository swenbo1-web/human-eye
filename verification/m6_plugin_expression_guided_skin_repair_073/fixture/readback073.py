"""Obtain original or resulting native geometry from a separately opened Blender file."""
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_visible_seam_reference_072"/"independent"))
from fixture import get_mesh,optics,render,read,put,pin,column


def coordinates(obj):
    graph=bpy.context.evaluated_depsgraph_get()
    evaluated=obj.evaluated_get(graph)
    mesh=evaluated.to_mesh()
    try:
        matrix=np.asarray(evaluated.matrix_world,dtype=np.float64)
        point=column(mesh.vertices,"co",3,np.float32)
        world=point@matrix[:3,:3].T+matrix[:3,3]
    finally:
        evaluated.to_mesh_clear()
    return world*1000.


def enumerate_keys(obj):
    blocks=getattr(obj.data.shape_keys,"key_blocks",[]) or []
    return [{"name":key.name,"value":key.value,"mute":key.mute,
             "relative":key.relative_key.name,"group":key.vertex_group} for key in blocks]


def acquire(job,leaf):
    began=perf_counter_ns()
    source=pin(bpy.data.filepath)
    if job["source"]!=source:
        raise ValueError("Independent Blender reopened wrong source")
    meta=read(job["approved"]["path"])
    obj=bpy.context.scene.objects[meta["object_name"]]
    geometry=get_mesh(obj)
    state=enumerate_keys(obj)
    base=coordinates(obj)
    np.savez_compressed(leaf/"NATIVE.npz",**geometry,world_mm=base,faces=geometry["triangles"])
    controls={}
    key_name=job.get("verify_layer")
    if job.get("check_photos"):
        controls["current_photos"]=render(leaf/"original_views",obj,optics(meta))
    if key_name:
        layer=obj.data.shape_keys.key_blocks[key_name]
        previous=layer.value
        layer.value=0.
        bpy.context.view_layer.update()
        off=coordinates(obj)
        if job.get("check_photos"):
            controls["disabled_photos"]=render(leaf/"disabled_views",obj,optics(meta))
        layer.value=previous
        bpy.context.view_layer.update()
        on=coordinates(obj)
        np.savez_compressed(leaf/"REVERSIBILITY.npz",enabled=base,disabled=off,restored=on)
        controls.update({"verified_layer":key_name,"enabled_value":previous,"exact_restored":bool(np.array_equal(base,on)),
                         "reversibility":pin(leaf/"REVERSIBILITY.npz")})
    if pin(bpy.data.filepath)!=source or enumerate_keys(obj)!=state:
        raise ValueError("Read-only check changed the source or keys")
    return {"source":source,"source_registered":job["approved"],"pid":os.getpid(),
            "world_units":"mm","native":pin(leaf/"NATIVE.npz"),"key_state":state,"controls":controls,
            "wall_ns":perf_counter_ns()-began}


if __name__ == "__main__":
    job_path=Path(sys.argv[sys.argv.index("--")+1]); job=read(job_path)
    put(job_path.parent/"RESULT.json",acquire(job,job_path.parent))
