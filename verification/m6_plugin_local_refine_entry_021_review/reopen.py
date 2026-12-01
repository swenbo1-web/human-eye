"""Read the delivered copy, toggle its named layer in memory and compare the live arrays."""
import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np


root = Path(sys.argv[sys.argv.index("--") + 1])
before = root / "fixture/before_002"
after = root / "fixture/delivery_003"
registration = json.loads((root / "fixture/REGISTRATION.json").read_bytes())
assert Path(bpy.data.filepath).resolve() == (root / "runtime/primary_003/delivery/lift-keep-001.blend").resolve()
obj = bpy.context.scene.objects[registration["object_name"]]
key = obj.data.shape_keys.key_blocks["Human Eye · Local Lift"]
assert key.value == 1 and key.relative_key.name == "Basis" and not key.mute

def current_points():
    bpy.context.view_layer.update()
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    points = np.empty((len(mesh.vertices), 3), dtype=np.float32)
    mesh.vertices.foreach_get("co", points.ravel())
    return points

checked = []
for weight, expected in ((1, after), (0, before), (1, after)):
    key.value = weight
    with np.load(expected / "EVALUATED.npz", allow_pickle=False) as saved:
        assert current_points().tobytes() == saved["points"].tobytes()
    checked.append(weight)
print("M6_REVIEW_REOPEN " + json.dumps({"pid": os.getpid(), "blender": bpy.app.version_string,
      "frame": bpy.context.scene.frame_current, "key": key.name, "weights_verified": checked,
      "vertices": len(obj.data.vertices)}))
