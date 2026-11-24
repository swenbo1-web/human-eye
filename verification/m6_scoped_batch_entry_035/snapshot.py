"""Read-only full scene source custody, executed outside the timed business window."""
import hashlib
import json
import os
import threading

import bpy
import numpy as np


def packed(values, dtype):
    return hashlib.sha256(np.asarray(values, dtype=dtype).tobytes(order="C")).hexdigest()


def mesh_data(mesh, matrix, scale, evaluated):
    vertices = np.empty(3*len(mesh.vertices), dtype=np.float32)
    mesh.vertices.foreach_get("co", vertices)
    vertices = vertices.reshape((-1,3)).astype(np.float64)
    m = np.asarray(matrix, dtype=np.float64)
    world = (((vertices[:,0,None]*m[None,:3,0]+vertices[:,1,None]*m[None,:3,1])
              +vertices[:,2,None]*m[None,:3,2])+m[None,:3,3])*scale
    mesh.calc_loop_triangles()
    faces = np.empty(3*len(mesh.loop_triangles), dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", faces)
    edges = np.empty(2*len(mesh.edges), dtype=np.int32)
    mesh.edges.foreach_get("vertices", edges)
    return {"vertex_count": len(vertices), "triangle_count": len(faces)//3,
            "evaluated_world_f64_le_sha256": packed(world, "<f8"),
            "native_faces_i32_le_sha256": packed(faces, "<i4"),
            "local_f64_sha256": packed(vertices,"<f8"), "edges_i32_sha256": packed(edges,"<i4"),
            "polygon_count": len(mesh.polygons), "from_evaluated_object": evaluated}


def snapshot():
    scene = bpy.context.scene
    layer = bpy.context.view_layer
    graph = bpy.context.evaluated_depsgraph_get()
    scale = scene.unit_settings.scale_length
    rows = {}
    for obj in sorted(scene.objects, key=lambda o:o.name):
        evaluated = obj.evaluated_get(graph)
        matrix = [list(row) for row in evaluated.matrix_world]
        row = {"object_type": obj.type, "instance": str(obj.session_uid), "matrix_world": matrix,
               "visible_get": obj.visible_get(view_layer=layer), "hide_get": obj.hide_get(view_layer=layer),
               "hide_viewport": obj.hide_viewport, "hide_render": obj.hide_render,
               "parent": obj.parent.name if obj.parent else None,
               "material_slots": [s.material.name if s.material else None for s in obj.material_slots],
               "modifier_types": [m.type for m in obj.modifiers]}
        if obj.type == "MESH":
            native = obj.data
            row["native"] = mesh_data(native, [list(r) for r in obj.matrix_world], scale, False)
            mesh = evaluated.to_mesh()
            try:
                row.update(mesh_data(mesh,matrix,scale,True))
            finally:
                evaluated.to_mesh_clear()
        rows[obj.name] = row
    return {"objects": rows, "frame":scene.frame_current, "subframe":scene.frame_subframe,
            "scale_length":scale, "view_layer":layer.name, "scene":scene.name,
            "asset_copy":bpy.data.filepath, "render_path":scene.render.filepath,
            "application_background":bpy.app.background, "pid":os.getpid(),
            "main_thread":threading.current_thread() is threading.main_thread()}


print("M6_035_CUSTODY:"+json.dumps(snapshot(),ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False))
