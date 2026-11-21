"""Supply the existing scientific worker's dependency path before its first import."""

import argparse
from pathlib import Path
import runpy
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import PYTHON, read
from fixture import PRIVATE, artifact, fresh
import run_study


def launch(condition, method, path, diagnostic):
    args = [str(PYTHON), "-I", "-B", "-X", "utf8", str(HERE/"grid_bootstrap.py"), "worker",
            "--case", str(PRIVATE/"public"/condition), "--output", str(path), "--method", method]
    if diagnostic:
        args.append("--diagnostic")
    start=time.perf_counter()
    result=subprocess.run(args,cwd=path,capture_output=True,timeout=180)
    (path/"solve.stdout.log").write_bytes(result.stdout)
    (path/"solve.stderr.log").write_bytes(result.stderr)
    fresh(path/"SOLVE_PROCESS.json",dict(command=args,returncode=result.returncode,wall_s=time.perf_counter()-start))
    if result.returncode:
        raise RuntimeError("owned_cell_worker_failed_"+result.stderr.decode("utf8","replace"))
    return artifact(path/"SOLVE.json")


def recover_import():
    parent=PRIVATE/"runs"
    source=(parent/"normal_A").resolve()
    archive=(parent/"normal_A_import_failure").resolve()
    if source.parent!=parent.resolve() or archive.parent!=parent.resolve() or archive.exists():
        raise ValueError("recovery_requires_two_distinct_owned_paths")
    if {p.name for p in source.iterdir()}!={"solve.stdout.log","solve.stderr.log","SOLVE_PROCESS.json"}:
        raise ValueError("first_cell_has_more_than_a_startup_failure")
    stderr=(source/"solve.stderr.log").read_text(encoding="utf8")
    if "No module named 'scipy'" not in stderr or read(source/"SOLVE_PROCESS.json")["returncode"]==0:
        raise ValueError("first_cell_failure_cause_changed")
    if (PRIVATE/"jobs"/"normal_A_edit").exists():
        raise ValueError("normal_A_had_an_actual_edit")
    source.rename(archive)
    fresh("EXECUTION_RECOVERY.json",dict(cause="Normal A startup imported archived correspondence before the bundled SciPy path was installed.",
        failed_grid=artifact(PRIVATE/"measured/grid_001.json"), retained_startup=artifact(archive/"SOLVE_PROCESS.json"),
        retained_stderr=artifact(archive/"solve.stderr.log"), bootstrap=artifact(HERE/"grid_bootstrap.py"),
        fixed_algorithm_code=artifact(HERE/"solve_public.py"), no_fitting_or_Blender_started_in_failed_attempt=True,
        correction="Import common before loading the same fixed worker. No input, fit, candidate or plan bytes changed."))


if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="worker":
        del sys.argv[1]
        runpy.run_path(str(HERE/"solve_public.py"),run_name="__main__")
    else:
        p=argparse.ArgumentParser(description=__doc__)
        p.add_argument("phase",choices=("grid","diagnose"))
        a=p.parse_args()
        run_study.run_solver=launch
        if a.phase=="grid":
            recover_import()
            run_study.main_grid()
        else:
            run_study.diagnose()
