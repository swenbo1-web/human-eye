"""Launch owned factory/background Blender to save and re-open tiny 012 calibration."""

from __future__ import annotations

from pathlib import Path
import subprocess
from time import perf_counter_ns

import numpy as np
from PIL import Image

from fixture_holdout import HERE, ROOT, pin, read, save
from fixture_prepare import BLENDER


def run(folder, phase, source=None):
    cmd=[str(BLENDER),"--factory-startup","--background","--disable-autoexec"]
    if source is not None:
        cmd.append(str(source))
    cmd+=["--python-exit-code","8","--python",str(HERE/"fixture_calibration_blender.py"),"--",phase,str(folder)]
    began=perf_counter_ns()
    with (folder/(phase+".stdout")).open("xb") as stdout, (folder/(phase+".stderr")).open("xb") as stderr:
        proc=subprocess.Popen(cmd,stdout=stdout,stderr=stderr,creationflags=subprocess.CREATE_NO_WINDOW)
        forced=False
        try:
            code=proc.wait(timeout=65)
        except subprocess.TimeoutExpired:
            forced=True
            proc.kill()
            code=proc.wait(timeout=5)
    result=save(folder/(phase+"_PROCESS.json"),dict(argv=cmd,pid=proc.pid,reaped=True,returncode=code,
         forced=forced,wall_ns=perf_counter_ns()-began,
         stdout=pin(folder/(phase+".stdout")),stderr=pin(folder/(phase+".stderr"))))
    if code or forced:
        raise RuntimeError("Calibration Blender stage failed.")
    return result


def prepare():
    folder=ROOT/"calibration"
    folder.mkdir(exist_ok=False)
    build=run(folder,"build")
    blend=pin(folder/"current.blend")
    reference=pin(folder/"reference.png")
    reopen=run(folder,"reopen",Path(blend["path"]))
    native=pin(folder/"NATIVE.json")
    checked=pin(folder/"validating_front.png")
    with Image.open(reference["path"]) as initial, Image.open(checked["path"]) as found:
        if initial.mode!=found.mode or not np.array_equal(np.array(initial),np.array(found)):
            raise ValueError("Calibration front failed pixel repeatability.")
    return save(folder/"PUBLIC.json",dict(status="ready",blend=blend,reference=reference,
            camera=read(native["path"])["camera"], native=native, independently_built=True,
            process_receipts=[build,reopen], separate_no_model_calibration=True))


if __name__=="__main__":
    print(prepare())
