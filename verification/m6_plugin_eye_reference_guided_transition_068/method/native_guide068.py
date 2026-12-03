"""Read-only native guide forecast and exact whole-face visible-support preflight."""

import json
from pathlib import Path
import sys
from time import perf_counter_ns
from types import ModuleType

import bpy
import numpy as np

pkg = ModuleType("human_eye_plugin")
pkg.__path__ = [str(Path(__file__).resolve().parents[3]/"human_eye_plugin")]
sys.modules[pkg.__name__] = pkg
from human_eye_plugin import local_refine_native as native
from human_eye_plugin.local_refine_eye_dose import propose
from human_eye_plugin.local_refine_eye_guide import reconstruct_guided_delta


if __name__ == "__main__":
    start = perf_counter_ns()
    path = Path(sys.argv[sys.argv.index("--")+1])
    job = json.loads(path.read_bytes())
    reg = job["registration"]
    obj = bpy.context.scene.objects[reg["object_name"]]
    if obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    mesh = native.mesh_read(obj)
    key_before = native.key_state(obj)
    anchor, direction, eligible, hard, units, radius = native.registered_surface(mesh,obj,reg)
    weights, edges, lengths = native.brush(mesh,anchor,eligible,reg["source_vertices"],radius,units)
    scope = {"anchor":anchor,"direction":direction,"eligible":eligible,"hard":hard,"key":None,
             "metres":units,"radius":radius,"original":mesh,"active":None,"weights":weights,"edges":edges,
             "lengths":lengths,"before_contact":native.capture_contact()}
    cfg = {"deadline_ns":start+80_000_000_000,"eye_surface":job["eye_surface"],"registration":reg,
           "eye_transition_guide":job["eye_transition_guide"],"eye_surface_visible_only":True}
    amount = radius*native.STRENGTH_FRACTIONS[job["strength"]]
    unconcealed, draft = reconstruct_guided_delta(cfg,scope,obj,amount)
    accepted, result, work, clearance = propose(cfg,scope,obj,mesh,amount)
    store = {}
    for name, delta in (("raw",unconcealed),("visibility_limited",accepted)):
        if delta is None:
            continue
        swept = np.linalg.norm(delta,axis=1)*1000.*units
        center = np.array(reg["barycentric"]) @ delta[reg["source_vertices"]]
        store[name] = {"center_mm":float(center @ direction)*units*1000.,"points":int(np.count_nonzero(swept)),
                       "dose_mm":float(swept.sum()),"peak_mm":float(swept.max()),
                       "protected_exact_nonzero":int(np.count_nonzero(swept[np.logical_or.reduce(list(hard.values()))])),
                       "outside_exact_nonzero":int(np.count_nonzero(swept[~eligible]))}
    if mesh.geometry() != native.mesh_read(obj).geometry() or key_before != native.key_state(obj):
        raise ValueError("Guide preflight unexpectedly modified scoped native object")
    if accepted is not None:
        np.savez_compressed(path.with_name("FORECAST.npz"),delta=accepted, original=mesh.world,faces=mesh.faces)
    with path.with_name("FORECAST.json").open("x",encoding="utf8") as stream:
        json.dump({"method_before_mask":draft,"ordinary_visibility_path":result,
                   "raw_and_visible_effect":store,"before_mesh_sha256":mesh.geometry(),
                   "geometry_and_keys_unchanged":True,"wall_ns":perf_counter_ns()-start},stream,indent=2,allow_nan=False)
