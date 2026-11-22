"""Run each frozen 018 Pro-login consumer once in its own isolated process."""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import queue
import re
import subprocess
import threading
import time

HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
CYCLE = "M6-ORBIT-WORKFLOW-018"
CLI = Path("C:/Users/Administrator/AppData/Local/Programs/OpenAI/Codex/bin/codex.exe")
PYTHON = HERE.parent / "m6_shape_train_001/private/venv/Scripts/python.exe"
SERVER = "task_geometry"
COMMON_TOOLS = ("images", "state", "inspect", "execute_python", "preview", "submit_edit", "save_readback")
USAGE_KEYS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens",
              "reasoning_output_tokens", "reasoning_tokens", "total_tokens")
TOOL_TYPES = {"command_execution", "mcp_tool_call", "custom_tool_call", "function_call", "web_search",
              "image_view", "file_change", "todo_list", "collab_tool_call"}
CREATE_HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def now():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".next")
    temporary.write_bytes((json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf8"))
    temporary.replace(path)


def identity(path):
    path = Path(path).resolve()
    raw = path.read_bytes()
    return dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def local_path(value):
    path = (HERE / value).resolve()
    if not path.is_relative_to(HERE):
        raise ValueError("018_artifact_path_outside_batch")
    return path


def verified(row):
    path = local_path(row["path"])
    actual = identity(path)
    if any(actual[key] != row[key] for key in ("bytes", "sha256")):
        raise ValueError("frozen_artifact_changed_" + path.name)
    return path


def toml(value):
    if isinstance(value, dict):
        return "{" + ",".join(json.dumps(key) + "=" + toml(item) for key, item in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(toml(item) for item in value) + "]"
    return json.dumps(value, ensure_ascii=True)


def environment():
    removed = ("CODEX_THREAD", "CODEX_APP_TOOLS", "CODEX_SESSION", "CODEX_TOOL_CALL", "CODEX_AGENT",
               "OPENAI_API", "OPENAI_BASE_URL", "GEMINI_API", "GOOGLE_API", "AGENT_LEARNING", "MCP_")
    excluded = {"APP_TOOLS_PIPE_PATH", "CODEX_PERMISSION_PROFILE", "CODEX_TASK_WORKSPACE_VERIFYING_IDENTITY",
                "PYTHONPATH", "PYTHONHOME"}
    value = {key: item for key, item in os.environ.items() if key.upper() not in excluded
             and not key.upper().startswith(removed) and not key.upper().endswith(("_API_KEY", "_ACCESS_TOKEN"))}
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
                "PYTHONDONTWRITEBYTECODE"):
        value[key] = "1"
    return value


def settings(config):
    value = dict(model=config["model"], model_reasoning_effort=config["reasoning_effort"],
                 model_provider="openai_http", service_tier="default", forced_login_method="chatgpt",
                 hide_agent_reasoning=True, show_raw_agent_reasoning=False, web_search="disabled",
                 project_doc_max_bytes=0, sandbox_mode="read-only", approval_policy="never")
    value["model_providers.openai_http"] = dict(name="OpenAI", wire_api="responses", requires_openai_auth=True,
        supports_websockets=False, supports_standalone_web_search=True,
        base_url="https://chatgpt.com/backend-api/codex")
    disabled = ("hooks", "apps", "memories", "multi_agent", "multi_agent_v2", "goals", "remote_plugin",
                "plugins", "shell_tool", "view_image", "browser_use", "browser_use_external",
                "browser_use_full_cdp_access", "computer_use", "in_app_browser", "image_generation",
                "code_mode_host", "skill_search", "tool_suggest", "workspace_dependencies", "standalone_web_search")
    value.update({"features." + key: False for key in disabled})
    value.update({"features.skip_host_skill_discovery": True, "skills.bundled.enabled": False,
                  "skills.include_instructions": False, "memories.use_memories": False})
    return value


def valid_plan():
    plan = read(HERE / "PLAN.json")
    sequence, config = plan["sequence"], plan["consumer"]
    if (plan["cycle_id"] != CYCLE or len(sequence) != 2
            or {row["route"] for row in sequence} != {"native", "m6"}
            or len({row["cell_id"] for row in sequence}) != 2):
        raise ValueError("fixed_two_independent_cells_required")
    for row in sequence:
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", row["cell_id"]):
            raise ValueError("invalid_cell_id")
    for key in ("max_tool_calls", "max_session_seconds"):
        if type(config[key]) is not int or config[key] <= 0:
            raise ValueError("invalid_fixed_consumer_budget")
    if not config["model"] or not config["reasoning_effort"]:
        raise ValueError("fixed_model_and_effort_required")
    return plan


def command_for(plan, row, folder, work, deadline_epoch):
    config = plan["consumer"]
    tools = tuple(config.get("common_tools", COMMON_TOOLS))
    if not set(COMMON_TOOLS) <= set(tools) or "m6_preview" in tools or len(set(tools)) != len(tools):
        raise ValueError("invalid_shared_tool_configuration")
    tools += ("m6_preview",) if row["route"] == "m6" else ()
    cell = PRIVATE / "consumer_cases" / row["cell_id"]
    session = PRIVATE / "sessions" / row["cell_id"]
    value = settings(config)
    value["mcp_servers." + SERVER] = dict(command=str(PYTHON), args=["-I", "-B", "-X", "utf8",
        str(local_path(plan.get("bridge", "bridge.py"))), "--case", str(cell), "--session", str(session),
        "--audit", str(folder / "bridge"), "--route", row["route"],
        "--adapter", str(local_path(plan.get("adapter", "adapter.py"))),
        "--max-tool-calls", str(config["max_tool_calls"]), "--deadline-epoch", str(deadline_epoch),
        "--python-timeout-s", str(config.get("python_timeout_s", 45)),
        "--python-output-chars", str(config.get("python_output_chars", 16000))], cwd=str(work), required=True,
        startup_timeout_sec=90, tool_timeout_sec=config["max_session_seconds"], enabled_tools=list(tools),
        tools={name: dict(approval_mode="approve") for name in tools})
    command = [str(CLI), "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral", "--strict-config",
               "--json", "--skip-git-repo-check", "-C", str(work), "--color", "never"]
    for key, item in value.items():
        command += ["-c", key + "=" + toml(item)]
    return command + ["-m", config["model"], "-o", str(folder / "final.txt"), "-"], tools, value


def owned_processes(cell_id):
    command = ("Get-CimInstance Win32_Process -ErrorAction Stop | "
               "Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Compress")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                            capture_output=True, check=True, timeout=25, creationflags=CREATE_HIDDEN)
    rows = json.loads(result.stdout) if result.stdout.strip() else []
    rows = rows if isinstance(rows, list) else [rows]
    markers = [str(PRIVATE / name / cell_id).replace("\\", "/").casefold()
               for name in ("consumer_cases", "sessions", "consumers")]
    return [row for row in rows if re.match(r"^(python|pythonw|blender|codex).*\.exe$", row["Name"], re.I)
            and any(marker in (row["CommandLine"] or "").replace("\\", "/").casefold() for marker in markers)]


def kill_tree(process):
    result = dict(pid=None if process is None else process.pid, tree_kill_requested=False, parent_reaped=process is None)
    if process is None:
        return result
    if process.poll() is None:
        result["tree_kill_requested"] = True
        try:
            stopped = subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True,
                                     timeout=10, creationflags=CREATE_HIDDEN)
            result.update(returncode=stopped.returncode, stdout=stopped.stdout.decode("utf8", "replace"),
                          stderr=stopped.stderr.decode("utf8", "replace"))
        except (OSError, subprocess.SubprocessError) as error:
            result["error"] = repr(error)
    if process.poll() is None:
        process.kill()
    process.wait(timeout=10)
    result.update(parent_reaped=True, parent_exit=process.returncode)
    return result


def image_audit(folder, calls, initial, cli_calls):
    expected = sorted(item["sha256"] for item in initial)
    observations = []
    for call in calls:
        if call.get("name") not in ("images", "preview", "m6_preview"):
            continue
        index = call["index"]
        path = folder / "bridge" / ("tool_" + str(index).zfill(2)) / "RESPONSE.json"
        item = dict(index=index, name=call["name"], bridge_response=identity(path) if path.is_file() else None)
        try:
            response = read(path)
            content = response.get("content", response.get("result", {}).get("content", []))
            data = [base64.b64decode(block["data"], validate=True) for block in content if block.get("type") == "image"]
            shas = sorted(hashlib.sha256(raw).hexdigest() for raw in data)
            item.update(native_image_blocks=len(data), PNG_bytes=sum(map(len, data)), PNG_sha256=shas,
                        initial_image_bytes_match=bool(call["name"] == "images" and data and shas == expected),
                        actual_CLI_call_observed=any(row["item"].get("tool") == call["name"] for row in cli_calls),
                        error_response=bool(response.get("isError")))
        except (OSError, ValueError, KeyError, TypeError) as error:
            item["error"] = repr(error)
        observations.append(item)
    return observations


def initial_bindings(cell_id):
    cell = PRIVATE / "consumer_cases" / cell_id
    task = read(cell / "task.json")
    work = cell / "work"
    if not work.is_dir() or any(work.iterdir()):
        raise ValueError("fresh_empty_isolated_work_directory_required")
    inputs = [identity(cell / name) for name in ("task.json", "input.npz")]
    images = []
    for row in task["images"]:
        path = (cell / row["path"]).resolve()
        if path.parent != cell / "images" or path.suffix.casefold() != ".png":
            raise ValueError("image_must_be_case_owned_PNG")
        actual = identity(path)
        if any(actual[key] != row[key] for key in ("bytes", "sha256")):
            raise ValueError("frozen_initial_image_changed")
        images.append(dict(row, path=str(path)))
    if not images or len({row["role"] for row in images}) != len(images):
        raise ValueError("initial_image_roles_must_be_nonempty_and_unique")
    return work, inputs, images


def pristine_session(cell_id):
    session = PRIVATE / "sessions" / cell_id
    state_path = session / "state.json"
    state = read(state_path)
    if state["version"] != 0 or state["operations"] or state.get("pending") is not None:
        raise ValueError("formal_cell_requires_common_initial_saved_state")
    registry = session / "payload_registry.json"
    if registry.is_file() and read(registry):
        raise ValueError("formal_cell_requires_empty_candidate_registry")
    for name in ("payloads", "m6"):
        folder = session / name
        if folder.is_dir() and any(folder.iterdir()):
            raise ValueError("formal_cell_requires_empty_candidate_cache")
    return identity(state_path)


def process_events(process, prompt, folder, record, deadline, prior_threads, tools):
    events = queue.Queue()
    clock = time.perf_counter_ns
    readers = []

    def read_stream(stream, label):
        try:
            path = folder / ("stdout.raw.jsonl" if label == "stdout" else "stderr.raw.bin")
            with path.open("wb") as output:
                for raw in iter(stream.readline, b""):
                    received = clock()
                    output.write(raw)
                    output.flush()
                    events.put((label, raw, received))
        except (OSError, ValueError) as error:
            events.put(("reader_error", str(error).encode("utf8"), clock()))
        finally:
            events.put((label, None, clock()))

    for label, stream in (("stdout", process.stdout), ("stderr", process.stderr)):
        reader = threading.Thread(target=read_stream, args=(stream, label), daemon=True)
        reader.start()
        readers.append(reader)
    record["reader_threads"] = readers
    record["prompt_write_started_perf_ns"] = clock()
    process.stdin.write(prompt)
    process.stdin.close()
    record["prompt_submitted_perf_ns"] = clock()
    closed = 0
    try:
        with (folder / "events.jsonl").open("w", encoding="utf8") as public_log:
            while closed < 2:
                left = (deadline - clock()) / 1e9
                if left <= 0:
                    raise TimeoutError("fixed_consumer_deadline_reached")
                try:
                    label, raw, received = events.get(timeout=min(.2, left))
                except queue.Empty:
                    continue
                if raw is None:
                    closed += 1
                    continue
                if label == "reader_error":
                    raise RuntimeError(raw.decode("utf8", "replace"))
                if label == "stderr":
                    text = raw.decode("utf8", "replace")
                    if any(word in text.casefold() for word in ("retry", "reconnect", "429", "503", "rate limit", "quota", "usage limit")):
                        record["provider_retry_observations"].append(dict(perf_ns=received, text=text))
                    continue
                event = json.loads(raw)
                kind, item = event.get("type"), event.get("item", {})
                public = event
                if item.get("type") in ("reasoning", "analysis"):
                    public = dict(type=kind, item=dict(type=item["type"], redacted=True), raw_bytes=len(raw),
                                  raw_sha256=hashlib.sha256(raw).hexdigest())
                public_log.write(json.dumps(dict(perf_ns=received, event=public), ensure_ascii=True) + "\n")
                public_log.flush()
                if kind == "thread.started":
                    record["thread_id"] = event.get("thread_id")
                    if record["thread_id"] in prior_threads:
                        raise ValueError("fresh_cell_reused_prior_provider_thread")
                if event.get("model"):
                    record["observed_model"] = event["model"]
                if kind == "item.started" and item.get("type") in TOOL_TYPES:
                    if (item.get("type") != "mcp_tool_call" or item.get("server") != SERVER
                            or item.get("tool") not in tools):
                        record["unexpected_tool_events"].append(item)
                        raise ValueError("unexpected_model_tool_started")
                if kind in ("error", "turn.failed"):
                    record["errors"].append(dict(perf_ns=received, event=event))
                if kind == "turn.completed":
                    record["turn_completed_perf_ns"] = received
                    record["model_turns_completed"] += 1
                    usage = event.get("usage", {})
                    values = {key: usage[key] for key in USAGE_KEYS if key in usage}
                    if any(type(value) is not int or value < 0 for value in values.values()):
                        raise ValueError("invalid_public_usage_count")
                    record["usage_rows"].append(values)
                    record["usage"] = {key: sum(row.get(key, 0) for row in record["usage_rows"])
                                       for key in {name for row in record["usage_rows"] for name in row}}
                if kind == "item.completed":
                    if item.get("type") == "agent_message":
                        record["public_messages"].append(dict(perf_ns=received, text=item.get("text", "")))
                        record["final_received_perf_ns"] = received
                        record["final"] = item.get("text", "")
                    elif item.get("type") == "mcp_tool_call":
                        record["tool_calls"].append(dict(perf_ns=received, item=item))
                        if item.get("server") != SERVER or item.get("tool") not in tools:
                            record["unexpected_tool_events"].append(item)
                        if len(record["tool_calls"]) > record["max_tool_calls"]:
                            raise ValueError("model_tool_budget_exceeded")
                    elif item.get("type") in TOOL_TYPES:
                        record["unexpected_tool_events"].append(item)
            process.wait(timeout=max(.01, (deadline - clock()) / 1e9))
    finally:
        record["reader_threads"] = readers


def finish(folder, claim, record, initial, inputs):
    began = time.perf_counter()
    bridge_path = folder / "bridge/BRIDGE_RESULT.json"
    try:
        bridge = read(bridge_path) if bridge_path.is_file() else dict(calls=[])
    except (OSError, ValueError) as error:
        bridge = dict(calls=[])
        record["errors"].append(dict(type="BridgeReceipt", message=str(error)))
    record["bridge"] = identity(bridge_path) if bridge_path.is_file() else None
    calls = bridge.get("calls", [])
    record["bridge_calls"] = calls
    record["tool_count"] = len(record["tool_calls"])
    record["bridge_tool_count"] = len(calls)
    record["tool_budget_respected"] = max(record["tool_count"], len(calls)) <= record["max_tool_calls"]
    record["image_delivery_audit"] = image_audit(folder, calls, initial, record["tool_calls"])
    record["actual_initial_images_verified"] = any(row.get("initial_image_bytes_match") and row.get("actual_CLI_call_observed")
        for row in record["image_delivery_audit"])
    record["first_tool_images"] = bool(calls and calls[0].get("name") == "images")
    try:
        for row in inputs + initial:
            verified(row)
        record["initial_inputs_unchanged"] = True
    except (OSError, ValueError) as error:
        record["initial_inputs_unchanged"] = False
        record["errors"].append(dict(type="InputIdentity", message=str(error)))
    try:
        live = owned_processes(claim["cell_id"])
        record["owned_process_scan"] = dict(success=True, processes=live)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        live = None
        record["owned_process_scan"] = dict(success=False, error=repr(error))
    record["safe_to_continue"] = bool(live == [] and record.get("process_cleanup", {}).get("parent_reaped")
                                      and record.get("readers_stopped"))
    record["model_lifecycle_completed"] = bool(record.get("exit_code") == 0 and record.get("thread_id")
        and record.get("turn_completed_perf_ns") and record.get("final_received_perf_ns")
        and record["turn_completed_perf_ns"] <= record["deadline_perf_ns"]
        and record["final_received_perf_ns"] <= record["deadline_perf_ns"]
        and not record["errors"] and not record["unexpected_tool_events"])
    record["valid_model_completion"] = bool(record["model_lifecycle_completed"] and record["safe_to_continue"]
        and record["tool_budget_respected"] and record["actual_initial_images_verified"]
        and record["first_tool_images"] and record["initial_inputs_unchanged"])
    record["status"] = "completed" if record["valid_model_completion"] else "failed"
    record["finished_UTC"] = now()
    record["completion_audit_wall_s"] = time.perf_counter() - began
    record["technical_completion"] = "independent_saved_file_and_delivery_evaluation_required"
    record["fees"] = None
    record["provider_requests"] = None
    record["measurement_scope"] = "Actual CLI lifecycle, public usage and owned bridge records. Provider internal retries, resolved effort and fees are unmeasured."
    for name in ("stdout.raw.jsonl", "stderr.raw.bin", "events.jsonl", "final.txt"):
        path = folder / name
        record[name] = identity(path) if path.is_file() else None
    if record.get("final") is not None:
        path = folder / "PUBLIC_FINAL.txt"
        path.write_bytes(record["final"].encode("utf8"))
        record["public_final"] = identity(path)
    write(folder / "CONSUMER.json", record)
    if record["safe_to_continue"]:
        write(folder / "FINAL_DECISION.json", dict(cycle_id=CYCLE, cell_id=claim["cell_id"], route=claim["route"],
            status=record["status"], launched=claim["launch_state"] in ("launching", "launched"),
            consumer=identity(folder / "CONSUMER.json"), claim=identity(folder / "CLAIM.json"),
            thread_id=record.get("thread_id"), frozen_UTC=now()))
    return record


def run_attempt(plan, row, prior_threads):
    cell_id, config = row["cell_id"], plan["consumer"]
    work, inputs, initial = initial_bindings(cell_id)
    initial_state = pristine_session(cell_id)
    prompt_path = verified(plan["common_prompt"])
    prompt = prompt_path.read_bytes()
    folder = PRIVATE / "consumers" / cell_id
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "PROMPT.txt").write_bytes(prompt)
    began = time.perf_counter_ns()
    deadline = began + config["max_session_seconds"] * 10**9
    epoch = time.time() + config["max_session_seconds"]
    command, tools, value = command_for(plan, row, folder, work, epoch)
    claim = dict(cycle_id=CYCLE, cell_id=cell_id, route=row["route"], launch_state="prepared", pid=None,
                 initial_state=initial_state)
    write(folder / "CLAIM.json", claim)
    record = dict(cycle_id=CYCLE, cell_id=cell_id, route=row["route"], status="running", started_UTC=now(),
        started_perf_ns=began, deadline_perf_ns=deadline, deadline_epoch=epoch, max_tool_calls=config["max_tool_calls"],
        requested_model=config["model"], requested_effort=config["reasoning_effort"], resolved_model=None,
        argv=command, settings=value, CLI=identity(CLI), source=identity(__file__), common_prompt=identity(prompt_path),
        initial_inputs=inputs, initial_images=initial, tool_calls=[], errors=[], unexpected_tool_events=[],
        initial_state=initial_state,
        public_messages=[], provider_retry_observations=[], usage_rows=[], usage=None, model_turns_completed=0,
        thread_id=None, prompt_submitted_perf_ns=None, final_received_perf_ns=None, turn_completed_perf_ns=None)
    write(folder / "CONSUMER.json", record)
    process = None
    try:
        claim["launch_state"] = "launching"
        write(folder / "CLAIM.json", claim)
        process = subprocess.Popen(command, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=environment(), creationflags=CREATE_HIDDEN)
        claim.update(launch_state="launched", pid=process.pid, launched_UTC=now(), launched_epoch=time.time())
        write(folder / "CLAIM.json", claim)
        record["consumer_pid"] = process.pid
        process_events(process, prompt, folder, record, deadline, prior_threads, tools)
    except BaseException as error:
        if process is None:
            claim.update(launch_state="local_launch_failed", error=repr(error))
            write(folder / "CLAIM.json", claim)
        record["errors"].append(dict(type=type(error).__name__, message=str(error)))
    finally:
        record["process_cleanup"] = kill_tree(process)
        readers = record.pop("reader_threads", [])
        for reader in readers:
            reader.join(timeout=2)
        record["readers_stopped"] = all(not reader.is_alive() for reader in readers)
        record["exit_code"] = None if process is None else process.returncode
        terminal = time.perf_counter_ns()
        record["process_exit_perf_ns"] = terminal
        record["wall_s"] = (terminal - began) / 1e9
        user, final = record["prompt_submitted_perf_ns"], record["final_received_perf_ns"]
        record["prompt_to_final_s"] = (final - user) / 1e9 if final and user else None
    return finish(folder, claim, record, initial, inputs)


def recover(cell_id):
    """Seal an interrupted cell from existing events and saved state."""
    plan = valid_plan()
    target = next(row for row in plan["sequence"] if row["cell_id"] == cell_id)
    folder = PRIVATE / "consumers" / cell_id
    if (folder / "FINAL_DECISION.json").exists():
        raise ValueError("frozen_formal_decision_cannot_be_rewritten")
    claim = read(folder / "CLAIM.json")
    if claim["cycle_id"] != CYCLE or (claim["cell_id"], claim["route"]) != (cell_id, target["route"]):
        raise ValueError("interrupted_cell_claim_binding_mismatch")
    if owned_processes(cell_id):
        raise ValueError("interrupted_owned_processes_must_finish_or_be_cleaned_before_recovery")
    record = read(folder / "CONSUMER.json")
    archive = folder / ("PRE_RECOVERY_" + str(len(list(folder.glob("PRE_RECOVERY_*.json"))) + 1).zfill(2) + ".json")
    archive.write_bytes((folder / "CONSUMER.json").read_bytes())
    record.update(tool_calls=[], usage_rows=[], usage=None, public_messages=[], model_turns_completed=0,
                  process_cleanup=dict(parent_reaped=True, recovery_confirmed_no_owned_processes=True),
                  readers_stopped=True)
    events = folder / "events.jsonl"
    if events.is_file():
        for raw in events.read_bytes().splitlines():
            try:
                row = json.loads(raw)
                event, received = row["event"], row["perf_ns"]
                kind, item = event.get("type"), event.get("item", {})
                if kind == "thread.started":
                    record["thread_id"] = event.get("thread_id")
                if kind == "item.completed" and item.get("type") == "mcp_tool_call":
                    record["tool_calls"].append(dict(perf_ns=received, item=item))
                if kind == "item.completed" and item.get("type") == "agent_message":
                    record["public_messages"].append(dict(perf_ns=received, text=item.get("text", "")))
                    record["final"], record["final_received_perf_ns"] = item.get("text", ""), received
                if kind == "turn.completed":
                    record["turn_completed_perf_ns"] = received
                    record["model_turns_completed"] += 1
                    record["usage_rows"].append({key: value for key, value in event.get("usage", {}).items() if key in USAGE_KEYS})
            except (ValueError, KeyError, TypeError) as error:
                record["errors"].append(dict(type="InterruptedEventLog", message=str(error)))
    record["usage"] = {key: sum(row.get(key, 0) for row in record["usage_rows"])
                       for key in {name for row in record["usage_rows"] for name in row}} or None
    record["errors"].append(dict(type="InterruptedConsumer", message="Existing cell sealed from retained events. Model launch count unchanged."))
    record["recovery_UTC"] = now()
    return finish(folder, claim, record, record["initial_images"], record["initial_inputs"])


def execute(cell_id):
    plan = valid_plan()
    freeze_path = HERE / "EXECUTION_FREEZE.json"
    freeze = read(freeze_path)
    if freeze["cycle_id"] != CYCLE or freeze["status"] != "ready" or freeze["sequence"] != plan["sequence"]:
        raise ValueError("central_execution_gates_required")
    rows = freeze["files"]
    for row in rows:
        verified(row)
    required = {HERE / "PLAN.json", HERE / "consumer.py", local_path(plan.get("bridge", "bridge.py")),
                local_path(plan.get("adapter", "adapter.py")), verified(plan["common_prompt"])}
    if not required <= {local_path(row["path"]) for row in rows}:
        raise ValueError("execution_sources_and_prompt_must_be_frozen")
    target = next(row for row in plan["sequence"] if row["cell_id"] == cell_id)
    permission = [row for row in freeze["authorizations"] if row["cell_id"] == cell_id and row["route"] == target["route"]]
    if len(permission) != 1 or permission[0].get("allow_model_launch") is not True:
        raise ValueError("central_cell_model_authorization_required")
    qualification = read(PRIVATE / "consumer_qualification/LATEST.json")
    if qualification["status"] != "pass" or qualification["CLI"] != identity(CLI):
        raise ValueError("current_nonmodel_CLI_qualification_required")
    folder = PRIVATE / "consumers"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "launch.lock").open("a+b") as lock:
        if lock.seek(0, 2) == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            prior_threads = set()
            rank = plan["sequence"].index(target)
            for row in plan["sequence"][:rank]:
                decision = read(folder / row["cell_id"] / "FINAL_DECISION.json")
                prior = read(verified(decision["consumer"]))
                if not prior["safe_to_continue"]:
                    raise ValueError("previous_cell_cleanup_incomplete")
                if prior.get("thread_id"):
                    prior_threads.add(prior["thread_id"])
            if any((folder / row["cell_id"]).exists() for row in plan["sequence"][rank:]):
                raise ValueError("reserved_formal_cell_cannot_be_replayed")
            if owned_processes(cell_id):
                raise ValueError("owned_cell_processes_already_running")
            return run_attempt(plan, target, prior_threads)
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", metavar="CELL")
    mode.add_argument("--recover", metavar="CELL")
    args = parser.parse_args()
    record = execute(args.run) if args.run else recover(args.recover)
    print(json.dumps({key: record.get(key) for key in ("cell_id", "status", "wall_s", "usage", "tool_count", "safe_to_continue")}))


if __name__ == "__main__":
    main()
