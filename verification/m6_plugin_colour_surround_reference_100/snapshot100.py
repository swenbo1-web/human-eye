"""Isolate the first native snapshot refusal using the retained request and renderer."""
import importlib
import json
from pathlib import Path
import sys
import types

import bpy
import numpy as np


request, output = (Path(v) for v in sys.argv[sys.argv.index("--") + 1:])
data = json.loads(request.read_bytes())
worker = json.loads(request.with_name("RENDER_PROCESS.json").read_bytes())
package = types.ModuleType("_inspection")
package.__path__ = [str(Path(worker["argv"][-3]).parent)]
sys.modules[package.__name__] = package
source, render, effect = (importlib.import_module("_inspection.local_refine_" + n)
                          for n in ("appearance_surface", "colour_render", "colour_surround"))
scene = bpy.context.scene
bpy.context.view_layer.update()
job = data["config"]["registered_colour_surround"]
obj, = (obj for obj in scene.objects if obj.type == "MESH" and obj.material_slots
        and obj.data.uv_layers.get(job["uv_map"]) is not None and len(obj.data.polygons) > max(job["faces"]))
current = source.surface(obj, job["uv_map"])
material = obj.material_slots[job["material_slot"]].material
_, node, _ = source.route(material, job["uv_map"])
a, b = source.pixels(node.image), source.archived_pixels(job["candidate"])
identity = render.render_identity(scene)


def diff(current, expected, where=""):
    if isinstance(current, dict) and isinstance(expected, dict):
        for key in sorted(current.keys() | expected.keys()):
            yield from diff(current.get(key), expected.get(key), where + "/" + key)
    elif isinstance(current, list) and isinstance(expected, list) and len(current) == len(expected):
        for i, (x, y) in enumerate(zip(current, expected)):
            yield from diff(x, y, where + "/" + str(i))
    elif current != expected:
        yield dict(path=where, actual=current, expected=expected)


result = {"snapshot": data["snapshot"], "object": obj.name, "users": obj.data.users,
          "original": source.packed_sha(node.image) == job["old_sha256"],
          "source_equal": effect._digest(a) == job["before_rgb8_sha256"],
          "candidate_equal": effect._digest(b) == job["after_rgb8_sha256"],
          "texels": [int(np.any(a != b, axis=2).sum()), job["texel_count"]],
          "render_identity": list(diff(identity, job["render_identity"]))}
with output.open("x") as stream:
    json.dump(result, stream, indent=2)
print(result)
