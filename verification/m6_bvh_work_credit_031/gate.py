"""Run the frozen 029 regression assertions on A/F/G and seal the 031 numerical gate."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
PRIOR = HERE.parent / "m6_bvh_witness_projection_029"
REGRESSION = PRIOR / "test_controls.py"
REGRESSION_PIN = "efa84898d6fcf29f9a66422c569bdf0ba7b6f88f4d0991f9afe1e0948bbae431"
ARMS = "AFG"


def read(path):
    return json.loads(Path(path).read_bytes())


def artifact(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path": str(path), "bytes": path.stat().st_size,
                "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def save(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def frozen_regression():
    assert artifact(REGRESSION)["sha256"] == REGRESSION_PIN
    spec = importlib.util.spec_from_file_location("_regressions029", REGRESSION)
    helper = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = helper
    spec.loader.exec_module(helper)
    helper.PRIVATE = PRIVATE
    return helper


def regressions(output, a_f_reproduction):
    original = read(a_f_reproduction)
    assert original["status"].lower() == "pass", "original A/F budget split required first"
    output.mkdir(parents=True)
    began = time.perf_counter_ns()
    source_root = output / "source"
    frozen_regression().prepare_regressions(source_root)
    rows = []
    for arm in ARMS:
        dest = output / arm
        dest.mkdir()
        temp = dest / "tmp"
        temp.mkdir()
        env = {**os.environ, "TEMP": str(temp), "TMP": str(temp), "PYTHONDONTWRITEBYTECODE": "1"}
        command = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "regression-child", str(dest), "--arm", arm, "--source-root", str(source_root)]
        mark = time.perf_counter_ns()
        with (dest / "STDOUT.bin").open("xb") as stdout, (dest / "STDERR.bin").open("xb") as stderr:
            process = subprocess.run(command, env=env, stdout=stdout, stderr=stderr,
                                     timeout=300, check=False, cwd=HERE)
        report = dest / "RESULT.json"
        rows.append({"arm": arm, "returncode": process.returncode, "wall_ns": time.perf_counter_ns() - mark,
                     "receipt": artifact(report) if report.is_file() else None})
    good = all(row["returncode"] == 0 and read(row["receipt"]["path"])["status"] == "PASS" for row in rows)
    save(output / "RESULT.json", {"status": "pass" if good else "fail",
         "reproduction_seen_before_tests": artifact(a_f_reproduction), "source": artifact(REGRESSION),
         "arms": rows, "elapsed_ns": time.perf_counter_ns() - began, "new_Blender": 0})
    return int(not good)


def seal(output, controls, archived, regression, oracle):
    refs = {"controls": artifact(controls), "archived_exact": artifact(archived),
            "same_source_regressions": artifact(regression), "independent_oracle": artifact(oracle)}
    good = all(read(ref["path"])["status"].lower() in ("pass", "passed") for ref in refs.values())
    kernels = {arm: artifact(PRIVATE / "runtime" / arm / "repo" / "human_eye_plugin" / "surface_proximity.py")
               for arm in ARMS}
    anchor_map = {}
    for ref in read(oracle)["cases"]:
        assert artifact(ref["path"]) == ref
        record = read(ref["path"])
        anchor_map[record["case"]] = record["oracle"]
    assert "m3_rotated_n02_n05" in anchor_map
    mapped_oracle = output.with_name("ORACLE_FOR_ENTRY.json")
    save(mapped_oracle, anchor_map)
    save(output, {"cycle_id": "M6-BVH-WORK-CREDIT-031", "status": "pass" if good else "fail",
                  "strict_order": "original A and F reproduction before candidate G comparisons",
                  "references": refs, "active_kernels": kernels, "oracle_for_entry": artifact(mapped_oracle), "Blender": 0})
    return int(not good)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("regressions", "regression-child", "seal"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--arm", choices=tuple(ARMS))
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--original", type=Path)
    parser.add_argument("--controls", type=Path)
    parser.add_argument("--archived", type=Path)
    parser.add_argument("--regression", type=Path)
    parser.add_argument("--oracle", type=Path)
    opt = parser.parse_args()
    output = opt.output.resolve()
    assert output.is_relative_to(PRIVATE.resolve())
    if opt.action == "regression-child":
        return frozen_regression().regression_child(opt.arm, opt.source_root, output)
    if opt.action == "regressions":
        return regressions(output, opt.original)
    return seal(output, opt.controls, opt.archived, opt.regression, opt.oracle)


if __name__ == "__main__":
    raise SystemExit(main())
