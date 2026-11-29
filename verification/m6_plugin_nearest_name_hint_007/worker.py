"""Exercise the released request path with the actual fixed Blender subprocess worker."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import sys
from time import perf_counter_ns
import traceback

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007")
BLENDER = Path("D:/Tools/blender5.2/blender.exe")


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    return {"path": str(path), "bytes": path.stat().st_size,
            "sha256": sha256(path.read_bytes()).hexdigest()}


def verified(ref):
    path = Path(ref["path"]).resolve()
    if any(pin(path)[key] != ref[key] for key in ("bytes", "sha256")):
        raise ValueError("Evidence bytes changed: " + str(path))
    return path


def save(path, document):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(document, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")


def run(blender, folder, binding, live):
    began = perf_counter_ns()
    entry = binding.with_name("target_runtime_entry.py")
    spec = importlib.util.spec_from_file_location("name_hint_007_fixed", entry)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = module.validate_binding(expected_python=sys.executable)
    sys.path.insert(0, source["module_root"])
    identity, _ = module.verify_imported_runtime(source)
    config = folder / "CONFIG.json"
    save(config, {"schema_version": "1.0", "enabled": True, "project_root": source["module_root"],
                  "state_file": str(folder / "STATE.json"), "audit_file": str(folder / "AUDIT.jsonl"),
                  "expected_identity": {"build_id": identity["build_id"]}, "request_budget_s": 30})
    asset = verified(live["case"]["asset"])
    scene = folder / "input.blend"
    shutil.copyfile(asset, scene)
    from human_eye_plugin.blender_process import BlenderProcessHost
    from human_eye_plugin.live_service import LiveSpatialService
    from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer

    rows = []
    terminal = {"status": "fail", "source": source, "config": pin(config), "asset": pin(asset),
                "started_ns": began, "requests": rows}
    host = None
    prior_env = {key: os.environ.get(key) for key in ("BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS")}
    for name, key in [("config", "BLENDER_USER_CONFIG"), ("scripts", "BLENDER_USER_SCRIPTS")]:
        path = folder / name
        path.mkdir()
        os.environ[key] = str(path)
    try:
        host = BlenderProcessHost(blender, scene)
        terminal["started_worker"] = {"pid": host._process.pid, "capabilities": host.capabilities(),
                                      "args": host._process.args}
        service = LiveSpatialService(config, host=host, production_mode=True)
        server = LiveSpatialMCPServer(service)

        def call(ident, args):
            request = {"jsonrpc": "2.0", "id": ident, "method": "tools/call", "params": args}
            required_stage = host._sequence
            t0 = perf_counter_ns()
            response = server.handle_jsonrpc_message(json.loads(json.dumps(request, ensure_ascii=False)))
            elapsed = perf_counter_ns() - t0
            save(folder / f"{ident}.TX.json", request)
            save(folder / f"{ident}.RX.json", response)
            assert host._sequence == required_stage + 1
            rows.append({"id": ident, "host_requests": host._sequence - required_stage, "wall_ns": elapsed,
                         "tx": pin(folder / f"{ident}.TX.json"), "rx": pin(folder / f"{ident}.RX.json")})
            return response["result"]

        invalid = call(1, {"name": "human_eye_scene_observe", "arguments": live["request"]})
        invalid_body = json.loads(invalid["content"][0]["text"])
        correction = invalid_body.pop("correction")
        assert invalid["isError"] and invalid_body == live["old_error_body"] and host.is_alive
        assert correction["name"] == live["truth"]["name"]
        assert correction["same_session"] == {"name": "human_eye_scene_observe",
                    "arguments": live["legal_named_request"]}
        result = call(2, correction["same_session"])
        measured = json.loads(result["content"][0]["text"])
        assert not result["isError"] and measured["status"] == "complete"
        assert [obj["name"] for obj in measured["nearest_objects"]] == live["truth"]["winners"]
        assert measured["distance_m"] == live["truth"]["distance_m"]
        assert measured["binding"]["runtime_source_sha256"] == identity["source_sha256"]
        worker_digest = next(row["sha256"] for row in identity["source_files"]
                             if row["path"] == "human_eye_plugin/blender_host.py")
        assert measured["binding"]["host_source_sha256"] == worker_digest
        terminal["status"] = "pass"
    except Exception:
        terminal["error"] = traceback.format_exc()
        raise
    finally:
        for key, value in prior_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if host is not None:
            host.close()
            terminal["closed"] = {"returncode": host._process.poll(),
                                  "stdout_joined": not host._stdout_thread.is_alive(),
                                  "stderr_joined": not host._stderr_thread.is_alive(),
                                  "diagnostics": host.diagnostics}
        terminal["scene_unchanged"] = pin(scene)["sha256"] == live["case"]["asset"]["sha256"]
        terminal["wall_ns"] = perf_counter_ns() - began
        save(folder / "RESULT.json", terminal)
    assert terminal["scene_unchanged"] and terminal["closed"]["returncode"] == 0 \
           and terminal["closed"]["stdout_joined"] and terminal["closed"]["stderr_joined"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", default="actual_001")
    args = parser.parse_args()
    live = read(ROOT / "runtime/LIVE_PLAN.json")
    pins = read(ROOT / "candidate/PINS.json")
    folder = ROOT / "worker" / args.attempt
    folder.mkdir(parents=True, exist_ok=False)
    with (folder / "CONTROLLER.txt").open("x", encoding="utf-8") as log, redirect_stdout(log):
        run(BLENDER, folder, verified(pins["binding"]), live)
    print(folder / "RESULT.json")
