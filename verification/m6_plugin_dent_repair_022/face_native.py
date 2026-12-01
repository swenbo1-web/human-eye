"""Independent native Face fixture registration and readback on actual Blender files."""
from __future__ import annotations

from hashlib import file_digest
from heapq import heappop, heappush
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as source:
        hexdigest = file_digest(source, "sha256").hexdigest()
    return {"path": str(path), "sha256": hexdigest, "bytes": path.stat().st_size}


def rows(collection, member, n, dtype):
    result = np.empty((len(collection), n), dtype=dtype)
    collection.foreach_get(member, result.ravel())
    return result


def native(mesh, evaluated):
    mesh.calc_loop_triangles()
    evaluated.calc_loop_triangles()
    faces = rows(evaluated.loop_triangles, "vertices", 3, np.int32)
    loops = rows(evaluated.loop_triangles, "loops", 3, np.int32)
    polygons = rows(evaluated.loop_triangles, "polygon_index", 1, np.int32).ravel()
    if not (np.array_equal(faces, rows(mesh.loop_triangles, "vertices", 3, np.int32))
            and np.array_equal(loops, rows(mesh.loop_triangles, "loops", 3, np.int32))
            and np.array_equal(polygons, rows(mesh.loop_triangles, "polygon_index", 1, np.int32).ravel())
            and np.array_equal(rows(evaluated.loops, "vertex_index", 1, np.int32)[loops, 0], faces)):
        raise ValueError("Face evaluated vertex and corner identities cannot be tied to the source mesh")
    attribute = mesh.attributes.get("custom_normal")
    authored = np.asarray([tuple(row.value) for row in attribute.data], np.int16) if attribute else np.empty((0, 2), np.int16)
    return {"points": rows(evaluated.vertices, "co", 3, np.float32), "base": rows(mesh.vertices, "co", 3, np.float32),
            "faces": faces, "loops": loops, "polygons": polygons, "authored": authored,
            "normals": rows(evaluated.corner_normals, "vector", 3, np.float32)}


def project(points, matrix, width, height, scale):
    # These are the same continuous camera coordinates from which the 018
    # registered integer samples and hand-drawn face-guide band were located.
    offsets = (points - matrix[:3, 3]) @ matrix[:3, :2]
    return np.array([width / 2, height / 2]) + offsets * np.array([width / scale, -height / scale])


def connected(vertices, edges, seeds):
    graph = {}
    for i,j in edges:
        if vertices[i] and vertices[j]:
            graph.setdefault(int(i), []).append(int(j))
            graph.setdefault(int(j), []).append(int(i))
    present = set(seeds)
    frontier = list(seeds)
    while frontier:
        for j in graph.get(frontier.pop(), []):
            if j not in present:
                present.add(j)
                frontier.append(j)
    return np.asarray(sorted(present), dtype=np.int32)


def brush_support(eligible, edges, points, anchor, seeds, radius):
    # Qualification uses live geodesic membership and its boundary only; it
    # never fits a surface or predicts effects relative to normal.
    adjacency = {}
    boundary = set()
    for i,j in edges:
        if eligible[i] and eligible[j]:
            d = float(np.linalg.norm(points[i]-points[j]))
            adjacency.setdefault(int(i), []).append((int(j),d))
            adjacency.setdefault(int(j), []).append((int(i),d))
        elif eligible[i] != eligible[j]:
            boundary.add(int(i if eligible[i] else j))
    initial = {i: float(np.linalg.norm(points[i] - anchor)) for i in seeds}
    best = {i: d for i,d in initial.items() if d < radius}
    pending = [(d,i) for i,d in best.items()]
    pending.sort()
    while pending:
        dist,i = heappop(pending)
        if best[i] != dist:
            continue
        for j,weight in adjacency.get(i, []):
            trial=dist+weight
            if trial < min(radius,best.get(j,np.inf)):
                best[j]=trial
                heappush(pending,(trial,j))
    return len(best.keys() - boundary)


def register(scene, obj, data, matrix, job):
    camera = job["camera"]
    guide = job["mark"]
    width,height = camera["resolution"]
    scale = camera["ortho_scale"]
    view = np.asarray(camera["matrix_world"],np.float64)
    pixel = guide["anchor_pixel"]
    axis = view[:3, 2]
    origin = (view[:3, 3] + view[:3, 0] * (pixel[0]-width/2)*scale/width
              + view[:3, 1] * (height/2-pixel[1])*scale/height)
    hit, location, normal, polygon, hit_obj, _ = scene.ray_cast(
        bpy.context.evaluated_depsgraph_get(),Vector(origin),Vector(-axis),distance=1.0)
    if not hit or hit_obj.original != obj or np.dot(np.asarray(normal), axis) < .25:
        raise ValueError("Published Face guide anchor is not a confirmed outward first hit")
    triangle, = np.flatnonzero(data["polygons"] == polygon)
    at = np.asarray(location,np.float64)
    points = data["points"] @ matrix[:3,:3].T + matrix[:3,3]
    vertices = data["faces"][triangle]
    corners = points[vertices]
    uv = np.linalg.lstsq((corners[1:] - corners[0]).T, at - corners[0], rcond=None)[0]
    weights = np.array([1-uv.sum(),*uv])
    if weights.min() < -1e-5 or np.linalg.norm(weights @ corners-at) > 2e-6:
        raise ValueError("Native hit not stably within one exact triangulated source face")
    positions = project(points, view, width,height,scale)
    x,y = positions.T
    lower = np.asarray(guide["lower_lid_polyline"],np.float64)
    x0,y0,x1,y1 = guide["contralateral_eye_box"]
    l0,l1 = lower[0,0],lower[-1,0]
    lid = (x >= l0)&(x <= l1)&(np.abs(y - np.interp(x,lower[:,0],lower[:,1])) <= guide["lower_lid_band_halfwidth_px"])
    other = (x >= x0)&(x <= x1)&(y >= y0)&(y <= y1)
    qx0,qy0,qx1,qy1=guide["allowed_transition_box"]
    region = (x>=qx0)&(x<=qx1)&(y>=qy0)&(y<=qy1)&~(lid|other)
    if not region[vertices].all() or not lid.any() or not other.any() or np.any(lid&other):
        raise ValueError("Visible mark conflicts with hard-protection bands or transition")
    edges=np.unique(np.sort(data["faces"][:,((0,1),(1,2),(0,2))].reshape(-1,2),axis=1),axis=0)
    allowed = connected(region,edges,list(map(int,vertices)))
    active=np.zeros(len(points),dtype=bool)
    active[allowed]=True
    count=brush_support(active,edges,points,at,list(map(int,vertices)),guide["max_radius_m"])
    if not 0<count<=256:
        raise ValueError("Predeclared Face brush does not qualify for the inherited local support limit")
    declaration = {"object_name":obj.name,"source_triangle":int(triangle),"source_polygon":int(polygon),
          "source_vertices":vertices.tolist(),"source_corner_loops":data["loops"][triangle].tolist(),
          "barycentric":weights.tolist(),"point_world":at.tolist(),"view_direction_outward":axis.tolist(),
          "visibility_ray":{"origin_world":origin.tolist(),"direction_world":(-axis).tolist(),"max_distance_world":1.0},
          "hard_regions":{"lower_lid":np.flatnonzero(lid).tolist(),"contralateral_eye":np.flatnonzero(other).tolist()},
          "transition_vertices":allowed.tolist(), "max_radius_m":guide["max_radius_m"],
          "units_m":float(scene.unit_settings.scale_length), "frame":[scene.frame_current,scene.frame_subframe]}
    return declaration, {"view_first_hit":True,"source_first_hit_normal":list(normal),
                         "nonzero_fixed_brush_support":count,"position_tolerance_m":2e-6,
                         "annotation_type":"camera pixel bands extruded through registered row; paired source topology proved"}


def main(req_file):
    began=perf_counter_ns()
    req_file=Path(req_file).resolve(strict=True)
    job=json.loads(req_file.read_bytes())
    root=Path(job["owned_root"]).resolve(strict=True)
    current=pin(bpy.data.filepath)
    if current != job["input"] or not Path(current["path"]).is_relative_to(root):
        raise ValueError("Real Face native process received the wrong isolated file")
    scene=bpy.context.scene
    obj=scene.objects[job["object_name"]]
    if (obj.type!="MESH" or obj.mode!="OBJECT" or obj.modifiers or obj.library is not None or obj.data.library is not None
            or obj.data.users!=1 or obj.show_only_shape_key or not obj.visible_get()):
        raise ValueError("Legacy Face fixture does not qualify for the same native writable surface")
    bpy.context.view_layer.update()
    ob=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    data=native(obj.data,ob.data)
    matrix=np.asarray(ob.matrix_world,np.float64)
    outcome={"status":"pass","pid":os.getpid(),"file":current,"object_name":obj.name,
             "vertex_count":len(data["points"]),"triangles":len(data["faces"]),"mode":obj.mode,
             "frame":[scene.frame_current,scene.frame_subframe],"unit_m":float(scene.unit_settings.scale_length),
             "has_modifiers":bool(obj.modifiers),"single_native_owner":obj.data.users==1,
             "bpy_version":bpy.app.version_string,"public_normal_geometry_opened":job.get("normal_slot",False)}
    keys=obj.data.shape_keys
    outcome["keys"]=[{"name":key.name,"weight":key.value,"relative_to":key.relative_key.name,
                      "mute":key.mute} for key in keys.key_blocks] if keys else []
    if job["op"] == "register":
        if keys:
            raise ValueError("Face archived inputs should arrive without a previous edit layer")
        outcome["registration"],outcome["qualification"]=register(scene,obj,data,matrix,job)
    elif job["op"] == "readback":
        mesh=ob.data
        material_indices=rows(mesh.polygons,"material_index",1,np.int32).ravel()
        output=req_file.parent/"GEOMETRY.npz"
        with output.open("xb") as f:
            np.savez_compressed(f,**data,matrix=matrix,material_indices=material_indices)
        outcome["arrays"]=pin(output)
    else:
        raise ValueError("Unknown native qualification action")
    outcome.update(wall_ns=perf_counter_ns()-began, original_file_unchanged=pin(bpy.data.filepath)==current)
    with (req_file.parent/"NATIVE.json").open("x", encoding="utf8") as f:
        json.dump(outcome,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--")+1])
