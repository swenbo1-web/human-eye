"""Qualify fixture semantics and pin the exact first-version executable inputs."""
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from experiment_plan import CYCLE,HERE,PRIVATE,artifact,fresh,read
from synthetic_tests import run as semantic_fixtures
from traversal import synthetic_preflight,public_spec


def run():
    start=time.perf_counter()
    semantic=semantic_fixtures()
    traversal=synthetic_preflight()
    if semantic["status"]!="pass" or traversal["status"]!="pass":
        raise ValueError("independent_fixture_requirements_not_satisfied")
    sources=("benchmark.py","classification.py","experiment_plan.py","input_binding.py",
             "measure_process.py","preflight.py","synthetic_tests.py","traversal.py")
    result=fresh(PRIVATE/"EXECUTION_FREEZE.json",dict(cycle_id=CYCLE,variant="V1",
        code=[artifact(HERE/name) for name in sources],
        plan=artifact(PRIVATE/"PLAN.json"),inputs=artifact(PRIVATE/"inputs/INPUT_BINDING.json"),
        independent_archive_witnesses=artifact(PRIVATE/"inputs/NAMED_WITNESS_RECHECK.json"),
        implementation=public_spec(),hand_check_fixtures=semantic,traversal_fixtures=traversal,
        freeze_wall_s=time.perf_counter()-start))
    print(result["sha256"])


if __name__=="__main__":
    run()
