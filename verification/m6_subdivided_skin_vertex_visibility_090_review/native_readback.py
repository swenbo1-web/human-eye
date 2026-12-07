"""Read a single 090 delivery in a fresh Blender process. No add-on, render, or save."""
import json
import hashlib
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
task = json.loads(Path(sys.argv[-1]).read_bytes())
src = Path(task["file"])
before_sha = hashlib.sha256(src.read_bytes()).hexdigest()
bpy.ops.wm.open_mainfile(filepath=str(src), load_ui=False, use_scripts=False)
obj = bpy.data.objects[task["object"]]
edit = obj.data.shape_keys.key_blocks["Human Eye · Local Lift"]
assert edit.value == 1.0 and not edit.mute


def read():
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.data
    mesh.calc_loop_triangles()
    co = np.empty(len(mesh.vertices)*3, np.float32)
    tri = np.empty(len(mesh.loop_triangles)*3, np.int32)
    mesh.vertices.foreach_get("co", co)
    mesh.loop_triangles.foreach_get("vertices", tri)
    mat = np.asarray(evaluated.matrix_world)
    return ((co.reshape(-1,3).astype(float) @ mat[:3,:3].T + mat[:3,3])*1000., tri.reshape(-1,3))


first, faces = read()
edit.value = 0.
base, off_faces = read()
edit.value = 1.
again, on_faces = read()
assert np.array_equal(first, again) and np.array_equal(faces, off_faces) and np.array_equal(faces, on_faces)
assert before_sha == hashlib.sha256(src.read_bytes()).hexdigest()
np.savez(task["out"], before=base, trial=first, faces=faces)
