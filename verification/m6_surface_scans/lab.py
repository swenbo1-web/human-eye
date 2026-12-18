"""Private operator's harness. It never opens a user document or reuses a running Blender."""
from pathlib import Path
from zipfile import ZipFile
import os
import subprocess as sp
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import (HERE, HOST, AMB, BOX, ensure_isolated, need, save, pin, verify, read, loaded,
                   verify_sources, sources_lock, BASE)


def process(folder, label, args):
    """Each experiment has a disposable profile. Factory hosts own their own lifetime."""
    before = time.perf_counter()
    log = folder/(label+".log")
    environment = dict(os.environ, BLENDER_USER_CONFIG=str(folder/"config"),
                       BLENDER_USER_SCRIPTS=str(folder/"scripts"), TEMP=str(folder), TMP=str(folder),
                       OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    with log.open("xb") as stream:
        p = sp.Popen(args, cwd=folder, env=environment, stdout=stream, stderr=sp.STDOUT,
                     stdin=sp.DEVNULL, creationflags=getattr(sp, "CREATE_NO_WINDOW", 0))
        try:
            p.wait()
        finally:
            if p.poll() is None:
                p.wait()
    run = dict(pid=p.pid, returncode=p.returncode, elapsed_s=time.perf_counter()-before, log=pin(log))
    save(folder/(label+".receipt.json"), run)
    return run


def python(folder, label, *args):
    return process(folder, label, [sys.executable, "-IB", *args])


def batch(folder, label, binary, script, *args):
    args = [verify(binary), "--background", "--factory-startup", "--disable-autoexec", "-t", "2",
            "--python-exit-code", "17", "--python", script, "--", *args]
    result = process(folder, label, args)
    need(result["returncode"] == 0 and b"Blender quit" in verify(result["log"]).read_bytes(), label+" failed")
    return dict(pid=result["pid"], binary=binary, returncode=0, log=result["log"])


def setup(root, binary):
    sys.path.insert(0, str(AMB))
    from host_lab import KIT_HASH, KIT_INDEX
    root.mkdir()
    kit, archive = root/"kit", root/"kit.zip"
    build = python(root, "build", HOST/"build_kit.py", archive)
    need(build["returncode"] == 0 and pin(archive)["sha256"] == KIT_HASH, "kit changed")
    with ZipFile(archive) as z:
        for member in z.namelist():
            need((kit/member).resolve().is_relative_to(kit), "untrusted entry")
        z.extractall(kit)
    need(pin(kit/"KIT.json")["sha256"] == KIT_INDEX, "changed kit index")
    installation = python(root, "setup", kit/"setup_owner.py", KIT_INDEX, root/"isolated")
    need(installation["returncode"] == 0, "installation failed")
    inst = loaded(installation["log"])
    verify(inst)
    print(save(root/"DEPLOY.json", dict(installation=inst, kit=str(kit), kit_sha256=KIT_INDEX,
        blender=pin(binary), package=pin(archive), base=BASE)))


def make(root, key, deploy, specimen=None):
    sys.path.insert(0, str(HERE))
    from shape import roles
    folder = root/key
    folder.mkdir()
    src = folder/"sources"
    src.mkdir()
    runtime = loaded(deploy)
    lock = save(src/"BUILD_PLAN.json", dict(key=key, specimen=specimen, shapes=roles(key),
        deployment=deploy, installation=runtime["installation"], factory=pin(HERE/"factory.py"),
        formula=pin(HERE/"shape.py"), binary=runtime["blender"]))
    closed = batch(src, "factory", runtime["blender"], HERE/"factory.py", src, lock["sha256"])
    close_pin = save(src/"CLOSED.json", closed)
    reg = python(folder, "register", HERE/"registry.py", folder, lock["sha256"])
    need(reg["returncode"] == 0, "registration failed")
    return dict(build=lock, closed=close_pin, plans=pin(folder/"plans"/"INDEX.json"))


def capture(root, desc, token):
    """One same-source common measurement. Controls with other sources get fresh sessions."""
    ref = loaded(desc["plans"])["jobs"][token]
    out = root/token
    r = python(root, token, HOST/"live.py", verify(ref), ref["sha256"], out)
    return dict(launcher=r, issue=ref, succeeded_wrapper=r["returncode"] == 0,
                receipt=pin(out/"RESULT.json") if (out/"RESULT.json").is_file() else None)


def block(root, key, deploy, specimen=None):
    started = time.perf_counter()
    p = root/key
    stage = "factory"
    result = {}
    try:
        result = make(root, key, deploy, specimen)
        runs = result["receipts"] = {}
        for token in loaded(result["plans"])["order"]:
            stage = "measurement_"+token
            runs[token] = capture(p, result, token)
        stage = "closed"
    except Exception as exc:
        import traceback
        traceback.print_exc()
        result["exception"] = str(exc)
    result.update(stage=stage, elapsed_s=time.perf_counter()-started)
    print(key, stage, round(result["elapsed_s"], 3), flush=True)
    return save(p/"RAW.json", result)


if __name__ == "__main__":
    ensure_isolated()
    mode, out, *opts = sys.argv[1:]
    out = Path(out).resolve()
    if mode == "setup":
        setup(out, Path(opts[0]).resolve(strict=True))
    elif mode == "pilot":
        out.mkdir()
        block(out, "pilot", pin(Path(opts[0])/"DEPLOY.json"))
    else:
        raise ValueError(mode)
