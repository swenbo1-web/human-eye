"""Open isolated source copies for broad views without consulting historical fine registrations."""
from pathlib import Path
import argparse
import os
import shutil
import subprocess
import sys
from time import perf_counter_ns


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_yanyite_patch_060"))
from open060 import BLENDER,pin,dump


ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/face")
FACE=ROOT.parent.with_name("M6-PLUGIN-DENT-REPAIR-022")/"fixture_face"
WIND=ROOT.parent.with_name("M6-PLUGIN-LOCAL-REFINE-ENTRY-021")/"fixture/before.blend"
DATA={"fengchi":WIND,"face_current":FACE/"damaged/input.blend","face_normal":FACE/"normal/input.blend",
      "lighting_only":FACE/"normal/input.blend"}
WIND_SHA="0cd714cd972ad89ea56d2d66cdba15f9f0802d943bc01185d7dd93dceab3b7a3"


def broad(generation,roles):
    base=ROOT/"intake"/generation
    base.mkdir(parents=True,exist_ok=False)
    receipts={}
    for role in roles:
        where=base/role
        where.mkdir()
        original=DATA[role]
        source=pin(original)
        if role=="fengchi" and source["sha256"]!=WIND_SHA:
            raise ValueError("Fengchi source bytes changed")
        copied=where/"public_copy.blend"
        shutil.copyfile(original,copied)
        job=where/"JOB.json"
        dump(job,{"input":str(copied),"sha256":source["sha256"],"role":role})
        cmd=[str(BLENDER),"-b","--factory-startup","--disable-autoexec",str(copied),
             "--python-exit-code","1","--python",str(HERE/"face_open065.py"),"--",str(job)]
        t0=perf_counter_ns()
        with (where/"STDOUT.txt").open("xb") as out,(where/"STDERR.txt").open("xb") as err:
            with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err,cwd=where,
                                  env={**os.environ,"BLENDER_USER_RESOURCES":str(where/"blender_profile")},
                                  creationflags=subprocess.CREATE_NO_WINDOW) as proc:
                dump(where/"SPAWN.json",{"pid":proc.pid,"command":cmd})
                try:
                    code=proc.wait(timeout=150)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    code=proc.wait(timeout=10)
        custody=pin(original)==source and pin(copied)["sha256"]==source["sha256"]
        output=where/"RESULT.json"
        proof={"status":"pass" if code==0 and output.is_file() and custody else "failed",
               "source":source,"pid":proc.pid,"exit_code":code,"file_unchanged":custody,
               "elapsed_ns":perf_counter_ns()-t0,"native":pin(output) if output.is_file() else None}
        dump(where/"CLOSED.json",proof)
        receipts[role]=proof
    ok=all(r["status"]=="pass" for r in receipts.values())
    dump(base/"RESULT.json",{"status":"pass" if ok else "failed","roles":receipts,"new_blend_deliveries":0})
    return ok


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("roles",nargs="+",choices=tuple(DATA))
    args=cli.parse_args()
    raise SystemExit(0 if broad(args.generation,args.roles) else 1)
