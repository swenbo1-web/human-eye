"""Apply the frozen detector inside an independent read-only Blender process."""

import json
from pathlib import Path
import sys
from time import perf_counter_ns
from types import ModuleType

import bpy
import numpy as np

package = ModuleType("human_eye_plugin")
package.__path__ = [str(Path(__file__).resolve().parents[3] / "human_eye_plugin")]
sys.modules[package.__name__] = package
from human_eye_plugin.local_refine_native import brush, key_state, mesh_read, registered_surface, STRENGTH_FRACTIONS
from human_eye_plugin.local_refine_eye_surface import reconstruct_delta


if __name__ == "__main__":
    start = perf_counter_ns()
    path = Path(sys.argv[sys.argv.index("--")+1])
    job = json.loads(path.read_bytes())
    reg = job["registration"]
    obj = bpy.context.scene.objects[reg["object_name"]]
    if obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    initial = mesh_read(obj)
    keys = key_state(obj)
    anchor, direction, eligible, hard, scale, radius = registered_surface(initial,obj,reg)
    weight, edges, lengths = brush(initial,anchor,eligible,reg["source_vertices"],radius,scale)
    scope = {"anchor":anchor,"direction":direction,"eligible":eligible,"hard":hard,"metres":scale,"radius":radius,
             "original":initial,"weights":weight,"edges":edges,"lengths":lengths}
    cfg = {"deadline_ns":start+60_000_000_000, "eye_surface":job["eye_surface"],"eye_damage_discrimination":True}
    delta, receipt = reconstruct_delta(cfg,scope,obj,radius*STRENGTH_FRACTIONS["moderate"])
    if mesh_read(obj).geometry() != initial.geometry() or key_state(obj) != keys:
        raise ValueError("Read-only forecast mutated native geometry or keys")
    if delta is not None:
        np.savez_compressed(path.with_name("FORECAST.npz"),delta=delta, before=initial.world, faces=initial.faces)
    with path.with_name("FORECAST.json").open("x",encoding="utf8") as out:
        json.dump({"wall_ns":perf_counter_ns()-start,"receipt":receipt,
                   "geometry_unchanged":True,"before_geometry_sha256":initial.geometry()},
                  out,indent=2,allow_nan=False)
