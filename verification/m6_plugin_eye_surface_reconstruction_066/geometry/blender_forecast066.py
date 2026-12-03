"""Read the two real protected scopes in fresh Blender without writing a shape key."""

import json
from pathlib import Path
import sys
from time import perf_counter_ns
from types import ModuleType

import bpy
import numpy as np

# Native host loads a dedicated package with relative imports in Blender. The
# production client's top-level import also loads Pillow outside Blender.
package = ModuleType("human_eye_plugin")
package.__path__ = [str(Path(__file__).resolve().parents[3] / "human_eye_plugin")]
sys.modules[package.__name__] = package

from human_eye_plugin import local_refine_native as native
from human_eye_plugin.local_refine_eye_surface import reconstruct_delta


def work(plan):
    start = perf_counter_ns()
    reg = plan["registration"]
    obj = bpy.context.scene.objects[reg["object_name"]]
    before_mode = obj.mode
    if obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    mesh = native.mesh_read(obj)
    anchor, outward, eligible, hard, metres, radius = native.registered_surface(mesh, obj, reg)
    weights, edges, lengths = native.brush(mesh, anchor, eligible, reg["source_vertices"], radius, metres)
    scope = {"anchor":anchor,"direction":outward,"weights":weights,"edges":edges,"lengths":lengths,
             "original":mesh,"eligible":eligible,"hard":hard,"metres":metres}
    key = native.key_state(obj)
    amount = radius*native.STRENGTH_FRACTIONS["moderate"]
    delta, status = reconstruct_delta({"deadline_ns":start+80_000_000_000,"eye_surface":plan["eye_surface"]},
                                      scope,obj,amount)
    after = native.mesh_read(obj)
    if not (mesh.geometry() == after.geometry() and key == native.key_state(obj)):
        raise RuntimeError("A read-side forecast changed the native scene")
    path = Path(plan["output"])
    if delta is not None:
        np.savez_compressed(path/"FORECAST.npz", delta=delta, world=mesh.world, edges=edges,
                            lengths=lengths, eligible=eligible, weights=weights, faces=mesh.faces,
                            visible=delta.any(axis=1), hard=np.logical_or.reduce(list(hard.values())))
    with (path/"NATIVE_FORECAST.json").open("x", encoding="utf-8") as out:
        json.dump({"estimate":status,"closed_file_without_saving":True,"mode_open":before_mode,
                   "mesh_before":mesh.geometry(),"mesh_after":after.geometry(),
                   "no_shape_key_changed":True,"per_vertex_cap_mm":amount*1000.,
                   "total_cap_mm":amount*float(weights.sum())*1000.,"elapsed_ns":perf_counter_ns()-start},
                  out, indent=2, allow_nan=False)


if __name__ == "__main__":
    work(json.loads(Path(sys.argv[sys.argv.index("--")+1]).read_bytes()))
