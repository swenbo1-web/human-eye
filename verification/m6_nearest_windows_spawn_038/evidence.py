"""Fixed Windows runtime identity and local receipt utilities for 038."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN")
BASE = "6c93f2375d1073b33e721a168f1fcf610ac6dbdc"
SOURCE = "0f9e6336ec54adf9e7b9a5379b02d2c2cab9f6d1f734138c3fde29e08ccee241"
PRIVATE = Path("D:/he_m3_bvh032_private_654c1f69")
PYTHON = PRIVATE/"venv/Scripts/python.exe"
RELEASE = PRIVATE/".human-eye/releases/9.7.2+b32g"
SITE = RELEASE/"site-packages"


def digest(body):
    return hashlib.sha256(body).hexdigest()


def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf8")


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path=Path(path).resolve(strict=True)
    with path.open("rb") as file:
        return {"path":str(path),"bytes":path.stat().st_size,
                "sha256":hashlib.file_digest(file,"sha256").hexdigest()}


def raw_path(path):
    result=Path(path).resolve()
    assert result.is_relative_to(RAW.resolve())
    result.parent.mkdir(parents=True,exist_ok=True)
    return result


def write(path, body):
    path=raw_path(path)
    with path.open("xb") as file:
        file.write(body)
    return pin(path)


def save(path,value):
    return write(path,(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf8"))


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    loaded=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def add_product_path():
    directory=str(SITE.resolve(strict=True))
    if directory not in sys.path:
        sys.path.insert(0,directory)
    assert Path(sys.executable).resolve()==PYTHON.resolve()


def verify_installed():
    prior=module("_038_identity_verifier",HERE.parent/"m6_post032_profile_036/runtime_prepare.py")
    out=RAW/"install/IDENTITY.json"
    if out.exists():
        saved=read(out)
        for ref in saved["installation"]["refs"].values():
            assert pin(ref["path"])==ref
        for ref in saved["installation"]["installed_sources"]:
            assert pin(ref["path"])=={key:ref[key] for key in ("path","sha256","bytes")}
        return pin(out)
    start=time.perf_counter_ns()
    installation=prior.verify_installation()
    assert installation["source_count"]==143 and installation["baseline_commit"]==BASE
    argv=[*prior.prefix(),"identity"]
    completed=subprocess.run(argv,cwd=RAW,capture_output=True,check=True)
    identity=json.loads(completed.stdout)
    assert identity["runtime_identity"]["source_sha256"]==SOURCE
    assert identity["runtime_identity"]["distribution_version"]=="9.7.2+b32g"
    assert Path(identity["python"]).resolve()==PYTHON.resolve()
    return save(out,{"status":"pass","installation":installation,"argv":argv,
        "launcher_identity":write(RAW/"install/IDENTITY.stdout",completed.stdout),
        "launcher_stderr":write(RAW/"install/IDENTITY.stderr",completed.stderr),
        "elapsed_ns":time.perf_counter_ns()-start})
