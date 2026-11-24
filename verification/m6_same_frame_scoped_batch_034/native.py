"""Launch and close only the pinned owned QA Blender, on a private asset copy."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import time


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
BLENDER_PIN = "284f4041f98e113f3dc10654a7193ffaaa9bfdfec8b87fa116620a48b5f6d4cb"
SOURCES = {
    "owned_native.py": ("e800667077a6c390dbc1f49aa46ba9a01b153de5:verification/m2_tight_directory_001/measurement/owned_native.py",
                        "6216d08080fe4ecbe23cd530f437184cc03bd2dff57197017b245c2b2625c362"),
    "wire_meter.py": ("e800667077a6c390dbc1f49aa46ba9a01b153de5:verification/m2_tight_directory_001/measurement/wire_meter.py",
                      "8d3e486a4d4ad3a68e46f376c62c24a00ce472424d8d54d9e579247a96d9e5a9"),
    "qa_snapshot.py": ("743a484f16f1dadff8dedcf1abad8d0a14398d17:verification/m3_pair_scalability_001/entry/qa_snapshot.py",
                       "be63498359f55b21e994d9dde36b820029941d59baafa8bdfc9fb98657cf3ad1"),
}


def require(value, label):
    if not value:
        raise ValueError(label)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def artifact(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path": str(path), "bytes": path.stat().st_size,
                "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def save(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def read(path):
    return json.loads(Path(path).read_bytes())


def events(path):
    return [json.loads(row) for row in path.read_bytes().splitlines() if row] if path.exists() else []


def prepare():
    out = PRIVATE / "support"
    out.mkdir(parents=True, exist_ok=True)
    result = {}
    for name, (source, digest) in SOURCES.items():
        path = out / name
        if not path.is_file():
            data = subprocess.check_output(["git", "show", source], cwd=ROOT)
            require(hashlib.sha256(data).hexdigest() == digest, "Git support source pin")
            with path.open("xb") as stream:
                stream.write(data)
        row = artifact(path)
        require(row["sha256"] == digest, "owned support source pin")
        result[name] = {**row, "git": source}
    exe = artifact(BLENDER)
    require(exe["sha256"] == BLENDER_PIN, "fixed Blender binary")
    result["blender"] = exe
    return result


class Owned:
    def __init__(self, folder, asset, support, window):
        require(window["status"] == "available" and window["cycle_id"] == "M6-SAME-FRAME-SCOPED-BATCH-034",
                "verified existing serial QA window required")
        require(artifact(asset["path"]) == {k: asset[k] for k in ("path", "bytes", "sha256")},
                "frozen scene file")
        folder = folder.resolve()
        require(folder.is_relative_to(PRIVATE.resolve()) and not folder.exists(), "fresh owned host folder")
        self.identity_tools = load_module("_frozen_028_pid_tools", HERE.parent /
            "m6_bounded_surface_scan_live_028" / "live_host.py")
        self.support = support
        self.asset = asset
        self.closed = False
        self.native = None
        helper = load_module("_owned_034_native_runtime", Path(support["owned_native.py"]["path"]))
        self.marker = time.perf_counter_ns()
        try:
            self.native = helper.NativeSession.start(blender=support["blender"]["path"], asset=asset["path"],
                workspace=folder, deadline_ns=self.marker + 590 * 10**9, condition="N",
                max_calls=128, expected_asset_sha256=asset["sha256"])
            self.workspace, self.host, self.port = self.native.workspace, self.native.host, self.native.port
            self.pid = self.native.ready["pid"]
            require(self.pid == self.native.process.pid, "owned Popen and ready PID must agree")
            identity = self.identity_tools.process_identity(self.pid)
            port = self.identity_tools.port_identity(self.host, self.port, self.pid)
            require(port["owned_listener"], "owned process must hold the fresh loopback port")
            require(Path(identity["image_path"]).resolve() == Path(support["blender"]["path"]).resolve(),
                    "started executable differs")
            self.start_proof = {"window": window["token"], "pid": self.pid, "process": identity,
                 "ready": self.native.ready, "port_ownership": port, "scene": asset,
                 "startup_ns": time.perf_counter_ns() - self.marker}
            save(folder / "OWNERSHIP.json", self.start_proof)
        except BaseException:
            if self.native is not None:
                save(folder / "RECOVERED_CLOSE.json", self.native.close())
            raise

    def snapshot(self, out):
        code = Path(self.support["qa_snapshot.py"]["path"]).read_text(encoding="utf8")
        receipt = self.native.run(code, timeout_s=30)
        save(out / "QA_SNAPSHOT_RECEIPT.json", receipt)
        response = receipt["response"]
        require(response["status"] == "success", "read-only native QA snapshot failed")
        body = json.loads(response["result"]["result"])
        save(out / "REOPENED_SNAPSHOT.json", body)
        return body

    def close(self):
        require(not self.closed and self.native.process.pid == self.pid, "owned native close once")
        self.closed = True
        mark = time.perf_counter_ns()
        result = self.native.close()
        port_after = self.identity_tools.port_identity(self.host, self.port, self.pid)
        good = (result["process_reaped"] and result["exit_code"] == 0 and result["error"] is None
                and not port_after["owned_listener"])
        proof = {"pid": self.pid, "child": result, "released_port": port_after,
                 "source_unchanged": artifact(self.asset["path"])["sha256"] == self.asset["sha256"],
                 "elapsed_ns": time.perf_counter_ns() - mark, "status": "pass" if good else "fail"}
        save(self.workspace / "TERMINAL_OWNERSHIP.json", proof)
        require(good and proof["source_unchanged"], "native close or scene custody did not pass")
        return proof
