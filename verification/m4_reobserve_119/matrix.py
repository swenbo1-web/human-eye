"""Run a bounded, single-pass M4 development matrix in a fresh local directory."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/"m4_m6_current_point_113"
# The one thin-occlusion qualification is counted separately and not repeated.
# These are known engineering conditions, not held-out model performance.
CASES = [
    ("clear","clear","C3","already_visible"),
    ("change","shift","C3","native_confirmed"),
    ("other_layer","far","C3","already_visible"),
    ("all_gaps","several","C3","native_confirmed"),
    ("all_blocked","closed","C3","no_supported_direction"),
    ("front","front","C3","no_confirmed_profile"),
    ("bow","curve","C3","native_confirmed"),
    ("tie","contact","C3","ambiguous_blocker"),
    ("declined","shift","skip","no_confirmed_profile"),
    ("background","clear","empty","no_confirmed_profile"),
    ("other_position","shift","A2","already_visible"),
    ("reopen","narrow","C3","registered_trace_unavailable")
]


def pin(path):
    data = path.read_bytes()
    return dict(path=str(path),sha256=sha256(data).hexdigest(),bytes=len(data))


def save(path, item):
    with path.open("x",encoding="utf8") as fp:
        json.dump(item,fp,ensure_ascii=True,allow_nan=False,indent=2)


def run(bundle, sources, source_sha, directory):
    inputs = pin(sources)
    if inputs["sha256"] != source_sha:
        raise ValueError("wrong_sources")
    pins = [inputs,pin(bundle/"VERIFIED.json"),pin(bundle/"installed/INSTALL.json"),
            pin(bundle/"PACKAGE.json"),pin(bundle/"INSTALL_PIN.json"),pin(HERE/"make_controls.py"),
            pin(HERE/"matrix.py"),pin(HERE/"live.py"),pin(HERE/"fixture.py"),
            pin(BASE/"joint_acceptance.py"),pin(BASE/"joint_fixture.py"),pin(BASE/"kit_acceptance.py")]
    directory.mkdir()
    save(directory/"LOCK.json",dict(pins=pins,cases=CASES,baseline_first_azimuth=45,
         one_extra_read_max=True,duplicate_runs=0,models=0,edits=0))
    lock = pin(directory/"LOCK.json")
    log = {}
    for name, asset, mode, _ in CASES:
        if any(pin(Path(p["path"]))!=p for p in pins+[lock]):
            raise ValueError("changed_input")
        cmd = [sys.executable,"-IB","-X","utf8",str(HERE/"live.py"),str(bundle),str(sources),
               source_sha,asset,mode,str(directory/name)]
        if name=="reopen":
            cmd.append("--reload")
        with (directory/(name+".log")).open("xb") as fp:
            done = subprocess.run(cmd,stdout=fp,stderr=subprocess.STDOUT,timeout=175)
        log[name] = dict(exit=done.returncode,log=pin(directory/(name+".log")))
        if (directory/name/"RESULT.json").is_file():
            log[name]["result"] = pin(directory/name/"RESULT.json")
        save(directory/(name+".json"),log[name])
        print(name,done.returncode,flush=True)
        if not (directory/name/"BLENDER_CLOSED.json").is_file():
            raise RuntimeError("check_owned_process")
    save(directory/"FINISHED.json",dict(lock=lock,rows=log))
    if not all(r["exit"]==0 for r in log.values()):
        raise RuntimeError("check_original_failures")


if __name__=="__main__":
    if not sys.flags.isolated or not sys.dont_write_bytecode:
        raise ValueError("isolated_python")
    bundle, cases, expected, directory = sys.argv[1:]
    run(Path(bundle).resolve(strict=True),Path(cases).resolve(strict=True),
        expected,Path(directory).resolve())
