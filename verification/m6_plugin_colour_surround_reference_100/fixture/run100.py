"""Run 100 matched render comparators without access to heldout photographs in Blender."""
from pathlib import Path
from time import perf_counter
import os
import subprocess
import tempfile
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from freeze100 import pin, exact, read, rgb, save
BLENDER=Path("D:/Tools/blender5.2/blender.exe")


def task(freeze, ordinary_label, final):
    began=perf_counter()
    spec=read(freeze/"FROZEN.json")
    checker=read(freeze/"PRIVATE_SCORE_PLAN.json")
    assert checker["frozen_inputs"]==pin(freeze/"FROZEN.json")
    current=spec["material_trial_source_cases"][ordinary_label]
    raw=checker["reversed_cases"][ordinary_label]
    register=read(exact(current["source_registration"]))["cases"][current["case"]]
    owned=sorted({face for row in raw["original_actual_selected_texels_and_complete_owners"] for face in row["native_faces"]})
    assert set(owned)<=set(register["writable_faces"])-set(register["protected_faces"])
    paint=[row["texel_top_left"] for row in raw["original_actual_selected_texels_and_complete_owners"]]
    job={
       "current_native_blend":current["source_pose_native"]["blend"],"frame":register["frame"],
       "units_m":register["units_m"],"object":register["object_name"],
       "original_material_slot":register["material_slot"],
       "views":{role:{k:view[k] for k in ("world_camera","scale","full_resolution")} for role,view in register["views"].items()},
       "currently_used_atlas":register["colour_source"]["current"]["image"],
       "trusted_same_source_rgb":register["colour_source"]["reference"]["image"],
       "reversed_authorized_counterfactual":raw["actual_reversed_only_original_candidate_atlas"],
       "frozen_atlas_indices":{"same_candidate_science_texel_top_left":paint},
       "public_authorized":register["writable_faces"],"hard_protection":register["protected_faces"],
       "physical_scope":{"before":[],"before_repeat":[],"eligible_prediction":owned,
                         "registered_same_studio_reference":[],"adverse":owned},
    }
    final.mkdir()
    p=final/"NATIVE_RENDER_JOB.json"
    save(p,job)
    with tempfile.TemporaryDirectory(prefix="owned_profile_",dir=final) as settings:
        env={**os.environ,"BLENDER_USER_CONFIG":settings,"BLENDER_USER_DATAFILES":settings,
             "BLENDER_USER_SCRIPTS":settings,"BLENDER_USER_EXTENSIONS":settings,
             "TEMP":settings,"TMP":settings}
        with (final/"RENDER_WORKER.log").open("xb") as out:
            command=[str(BLENDER),"--background","--factory-startup","--disable-autoexec","--threads","2",
                     "--python-exit-code","7","--python",str(HERE/"render100.py"),"--",str(p),str(final/"OUTPUT")]
            process=subprocess.Popen(command,stdout=out,stderr=subprocess.STDOUT,env=env)
            try:
                code=process.wait(timeout=120)
            except subprocess.TimeoutExpired:
                process.kill()
                code=process.wait(10)
    info={"owned_renderer_pid":process.pid,"exit_code":code,"background_profile_removed":not Path(settings).exists(),
          "argv":command,"wall_s":perf_counter()-began}
    save(final/"PROCESS.json",info)
    assert code==0

if __name__=="__main__":
    freeze,label,output=sys.argv[1:]
    task(Path(freeze).resolve(),label,Path(output).resolve())
