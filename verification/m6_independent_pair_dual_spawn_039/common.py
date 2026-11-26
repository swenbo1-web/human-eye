"""Local evidence and the fixed installed 032 identity."""
from __future__ import annotations
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN")
SOURCE = "0f9e6336ec54adf9e7b9a5379b02d2c2cab9f6d1f734138c3fde29e08ccee241"
PYTHON = Path("D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe")
SITE = PYTHON.parents[2]/".human-eye/releases/9.7.2+b32g/site-packages"


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as source:
        return {"path": str(path), "bytes": path.stat().st_size, "sha256": hashlib.file_digest(source, "sha256").hexdigest()}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    path = Path(path).resolve()
    assert path.is_relative_to(RAW.resolve())
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as target:
        target.write(encode(value) + b"\n")
    return pin(path)


def original():
    assert Path(sys.executable).resolve() == PYTHON.resolve()
    assert SITE.is_dir()
    if str(SITE) not in sys.path:
        sys.path.insert(0, str(SITE))
    from human_eye_plugin import surface_proximity as exact
    from human_eye_plugin.runtime_identity import runtime_identity, check_task_source
    identity = runtime_identity(mode="live")
    assert identity["source_sha256"] == SOURCE and len(identity["source_files"]) == 143
    assert identity["distribution_version"] == "9.7.2+b32g" and check_task_source()["compatible"]
    assert Path(exact.__file__).resolve() == (SITE/"human_eye_plugin/surface_proximity.py").resolve()
    result = {"source": SOURCE, "version": identity["distribution_version"], "source_count":143,
              "kernel":pin(exact.__file__),"python":str(Path(sys.executable).resolve())}
    return exact, result
