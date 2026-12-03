"""Capture one genuine native read-only forecast for each frozen public scope."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from time import perf_counter_ns

from public_scope066 import ROOT, RUNS, pin, read


def put(path, data):
    with path.open("x",encoding="utf-8") as out:
        json.dump(data,out,indent=2,allow_nan=False)


def run(case,generation,settings_name,learned):
    manifest = (RUNS/"M6-PLUGIN-REFINE-OPPOSITE-EYE-048/INPUTS.json" if case=="wind" else
                RUNS/"M6-PLUGIN-DENT-REPAIR-022/fixture_face/damaged/REGISTRATION.json")
    if case=="wind":
        prior = read(manifest)
        source, reg = Path(prior["inputs"]["base"]["path"]),prior["registration"]
    else:
        source, reg = manifest.with_name("input.blend"),read(manifest)
    slot = ROOT/generation/case
    slot.mkdir(parents=True,exist_ok=False)
    owned = slot/"input.blend"
    original = pin(source)
    shutil.copyfile(source,owned)
    settings_path = ROOT/settings_name
    settings = read(settings_path)[case]
    if learned is not None:
        settings["learned"] = read(learned)
    put(slot/"JOB.json",{"registration":reg,"source":original,"output":str(slot),
                         "eye_surface":settings,"settings_pin":pin(settings_path),
                         "model_pin":pin(learned) if learned is not None else None,"scope":pin(manifest)})
    command = ["D:/Tools/blender5.2/blender.exe","-b","--factory-startup","--disable-autoexec",
               str(owned),"--python-exit-code","1","--python",str(Path(__file__).with_name("blender_forecast066.py")),
               "--",str(slot/"JOB.json")]
    env = {**os.environ,"BLENDER_USER_RESOURCES":str(slot/"profile"),"OMP_NUM_THREADS":"1"}
    start = perf_counter_ns()
    with (slot/"BLENDER.log").open("xb") as log:
        with subprocess.Popen(command,stdin=subprocess.DEVNULL, stdout=log,stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW,env=env,cwd=slot) as child:
            put(slot/"SPAWN.json",{"pid":child.pid,"argv":command,"at_ns":start})
            forced = False
            try:
                code = child.wait(timeout=110)
            except subprocess.TimeoutExpired:
                child.kill()
                code = child.wait(timeout=5)
                forced = True
    outcome = {"pid":child.pid,"exit_code":code,"forced":forced,"wall_ns":perf_counter_ns()-start,
               "source_unchanged":pin(source)==original,"owned_bytes_unchanged":pin(owned)["sha256"]==original["sha256"]}
    put(slot/"CLOSED.json",outcome)
    print(json.dumps({"case":case,**outcome},ensure_ascii=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("case",choices=["wind","face"])
    cli.add_argument("--settings",default="SETTINGS.json")
    cli.add_argument("--learned",type=Path)
    opts = cli.parse_args()
    run(opts.case, opts.generation, opts.settings, opts.learned)
