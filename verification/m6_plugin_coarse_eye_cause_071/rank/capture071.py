"""Run the 071 ordinary capture implementation against immutable local assets."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter_ns
import os
import subprocess
import sys

from fixtures071 import ROOT, put, pin, read, verify


BLENDER = Path("D:/Tools/blender5.2/blender.exe")
SCRIPT = Path(__file__).with_name("native_rank071.py").resolve()
REPO = SCRIPT.parents[3]
FACE = ROOT.parent / "shape/fixture_002"
FACE_NEUTRAL = ROOT.parents[1] / "M6-PLUGIN-EYE-CAUSE-018/fixtures/face/public_002/t8e17b04f25ca/current.blend"


def face_config(asset, frame):
    views = frame["views"]
    return {"asset":asset,"object_name":frame["object"],"frame":[frame["frame"],0.],"units_m":frame["units_m"],
            "skin_material_slots":[0],"eyes": {"screen_left":frame["screen_left_outer_inner_px"],
                                               "screen_right":frame["screen_right_inner_outer_px"]},
            "cameras":{role:{"world_camera":views[name]["matrix"],"scale":views[name]["scale"],
                             "full_resolution":[frame["width"],frame["height"]]}
                       for role,name in (("front","front"),("oblique","oblique_b"))}}


def freeze_face(directory):
    directory.mkdir(parents=True,exist_ok=False)
    frame_file = FACE / "COARSE_FRAME.json"
    frame = read(frame_file)
    cases = {"f01":face_config(pin(FACE_NEUTRAL),frame),
             "f02":face_config(pin(FACE/"ordinary_input/scene.blend"),frame)}
    return put(directory/"FACE_PUBLIC.json",{"production_group":"independent_Sumner_Popovic_actual_Face",
                       "coarse_frame":pin(frame_file),"case_current":cases})


def run_case(directory, name, config, immediate, script=SCRIPT, timeout=120):
    output = directory / name
    output.mkdir(parents=True,exist_ok=False)
    asset = verify(config["asset"])
    job = put(output/"CALL.json",{"config":config,"output":str(output), "repository":str(REPO),
                                  "rule_immediately":immediate})
    home = output/"private_env"
    home.mkdir()
    env = dict(os.environ)
    env.update({key:str(home) for key in ("TMP","TEMP","BLENDER_USER_RESOURCES")})
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONHASHSEED="0")
    cmd = [str(BLENDER), "--background", asset["path"], "--factory-startup", "--disable-autoexec", "-t", "2",
           "--python-exit-code", "31", "--python", str(script), "--",job["path"]]
    started = perf_counter_ns()
    with (output/"BLENDER.log").open("xb") as log:
        try:
            rc = subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=timeout,
                                creationflags=subprocess.CREATE_NO_WINDOW).returncode
        except subprocess.TimeoutExpired:
            rc = "timeout_process_reaped_by_parent"
    result = put(output/"PROCESS.json",{"exit":rc,"command":cmd,"wall_ns":perf_counter_ns()-started,
                        "asset_after":pin(asset["path"]),"log":pin(output/"BLENDER.log")})
    print(name,rc,result["path"],flush=True)


if __name__ == "__main__":
    mode, name = sys.argv[1:3]
    out = ROOT/name
    cases = read(freeze_face(out)["path"] if mode=="face" else str(sys.argv[3]))["case_current"]
    if mode == "face":
        run_case(out,"f02",cases["f02"],True)
        run_case(out,"f01",cases["f01"],False)
    else:
        select = sys.argv[4:] or list(cases)
        script = SCRIPT.with_name("render_rank071.py") if mode=="rasters" else SCRIPT
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(run_case,out,key,cases[key],False,script,180 if mode=="rasters" else 120) for key in select]
            for job in jobs:
                job.result()
