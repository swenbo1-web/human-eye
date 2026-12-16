"""Pure readback in an isolated Blender already opened on our own diagnostic file."""
import json
from pathlib import Path
import sys
import bpy

base = Path(sys.argv[sys.argv.index("--")+1])
need_file = (base/"run"/"controlled.blend").resolve(strict=True)
if Path(bpy.data.filepath).resolve() != need_file:
    raise RuntimeError("unexpected controlled test input")
schedule = json.loads((base/"EXTRA.json").read_bytes())
original = json.loads((base/"run"/"open.json").read_bytes())["objects"]
if set(original) != set(bpy.data.objects.keys()):
    raise RuntimeError("wrong objects")
records = {}
graph = bpy.context.evaluated_depsgraph_get()
for name in sorted(original):
    obj = bpy.data.objects[name]
    if not obj.matrix_world.is_identity or obj.modifiers:
        raise RuntimeError("transformed")
    keys = obj.data.shape_keys.key_blocks
    def ready():
        return (keys[0].name == "Original" and keys[0].value == 1.
                and set(keys.keys()) == {"Original", *original[name]["keys"]}
                and all(key.relative_key == keys[0] and key.value == 0. for key in list(keys)[1:]))
    if not ready():
        raise RuntimeError("unexpected basis or nonzero other key")
    item = records[name] = {}
    for label in original[name]["keys"]:
        data = []
        key = keys[label]
        for w in schedule:
            key.value = w
            bpy.context.view_layer.update()
            mesh = obj.evaluated_get(graph).data
            if any(tuple(v.co[:2]) != tuple(row[:2]) for v, row in
                   zip(mesh.vertices, original[name]["basis"], strict=True)):
                raise RuntimeError("non-axial readback")
            data.append([key.value, [v.co.z for v in mesh.vertices]])
        item[label] = data
    if not ready():
        raise RuntimeError("did not return to base")
with (base/"WEIGHTS.json").open("x", encoding="ascii") as f:
    json.dump(records, f, allow_nan=False, sort_keys=True, separators=(",", ":"))
