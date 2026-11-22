"""Exercise runner event/failure handling with local Python subprocesses."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import consumer

FAKE = '''import json,sys,time
mode=sys.argv[1]
sys.stdin.buffer.read()
def emit(value):
    print(json.dumps(value),flush=True)
emit({"type":"thread.started","thread_id":"local-fixture-thread"})
if mode=="timeout":
    time.sleep(30)
elif mode=="unexpected":
    emit({"type":"item.started","item":{"type":"command_execution","id":"c1"}})
    time.sleep(30)
elif mode=="malformed":
    sys.stdout.write("retained non-json output\\nretained trailing output\\n")
    sys.stdout.flush()
elif mode=="failed":
    emit({"type":"turn.failed","error":{"message":"local fixture failure"}})
    sys.exit(9)
else:
    emit({"type":"item.completed","item":{"type":"mcp_tool_call","server":"task_geometry","tool":"images","id":"i1"}})
    emit({"type":"item.completed","item":{"type":"agent_message","text":"local fixture final"}})
    emit({"type":"turn.completed","usage":{"input_tokens":7,"cached_input_tokens":3,"output_tokens":2}})
    sys.stderr.write("local fixture stderr\\n")
'''


def check():
    began = time.perf_counter()
    cpu = time.process_time()
    root = HERE / "private/consumer_selfcheck"
    root.mkdir(parents=True, exist_ok=True)
    folder = root / ("attempt_" + str(len(list(root.glob("attempt_*"))) + 1).zfill(3))
    folder.mkdir(exist_ok=False)
    script = folder / "consumer_fake_cli.py"
    script.write_bytes(FAKE.encode("utf8"))
    for name in ("consumer.py", "consumer_selfcheck.py"):
        (folder / ("SOURCE_" + name)).write_bytes((HERE / name).read_bytes())
    checks, attempts = {}, []
    for mode in ("good", "repeat", "unexpected", "timeout", "malformed", "failed"):
        case = folder / mode
        case.mkdir()
        record = dict(max_tool_calls=2, tool_calls=[], errors=[], unexpected_tool_events=[], public_messages=[],
                      provider_retry_observations=[], usage_rows=[], model_turns_completed=0)
        command = [sys.executable, "-I", "-B", "-X", "utf8", str(script), mode]
        started = time.perf_counter()
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   cwd=case, env=consumer.environment(), creationflags=consumer.CREATE_HIDDEN)
        try:
            seconds = .2 if mode == "timeout" else 4
            prior = {"local-fixture-thread"} if mode == "repeat" else set()
            consumer.process_events(process, b"local non-model fixture", case, record,
                                    time.perf_counter_ns() + int(seconds * 1e9), prior, consumer.COMMON_TOOLS)
        except Exception as error:
            record["errors"].append(dict(type=type(error).__name__, message=str(error)))
        finally:
            record["cleanup"] = consumer.kill_tree(process)
            readers = record.pop("reader_threads", [])
            for reader in readers:
                reader.join(timeout=2)
            record["readers_stopped"] = all(not reader.is_alive() for reader in readers)
            record["returncode"] = process.returncode
            record["wall_s"] = time.perf_counter() - started
            record["argv"] = command
            consumer.write(case / "RECORD.json", record)
            attempts.append(consumer.identity(case / "RECORD.json"))
        if mode == "good":
            checks["actual_subprocess_lifecycle_and_usage"] = bool(record.get("final") == "local fixture final"
                and record.get("turn_completed_perf_ns") and record.get("usage") == dict(input_tokens=7,cached_input_tokens=3,output_tokens=2)
                and len(record["tool_calls"]) == 1 and record["returncode"] == 0)
            checks["exact_raw_stdout_and_stderr_retained"] = bool((case / "stdout.raw.jsonl").read_bytes().startswith(b'{"type": "thread.started"')
                and (case / "stderr.raw.bin").read_bytes() == b"local fixture stderr" + os.linesep.encode())
        elif mode == "repeat":
            checks["reused_thread_rejected"] = any(row["message"] == "fresh_cell_reused_prior_provider_thread" for row in record["errors"])
        elif mode == "unexpected":
            checks["unbound_tool_stops_before_completion"] = bool(record["unexpected_tool_events"] and record["cleanup"]["tree_kill_requested"])
        elif mode == "timeout":
            checks["deadline_kills_owned_tree"] = bool(any(row["type"] == "TimeoutError" for row in record["errors"])
                and record["cleanup"]["tree_kill_requested"] and record["wall_s"] < 4)
        elif mode == "malformed":
            raw_output = (case / "stdout.raw.jsonl").read_bytes()
            checks["malformed_raw_output_retained"] = bool(record["errors"] and b"retained non-json output" in raw_output)
            checks["trailing_raw_output_retained_after_parse_failure"] = b"retained trailing output" in raw_output
        elif mode == "failed":
            checks["nonzero_CLI_failure_kept"] = bool(record["returncode"] == 9 and record["errors"][0]["event"]["type"] == "turn.failed")
        checks[mode + "_subprocess_reaped"] = bool(record["cleanup"]["parent_reaped"] and record["readers_stopped"])
    cfg = dict(model="gpt-6.1-sol", reasoning_effort="medium", max_tool_calls=12, max_session_seconds=600)
    plan = dict(consumer=cfg, adapter="consumer_fixture_adapter.py")
    routes = {}
    for route in ("native", "m6"):
        argv, tools, settings = consumer.command_for(plan, dict(cell_id="local_fixture", route=route), folder, folder, 123456)
        routes[route] = dict(argv=argv, tools=tools, settings=settings)
    native, plugin = routes["native"], routes["m6"]
    checks["only_m6_optional_tool_differs"] = plugin["tools"] == native["tools"] + ("m6_preview",)
    checks["no_initial_CLI_image_duplication"] = all("--image" not in row["argv"] and "-i" not in row["argv"] for row in routes.values())
    checks["isolated_login_runtime_configuration"] = all(row["settings"]["forced_login_method"] == "chatgpt"
        and row["settings"]["features.shell_tool"] is False and row["settings"]["features.hooks"] is False
        and row["settings"]["features.memories"] is False and row["settings"]["project_doc_max_bytes"] == 0
        and len([key for key in row["settings"] if key.startswith("mcp_servers.")]) == 1 for row in routes.values())
    isolated = folder / "fixture_private"
    cell_id = "fixture_native"
    cell = isolated / "consumer_cases" / cell_id
    session = isolated / "sessions" / cell_id
    cell.mkdir(parents=True)
    session.mkdir(parents=True)
    consumer.write(session / "state.json", dict(version=0, operations=[], pending=None))
    old_private = consumer.PRIVATE
    old_plan = consumer.valid_plan
    old_scan = consumer.owned_processes
    consumer.PRIVATE = isolated
    try:
        checks["fresh_session_accepts_initial_state"] = consumer.pristine_session(cell_id)["sha256"] == consumer.identity(session / "state.json")["sha256"]
        consumer.write(session / "payload_registry.json", {"prior_candidate": True})
        try:
            consumer.pristine_session(cell_id)
            checks["preheated_candidate_registry_rejected"] = False
        except ValueError:
            checks["preheated_candidate_registry_rejected"] = True
        consumer.write(session / "payload_registry.json", {})
        audit = isolated / "consumers" / cell_id
        audit.mkdir(parents=True)
        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aEo0AAAAASUVORK5CYII=")
        image_path = cell / "images/fixture.png"
        image_path.parent.mkdir()
        image_path.write_bytes(png)
        image_row = dict(consumer.identity(image_path), role="fixture", width=1, height=1)
        response_path = audit / "bridge/tool_01/RESPONSE.json"
        response = dict(content=[dict(type="text", text="{}"), dict(type="image", mimeType="image/png", data=base64.b64encode(png).decode())])
        consumer.write(response_path, response)
        calls = [dict(index=1, name="images")]
        cli_calls = [dict(item=dict(tool="images"))]
        image_proof = consumer.image_audit(audit, calls, [image_row], cli_calls)[0]
        checks["native_ImageContent_exact_PNG_proof"] = bool(image_proof["native_image_blocks"] == 1 and image_proof["PNG_bytes"] == len(png)
            and image_proof["PNG_sha256"] == [hashlib.sha256(png).hexdigest()] and image_proof["initial_image_bytes_match"])
        response["content"][1]["data"] = base64.b64encode(b"changed").decode()
        consumer.write(response_path, response)
        checks["changed_image_bytes_rejected"] = not consumer.image_audit(audit, calls, [image_row], cli_calls)[0]["initial_image_bytes_match"]
        consumer.write(audit / "bridge/BRIDGE_RESULT.json", dict(calls=[]))
        (cell / "task.json").write_bytes(b"{}")
        (cell / "input.npz").write_bytes(b"local fixture sentinel without geometry")
        initial = [consumer.identity(cell / name) for name in ("task.json", "input.npz")]
        original = consumer.read(folder / "good/RECORD.json")
        original.update(cell_id=cell_id, cycle_id=consumer.CYCLE, route="native", initial_images=[image_row], initial_inputs=initial,
                        exit_code=0, deadline_perf_ns=time.perf_counter_ns() + 10**9)
        consumer.write(audit / "CONSUMER.json", original)
        consumer.write(audit / "CLAIM.json", dict(cell_id=cell_id, cycle_id=consumer.CYCLE, route="native", launch_state="launched"))
        (audit / "events.jsonl").write_bytes((folder / "good/events.jsonl").read_bytes())
        consumer.valid_plan = lambda: dict(sequence=[dict(cell_id=cell_id, route="native")])
        consumer.owned_processes = lambda cell: []
        recovered = consumer.recover(cell_id)
        checks["interrupted_cell_sealed_without_relaunch"] = bool(recovered["status"] == "failed" and recovered["safe_to_continue"]
            and recovered["usage"] == dict(input_tokens=7, cached_input_tokens=3, output_tokens=2) and len(recovered["tool_calls"]) == 1)
        frozen = consumer.identity(audit / "FINAL_DECISION.json")
        try:
            consumer.recover(cell_id)
            checks["frozen_decision_rewrite_rejected"] = False
        except ValueError:
            checks["frozen_decision_rewrite_rejected"] = consumer.identity(audit / "FINAL_DECISION.json") == frozen
    finally:
        consumer.PRIVATE, consumer.valid_plan, consumer.owned_processes = old_private, old_plan, old_scan
    result = dict(status="pass" if all(checks.values()) else "fail", checks=checks, attempts=attempts,
        source=consumer.identity(HERE / "consumer.py"), wall_s=time.perf_counter()-began, CPU_s=time.process_time()-cpu,
        model_sessions_launched=0, model_prompts_submitted=0, Bpy=0, asset_geometry_reads=0)
    consumer.write(folder / "SELF_CHECK.json", result)
    consumer.write(root / "LATEST.json", result)
    print(json.dumps(dict(status=result["status"], checks=sum(checks.values()), total=len(checks), models=0, receipt=str(folder / "SELF_CHECK.json"))))
    return result


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    raise SystemExit(0 if check()["status"] == "pass" else 1)
