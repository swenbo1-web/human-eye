"""Read only first-layer material sites from one exact frozen Face blend."""
from __future__ import annotations

import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent.parent/"m6_plugin_eye_surface_reconstruction_066"))
from fixture066 import need, pin, put, read


def events(asset, job):
    graph = bpy.context.evaluated_depsgraph_get()
    obj = bpy.context.scene.objects[job["object_name"]]
    mesh = obj.evaluated_get(graph).data
    mesh.calc_loop_triangles()
    transform = np.asarray(obj.matrix_world)
    xyz = np.asarray([tuple(v.co) for v in mesh.vertices]) @ transform[:3,:3].T + transform[:3,3]
    direction = np.asarray(job["axis"], dtype=np.float64)
    angle = np.asarray(job["oblique"], dtype=np.float64)
    scene = bpy.context.scene
    result = []
    for site in job["sites"]:
        start = np.asarray([*site["screen_plane_world_xy"], .55])
        hit, point, normal, face, seen, _ = scene.ray_cast(graph, Vector(start), Vector(-direction), distance=1.1)
        need(hit and seen.original == obj and (np.asarray(normal) @ direction) > .3, "No front first-hit on Face skin")
        possibles = []
        for row in mesh.loop_triangles:
            if row.polygon_index != face:
                continue
            a,b,c = xyz[list(row.vertices)]
            u,v = np.linalg.lstsq(np.column_stack((b-a,c-a)), np.array(point)-a, rcond=None)[0]
            weights = np.array([1-u-v, u, v])
            replay = weights @ xyz[list(row.vertices)]
            miss_mm = float(np.linalg.norm(replay-np.array(point))*1000.)
            if min(weights) > 1e-5 and miss_mm <= .002:
                possibles.append((row, weights, replay, miss_mm))
        need(len(possibles) == 1, "First-hit pose cannot uniquely name a triangle interior")
        row, weights, replay, miss_mm = possibles[0]
        # Independent first front layer on a second measured ray through the same native material point.
        ob_origin = replay + .5*angle
        found, other, _, ob_face, owner, _ = scene.ray_cast(graph, Vector(ob_origin), Vector(-angle), distance=1.)
        miss_angle = float(np.linalg.norm(replay-np.asarray(other))*1000.) if found else None
        verified = bool(found and owner.original == obj and ob_face == face and miss_angle <= .002)
        result.append({"role": site["role"], "verified": verified, "triangle": row.index,
            "corners": list(row.vertices), "loops": list(row.loops),
            "polygon": row.polygon_index, "native_slot": mesh.materials[mesh.polygons[face].material_index].name,
            "barycentric": weights.tolist(), "world": replay.tolist(), "closure_mm": miss_mm,
            "oblique_miss_mm": miss_angle, "passed_oblique_polygon": ob_face if found else None})
    return {"asset": asset, "pose": [scene.frame_current,scene.frame_subframe], "samples": result,
            "evaluated_source_counts": [len(mesh.vertices),len(mesh.loop_triangles)],
            "native_shape_keys": [] if obj.data.shape_keys is None else [k.name for k in obj.data.shape_keys.key_blocks]}


if __name__ == "__main__":
    t0 = perf_counter_ns()
    job_path = Path(sys.argv[sys.argv.index("--")+1])
    job = read(job_path)
    asset = pin(bpy.data.filepath)
    need(asset == job["asset"] and pin(job["mark_design"]["path"]) == job["mark_design"], "Frozen guide intake mismatched")
    out = events(asset, job)
    put(job_path.parent / "NATIVE.json", {"pid": os.getpid(), "wall_ns": perf_counter_ns()-t0, **out})
