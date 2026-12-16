"""Prepare new analytical development surfaces, separate from any user assets.

Parent: python -IB make_cases.py absolute-new-folder blender.exe INSTALL.json
Blender child: bound by the parent to its own inputs and output directory.
"""
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import time
from types import ModuleType

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent/"m4_m6_current_point_113"
sys.path.insert(0, str(TOOLS))
from reader import pin, put, check, need


def develop():
    # The main agent sees only the image and menu until all decisions have
    # been sealed. Locations are continuous, not snapped to any selectable row.
    rand = random.SystemRandom()
    rows = []
    for carrier in ("plane", "bow"):
        for sign in (-1, 0, 1, rand.choice((-1, 1))):
            rows.append(dict(carrier=carrier, meshing=rand.randrange(1 << 30),
                             origin_m=[rand.uniform(-0.018, 0.018) for _ in (0, 1)],
                             angle=rand.uniform(-math.pi, math.pi),
                             height_m=sign * rand.uniform(0.0018, 0.0032)))
    rand.shuffle(rows)
    cases = {"V%d" % (i+1): row for i, row in enumerate(rows)}
    cases["smoke"] = dict(carrier="plane", meshing=15115, origin_m=[0.,0.],
                          angle=.23, height_m=.002)
    return cases


def prepare(home, binary, install, *, cases=None, generator=None, supporting=()):
    home.mkdir()
    started = time.perf_counter()
    cases = develop() if cases is None else cases
    app = HERE/"make_cases.py" if generator is None else generator
    draw = put(home/"EVALUATOR_ONLY.json", cases)
    # The selected-region study never passes draw or this plan to either tool.
    spec = put(home/"GENERATION.json", dict(draw=draw, names=list(cases), install=pin(install),
        binary=pin(binary), method=pin(__file__), fixture=pin(TOOLS/"make_sources.py"),
        **(dict(generator=pin(app), dependencies=list(supporting)) if generator else {}),
        input_box=[144,144,496,496], no_user_files=True))
    log = home/"BLENDER.log"
    with log.open("xb") as stream:
        proc = subprocess.Popen([str(binary), "--background", "--factory-startup", "--disable-autoexec",
               "--python-exit-code", "17", "--python", str(app),
               "--", str(home), spec["sha256"]], cwd=home, stdout=stream, stderr=subprocess.STDOUT,
               stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            code = proc.wait(timeout=max(210, 18*len(cases)))
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
            raise
    closed = put(home/"CLOSED.json", dict(returncode=code, pid=proc.pid, log=pin(log),
                 binary=pin(binary), generation=spec, seconds=time.perf_counter()-started))
    need(code == 0 and b"Blender quit" in log.read_bytes(), "failed_capture")
    files = {}
    for name in cases:
        src = json.loads((home/name/"SOURCE.json").read_bytes())
        capture = pin(home/name/"CAPTURE.json")
        rec = json.loads(check(capture))
        need(rec["pid"] == proc.pid and all(rec["matches"].values()) and
             rec["native"] == src["native"] and rec["source"] == src["source"], "capture_changed")
        files[name] = dict(source=pin(home/name/"SOURCE.json"), capture=capture, closed=closed)
    print(json.dumps(put(home/"CASES.json", files)))


def capture(home, expected, *, generator=None, build_mesh=None):
    cfg = pin(home/"GENERATION.json")
    need(cfg["sha256"] == expected, "generator_drift")
    plan = json.loads(check(cfg))
    if generator is not None:
        need(plan["generator"] == pin(generator), "wrong_generator")
        for item in plan["dependencies"]:
            check(item)
    need(plan["method"] == pin(__file__) and plan["fixture"] == pin(TOOLS/"make_sources.py"), "wrong_method")
    installed = json.loads(check(plan["install"]))
    base = Path(installed["installation"])
    for p in installed["members"]:
        need(pin(base/p["path"])["sha256"] == p["sha256"], "mismatched_install")
    package = ModuleType("helpers")
    package.__path__ = [str(base/"human_eye_plugin")]
    sys.modules["helpers"] = package
    from helpers import local_refine_native, local_refine_visual
    from make_sources import acquire
    draw = json.loads(check(plan["draw"]))
    for name in plan["names"]:
        acquire(home/name, draw[name], local_refine_native, local_refine_visual, build_mesh=build_mesh)


if __name__ == "__main__":
    if "--" in sys.argv:
        location, key = sys.argv[sys.argv.index("--")+1:]
        capture(Path(location), key)
    else:
        need(sys.flags.isolated and sys.dont_write_bytecode, "use_python_-IB")
        prepare(*(Path(p).resolve() for p in sys.argv[1:]))
