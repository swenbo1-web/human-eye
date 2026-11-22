"""Measure isolated Python worker launches with raw logs retained on any exit."""
import argparse
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from experiment_plan import CYCLE,HERE,PRIVATE,PYTHON,artifact,fresh


def run(label,script,args):
    output=PRIVATE/"processes"/label
    output.mkdir(parents=True,exist_ok=False)
    p=HERE/script
    if not p.is_file() or p.parent!=HERE:
        raise ValueError("only_owned_022_worker_source_allowed")
    cmd=[str(PYTHON),"-I","-B","-X","utf8",str(p),*args]
    t=time.perf_counter()
    with (output/"stdout.log").open("xb") as out, (output/"stderr.log").open("xb") as err:
        result=subprocess.run(cmd,cwd=HERE,stdout=out,stderr=err,check=False)
    record=fresh(output/"PROCESS.json",dict(cycle_id=CYCLE,wall_s=time.perf_counter()-t,
        returncode=result.returncode,source=artifact(p),python_command=cmd,
        stdout=artifact(output/"stdout.log"),stderr=artifact(output/"stderr.log"),Blender_processes=0))
    print(dict(label=label,receipt=record["path"],status=result.returncode),flush=True)
    return result.returncode


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("script")
    parser.add_argument("args",nargs=argparse.REMAINDER)
    cfg=parser.parse_args()
    path=Path(cfg.label)
    if not cfg.label or path.name!=cfg.label or path.is_absolute():
        parser.error("label must be one private process folder name")
    raise SystemExit(run(cfg.label,cfg.script,cfg.args))


if __name__=="__main__":
    main()
