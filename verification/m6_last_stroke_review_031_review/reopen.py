"""Read-only Blender check of the shipped model, accepted state and unedited mesh."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np


def read(path):
    return json.loads(Path(path).read_bytes())


def array(items, key, kind, width=None):
    output = np.empty((len(items), width) if width else len(items), dtype=kind)
    items.foreach_get(key, output.ravel())
    return output


root, previous, case = sys.argv[sys.argv.index("--") + 1:]
root, previous = Path(root), Path(previous)
states = {"accepted": read(previous / "intake/ACCEPTED_BASELINES.json")[case]["native"],
          "source": read(previous / "intake" / (case + ".json"))["old_original_native"],
          "preview": read(previous / "scoring/model_selected_001/READBACK.json")["per_case"][case]["new_native"]}
stored = read(root / "engineering/candidate_002" / case / "RESULT.json")["delivery"]
assert Path(stored["path"]).resolve() == Path(bpy.data.filepath).resolve()
subject = bpy.data.objects[read(states["accepted"]["proof"]["path"])["object_name"]]
keys = subject.data.shape_keys
parent, last = keys.key_blocks["Human Eye · Local Lift"], keys.key_blocks["Human Eye · Last Stroke"]
assert keys.use_relative and parent.relative_key == keys.reference_key and last.relative_key == parent
assert len(keys.key_blocks) == 3 and (parent.value, last.value) == (1, 1)
proof = {}
for state, first, second in (("preview", 1, 1), ("accepted", 1, 0), ("source", 0, 0), ("preview", 1, 1)):
    parent.value, last.value = first, second
    bpy.context.view_layer.update()
    evaluated = subject.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.data
    mesh.calc_loop_triangles()
    matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
    local = array(mesh.vertices, "co", np.float32, 3)
    actual = dict(local=local, world=local.astype(float) @ matrix[:3, :3].T + matrix[:3, 3], matrix=matrix,
                  triangles=array(mesh.loop_triangles, "vertices", np.int32, 3),
                  loops=array(mesh.loop_triangles, "loops", np.int32, 3),
                  polygons=array(mesh.loop_triangles, "polygon_index", np.int32))
    pin = states[state]["arrays"]
    assert hashlib.sha256(Path(pin["path"]).read_bytes()).hexdigest() == pin["sha256"]
    with np.load(pin["path"], allow_pickle=False) as archive:
        assert all(archive[k].shape == v.shape and archive[k].tobytes() == v.tobytes() for k, v in actual.items())
    proof[state] = hashlib.sha256(local.tobytes()).hexdigest()
print("M6_STATES=" + json.dumps(dict(vertex_count=len(local), triangle_count=len(mesh.loop_triangles),
                                    blender=bpy.app.version_string, local_f32=proof, restored=[parent.value, last.value])))
