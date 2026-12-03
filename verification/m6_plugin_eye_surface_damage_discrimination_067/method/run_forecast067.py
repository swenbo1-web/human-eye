"""Freeze the source manifest and supervise an owned headless Blender forecast."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from time import perf_counter_ns

from analytic067 import HERE, ROOT, pin, put


def read(path):
    return json.loads(Path(path).read_bytes())


def run(generation,case):
    slot = ROOT/generation/case
    slot.mkdir(parents=True,exist_ok=False)
    precursor = ROOT.parent.with_name("M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066")
    config_path = precursor/"geometry/SETTINGS_002.json"
    fixture = precursor/"fixtures/frozen_002/inputs/PUBLIC.json"
    settings = read(config_path)["wind" if case=="wind" else "face"]
    lane = read(fixture)["lanes"][case]
    expected_source = lane["asset"]["sha256"]
    source = Path(lane["asset"]["path"])
    if pin(source)["sha256"] != expected_source:
        raise ValueError("Known case source no longer has the locked bytes")
    owned = slot/"input.blend"
    shutil.copyfile(source,owned)
    plan = slot/"JOB.json"
    put(plan,{"registration":read(lane["registration"]["path"]),"eye_surface":settings,
              "freeze":{"source":pin(source),"public_fixture":pin(fixture),"public_frame":pin(config_path),
                        "product":pin(HERE.parents[2]/"human_eye_plugin/local_refine_eye_damage.py")}})
    cmd = ["D:/Tools/blender5.2/blender.exe","-b","--factory-startup","--disable-autoexec",str(owned),
           "--python-exit-code","1","--python",str(HERE/"native_forecast067.py"),"--",str(plan)]
    start = perf_counter_ns()
    ledger = {**os.environ,"BLENDER_USER_RESOURCES":str(slot/"profile"),"OMP_NUM_THREADS":"1"}
    with (slot/"BLENDER.log").open("xb") as log:
        with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW,cwd=slot,env=ledger) as child:
            put(slot/"SPAWN.json",{"pid":child.pid,"argv":cmd,"started_ns":start})
            aborted = False
            try:
                status = child.wait(timeout=95)
            except subprocess.TimeoutExpired:
                child.kill()
                aborted,status = True,child.wait(timeout=5)
    outcome = {"wall_ns":perf_counter_ns()-start,"exit_code":status,"aborted":aborted,
               "native_original_unchanged":pin(source)["sha256"]==expected_source,
               "isolated_source_unchanged":pin(owned)["sha256"]==expected_source}
    put(slot/"CLOSED.json",outcome)
    print(case,outcome)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("case",choices=("wind","face_tight","face_normal","face_wide"))
    opts = cli.parse_args()
    run(opts.generation,opts.case)
