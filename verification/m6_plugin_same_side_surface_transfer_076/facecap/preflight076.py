"""Check the same-index native operation in a reopened real source before stdio packaging."""
from pathlib import Path
import sys
from time import perf_counter_ns
from types import ModuleType

import bpy

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from intake076 import pin,put,read


def execute(path):
    job=read(path)
    source=job["source"]
    scene=Path(source["path"])
    if pin(scene)!=source:
        raise ValueError("Frozen proof input changed")
    registration=read(job["registration"]["path"])
    plugin=ModuleType("human_eye_plugin")
    plugin.__path__=[str(HERE.parents[2]/"human_eye_plugin")]
    sys.modules.setdefault("human_eye_plugin",plugin)
    from human_eye_plugin.local_refine_same_side_pose_native import dispatch
    bpy.ops.wm.open_mainfile(filepath=str(scene),load_ui=False,use_scripts=False)
    bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
    out=path.parent/"delivery"
    out.mkdir(exist_ok=False)
    result=dispatch({"op":"measure_same_side_surface","armed_input":str(scene),"output_root":str(out),
                       "expected_input_sha256":source["sha256"],"session_id":"native-only-facecap-076",
                       "same_side_review":registration["same_side_review"],"pictures":"none","detail":"vertical",
                       "deadline_ns":perf_counter_ns()+10*10**9})
    put(path.parent/"RESULT.json",result)


if __name__=="__main__":
    execute(Path(sys.argv[sys.argv.index("--")+1]))
