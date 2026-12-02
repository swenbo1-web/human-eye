"""Call a new unmodified Blender for each real Wind depth witness."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run040 as run

TARGET, BLOCKER = 49991, 49994
POINT = (-0.4806400706012479, 1.430882173637519, 1.498667227742954)


def axis_projection(points, origin, continuing, dominant):
    lateral = [axis for axis in range(3) if axis != dominant]
    points = np.asarray(points, dtype=np.float64)
    offset = (origin[dominant]-points[...,dominant])/continuing[dominant]
    return (points+offset[...,None]*continuing)[...,lateral]


def original_weights(path, reg):
    ray=reg["visibility_ray"]
    origin=np.asarray(ray["origin_world"])
    vector=np.asarray(ray["direction_world"])
    dominant=np.argmax(np.abs(vector))
    with np.load(path,allow_pickle=False) as source:
        tri=source["world"][source["triangles"][TARGET]]
        a,b,c=axis_projection(tri,origin,vector,dominant)
        p=axis_projection(POINT,origin,vector,dominant)
        x,y=np.linalg.solve(np.stack((b-a,c-a),axis=1),p-a)
        result=[float(1-x-y),float(x),float(y)]
    run.need(all(w>0 for w in result),"Predeclared witness left native target interior")
    return result


def stock_probe(job_path, leaf):
    from mathutils import Vector
    import bpy

    job=run.read(job_path)
    source=job["source"]
    reg=job["registration"]
    s=bpy.context.scene
    ob=s.objects[reg["object_name"]]
    if ob.mode!="OBJECT":
        bpy.context.view_layer.objects.active=ob
        bpy.ops.object.mode_set(mode="OBJECT")
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m=ev.data;m.calc_loop_triangles()
    target,blocker=(m.loop_triangles[j] for j in (TARGET,BLOCKER))
    target_world=sum((w*(ev.matrix_world@m.vertices[v].co) for w,v in
                      zip(job["weights"],target.vertices,strict=True)),Vector())
    origin=Vector(reg["visibility_ray"]["origin_world"])
    direction=Vector(reg["visibility_ray"]["direction_world"]).normalized()
    dom=max(range(3),key=lambda key:abs(direction[key]))
    start=target_world+(origin[dom]-target_world[dom])/direction[dom]*direction
    hit,xyz,normal,native_row,owner,matrix=s.ray_cast(bpy.context.evaluated_depsgraph_get(),start,direction,
                            distance=reg["visibility_ray"]["max_distance_world"])
    verdict=hit and owner.original==ob and native_row==blocker.polygon_index
    run.put(leaf/"RAY.json",{"pid":__import__("os").getpid(),"frame":[s.frame_current,s.frame_subframe],
         "source":source,"ray_start":list(start),"ray_direction":list(direction),
         "target_row":TARGET,"target_polygon":int(target.polygon_index),"target_vertices":list(target.vertices),
         "scope_original_vertices":reg["source_vertices"],"material_weights":job["weights"],
         "material_point_world":list(target_world),"reported_blocker_row":BLOCKER,
         "blocker_polygon":int(blocker.polygon_index),"blocker_vertices":list(blocker.vertices),
         "owner":owner.original.name if hit else None,"first_native_polygon":int(native_row) if hit else None,
         "first_hit_world":list(xyz) if hit else None,"first_expected_blocker":bool(verdict),
         "actual_gap_mm":float((target_world-xyz).dot(direction))*reg["units_m"]*1000 if hit else None})


def drive(out):
    out.mkdir(parents=True,exist_ok=False)
    family=run.read(run.INTAKE)["assets"]["wind"]
    prior=run.ROOT/"engineering/baseline_controls_001"
    weights=original_weights(prior/"wind_open_subtle/NATIVE_BEFORE.npz",run.read(run.checked(family["registration"])))
    assets={"before":family["asset"]}
    for dose in ("subtle","light"):
        entry=run.read(prior/f"wind_open_{dose}/CASE.json")
        assets[dose]=entry["cold"]["artifact"]
    result={}
    for name,source in assets.items():
        leaf=out/name
        leaf.mkdir()
        host=run.previous.audit._run_blender(run.previous.audit.BLENDER,
            {"source":source,"registration":run.read(run.checked(family["registration"])), "weights":weights},
            leaf,120,worker=__file__,required_result="RAY.json")
        data=run.read(leaf/"RAY.json")
        result[name]={"host":host,"ray":run.pin(leaf/"RAY.json"),
                     "actual_first_expected_blocker":data["first_expected_blocker"],"gap_mm":data["actual_gap_mm"]}
    run.put(out/"RESULT.json",{"type":"independent ordinary Blender read of native first hits; no writes","stages":result})


if __name__=="__main__":
    if "--" in sys.argv:
        stock_probe(*map(Path,sys.argv[sys.argv.index("--")+1:]))
    else:
        parser=argparse.ArgumentParser()
        parser.add_argument("output",type=Path)
        drive(parser.parse_args().output)
