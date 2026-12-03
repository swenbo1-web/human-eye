"""Read a private copy of a historical character mesh in Blender. No edit or save."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np


def column(collection, field, width, dtype):
    values = np.empty(len(collection)*width, dtype=dtype)
    collection.foreach_get(field, values)
    return values.reshape(-1, width) if width > 1 else values


def export(output):
    objects = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    target = next((o for o in objects if o.name == "1cfcd4b7-70cc-4834-815e-7c9bd3f17deb"), None)
    if target is None:
        matches = [o for o in objects if len(o.data.vertices) == 28318]
        if len(matches) == 1:
            target, = matches
    if target is None:
        return {"qualified_object":False,"mesh_sizes":sorted(len(o.data.vertices) for o in objects)}
    initial_mode = target.mode
    if initial_mode == "EDIT":
        assert bpy.context.view_layer.objects.active == target
        bpy.ops.object.mode_set(mode="OBJECT")
    ev = target.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh(preserve_all_data_layers=True, depsgraph=bpy.context.evaluated_depsgraph_get())
    try:
        mesh.calc_loop_triangles()
        np.savez(output, xyz=column(mesh.vertices,"co",3,np.float32),
                 matrix=np.asarray(ev.matrix_world,dtype=float),
                 triangle=column(mesh.loop_triangles,"vertices",3,np.int32),
                 triangle_loops=column(mesh.loop_triangles,"loops",3,np.int32),
                 polygon=column(mesh.loop_triangles,"polygon_index",1,np.int32),
                 starts=column(mesh.polygons,"loop_start",1,np.int32), ends=column(mesh.polygons,"loop_total",1,np.int32),
                 corners=column(mesh.loops,"vertex_index",1,np.int32),
                 normal=column(mesh.corner_normals,"vector",3,np.float32),
                 slots=column(mesh.polygons,"material_index",1,np.int32))
        return {"qualified_object":True,"object":target.name,"count":len(mesh.vertices),"polygons":len(mesh.polygons),
                "initial_mode":initial_mode,"units_m":bpy.context.scene.unit_settings.scale_length,"frame":bpy.context.scene.frame_current,
                "materials":[m.name for m in mesh.materials if m],"color_attributes":[a.name for a in mesh.color_attributes],
                "uv_layers":[layer.name for layer in mesh.uv_layers],"shape_keys":len(target.data.shape_keys.key_blocks) if target.data.shape_keys else 0}
    finally:
        ev.to_mesh_clear()


print("M6_067_HISTORY="+json.dumps(export(Path(sys.argv[sys.argv.index("--")+1])),allow_nan=False))
