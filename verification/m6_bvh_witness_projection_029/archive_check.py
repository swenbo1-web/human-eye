"""Check all three retained exact witnesses against the independent 029 oracle."""
from __future__ import annotations

import argparse
from fractions import Fraction
import importlib
import importlib.util
import json
from pathlib import Path
import sys
import time
import traceback
from types import ModuleType


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
PREVIOUS = HERE.parent / "m6_bvh_entry_qualification_024"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def engine(arm):
    package = ModuleType("_check029_" + arm)
    package.__path__ = [str(PRIVATE / "runtime" / arm / "repo" / "human_eye_plugin")]
    sys.modules[package.__name__] = package
    return importlib.import_module(package.__name__ + ".surface_proximity")


def bits(value):
    if type(value) is float:
        return value.hex()
    if type(value) is list:
        return [bits(item) for item in value]
    if type(value) is dict:
        return {key: bits(item) for key, item in value.items()}
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=PRIVATE / "inputs" / "INPUTS.json")
    parser.add_argument("--oracle", type=Path, default=PRIVATE / "oracle" / "RESULT.json")
    parser.add_argument("--output", type=Path, default=PRIVATE / "archive_check")
    args = parser.parse_args()
    out = args.output.resolve()
    assert out.is_relative_to(PRIVATE.resolve())
    out.mkdir(parents=True)
    mark = time.perf_counter_ns()
    inputs = load("_load029_inputs", HERE / "inputs.py")
    oracle = load("_independent029_math", HERE / "oracle.py")
    archive = load("_frozen024_exact_observer", PREVIOUS / "archive_exact.py")
    exact = load("_frozen024_math", PREVIOUS / "oracle.py")
    reference = inputs.load(args.inputs)
    receipt = json.loads(args.oracle.read_bytes())
    engines = {arm: engine(arm) for arm in "AOD"}
    completed = []
    report = {"status": "fail", "manifest": inputs.artifact(args.inputs), "oracle": inputs.artifact(args.oracle),
              "production_engines": {arm: inputs.artifact(module.__file__) for arm, module in engines.items()},
              "case_receipts": completed, "Blender": 0, "MCP": 0}
    try:
        for ref in receipt["cases"]:
            inputs.verify_ref(ref)
            path = Path(ref["path"])
            choice = json.loads(path.read_bytes())
            case, wanted = choice["case"], choice["oracle"]
            left, right, binding = inputs.case_meshes(case, reference)
            rows = {}
            for arm, kernel in engines.items():
                measured = archive._measure(kernel, (left, right), exact)
                assert measured["public_result"]["measurement_valid"]
                assert Fraction(measured["rational_distance_squared_world_m2"]) == Fraction(wanted["distance_squared"])
                points = tuple(tuple(Fraction(axis) for axis in row)
                               for row in measured["exact_selected_witness_world_m"])
                assert measured["chosen_pair"] == wanted["input_pair"], (arm, case, "canonical exact row")
                oracle.validate_exact_witness(
                    {"distance_squared": Fraction(wanted["distance_squared"]), "input_pair": wanted["input_pair"]},
                    measured["chosen_pair"], points, left, right)
                assert measured["public_result"]["distance_m"].hex() == wanted["correctly_rounded_distance_m"].hex()
                rows[arm] = measured
            def core(row):
                return bits({key: row[key] for key in ("public_result", "chosen_pair", "exact_selected_witness_world_m")})
            assert core(rows["A"]) == core(rows["O"]) == core(rows["D"]), case
            artifact = archive.fresh(out / (case + ".json"),
                         {"case": case, "status": "pass", "geometry": binding, "arms": rows})
            completed.append(artifact)
            print(case, "A/O/D exact equality", flush=True)
        assert len(completed) == 8
        report["status"] = "pass"
    except Exception:
        report["traceback"] = traceback.format_exc()
    finally:
        report["elapsed_ns"] = time.perf_counter_ns() - mark
        archive.fresh(out / "RESULT.json", report)
    return int(report["status"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
