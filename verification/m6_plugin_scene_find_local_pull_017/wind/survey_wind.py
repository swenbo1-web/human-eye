"""Read the actual Blender scene and saved shape state without editing it."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sys

import bpy
import numpy as np


def packed(image):
    return [{"location": word.filepath, "bytes": word.packed_file.size,
             "sha256": sha256(word.packed_file.data).hexdigest()} for word in image.packed_files]


def snapshot(object_):
    mesh = object_.data
    keys = mesh.shape_keys
    return {"name": object_.name, "mesh": mesh.name, "matrix": [list(row) for row in object_.matrix_world],
            "vertices": len(mesh.vertices), "faces": len(mesh.polygons), "loops": len(mesh.loops),
            "has_corner_normals": mesh.has_custom_normals, "modifier_types": [x.type for x in object_.modifiers],
            "materials": [x.name if x else None for x in mesh.materials],
            "uv": [x.name for x in mesh.uv_layers], "properties": list(object_.keys()),
            "shape_keys": [{"name": k.name, "value": k.value, "relative": k.relative_key.name,
                             "vertex_group": k.vertex_group, "muted": k.mute} for k in keys.key_blocks] if keys else [],
            "relative": keys.use_relative if keys else None,
            "key_animation": bool(keys and keys.animation_data)}


def main(path):
    output = Path(path)
    graph = bpy.context.evaluated_depsgraph_get()
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    evaluations = []
    for o in meshes:
        data = o.evaluated_get(graph).data
        result = np.empty(len(data.vertices)*3, np.float32)
        source = np.empty(len(o.data.vertices)*3, np.float32)
        data.vertices.foreach_get("co", result)
        o.data.vertices.foreach_get("co", source)
        delta = np.linalg.norm((result-source).reshape((-1, 3)), axis=1) if len(result) == len(source) else []
        evaluations.append({"name": o.name, "evaluated_vertices": len(data.vertices), "evaluated_faces": len(data.polygons),
                            "evaluated_changed_vertices": int(np.count_nonzero(delta)),
                            "evaluated_maximum_local_displacement": float(max(delta, default=0))})
    record = {"file": bpy.data.filepath, "scene": bpy.context.scene.name, "unit_scale": bpy.context.scene.unit_settings.scale_length,
              "objects": [snapshot(o) for o in meshes], "evaluations": evaluations, "libraries": [x.filepath for x in bpy.data.libraries],
              "linked_objects": [x.name for x in bpy.context.scene.objects if x.library],
              "texts": [x.name for x in bpy.data.texts], "scene_custom_properties": list(bpy.context.scene.keys()),
              "images": [{"name": i.name, "users": i.users, "source": i.source, "fallback": i.filepath, "packed": packed(i)}
                         for i in bpy.data.images]}
    with output.open("x", encoding="utf8") as file:
        json.dump(record, file, ensure_ascii=False, allow_nan=False, indent=2)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--")+1])
