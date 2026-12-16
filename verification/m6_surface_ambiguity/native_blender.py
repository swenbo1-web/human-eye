"""Blender-only script. Use through native.py in disposable factory processes."""
import json
from pathlib import Path
import sys

import bpy

root, mode = sys.argv[sys.argv.index("--")+1:]
root = Path(root)
manifest = json.loads((root/"build.json").read_text(encoding="utf8"))
path = root/"controlled.blend"

if mode == "make":
    # Empty in-memory data only. Never open the user's startup file.
    if bpy.data.filepath or path.exists():
        raise RuntimeError("requires a fresh factory process and a new path")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name, data in manifest.items():
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(data["base"], [], data["faces"])
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.shape_key_add(name="Original", from_mix=False)
        for key, zs in data["keys"].items():
            layer = obj.shape_key_add(name=key, from_mix=False)
            for vertex, z in zip(layer.data, zs, strict=True):
                vertex.co.z = z
            layer.value = 0.
    bpy.context.view_layer.update()
    if bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False, compress=False) != {"FINISHED"}:
        raise RuntimeError("save failed")
elif mode != "open" or Path(bpy.data.filepath).resolve() != path.resolve():
    raise RuntimeError("wrong verification target")

if set(bpy.data.objects.keys()) != set(manifest):
    raise RuntimeError("unexpected source")
out = {"version": bpy.app.version_string, "objects": {}}
for name, data in manifest.items():
    obj = bpy.data.objects[name]
    if not obj.matrix_world.is_identity or obj.modifiers:
        raise RuntimeError("unexpected transform")
    mesh = obj.data
    mesh.calc_loop_triangles()
    item = out["objects"][name] = dict(keys={}, faces=[list(t.vertices) for t in mesh.loop_triangles])
    item["basis"] = [list(v.co) for v in mesh.vertices]
    for key in data["keys"]:
        layer = mesh.shape_keys.key_blocks[key]
        entry = item["keys"][key] = dict(stored=[v.co.z for v in layer.data], evaluated=[])
        for w in [0., .25, .5, .75, 1., .375, .37, 0.]:
            layer.value = w
            bpy.context.view_layer.update()
            live = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            if any(tuple(a.co[:2]) != tuple(b.co[:2])
                   for a, b in zip(mesh.vertices, live.vertices, strict=True)):
                raise RuntimeError("lateral change")
            entry["evaluated"].append([layer.value, [v.co.z for v in live.vertices]])
with (root/(mode+".json")).open("x", encoding="utf8") as stream:
    json.dump(out, stream, sort_keys=True, allow_nan=False)
