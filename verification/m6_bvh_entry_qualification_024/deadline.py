"""Isolated original-deadline controls over frozen capture replay and product stdio.

This is a fault-injection control, never a timing measurement. Only this script's
module-local clock proxy advances; product sources and the original request
deadline remain unchanged. No Blender or live capture is used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
OUTPUT = PRIVATE / "deadline"
REPLAY = PRIVATE / "replay_inputs/m3.json"
INPUTS = PRIVATE / "inputs/INPUTS.json"
BUDGET_S = 30.0


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf8")


def artifact(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return {"path": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def read(path):
    return json.loads(Path(path).read_bytes())


def fresh(path, value):
    path = Path(path).resolve()
    if not path.is_relative_to(OUTPUT.resolve()):
        raise ValueError("deadline outputs must stay in 024/private/deadline")
    with path.open("xb") as stream:
        stream.write(encode(value) + b"\n")
    return artifact(path)


def runtime(arm):
    return PRIVATE / "runtime" / arm / "repo"


def verify_runtime(arm):
    folder = runtime(arm)
    baseline = read(folder.parent / "EXTRACTION.json")
    build = read(folder.parent / "BUILD.json")
    rows = []
    for row in baseline["files"]:
        ref = build["kernel"] if row["relative_path"] == "human_eye_plugin/surface_proximity.py" else row
        current = artifact(folder / row["relative_path"])
        if any(current[key] != ref[key] for key in ("bytes", "sha256")):
            raise ValueError("runtime source changed: " + current["path"])
        rows.append(current)
    return {"arm": arm, "build": artifact(folder.parent / "BUILD.json"), "verified_files": rows}


class ClockProxy:
    """Preserve all real clock functions except an explicitly advanced monotonic."""
    def __init__(self, original):
        self.original = original
        self.advanced = None

    def __getattr__(self, name):
        return getattr(self.original, name)

    def monotonic(self):
        return self.original.monotonic() if self.advanced is None else self.advanced


def child(opt):
    folder = opt.folder.resolve(strict=True)
    if not folder.is_relative_to(OUTPUT.resolve()):
        raise ValueError("invalid deadline child output")
    repo = runtime(opt.arm).resolve(strict=True)
    sys.path[:0] = [str(repo), str(HERE), str(opt.dependencies.resolve(strict=True))]
    from human_eye_plugin import production_server, live_service
    from replay import install, ReplayHost
    install(production_server, REPLAY)
    original_constructor = production_server.construct_live_service
    state = {"arm": opt.arm, "requested_stage": opt.stage, "injections": 0,
             "expired_exceptions": [], "checks": [], "host_close_calls": 0,
             "execution_origin": "archived_transport_replay", "Blender_started": False,
             "clock_control": "live_service module-local monotonic proxy only",
             "original_deadline_modified": False, "measured_performance": False}
    original_time = live_service.time
    proxy = ClockProxy(original_time)
    live_service.time = proxy
    service_box = {}

    def construct(config):
        service = original_constructor(config)
        service_box["service"] = service
        if not isinstance(service.host, ReplayHost):
            raise ValueError("deadline control requires frozen replay host")
        state["replay_provenance"] = service._qualification_replay
        original_check = service._check_request_budget
        original_close = service.host.close

        def close():
            state["host_close_calls"] += 1
            return original_close()

        service.host.close = close

        def check(stage, *, publication=False):
            budget = live_service._REQUEST_BUDGET.get()
            if budget is None or budget["service"] is not service:
                raise AssertionError("checkpoint outside original request budget")
            identity, deadline = id(budget), budget["deadline"]
            if "original_budget_identity" not in state:
                state.update(original_budget_identity=identity, original_deadline=deadline,
                             request_budget_s=service.request_budget_s)
            if identity != state["original_budget_identity"] or deadline != state["original_deadline"]:
                raise AssertionError("original budget or deadline was renewed")
            event = {"stage": stage, "publication": publication, "budget_identity": identity,
                     "deadline": deadline, "clock_before": proxy.monotonic()}
            state["checks"].append(event)
            if stage == opt.stage and state["injections"] == 0:
                if deadline is None:
                    raise AssertionError("missing original deadline")
                proxy.advanced = deadline + 1.0
                state["injections"] += 1
                state["injection"] = dict(event, clock_after=proxy.monotonic(),
                                           unchanged_deadline=budget["deadline"])
            try:
                return original_check(stage, publication=publication)
            except live_service.RequestBudgetError as exc:
                event["original_exception"] = type(exc).__name__
                state["expired_exceptions"].append(exc.to_error_fields())
                raise

        service._check_request_budget = check
        return service

    production_server.construct_live_service = construct
    code = None
    try:
        code = production_server.main(["--config", str(folder / "CONFIG.json"), "--region-task-evidence"])
        return code
    finally:
        service = service_box.get("service")
        state["host_closed"] = service.host._closed if service is not None else None
        state["product_main_returncode"] = code
        state["same_deadline_all_checkpoints"] = all(
            row["deadline"] == state.get("original_deadline") and
            row["budget_identity"] == state.get("original_budget_identity") for row in state["checks"])
        live_service.time = original_time
        fresh(folder / "HOOK.json", state)


def body_of(response):
    result = response.get("result", {})
    if isinstance(result.get("structuredContent"), dict):
        return result["structuredContent"]
    return json.loads(result["content"][0]["text"])


def run():
    OUTPUT.mkdir(parents=True, exist_ok=False)
    bindings = {arm: verify_runtime(arm) for arm in "AOT"}
    inputs = read(INPUTS)
    scene = next(row for row in inputs["scenes"] if row["id"] == "m3")
    case = next(row for row in scene["cases"] if row["id"] == "m3_development")
    matrix = [{"arm": arm, "stage": stage} for arm in "AOT" for stage in (
        "surface_proximity_admission",
        "surface_proximity_surface_bvh_build" if arm == "A" else "surface_proximity_source_min_index",
        "before_stdio_write")]
    deps = Path(sys.prefix) / "Lib/site-packages"
    plan = {"schema": "m6-024-original-deadline-control-v1", "source": artifact(__file__),
            "replay_source": artifact(HERE / "replay.py"), "replay": artifact(REPLAY),
            "inputs": artifact(INPUTS), "runtime_sources": bindings, "case": case,
            "matrix": matrix, "original_request_budget_s": BUDGET_S,
            "fault": "one monotonic advancement to original deadline + 1 second per request",
            "scope": "non-timed archived replay production stdio; no live Blender; not client-driven cancellation"}
    fresh(OUTPUT / "PLAN.json", plan)
    rows = []
    for item in matrix:
        arm, stage = item["arm"], item["stage"]
        folder = OUTPUT / (arm + "_" + stage)
        folder.mkdir()
        config = {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
                  "project_root": str(runtime(arm).resolve()), "state_file": str(folder / "STATE.json"),
                  "audit_file": str(folder / "AUDIT.jsonl"), "request_budget_s": BUDGET_S,
                  "blender": {"host": "127.0.0.1", "port": 9, "timeout_s": BUDGET_S}}
        fresh(folder / "CONFIG.json", config)
        requests = [
            {"jsonrpc": "2.0", "id": "initialize", "method": "initialize", "params": {
                "protocolVersion": "2025-03-26", "capabilities": {},
                "clientInfo": {"name": "m6-024-deadline-control", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": "tools", "method": "tools/list"},
            {"jsonrpc": "2.0", "id": "expiry", "method": "tools/call", "params": {
                "name": "human_eye_scene_observe", "arguments": {
                    "session_id": "024-deadline-control", "include_image": False, "query": case["query"]}}}]
        tx = b"".join(encode(request) + b"\n" for request in requests)
        (folder / "STDIO.stdin.bin").write_bytes(tx)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("HUMAN_EYE_", "PYTHON"))}
        for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            env[key] = "1"
        command = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "child", "--arm", arm, "--stage", stage, "--folder", str(folder), "--dependencies", str(deps)]
        started = time.perf_counter()
        proc = subprocess.run(command, input=tx, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              cwd=runtime(arm), env=env, timeout=60,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        (folder / "STDIO.stdout.bin").write_bytes(proc.stdout)
        (folder / "STDIO.stderr.bin").write_bytes(proc.stderr)
        responses = [json.loads(line) for line in proc.stdout.splitlines() if line]
        terminal = [row for row in responses if row.get("id") == "expiry"]
        hook = read(folder / "HOOK.json")
        body = body_of(terminal[0]) if len(terminal) == 1 else None
        checks = {"process_exit_zero": proc.returncode == 0,
                  "exactly_three_rpc_responses": [row.get("id") for row in responses] == ["initialize", "tools", "expiry"],
                  "exactly_one_terminal_response": len(terminal) == 1,
                  "tool_error": len(terminal) == 1 and terminal[0].get("result", {}).get("isError") is True,
                  "original_expiry_code": isinstance(body, dict) and body.get("code") == "live_request_expired",
                  "requested_stage_reported": isinstance(body, dict) and body.get("budget_stage") == stage,
                  "no_successful_facts_published": isinstance(body, dict) and "facts" not in body,
                  "automatic_retry_false": isinstance(body, dict) and body.get("automatic_retry") is False,
                  "one_injection_one_original_exception": hook["injections"] == 1 and len(hook["expired_exceptions"]) == 1,
                  "same_original_deadline": hook["same_deadline_all_checkpoints"] is True,
                  "host_closed_once": hook["host_closed"] is True and hook["host_close_calls"] == 1,
                  "publication_flag": hook["injection"]["publication"] == (stage == "before_stdio_write")}
        row = dict(item, status="PASS" if all(checks.values()) else "FAIL", checks=checks,
                   terminal=terminal[0] if len(terminal) == 1 else terminal, body=body,
                   raw_stdin=artifact(folder / "STDIO.stdin.bin"), raw_stdout=artifact(folder / "STDIO.stdout.bin"),
                   raw_stderr=artifact(folder / "STDIO.stderr.bin"), hook=artifact(folder / "HOOK.json"),
                   process_returncode=proc.returncode, control_wall_s=time.perf_counter() - started)
        fresh(folder / "RESULT.json", row)
        rows.append(row)
        print(json.dumps({"arm": arm, "stage": stage, "status": row["status"]}), flush=True)
    for arm in "AOT":
        if verify_runtime(arm) != bindings[arm]:
            raise AssertionError("runtime source identity changed during control")
    result = {"status": "PASS" if all(row["status"] == "PASS" for row in rows) else "FAIL",
              "plan": artifact(OUTPUT / "PLAN.json"), "controls": rows,
              "runtime_sources_unchanged": True, "Blender_started": False,
              "claim": "original same-deadline refusal through production replay stdio; no wall-time or in-flight client cancellation claim"}
    fresh(OUTPUT / "RESULT.json", result)
    print(json.dumps({"status": result["status"], "controls": len(rows), "result": str(OUTPUT / "RESULT.json")}))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "child"))
    parser.add_argument("--arm", choices=("A", "O", "T"))
    parser.add_argument("--stage")
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--dependencies", type=Path)
    options = parser.parse_args()
    raise SystemExit(run() if options.command == "run" else child(options))
