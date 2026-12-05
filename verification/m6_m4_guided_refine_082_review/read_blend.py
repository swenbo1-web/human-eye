"""Read three shape-key states in a private Blender process. Never save the scene."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np


def coordinates(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    vertices = evaluated.data.vertices
    local = np.empty(3 * len(vertices), dtype=np.float32)
    vertices.foreach_get("co", local)
    matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
    world = local.reshape(-1, 3).astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
    return world * bpy.context.scene.unit_settings.scale_length * 1000


job = json.loads(Path(sys.argv[-1]).read_bytes())
obj = bpy.data.objects[job["object"]]
key = obj.data.shape_keys.key_blocks[job["layer"]]
assert key.value == 1.0
mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
mesh.calc_loop_triangles()
faces = np.empty(3 * len(mesh.loop_triangles), dtype=np.int32)
mesh.loop_triangles.foreach_get("vertices", faces)
actual = {"world_mm": coordinates(obj), "faces": faces.reshape(-1, 3)}
for value, label in ((0.0, "zero_mm"), (1.0, "restored_mm")):
    key.value = value
    bpy.context.view_layer.update()
    actual[label] = coordinates(obj)
assert np.array_equal(actual["world_mm"], actual["restored_mm"])
print("082_NATIVE " + json.dumps({
    "pid": os.getpid(), "layer": key.name, "vertices": len(actual["world_mm"]),
    "triangles": len(actual["faces"]),
    "array_sha256": {name: sha256(array.tobytes()).hexdigest() for name, array in actual.items()},
}))
