"""Replay the read-only selector on the signed current files without operation rights."""
import importlib
from pathlib import Path
import sys
from time import perf_counter_ns
import types

import bpy


sys.path.insert(0,str(Path(__file__).resolve().parent))
from register073 import ROOT,pin,read,write


if __name__ == "__main__":
    out,code = sys.argv[sys.argv.index("--")+1:]
    directory = ROOT/out
    directory.mkdir(exist_ok=False)
    package = types.ModuleType("_human_eye_073_selector")
    package.__path__ = [code]
    sys.modules[package.__name__] = package
    detect = importlib.import_module(package.__name__+".local_refine_corner_localize")
    shading = importlib.import_module(package.__name__+".local_refine_shading_native")
    inputs = read(ROOT/"intake_001/INPUTS.json")
    for name,lane in inputs["cases"].items():
        approved = lane["asset"]
        bpy.ops.wm.open_mainfile(filepath=approved["path"],load_ui=False,use_scripts=False)
        obj = bpy.context.scene.objects[lane["registration"]["object_name"]]
        if obj.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        baseline = shading.snapshot(obj)
        spec = {"registration":lane["registration"],"eye_shading":lane["automatic"],
                "deadline_ns":perf_counter_ns()+75*10**9,"session_id":"native-preflight-073"}
        report,candidates = detect.discover(spec,obj,baseline)
        assert shading.snapshot(obj)["state_sha256"]==baseline["state_sha256"] and pin(approved["path"])==approved
        write(directory/(name+".json"),{"report":report,"prepared_patches":list(candidates.values()),
                                       "native_geometry_and_normals_reobserved":True})
