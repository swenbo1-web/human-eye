"""Lock, commission and run a small cross-module transfer without a history source."""
from io import BytesIO
import json
from pathlib import Path
import random
import secrets
import subprocess
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reader import check, digest, need, pin, put
from prepare import commission

NAMES = ["K1", "K2", "K3"]
BOX = [144, 144, 496, 496]
M6 = "53fb7660aa1b9de2f0d6e2b50446a61747daf005"


def lock(root):
    parent = root.parent
    plan = json.loads((parent/"PLAN.json").read_bytes())
    reg = json.loads(check(plan["binding"]))
    install = json.loads(check(reg["installation"]))
    need(pin(HERE/"reader.py")["sha256"] == reg["reader"]["sha256"], "wrong_reader")
    check(install["wheel"])
    root.mkdir()
    scripts = [pin(HERE/n) for n in ("make_sources.py", "transfer.py", "prepare.py", "reader.py", "live.py")]
    spec = dict(schema="m4.current.transfer.v1", installation=reg["installation"],
                wheel=install["wheel"], blender=plan["blender"], helper_commit=M6,
                source_codes=scripts, names=NAMES, region=BOX, selector_config="unchanged",
                drawing="random order, independent location and yaw; one common tessellation on the two planes",
                scoring="One exact, two-view, current-only primary inside the intervention with absolute "
                        "contribution at least half the peak. Count the plane separately. No hint or diagnosis "
                        "on the plane. Compare to the box centre at equal one-point budget. No retuning.",
                labels="Held separately until M4 selection and M6 live handoff. No truth in registrations.")
    print(json.dumps(put(root/"LOCK.json", spec)))


def register(root):
    lockfile = root/"LOCK.json"
    spec = json.loads(lockfile.read_bytes())
    for ref in spec["source_codes"]:
        check(ref)
    rng = random.Random(secrets.randbits(160))
    seed = rng.getrandbits(128)
    draws = []
    for kind, dz in (("plane", .0024), ("plane", 0.), ("bow", -.0024)):
        draws.append(dict(carrier=kind, height_m=dz, meshing=seed if kind=="plane" else rng.getrandbits(128),
                          origin_m=[rng.uniform(-.012, .012), rng.uniform(-.012, .012)],
                          angle=rng.uniform(-3., 3.)))
    rng.shuffle(draws)
    draw = put(root/"EVALUATOR.json", dict(zip(NAMES, draws)))
    execute(root, spec, draw)


def execute(root, spec, draw):
    # Use the two registration digests from M6, without writing to its checkout.
    checkout = HERE.parents[1]
    need(spec["helper_commit"] == M6, "unexpected_helpers")
    raw = subprocess.check_output(["git", "-C", str(checkout), "archive", "--format=zip",
                                   spec["helper_commit"], "human_eye_plugin"])
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        for key in archive.namelist():
            if (key.startswith("human_eye_plugin/local_refine") and key.endswith(".py")
                    or key == "human_eye_plugin/_surface_geometry_032.py"):
                dst = root/"source_helpers"/key
                need(dst.resolve().is_relative_to((root/"source_helpers").resolve()), "helper_path")
                dst.parent.mkdir(exist_ok=True, parents=True)
                with dst.open("xb") as stream:
                    stream.write(archive.read(key))
    check(spec["blender"])
    put(root/"GENERATION.json", dict(draw=draw, names=NAMES, lock=pin(root/"LOCK.json"),
                                    helper_commit=spec["helper_commit"], archive_sha256=digest(raw)))
    cmd = [spec["blender"]["path"], "--background", "--factory-startup", "--disable-autoexec",
           "--python-exit-code", "17", "--python", str(HERE/"make_sources.py"), "--", str(root)]
    log = root/"CAPTURE.log"
    start = time.monotonic()
    with log.open("xb") as f:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, cwd=root,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=15)
            raise
    closed = put(root/"CLOSED.json", dict(pid=proc.pid, returncode=proc.returncode, binary=spec["blender"],
                 command=cmd, elapsed_s=time.monotonic()-start, log=pin(log)))
    need(proc.returncode == 0 and b"Blender quit" in log.read_bytes(), "capture_failed")
    commission_all(root, spec, closed)


def commission_all(root, spec, closed):
    transfer = {}
    for name in NAMES:
        leaf = root/name
        src = json.loads((leaf/"SOURCE.json").read_bytes())
        binding = commission(leaf/"owner", src, capture=pin(leaf/"CAPTURE.json"), closed=closed,
                             installation=spec["installation"])
        plan = put(leaf/"PLAN.json", dict(site=json.loads(check(spec["installation"]))["installation"],
               binding=binding, blender=spec["blender"], commands=["capture_registered_strip_state"],
               fixture=pin(HERE.parent/"m4_m6_registered_strip_live_112"/"isolated_host.py"),
               controls=["finish"], current=src["source"], other=src["source"], region=BOX))
        transfer[name] = dict(current=pin(leaf/"SOURCE.json"), binding=binding, plan=plan,
                              reader=pin(leaf/"owner"/"reader.py"))
    print(json.dumps(put(root/"HANDOFF.json", dict(region_xyxy_px=BOX, cases=transfer))))


def test(root):
    # No label input is passed to any of the owner processes.
    offers = json.loads((root/"HANDOFF.json").read_bytes())["cases"]
    outputs = {}
    for name in NAMES:
        leaf = root/name
        check(offers[name]["plan"])
        cmd = [sys.executable, "-IB", str(HERE/"live.py"), str(leaf/"PLAN.json"), str(leaf/"live")]
        proc = subprocess.run(cmd, cwd=leaf, capture_output=True, timeout=110)
        outputs[name] = put(leaf/"EXIT.json", dict(code=proc.returncode, stdout=proc.stdout.decode("utf8"),
                                                  stderr=proc.stderr.decode("utf8", "replace")))
        print(name, proc.returncode, flush=True)
    print(json.dumps(put(root/"RUN.json", outputs)))


if __name__ == "__main__":
    {"lock": lock, "register": register, "test": test}[sys.argv[1]](Path(sys.argv[2]).resolve())
