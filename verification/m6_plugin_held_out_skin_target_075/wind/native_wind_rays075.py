"""Check saved-native first-layer witnesses using actual scene.ray_cast in Blender."""
from collections import Counter
from pathlib import Path
import os
import sys
from time import perf_counter_ns

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_refine_local_profile_037"))
from native037 import load, receipt, write


def check(job_path,destination):
    import bpy
    from mathutils import Vector

    started=perf_counter_ns()
    job=load(job_path)
    if receipt(bpy.data.filepath)!=job["source"]:
        raise ValueError("Wrong original .blend in actual first-hit process")
    scene=bpy.context.scene
    subject=scene.objects[job["registration"]["object_name"]]
    current=[scene.frame_current,scene.frame_subframe]
    if current!=job["registration"]["frame"]:
        raise ValueError("Wrong frame for native rays")
    graph=bpy.context.evaluated_depsgraph_get()
    rows=[]
    summary=Counter()
    for line in job["queries"]:
        for view,witness in (("front",line["front"]),(line["side"]+"_angle",line["oblique"])):
            if witness is None:
                continue
            camera=np.asarray(job["cameras"][view]["world_camera"])
            outward=camera[:3,2]
            expected=np.asarray(witness["world"])
            ray_to_camera=float((camera[:3,3]-expected)@outward)
            origin=expected+ray_to_camera*outward
            hit,point,_normal,polygon,obj,_=scene.ray_cast(graph,Vector(origin),Vector(-outward),distance=ray_to_camera+.02)
            owner=obj.original.name_full if obj else None
            expected_owner=subject.name_full if witness["owner"]=="subject" else job["occluder_array_sources"][witness["owner"]]["source"]
            error=float(np.linalg.norm(np.asarray(point)-expected)*job["registration"]["units_m"]*1000) if hit else None
            confirmed=bool(hit and owner==expected_owner and polygon==witness["polygon"] and error<=.002)
            summary[f"{line['claimed']}/{line['side']}/{view}/{('agreed' if confirmed else 'disagreed')}"]+=1
            rows.append({"line":line["line"],"kind":line["kind"],"index":line["index"],"side":line["side"],
                         "qualifier":line["claimed"],"view":view,"actual_owner":owner,"actual_polygon":polygon,
                         "expected_owner":expected_owner,"expected_polygon":witness["polygon"],"error_mm":error,
                         "position_and_polygon_match":confirmed})
    if receipt(bpy.data.filepath)!=job["source"]:
        raise ValueError("Ray check changed the source file")
    write(destination/"RAYS.json", {"pid":os.getpid(),"source":job["source"],"counts":dict(summary),"rows":rows,
        "maximum_verified_error_mm":max((row["error_mm"] for row in rows if row["position_and_polygon_match"]),default=None),
        "native_wall_ns":perf_counter_ns()-started})


if __name__=="__main__":
    check(*map(Path,sys.argv[sys.argv.index("--")+1:]))
