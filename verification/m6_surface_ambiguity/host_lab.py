"""Run the existing 116 review application unchanged in isolated factory processes.

For private new synthetic scenes only. No externally supplied Blender asset,
public tool, credential, network service or persistent installation is required.
"""
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
import argparse
import json
import os
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
BRIEF = HERE.parent/"m6_evidence_brief_116"
KIT_HASH = "4b1ed30cefd0c2cdc852291c2bddb5b02206e5fc5c4fe7257e4526049fc313d9"
KIT_INDEX = "5f3df150379dcdfa91d4f81e23825acbecfed72922e1932ffbfc1bfc1117f73e"
CASES = {
    "current": ("current", None), "toward": ("current", "target"),
    "milder": ("current", "shallow"), "away": ("current", "opposite"),
    "wrong_current": ("decoy", "target"), "stale_scope": ("current", "target"),
    "skip": ("current", "target"),
}


def load(p):
    return json.loads(Path(p).read_bytes())


def pin(p):
    p = Path(p).resolve(strict=True)
    data = p.read_bytes()
    return dict(path=str(p), sha256=sha256(data).hexdigest(), bytes=len(data))


def save(p, obj):
    with p.open("x", encoding="utf8", newline="\n") as fp:
        json.dump(obj, fp, sort_keys=True, indent=2, allow_nan=False)
    return pin(p)


def run(binary, root):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=False)
    local = dict(os.environ, BLENDER_USER_CONFIG=str(root/"config"),
                 BLENDER_USER_SCRIPTS=str(root/"scripts"), TEMP=str(root), TMP=str(root))
    flags = getattr(sp, "CREATE_NO_WINDOW", 0)

    def call(label, args):
        log = root/(label+".log")
        with log.open("xb") as stream:
            proc = sp.Popen(args, stdin=sp.DEVNULL, stdout=stream, stderr=sp.STDOUT,
                            cwd=root, creationflags=flags, env=local)
            try:
                # The existing driver owns launch, shutdown and deadlines for live slots.
                proc.wait()
            except BaseException:
                if proc.poll() is None:
                    proc.wait()
                raise
        if proc.returncode != 0:
            raise RuntimeError(f"{label} exited {proc.returncode}, see {log.name}")
        return proc.pid, log

    def python(label, *args):
        return call(label, [sys.executable, "-IB", *args])[1]

    zipfile = root/"kit.zip"
    kit = root/"kit"
    python("build", BRIEF/"build_kit.py", zipfile)
    assert pin(zipfile)["sha256"] == KIT_HASH
    with ZipFile(zipfile) as archive:
        for name in archive.namelist():
            if not (kit/name).resolve().is_relative_to(kit):
                raise RuntimeError("invalid archive path")
        archive.extractall(kit)
    assert pin(kit/"KIT.json")["sha256"] == KIT_INDEX
    installed = load(python("setup", kit/"setup_owner.py", KIT_INDEX, root/"isolated"))
    deployment = root/"deployment.json"
    save(deployment, dict(kit=str(kit), kit_sha256=KIT_INDEX,
                          installation=installed, package=pin(zipfile)))
    sources = root/"sources"
    sources.mkdir()
    lock = save(sources/"BUILD_PLAN.json", dict(
        installation=installed, factory=pin(HERE/"host_geometry.py"),
        code=pin(Path(__file__)), binary=pin(binary), cases=CASES))
    started = time.perf_counter()
    pid, log = call("factory", [binary, "--background", "--factory-startup", "--disable-autoexec",
                               "-t", "2", "--python-exit-code", "17", "--python", HERE/"host_geometry.py",
                               "--", sources, lock["sha256"]])
    assert b"Blender quit" in log.read_bytes()
    save(sources/"CLOSED.json", dict(pid=pid, binary=pin(binary), returncode=0, log=pin(log)))
    # Reuse only the existing input registration factory and v3 center selector.
    python("plans", HERE/"host_lab.py", "--commission", root)
    plans = load(root/"plans"/"LOCK.json")
    assert plans["order"] == list(CASES)
    assert pin(HERE/"host_geometry.py") == load(lock["path"])["factory"]
    stamps = save(root/"INPUTS.json", dict(geometry=lock, jobs=pin(root/"plans"/"LOCK.json"),
                  launcher=pin(BRIEF/"live.py"), code=pin(HERE/"host_lab.py")))
    slots = root/"slots"
    slots.mkdir()
    results = {}
    for case in plans["order"]:
        job = plans["jobs"][case]
        python(case, BRIEF/"live.py", job["path"], job["sha256"], slots/case)
        results[case] = pin(slots/case/"RESULT.json")
        print(case, load(results[case]["path"])["calls"], flush=True)
    save(root/"RUN.json", dict(inputs=stamps, cases=results, total_s=time.perf_counter()-started))


if __name__ == "__main__":
    if not sys.flags.isolated or not sys.dont_write_bytecode:
        raise RuntimeError("requires python -IB")
    if len(sys.argv) == 3 and sys.argv[1] == "--commission":
        work = Path(sys.argv[2]).resolve(strict=True)
        sys.path.insert(0, str(BRIEF))
        import prepare
        prepare.CASES = CASES
        prepare.prepare(work/"sources", work/"deployment.json", work/"plans", "v3")
    else:
        cli = argparse.ArgumentParser()
        cli.add_argument("binary", type=Path)
        cli.add_argument("new_directory", type=Path)
        args = cli.parse_args()
        run(args.binary.resolve(strict=True), args.new_directory)
