"""Measure a fresh offline 023 process and preserve output on failures."""
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from stage_common import CYCLE, HERE, PRIVATE, PYTHON, artifact, fresh


def run(label, filename, command):
    target = HERE / filename
    if target.parent != HERE or not target.is_file() or not label or Path(label).name != label:
        raise ValueError("use an owned worker and a single fresh process label")
    folder = PRIVATE / "processes" / label
    folder.mkdir(parents=True,exist_ok=False)
    argv = [str(PYTHON),"-I","-B","-X","utf8",str(target),*command]
    start = time.perf_counter()
    with (folder/"stdout.log").open("xb") as stdout, (folder/"stderr.log").open("xb") as stderr:
        result = subprocess.run(argv,cwd=HERE,stdout=stdout,stderr=stderr,check=False)
    receipt = fresh(folder/"PROCESS.json",dict(cycle_id=CYCLE,wall_s=time.perf_counter()-start,
        status=result.returncode,argv=argv,script=artifact(target),stdout=artifact(folder/"stdout.log"),
        stderr=artifact(folder/"stderr.log"),new_Blender_processes=0))
    print({"status":result.returncode,"receipt":receipt},flush=True)
    return result.returncode


if __name__ == "__main__":
    name,filename,*arguments = sys.argv[1:]
    raise SystemExit(run(name,filename,arguments))
