"""Read-only check of selected events in a separate Blender process."""
from pathlib import Path
import json
import sys
import bpy

path, folder = map(Path, sys.argv[sys.argv.index("--")+1:])
if path.resolve(strict=True) != Path(bpy.data.filepath).resolve(strict=True):
    raise RuntimeError("not the declared diagnostic file")
graph = bpy.context.evaluated_depsgraph_get()
inputs = json.loads((folder/"TEST_POINTS.json").read_bytes())["checks"]
out = []
for name, key, weights in inputs:
    obj = bpy.data.objects[name]
    blocks = obj.data.shape_keys.key_blocks
    if any(k.value != 0 or k.relative_key != blocks[0] for k in list(blocks)[1:]):
        raise RuntimeError("key mixing")
    if blocks[0].value != 1. or not obj.matrix_world.is_identity or obj.modifiers:
        raise RuntimeError("unsupported carrier")
    for k in (key, "Common"):
        for w in weights:
            blocks[k].value = w
            bpy.context.view_layer.update()
            m = obj.evaluated_get(graph).data
            if any(tuple(u.co[:2]) != tuple(v.co[:2])
                   for u, v in zip(obj.data.vertices, m.vertices, strict=True)):
                raise RuntimeError("lateral motion")
            # Express each ordinate by its exact code in the current bin.
            row = [v.co.z*(1 << 26) for v in m.vertices]
            if any(z != int(z) or not 1 << 23 <= z < 1 << 24 for z in row):
                raise RuntimeError("out of bin")
            out.append([name, k, blocks[k].value, list(map(int, row))])
        blocks[k].value = 0.
        bpy.context.view_layer.update()
with (folder/"HOST_POINTS.json").open("x", encoding="ascii") as f:
    json.dump(out, f, separators=(",", ":"), allow_nan=False)
