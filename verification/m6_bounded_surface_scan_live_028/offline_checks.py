"""Recheck 027 controls against exact copies of the new isolated runtime trees."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import time


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
PREVIOUS = HERE.parent / "m6_bounded_surface_scan_027"
SCRIPTS = ("oracle.py", "test_controls.py", "scheduling_controls.py", "inputs.py")


def digest(path):
    data = path.read_bytes()
    return {"path": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def copy_verified(path, destination, expected=None):
    destination.parent.mkdir(parents=True, exist_ok=True)
    data = path.read_bytes()
    with destination.open("xb") as target:
        target.write(data)
    result = digest(destination)
    assert result["sha256"] == (expected if expected is not None else digest(path)["sha256"]), path
    return result


def main():
    mark = time.perf_counter_ns()
    root = PRIVATE / "offline_recheck"
    root.mkdir(parents=True)
    gate = json.loads((PREVIOUS / "EVIDENCE.json").read_bytes())
    inputs = PREVIOUS / "private" / "inputs"
    restore = {"scripts": {}, "inputs": {}, "runtimes": {}}
    for name in SCRIPTS:
        restore["scripts"][name] = copy_verified(PREVIOUS / name, root / name, gate["sources"][name]["sha256"])
    for name in ("INPUTS.json", "BASE_REQUEST_BRIEF.json"):
        restore["inputs"][name] = copy_verified(inputs / name, root / "private" / "inputs" / name)
    for arm in "AB":
        base = PRIVATE / "runtime" / arm
        files = json.loads((base / "BUILD.json").read_bytes())["files"]
        work = root / "private" / "runtime" / arm
        (work / "repo").mkdir(parents=True)
        restore["runtimes"][arm] = {
            row["relative_path"]: copy_verified(base / "repo" / row["relative_path"],
                work / "repo" / row["relative_path"], row["sha256"])
            for row in files}
    restore_ns = time.perf_counter_ns() - mark

    commands = (
        ("boundaries", ["test_controls.py", "run", "--attempt", "recheck_028"]),
        ("coverage", ["scheduling_controls.py"]),
    )
    checks = []
    for name, arguments in commands:
        start = time.perf_counter_ns()
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", *arguments],
                              cwd=root, capture_output=True, timeout=180)
        (root / (name + ".stdout")).write_bytes(proc.stdout)
        (root / (name + ".stderr")).write_bytes(proc.stderr)
        checks.append({"name": name, "exit_code": proc.returncode, "wall_ns": time.perf_counter_ns() - start})
    raw = (root / "private" / "oracle")
    controls = (raw / "recheck_028" / "RESULT.json", raw / "scheduling" / "RESULT.json")
    outcomes = {str(path): json.loads(path.read_bytes()).get("status") if path.is_file() else "missing"
                for path in controls}
    passed = all(row["exit_code"] == 0 for row in checks) and all(v == "PASS" for v in outcomes.values())
    result = {"status": "PASS" if passed else "FAIL", "scope": "offline_original_027_only",
              "new_Blender": 0, "restoration": restore, "restoration_ns": restore_ns,
              "subprocesses": checks, "checks": outcomes,
              "elapsed_ns": time.perf_counter_ns() - mark}
    (root / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
