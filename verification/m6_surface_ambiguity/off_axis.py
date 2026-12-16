"""A new set of private sessions using the already verified kit from host_lab."""
from pathlib import Path
from hashlib import sha256
import json
import os
import subprocess
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from host_lab import BRIEF, KIT_HASH, KIT_INDEX, load, pin, save
from integer_surface import need
from off_axis_geometry import CASES


def run(deploy, root):
    meta = load(deploy)
    binary = Path(load(deploy.parent/"sources"/"CLOSED.json")["binary"]["path"])
    need(pin(binary) == load(deploy.parent/"sources"/"CLOSED.json")["binary"])
    need(pin(meta["package"]["path"]) == meta["package"] and meta["package"]["sha256"] == KIT_HASH)
    need(meta["kit_sha256"] == pin(Path(meta["kit"])/"KIT.json")["sha256"] == KIT_INDEX)
    need(pin(meta["installation"]["path"]) == meta["installation"])
    root.mkdir(exist_ok=False)
    src = root/"sources"
    src.mkdir()
    app = HERE/"off_axis_geometry.py"
    seal = save(src/"BUILD_PLAN.json", dict(installation=meta["installation"], factory=pin(app),
                basis=pin(HERE/"host_geometry.py"), code=pin(Path(__file__)), binary=pin(binary), cases=CASES))
    env = dict(os.environ, BLENDER_USER_CONFIG=str(root/"config"),
               BLENDER_USER_SCRIPTS=str(root/"scripts"), TEMP=str(root), TMP=str(root))

    def call(name, args):
        with (root/(name+".log")).open("xb") as log:
            with subprocess.Popen(args, cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                  stderr=subprocess.STDOUT,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as p:
                # Launcher live.py owns the Blender process shutdown and deadlines.
                code = p.wait()
            need(code == 0)
        return p.pid
    start = perf_counter()
    pid = call("factory", [binary, "--background", "--factory-startup", "--disable-autoexec", "-t", "2",
                           "--python-exit-code", "17", "--python", app, "--", src, seal["sha256"]])
    need(b"Blender quit" in (root/"factory.log").read_bytes())
    save(src/"CLOSED.json", dict(pid=pid, binary=pin(binary), returncode=0, log=pin(root/"factory.log")))
    call("commission", [sys.executable, "-IB", __file__, "commission", deploy, root])
    plans = root/"plans"/"LOCK.json"
    conf = load(plans)
    need(conf["order"] == list(CASES) and pin(app) == load(seal["path"])["factory"])
    stamps = save(root/"INPUTS.json", dict(geometry=seal, jobs=pin(plans), code=pin(Path(__file__)),
                 launcher=pin(BRIEF/"live.py")))
    outputs = {}
    (root/"slots").mkdir()
    for name in CASES:
        ref = conf["jobs"][name]
        out = root/"slots"/name
        call(name, [sys.executable, "-IB", BRIEF/"live.py", ref["path"], ref["sha256"], out])
        outputs[name] = pin(out/"RESULT.json")
        print(name, load(out/"RESULT.json")["calls"], flush=True)
    save(root/"RUN.json", dict(inputs=stamps, cases=outputs, total_s=perf_counter()-start))


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode)
    if len(sys.argv) == 4 and sys.argv[1] == "commission":
        sys.path.insert(0, str(BRIEF))
        import prepare
        prepare.CASES = CASES
        prepare.prepare(Path(sys.argv[3])/"sources", Path(sys.argv[2]), Path(sys.argv[3])/"plans", "v3")
    else:
        deploy, root = sys.argv[1:]
        run(Path(deploy).resolve(strict=True), Path(root).resolve())
