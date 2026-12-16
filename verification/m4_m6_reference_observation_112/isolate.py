"""One isolated Blender per independent set of owner-approved files."""
import json
from pathlib import Path
import subprocess
import sys
import time
import os

sys.dont_write_bytecode = True
from stage import verified, need, pin, save, SIDES

HERE = Path(__file__).resolve().parent


def run(root, cases, target, blender):
    need(target.resolve().is_relative_to(root.resolve()) and not target.exists(), "output_path")
    jobs = {}
    registers = {}
    for name in cases:
        stage = root / name / "INPUT.json"
        info = json.loads(stage.read_bytes())
        need(info["case"] == name, "case")
        verified(info["pair"])
        registers[name] = dict(input=pin(stage), capture={})
        for side in SIDES:
            files = info["files"][side]
            cfg = dict(files=files, object_name=info["sources"][side]["object_name"])
            key = files["source"]["sha256"]
            where = target / (key+".json")
            if key in jobs:
                need(cfg == jobs[key][0], "duplicated_source_with_different_registration")
            jobs[key] = [cfg, str(where)]
            registers[name]["capture"][side] = where
    task = save(target / "JOB.json", list(jobs.values()))
    binary = pin(blender)
    command = [str(blender), "--background", "--factory-startup", "--disable-autoexec",
               "--python-exit-code", "17", "--python", str(HERE/"capture.py"), "--", task["path"]]
    log = target / "BLENDER.log"
    before = time.perf_counter_ns()
    with log.open("xb") as f:
        pr = subprocess.Popen(command, cwd=target, stdin=subprocess.DEVNULL,
                              stdout=f, stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
        try:
            status = pr.wait(timeout=90)
        except subprocess.TimeoutExpired:
            pr.kill()
            pr.wait()
            raise
    duration = time.perf_counter_ns()-before
    closed = save(target / "CLOSED.json", dict(command=command, pid=pr.pid, returncode=status,
                                              elapsed_ns=duration, binary=binary, task=task, log=pin(log)))
    need(not status and b"Blender quit" in log.read_bytes(), "blender_exit")
    for name, reg in registers.items():
        meta = json.loads(verified(reg["input"]).read_bytes())
        records = {}
        for side, path in reg["capture"].items():
            cap = json.loads(path.read_bytes())
            need(cap["pid"] == pr.pid and cap["source"] == meta["files"][side]["source"] and
                 cap["binary"] == binary and cap["probe"] == pin(HERE/"capture.py"), "capture_source")
            records[side] = pin(path)
        print(json.dumps(save(root/name/"REGISTRATION.json",
                              dict(schema="m4.reference_registration.v1", case=name,
                                   input=reg["input"], capture=records, closed=closed))))


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[4:], Path(sys.argv[2]), Path(sys.argv[3]))
