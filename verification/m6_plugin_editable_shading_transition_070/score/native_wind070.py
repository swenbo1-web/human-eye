"""Read actual Wind rendering and native normal evidence in one clean Blender process."""

from pathlib import Path
import sys

import bpy
import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_local_shading_repair_069" / "appearance"))
import wind_native069 as old


def readback(request):
    original = old.pin(bpy.data.filepath)
    job = old.json.loads(request.read_bytes())
    old.main(request)
    obj = bpy.context.scene.objects[job["object_name"]]
    deps = bpy.context.evaluated_depsgraph_get()
    raw_base = old.codec(obj.data)[1]
    raw_current = old.codec(obj.evaluated_get(deps).data)[1]
    keys = obj.data.shape_keys
    key_rows = {b.name: {"value": b.value, "mute": b.mute, "relative": b.relative_key.name,
                         "vertex_group": b.vertex_group, "coords": old.digest(old.array(b.data, "co", 3, np.float32))}
                for b in keys.key_blocks} if keys else {}
    with (request.parent / "ENCODINGS.npz").open("xb") as stream:
        np.savez_compressed(stream, raw_base=raw_base, raw=raw_current)
    old.put(request.parent / "STATIC.json", {"shape_keys": key_rows,
            "modifiers": [m.name for m in obj.modifiers],
            "raw_rows": len(raw_base), "source_unchanged": old.pin(bpy.data.filepath) == original,
            "normals": old.pin(request.parent / "ENCODINGS.npz")})


if __name__ == "__main__":
    readback(Path(sys.argv[sys.argv.index("--")+1]))
