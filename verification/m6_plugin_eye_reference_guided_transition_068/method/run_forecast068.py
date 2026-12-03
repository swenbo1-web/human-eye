"""Run a registered-public-guide preflight in a fresh isolated Blender copy."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from time import perf_counter_ns

from freeze_wind068 import HERE, ROOT, RUN, pin, put, read


def run(generation,case):
    slot = ROOT.parent/generation/case
    slot.mkdir(parents=True,exist_ok=False)
    precursor = RUN/"M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066"
    fixture = precursor/"fixtures/frozen_002/inputs/PUBLIC.json"
    optics = precursor/"geometry/SETTINGS_002.json"
    actor = "wind" if case=="wind" else "face"
    guide_path = ROOT/"GUIDE_SHARED.json" if actor=="wind" else ROOT.parents[1]/"face/frozen_001/GUIDE_SHARED.json"
    lane = read(fixture)["lanes"][case]
    source = Path(lane["asset"]["path"])
    expected = lane["asset"]["sha256"]
    if pin(source)["sha256"] != expected:
        raise ValueError("Preflight input differs from locked source bytes")
    owned = slot/"input.blend"
    shutil.copyfile(source,owned)
    plan = slot/"JOB.json"
    put(plan,{"registration":read(Path(lane["registration"]["path"])),"eye_surface":read(optics)[actor],
              "eye_transition_guide":read(guide_path),"strength":"light" if case=="wind" else "moderate",
              "public_source":pin(source),"pins":[pin(path) for path in (fixture,optics,guide_path)]})
    cmd = ["D:/Tools/blender5.2/blender.exe","-b","--factory-startup","--disable-autoexec",str(owned),
           "--python-exit-code","1","--python",str(HERE/"native_guide068.py"),"--",str(plan)]
    clock = perf_counter_ns()
    env = {**os.environ,"BLENDER_USER_RESOURCES":str(slot/"profile"),
           "OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1"}
    with (slot/"BLENDER.log").open("xb") as log:
        with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW,cwd=slot,env=env) as child:
            put(slot/"SPAWN.json",{"pid":child.pid,"argv":cmd,"at_ns":clock})
            forced = False
            try:
                status = child.wait(timeout=95)
            except subprocess.TimeoutExpired:
                child.kill()
                status,forced = child.wait(timeout=5),True
    outcome = {"status":status,"forced":forced,"after_pid":child.pid,"elapsed_ns":perf_counter_ns()-clock,
               "original_unchanged":pin(source)["sha256"]==expected,"private_copy_unchanged":pin(owned)["sha256"]==expected}
    put(slot/"CLOSED.json",outcome)
    print(case,outcome)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("case",choices=("wind","face_tight","face_normal"))
    args = cli.parse_args()
    run(args.generation,args.case)
