"""Run the fixed public contour jobs and reopen delivered Blender files independently."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import subprocess
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFERENCE-CONTOUR-011")
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
OPEN = HERE / "blender_job.py"


def read(path):
    return json.loads(Path(path).read_bytes())


def identity(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        sha = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": sha}


def checked(ref):
    observed = identity(ref["path"])
    if any(observed[k] != ref[k] for k in ("sha256", "bytes")):
        raise ValueError("frozen public resource changed")
    return Path(observed["path"])


def save(path, value):
    with Path(path).open("x", encoding="utf8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    return identity(path)


def run_job(work, source, config):
    work.mkdir(exist_ok=False, parents=True)
    argv = [str(BLENDER), "--factory-startup", "--disable-autoexec", "-b", str(source),
            "--python-exit-code", "11", "--python", str(OPEN), "--", str(work / "REQUEST.json")]
    expected = identity(source)
    save(work / "REQUEST.json", {**config, "current_sha256": expected["sha256"]})
    started = perf_counter_ns()
    status = "not_started"
    body = None
    with (work / "STDOUT.txt").open("xb") as stdout, (work / "STDERR.txt").open("xb") as stderr:
        proc = subprocess.Popen(argv, cwd=work, stdout=stdout, stderr=stderr, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            proc.wait(timeout=100)
            status = "exited"
            if proc.returncode == 0:
                body = read(work / "NATIVE_RESULT.json")
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
            status = "owned_timeout_reaped"
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            save(work / "PROCESS.json", {"argv": argv, "pid": proc.pid, "exit_code": proc.returncode,
                 "status": status, "started_ns": started, "ended_ns": perf_counter_ns(), "reaped": True,
                 "unchanged_input": expected == identity(source), "result": identity(work/"NATIVE_RESULT.json")
                 if (work / "NATIVE_RESULT.json").is_file() else None})
    if expected != identity(source) or proc.returncode or body is None:
        raise RuntimeError(f"Owned Blender job failed, see {work/'PROCESS.json'}")
    return body


def normal_preflight(generation):
    work = RAW / "algorithm_preflight" / generation
    fixture = RAW / "fixtures/preflight_001"
    source = fixture / "input.blend"
    reference = identity(fixture / "front.png")
    registration = {"target": [0, 1.4901161193847656e-08, 0.499755859375],
                    "offset": [3, 0, 0], "scale": 1.0994628971166107, "resolution": [1000, 1400]}
    result = run_job(work, source, {"action": "analyze", "method": "scalar", "reference": reference["path"],
                     "reference_sha256": reference["sha256"], "registration_preflight": registration,
                     "save_model": False})
    print(result["status"], result["reason"], flush=True)


def run_set(manifest, generation, method):
    root = RAW / "engineering" / generation
    root.mkdir(parents=True, exist_ok=False)
    spec = read(manifest)
    reference = checked(spec["reference"])
    started = perf_counter_ns()
    source_files = [identity(HERE / file) for file in
                    ("CANDIDATE_RULES.md", "contour_math.py", "contour_blender.py", "blender_job.py",
                     "run_engineering.py", "fixture_render.py", "fixture_native.py")]
    if method == "vectorized":
        source_files.append(identity(HERE / "contour_optimized.py"))
    opening = save(root / "OPEN.json", {"manifest": identity(manifest), "method": method, "source_files": source_files,
                                        "blender": identity(BLENDER), "started_ns": started})
    slots = []
    for slot in [*spec["slots"], spec["visibility_case"]]:
        work = root / slot["id"]
        work.mkdir()
        raw = work / "snapshot.blend"
        source = checked(slot["blend"])
        shutil.copyfile(source, raw)
        if identity(raw)["sha256"] != slot["blend"]["sha256"]:
            raise ValueError("working_copy_mismatch")
        began = perf_counter_ns()
        case = {"case": slot["id"], "input": identity(raw), "status": "error"}
        try:
            live = run_job(work / "analyze", raw, {"action": "analyze", "method": method,
                           "reference": str(reference), "reference_sha256": spec["reference"]["sha256"],
                           "save_model": True})
            case.update(status=live["status"], analyze=identity(work / "analyze/NATIVE_RESULT.json"), live=live)
            if "saved" in live:
                observation = read(checked(live["analysis"]))
                saved = checked(live["saved"])
                before = run_job(work / "current_readback", raw, {"action": "reopen", "mesh": observation["mesh"]})
                after = run_job(work / "saved_readback", saved, {"action": "reopen", "mesh": observation["mesh"]})
                if read(work / "analyze/PROCESS.json")["pid"] == read(work / "saved_readback/PROCESS.json")["pid"]:
                    raise RuntimeError("readback_was_not_an_independent_process")
                case.update(before=before, after=after,
                            before_receipt=identity(work / "current_readback/NATIVE_RESULT.json"),
                            after_receipt=identity(work / "saved_readback/NATIVE_RESULT.json"))
        except Exception as e:
            case.update(status="error", controller_error=f"{type(e).__name__}: {e}")
        case["complete_ns"] = perf_counter_ns() - began
        slots.append(save(work / "CASE.json", case))
        print(case["case"], case["status"], case.get("controller_error", ""), flush=True)
    result = {"status": "complete", "opening": opening, "slots": slots, "method": method,
              "complete_ns": perf_counter_ns() - started, "new_model_turns": 0}
    print(save(root / "RESULT.json", result), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("normal-preflight", "formal-engineering"))
    parser.add_argument("--generation", required=True)
    parser.add_argument("--public-manifest", type=Path)
    parser.add_argument("--method", choices=("scalar", "vectorized"), default="scalar")
    args = parser.parse_args()
    if args.stage == "normal-preflight":
        normal_preflight(args.generation)
    else:
        run_set(args.public_manifest, args.generation, args.method)


if __name__ == "__main__":
    main()
