"""Read the R1 delivery against the independently accepted 021 endpoints, without saving."""
import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np


old, filename = map(Path, sys.argv[sys.argv.index("--") + 1:])
assert Path(bpy.data.filepath).resolve() == filename.resolve()
registration = json.loads((old / "fixture/REGISTRATION.json").read_bytes())
obj = bpy.context.scene.objects[registration["object_name"]]
key = obj.data.shape_keys.key_blocks["Human Eye · Local Lift"]
assert key.value == 1 and not key.mute and key.relative_key.name == "Basis"
assert [bpy.context.scene.frame_current, bpy.context.scene.frame_subframe] == registration["frame"]
with np.load(old / "fixture/before_002/EVALUATED.npz", allow_pickle=False) as f:
    original, transform = f["points"], f["matrix_world"][:3, :3]
with np.load(old / "fixture/delivery_003/EVALUATED.npz", allow_pickle=False) as f:
    selected = f["points"]
allowed = np.zeros(len(original), dtype=bool)
allowed[registration["transition_vertices"]] = True
hard = np.concatenate(list(registration["hard_regions"].values()))
rows = []
for weight in (1.0, 0.0, 0.5, 1.0):
    key.value = weight
    bpy.context.view_layer.update()
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    current = np.empty_like(original)
    mesh.vertices.foreach_get("co", current.ravel())
    assert current[~allowed].tobytes() == original[~allowed].tobytes()
    assert current[hard].tobytes() == original[hard].tobytes()
    if weight in (0, 1):
        expected = selected if weight else original
        assert current.tobytes() == expected.tobytes()
    displacement_mm = (current.astype(float) - original) @ transform.T * registration["units_m"] * 1000
    rows.append({"weight": weight, "changed_vertices": int((current != original).any(axis=1).sum()),
                 "max_mm": float(np.linalg.norm(displacement_mm, axis=1).max())})
assert 0 < rows[2]["max_mm"] < rows[0]["max_mm"]
print("R1_REOPEN " + json.dumps({"pid": os.getpid(), "blender": bpy.app.version_string,
      "vertices": len(original), "protected": [len(x) for x in registration["hard_regions"].values()],
      "endpoints_match_021": True, "readings": rows}))
