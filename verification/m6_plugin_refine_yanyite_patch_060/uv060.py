"""Supplement the current-only public native reopen with original UV loop custody."""
from pathlib import Path
import os
import shutil
import subprocess
from time import perf_counter_ns

from open060 import ROOT, PUBLIC, BLENDER, pin, dump
import json

HERE = Path(__file__).resolve().parent


def main():
    source=PUBLIC/"p043ea1f0bbf2/current.blend"
    prior=pin(source)
    if prior["sha256"]!="afcd55c6cfcfbe8d316417d0aa47e45628742d2dd478499c1c9b2c811414cb00":
        raise ValueError("The fixed public current file changed")
    stage=ROOT/"intake/current_uv_001"
    stage.mkdir(parents=True,exist_ok=False)
    owned=stage/"source.blend"
    shutil.copyfile(source,owned)
    req=stage/"JOB.json"
    dump(req,{"input":str(owned),"source_sha256":prior["sha256"],"name":"Character","phase":"public_current_uv"})
    cmd=[str(BLENDER),"-b","--factory-startup","--disable-autoexec",str(owned),"--python-exit-code","1",
         "--python",str(HERE/"native060.py"),"--",str(req)]
    start=perf_counter_ns()
    env={**os.environ,"BLENDER_USER_RESOURCES":str(stage/"blender_private")}
    p=subprocess.run(cmd,cwd=stage,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=45,
                     creationflags=subprocess.CREATE_NO_WINDOW,check=False)
    (stage/"STDOUT.txt").write_bytes(p.stdout);(stage/"STDERR.txt").write_bytes(p.stderr)
    passed=p.returncode==0 and pin(owned)["sha256"]==pin(source)["sha256"]==prior["sha256"]
    dump(stage/"RESULT.json",{"status":"pass" if passed else "failed","command":cmd,"exit_code":p.returncode,
          "source_unchanged":pin(source)==prior,"source":prior,"wall_ns":perf_counter_ns()-start,
          "native":pin(stage/"NATIVE.json") if (stage/"NATIVE.json").exists() else None})
    return passed


if __name__=="__main__":
    raise SystemExit(0 if main() else 1)

