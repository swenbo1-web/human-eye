"""Open approved public 018 sources in fresh Blender processes, record matched cameras."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-PATCH-060")
PUBLIC = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite/public")
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
CASES = ("current", "reference")


def pin(path):
    with path.open("rb") as stream:
        return {"path": str(path.resolve()), "sha256": file_digest(stream, "sha256").hexdigest(), "bytes": path.stat().st_size}


def dump(path, value):
    with path.open("x", encoding="utf8") as output:
        json.dump(value, output, indent=2)


def run_stage(work, stage, slot, origin, anchor):
    work.mkdir(exist_ok=False)
    original = Path(origin["path"]).resolve(strict=True)
    if not original.is_relative_to(PUBLIC.resolve(strict=True)) or pin(original)["sha256"] != origin["sha256"]:
        raise ValueError("File did not match the approved public archive")
    mount = work/"source.blend"
    shutil.copyfile(original, mount)
    job = work/"JOB.json"
    dump(job, {"owned": str(mount), "sha256": origin["sha256"], "stage": stage, "subject": slot["subject_name"],
               "views": slot["views"], "anchor": anchor["principal_anchor"]})
    env = dict(os.environ)
    env["BLENDER_USER_RESOURCES"] = str(work/"blender_private")
    env["OMP_NUM_THREADS"] = "1"
    command = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", str(mount),
               "--python-exit-code", "1", "--python", str(HERE/"native_open060.py"), "--", str(job)]
    begin = perf_counter_ns()
    with (work/"STDOUT.txt").open("xb") as out, (work/"STDERR.txt").open("xb") as err:
        with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=err, env=env,
                              creationflags=subprocess.CREATE_NO_WINDOW, cwd=work) as child:
            dump(work/"SPAWN.json", {"command": command, "pid": child.pid, "started_ns": begin})
            try:
                status = child.wait(timeout=215)
            except subprocess.TimeoutExpired:
                child.kill()
                status = child.wait(timeout=10)
    unchanged = pin(mount)["sha256"] == pin(original)["sha256"] == origin["sha256"]
    report = {"status": "pass" if status == 0 and unchanged else "failed", "exit_code": status, "original_unchanged": unchanged,
              "pid": child.pid, "child_exited": True, "wall_ns": perf_counter_ns()-begin,
              "metadata": pin(work/"NATIVE.json") if (work/"NATIVE.json").exists() else None,
              "pictures": pin(work/"PICTURES.json") if (work/"PICTURES.json").exists() else None,
              "stdout": pin(work/"STDOUT.txt"), "stderr": pin(work/"STDERR.txt")}
    dump(work/"RESULT.json", report)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generation", default="public_open_001")
    opts=cli.parse_args()
    target=ROOT/"intake"/opts.generation
    target.mkdir(parents=True, exist_ok=False)
    slots = json.loads((PUBLIC/"PUBLIC.json").read_bytes())["slots"]
    slot = next(row for row in slots if row["id"]=="p043ea1f0bbf2")
    anchor = json.loads((PUBLIC/"SKIN_ANCHOR_001.json").read_bytes())
    reports = {}
    for stage in CASES:
        reports[stage] = run_stage(target/stage, stage, slot, slot[stage], anchor)
        print(stage, reports[stage]["status"], flush=True)
    success = all(row["status"]=="pass" for row in reports.values())
    dump(target/"RESULT.json", {"status": "pass" if success else "failed", "inputs": pin(PUBLIC/"PUBLIC.json"),
                               "public_anchor": pin(PUBLIC/"SKIN_ANCHOR_001.json"), "cases": reports})
    return success


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

