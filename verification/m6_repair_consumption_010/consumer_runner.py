"""Run the fixed isolated CLI study, preserving real decisions and measured failures."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import msvcrt
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import PYTHON, identity, read, write
import numpy as np

LEGACY = HERE.parent / "plugin_version_llm_ab_001/run_consumers.py"
SPEC = importlib.util.spec_from_file_location("_existing_pro_login", LEGACY)
legacy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(legacy)
CLI = legacy.EXE
CYCLE = "M6-REPAIR-CONSUMPTION-010"
MODEL = "gpt-6.1-sol"
EFFORT = "medium"
TOOL_LIMIT = 12
DEADLINE_SECONDS = 600
COMMON_TOOLS = ("images", "execute_python", "render_candidate", "submit_edit", "state", "save_readback")
SERVER = "task_geometry"
ROUTES = ("N", "P", "P", "N", "P", "N", "N", "P")
USAGE = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens",
         "reasoning_output_tokens", "reasoning_tokens", "total_tokens")
PROMPT = """检查指定局部与参考是否匹配。需要时修复并保存，不需要时提交零修改并保存。给出简短依据。

Use the actual tools provided in this session. Start with images() to inspect two matched current and reference views. They share cameras, scale, material and lighting. The indicated editable region and protected boundary come from the current mesh. Lengths are source-native units. Decide whether any change is justified by the available evidence.

Use execute_python(code) for current mesh data, NumPy/SciPy calculations and image pixels. V is current world geometry, V0 the initial world geometry, and faces, source_ids, F_ids, I_ids and protected_ids give mesh indexing and scope. read_image_pixels(role) reads the bound RGB view. image_cameras gives its projection. Use save_edit(ids, values, mode='displacements_world' or 'positions_world') in the worker to create an opaque payload. Only I_ids may move. Preserve topology, fixed positions and the stated operation and cumulative budgets.

render_candidate(payload_id) actually renders an owned scratch copy using the two fixed views. It leaves the saved version unchanged. With no payload, it renders the current saved copy. For an edit use submit_edit(payload_id=..., operation_id=..., expected_version=...). If no edit is justified, use submit_edit(zero=true, operation_id=..., expected_version=...). Submission saves the isolated file and independently reopens the saved mesh. Query state() before repeating an ambiguous submission. save_readback() reopens the current saved file without submitting an edit.

Keep the actual calculation and final decision supported by the supplied views and current geometry. You have at most 12 tool calls and 600 seconds. Finish with a short decision and reason, actual operation_id and saved version if available, and any unresolved issue.
""".encode("utf8")


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def absolute(value):
    p = Path(value)
    return (HERE / p).resolve()


def verified(row):
    target = absolute(row["path"])
    actual = identity(target)
    if any(row[key] != actual[key] for key in ("bytes", "sha256")):
        raise ValueError("frozen_receipt_changed")
    return target


def valid_plan():
    plan = read("PLAN.json")
    sequence = plan["sequence"]
    expected = [("c" + str(i).zfill(2), route) for i, route in enumerate(ROUTES, 1)]
    if plan["cycle_id"] != CYCLE or [(row["cell_id"], row["route"]) for row in sequence] != expected:
        raise ValueError("fixed_eight_cell_order_changed")
    cfg = plan["consumer"]
    observed = (cfg["model"], cfg["reasoning_effort"], cfg["max_tool_calls"], cfg["max_session_seconds"])
    if observed != (MODEL, EFFORT, TOOL_LIMIT, DEADLINE_SECONDS):
        raise ValueError("fixed_model_effort_or_budget_changed")
    return cfg, sequence


def environment():
    env = legacy.safe_environment(os.environ)
    remove = ("CODEX_THREAD", "CODEX_APP_TOOLS", "CODEX_SESSION", "CODEX_TOOL_CALL", "CODEX_AGENT",
              "OPENAI_API", "OPENAI_BASE_URL", "GEMINI_API", "GOOGLE_API", "AGENT_LEARNING", "MCP_")
    env = {key: value for key, value in env.items() if not key.upper().startswith(remove)}
    env.update({key: "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                                    "NUMEXPR_NUM_THREADS", "PYTHONDONTWRITEBYTECODE")})
    return env


def command_for(cell_id, route, folder, config, work):
    tools = COMMON_TOOLS + (("suggestion",) if route == "P" else ())
    settings = legacy.settings()
    for name in ("browser_use", "browser_use_external", "browser_use_full_cdp_access", "computer_use",
                 "in_app_browser", "image_generation", "code_mode_host", "skill_search", "tool_suggest",
                 "workspace_dependencies", "standalone_web_search"):
        settings["features." + name] = False
    settings.update(model=MODEL, model_reasoning_effort=EFFORT)
    cell = HERE / "private/consumer_cases" / cell_id
    settings["mcp_servers." + SERVER] = dict(command=str(PYTHON), args=[
        "-I", "-B", "-X", "utf8", str(HERE / "consumer_bridge.py"), "--cell", str(cell),
        "--route", route, "--audit", str(folder / "bridge"), "--max-tool-calls", str(TOOL_LIMIT),
        "--python-timeout-s", str(config.get("python_timeout_s", 45)),
        "--python-output-chars", str(config.get("python_output_chars", 5000))],
        cwd=str(work), required=True, startup_timeout_sec=90, tool_timeout_sec=360,
        enabled_tools=list(tools), tools={name: dict(approval_mode="approve") for name in tools})
    command = [str(CLI), "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral",
               "--strict-config", "--json", "--skip-git-repo-check", "-C", str(work), "--color", "never"]
    for key, value in settings.items():
        command += ["-c", key + "=" + legacy.toml(value)]
    return command + ["-m", MODEL, "-o", str(folder / "final.txt"), "-"], tools, settings


def frozen_files(path):
    document = read(path)
    for row in document["files"]:
        verified(row)
    return document


def owned_processes(case_id):
    """Locate cell-owned CLI/bridge/workers after an ambiguous stop."""
    cmd = ("Get-CimInstance Win32_Process -ErrorAction Stop | "
           "Where-Object { $_.Name -match '^(python|pythonw|blender|codex).*\\.exe$' } | "
           "Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Compress")
    run = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
                         capture_output=True, check=True, timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
    if not run.stdout.strip():
        return []
    rows = json.loads(run.stdout)
    paths = [HERE / "private" / name / case_id for name in ("consumer_cases", "consumers", "sessions")]
    paths += [HERE / "private/cases" / (case_id + "_v"), HERE / "private/jobs" / ("s_" + case_id + "_v")]
    markers = [str(path).replace("\\", "/").casefold() for path in paths]
    markers += ["--label s_" + case_id + "_v"]
    rows = rows if isinstance(rows, list) else [rows]
    return [row for row in rows if any(marker in (row["CommandLine"] or "").replace("\\", "/").casefold()
                                      for marker in markers)]


def current_input(cell_id):
    cell = HERE / "private/consumer_cases" / cell_id
    task = read(cell / "task.json")
    work = cell / "work"
    if not work.is_dir() or any(work.iterdir()):
        raise ValueError("neutral_empty_working_directory_required")
    images = []
    for row in task["images"]:
        path = (cell / row["path"]).resolve()
        if path.parent != cell / "images" or path.suffix != ".png":
            raise ValueError("unsafe_image_binding")
        actual = identity(path)
        if any(actual[key] != row[key] for key in ("bytes", "sha256")):
            raise ValueError("neutral_initial_image_changed")
        images.append(dict(row, path=str(path)))
    if len(images) != 4 or len({row["role"] for row in images}) != 4:
        raise ValueError("required_four_neutral_input_images")
    return task, work, images


def image_audit(folder, bridge, initial, public_calls):
    from consumer_bridge import verify_image_response
    initial_shas = sorted(row["sha256"] for row in initial)
    cli_images = [row["item"] for row in public_calls if row["item"].get("tool") in ("images", "render_candidate")]
    out = []
    for call in bridge.get("calls", []):
        if call.get("name") not in ("images", "render_candidate"):
            continue
        sub = folder / "bridge" / ("tool_" + str(call["index"]).zfill(2))
        try:
            response = read(sub / "RESPONSE.json")
            content = response.get("content", response.get("result", {}).get("content", []))
            items = [block for block in content if block.get("type") == "image"]
            data = [base64.b64decode(block["data"], validate=True) for block in items]
            shas = sorted(hashlib.sha256(item).hexdigest() for item in data)
            empty = not data and bool(response.get("isError"))
            checked_delivery = verify_image_response(sub) if shas else None
            initial_delivery = (call["name"] == "images" and shas == initial_shas
                                and checked_delivery and checked_delivery["version"] == 0)
            public_cli = [item for item in cli_images if item.get("tool") == call["name"]
                          and all(sha in json.dumps(item, ensure_ascii=True) for sha in shas)]
            out.append(dict(index=call["index"], name=call["name"], PNGs=len(shas), sha256=shas,
                            total_bytes=sum(map(len, data)), initial_bound_bytes=bool(initial_delivery),
                            verified_bridge_delivery=checked_delivery,
                            public_cli_metadata_SHA256_verified=bool(shas and public_cli), error_reply=empty))
        except (OSError, KeyError, TypeError, ValueError) as error:
            out.append(dict(index=call["index"], name=call["name"], error=repr(error)))
    return out


def saved_decision(case_id):
    """Read the actual session commit and independent saved-file receipt."""
    session = HERE / "private/sessions" / case_id
    state_path = session / "session.json"
    state = read(state_path)
    stable = dict(session=identity(state_path), session_version=state["version"], pending=state.get("pending"),
                  initial_blend=identity(session / "before.blend"), initial_readback=identity(Path(state["initial_npz"])),
                  status="no_committed_final_save", independently_reopened=False, actual_changed_vertices=None)
    if state.get("pending"):
        stable["status"] = "pending_owned_operation_unresolved"
        return stable
    if not state["version"] or not state.get("operations"):
        return stable
    final = state["operations"][-1]
    if final["status"] != "saved_and_independently_read" or final["version"] != state["version"]:
        stable["status"] = "saved_operation_receipt_incomplete"
        return stable
    saved, after = verified(final["saved_blend"]), verified(final["readback"])
    if saved != Path(state["current_blend"]).resolve() or after != Path(state["current_npz"]).resolve():
        raise ValueError("saved_final_operation_and_session_disagree")
    receipt = HERE / "private/jobs" / final["reader_job"] / "receipt.json"
    reader = read(receipt)
    if (reader["status"] != "read_actual_saved_blend" or reader["input_unchanged"] is not True
            or reader["writer_arrays_or_receipts_read"] is not False
            or verified(reader["input_blend"]) != saved or verified(reader["readback_npz"]) != after):
        raise ValueError("final_saved_file_requires_matching_fresh_reader")
    if verified(reader["scene_signature_json"]) != Path(state["current_scene"]).resolve():
        raise ValueError("final_scene_signature_and_session_disagree")
    with np.load(state["initial_npz"], allow_pickle=False) as first, np.load(after, allow_pickle=False) as last:
        a, b = first["vertices_local"], last["vertices_local"]
        if a.shape != b.shape or a.dtype != b.dtype or a.ndim != 2 or a.shape[1] != 3:
            raise ValueError("final_source_coordinate_array_layout_changed")
        changed = int(np.any(a.view(np.uint8).reshape(len(a), -1) != b.view(np.uint8).reshape(len(b), -1), axis=1).sum())
    return dict(stable, status="zero_operation" if not changed else "modified", independently_reopened=True,
                operation_id=final["operation_id"], payload_sha256=final["payload_sha256"], saved_blend=final["saved_blend"],
                readback=final["readback"], reader_receipt=identity(receipt), actual_changed_vertices=changed,
                scene=reader["scene_signature_json"], operation=final,
                quality=identity(Path(final["quality_record"])) if final.get("quality_record") else None)


def run_attempt(case_id, route, config, prior_threads):
    _, work, images = current_input(case_id)
    folder = HERE / "private/consumers" / case_id
    if folder.exists():
        raise ValueError("cell_already_reserved_no_model_replay")
    command, tools, settings = command_for(case_id, route, folder, config, work)
    folder.mkdir(parents=True, exist_ok=False)
    claim = dict(cycle_id=CYCLE, cell_id=case_id, route=route, launch_state="prepared", pid=None, launched_epoch=None)
    write(folder / "CLAIM.json", claim)
    prompt_path = folder / "PROMPT.txt"
    prompt_path.write_bytes(PROMPT)
    frozen_files_init = {name:identity(HERE / "private/consumer_cases" / case_id / name) for name in ("task.json", "input.npz")}
    clock = time.perf_counter_ns
    began = clock()
    deadline = began + DEADLINE_SECONDS * 10**9
    record = dict(cycle_id=CYCLE, cell_id=case_id, route=route, status="running", started_UTC=now_utc(),
        started_perf_ns=began, deadline_perf_ns=deadline, requested_model=MODEL, requested_effort=EFFORT,
        model_provider="openai_http", requested_service_tier="default", resolved_model_settings=None,
        CLI=identity(CLI), settings=settings, argv=command, common_prompt=identity(prompt_path),
        task_identity=frozen_files_init["task.json"], input_identity=frozen_files_init["input.npz"],
        initial_images=images, thread_id=None, consumer_pid=None, tool_calls=[], errors=[], usage=None,
        usage_rows=[], model_turns_completed=0, fees=None, provider_requests=None, provider_retry_observations=[],
        unexpected_tool_events=[], public_messages=[], final_received_perf_ns=None, prompt_submitted_perf_ns=None,
        turn_completed_perf_ns=None)
    write(folder / "CONSUMER.json", record)
    process = None
    readers = []
    events = queue.Queue()
    timed_out = threading.Event()

    def read_stream(stream, label):
        try:
            for raw in iter(stream.readline, b""):
                events.put((label, raw, clock()))
        except BaseException as error:
            events.put(("reader_error", repr(error).encode(), clock()))
        finally:
            events.put((label, None, clock()))

    def timeout():
        timed_out.set()

    timer = threading.Timer(DEADLINE_SECONDS, timeout)
    timer.daemon = True
    try:
        timer.start()
        claim["launch_state"] = "launching"
        write(folder / "CLAIM.json", claim)
        process = subprocess.Popen(command, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env=environment(), creationflags=subprocess.CREATE_NO_WINDOW)
        claim.update(launch_state="launched", pid=process.pid, launched_epoch=time.time(), launched_UTC=now_utc())
        write(folder / "CLAIM.json", claim)
        record["consumer_pid"] = process.pid
        for label, stream in (("stdout", process.stdout), ("stderr", process.stderr)):
            th = threading.Thread(target=read_stream, args=(stream, label), daemon=True)
            th.start()
            readers.append(th)
        process.stdin.write(PROMPT)
        process.stdin.close()
        record["prompt_submitted_perf_ns"] = clock()
        closed = 0
        with (folder / "events.jsonl").open("w", encoding="utf8", newline="\n") as log, (folder / "stderr.raw.bin").open("wb") as err:
            while closed < 2:
                left = (deadline - clock()) / 10**9
                if left <= 0 or timed_out.is_set():
                    raise TimeoutError("fixed_600s_consumer_deadline")
                try:
                    label, raw, received = events.get(timeout=min(.2, left))
                except queue.Empty:
                    continue
                if raw is None:
                    closed += 1
                    continue
                if label == "reader_error":
                    raise RuntimeError(raw.decode("utf8", errors="replace"))
                if label == "stderr":
                    err.write(raw)
                    err.flush()
                    text = raw.decode("utf8", errors="replace")
                    if any(term in text.lower() for term in ("retry", "reconnect", "429", "503", "rate limit", "quota", "usage limit")):
                        record["provider_retry_observations"].append(dict(perf_ns=received, text=text))
                    continue
                try:
                    event = json.loads(raw)
                except (ValueError, UnicodeError):
                    (folder / "malformed_stdout.bin").write_bytes(raw)
                    raise ValueError("non_JSON_CLI_stdout_line_retained")
                kind = event.get("type")
                item = event.get("item", {})
                item_type = item.get("type")
                public = event
                if item_type in ("reasoning", "analysis"):
                    public = dict(type=kind, item=dict(type=item_type, redacted=True),
                                  raw_bytes=len(raw), raw_sha256=hashlib.sha256(raw).hexdigest())
                log.write(json.dumps(dict(perf_ns=received, event=public), ensure_ascii=True) + "\n")
                log.flush()
                if kind == "thread.started":
                    record["thread_id"] = event.get("thread_id")
                    if record["thread_id"] in prior_threads:
                        raise ValueError("provider_returned_previous_thread_in_fresh_cell")
                if kind in ("error", "turn.failed"):
                    record["errors"].append(dict(perf_ns=received, event=event))
                if kind == "turn.completed":
                    record["turn_completed_perf_ns"] = received
                    record["model_turns_completed"] += 1
                    usage = event.get("usage")
                    if isinstance(usage, dict):
                        values = {key: usage[key] for key in USAGE if key in usage}
                        if any(type(value) is not int or value < 0 for value in values.values()):
                            raise ValueError("invalid_public_usage_count")
                        record["usage_rows"].append(values)
                        record["usage"] = values
                if kind == "item.completed":
                    if item_type == "agent_message":
                        record["public_messages"].append(dict(perf_ns=received, text=item.get("text", "")))
                        record["final_received_perf_ns"] = received
                        record["final"] = item.get("text", "")
                    elif item_type == "mcp_tool_call":
                        record["tool_calls"].append(dict(perf_ns=received, item=item))
                        if item.get("server") != SERVER or item.get("tool") not in tools:
                            record["unexpected_tool_events"].append(item)
                    elif item_type in legacy.KNOWN_TOOL_TYPES:
                        record["unexpected_tool_events"].append(item)
            process.wait(timeout=max(.01, (deadline - clock()) / 10**9))
    except BaseException as error:
        if process is None:
            claim.update(launch_state="local_launch_failed", error=repr(error))
            write(folder / "CLAIM.json", claim)
        record["errors"].append(dict(type=type(error).__name__, message=str(error)))
    finally:
        timer.cancel()
        timer.join(timeout=7)
        record["process_cleanup"] = legacy.kill_owned_tree(process)
        for thread in readers:
            thread.join(timeout=1)
        record["readers_stopped"] = all(not thread.is_alive() for thread in readers)
        record["exit_code"] = None if process is None else process.poll()
        record["deadline_timer_fired"] = timed_out.is_set()
        terminal = clock()
        record["wall_s"] = (terminal - began) / 10**9
        final_time = record["final_received_perf_ns"]
        user_time = record["prompt_submitted_perf_ns"]
        record["prompt_to_final_s"] = (final_time - user_time) / 10**9 if final_time and user_time and final_time >= user_time else None
    return finish_record(folder, claim, record, initial=images, frozen_files_init=frozen_files_init)


def finish_record(folder, claim, record, *, initial=None, frozen_files_init=None, interrupted=False):
    here = time.perf_counter()
    case_id = claim["cell_id"]
    path = folder / "bridge/BRIDGE_RESULT.json"
    bridge = read(path) if path.is_file() else dict(calls=[])
    record["bridge"] = identity(path) if path.is_file() else None
    calls = bridge.get("calls", [])
    record["bridge_calls"] = calls
    record["tool_count"] = len(record.get("tool_calls", []))
    record["bridge_tool_count"] = len(calls)
    record["tool_budget_respected"] = max(record["tool_count"], record["bridge_tool_count"]) <= TOOL_LIMIT
    record["tool_responses_by_kind"] = {name: sum(row.get("name") == name for row in calls)
        for name in sorted({row["name"] for row in calls if "name" in row})}
    record["image_delivery_audit"] = image_audit(folder, bridge, initial, record["tool_calls"]) if initial is not None else []
    record["actual_initial_images_verified"] = any(row.get("initial_bound_bytes") and row.get("public_cli_metadata_SHA256_verified")
        for row in record["image_delivery_audit"])
    record["first_tool_images"] = bool(calls and calls[0].get("name") == "images")
    record["all_successful_image_deliveries_bound"] = all(
        row.get("verified_bridge_delivery") is not None or row.get("error_reply") for row in record["image_delivery_audit"])
    record["frozen_session_saved_state_verified"] = None
    record["source_bindings_unchanged"] = None
    if frozen_files_init is not None:
        try:
            for row in frozen_files_init.values():
                verified(row)
            for row in initial:
                verified(row)
            record["source_bindings_unchanged"] = True
        except (OSError, ValueError):
            record["source_bindings_unchanged"] = False
    try:
        live = owned_processes(case_id)
        record["owned_process_scan"] = dict(success=True, processes=live)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        live = None
        record["owned_process_scan"] = dict(success=False, error=repr(error))
    record["safe_to_continue"] = (live == [] and (interrupted or bool(
        record.get("process_cleanup", {}).get("parent_reaped") and record.get("readers_stopped"))))
    save = dict(status="unknown_owned_state", independently_reopened=False)
    if live == []:
        try:
            save = saved_decision(case_id)
        except (ValueError, KeyError, OSError) as error:
            save = dict(status="saved_evidence_incomplete", independently_reopened=False, error=repr(error))
    lifecycle = bool(not interrupted and record.get("exit_code") == 0 and record.get("thread_id")
        and record.get("turn_completed_perf_ns") and record.get("final_received_perf_ns")
        and not record.get("deadline_timer_fired") and not record["errors"] and not record["unexpected_tool_events"])
    record["model_lifecycle_completed"] = lifecycle
    record["final_actual_saved_decision"] = save
    record["frozen_session_saved_state_verified"] = save["independently_reopened"]
    record["valid_completion"] = bool(lifecycle and record["safe_to_continue"] and record["tool_budget_respected"]
        and record["source_bindings_unchanged"] and record["actual_initial_images_verified"]
        and record["all_successful_image_deliveries_bound"] and record["first_tool_images"]
        and save["independently_reopened"])
    record["status"] = "completed" if record["valid_completion"] else "failed"
    record["finished_UTC"] = now_utc()
    record["completion_audit_wall_s"] = time.perf_counter() - here
    record["measurement_scope"] = ("Public CLI usage/events and actual bridge receipts. Hidden provider calls, "
        "resolved effort and fees remain unknown. Session time ends before independent private evaluation.")
    final = record.get("final")
    if final is not None:
        public = folder / "PUBLIC_FINAL.txt"
        public.write_text(final, encoding="utf8", newline="\n")
        record["public_final_identity"] = identity(public)
    write(folder / "CONSUMER.json", record)
    if record["safe_to_continue"]:
        decision = dict(cycle_id=CYCLE, cell_id=case_id, route=claim["route"], status=record["status"],
            completed=record["valid_completion"], valid_completion=record["valid_completion"],
            model_lifecycle_completed=record["model_lifecycle_completed"], actual_saved=save["independently_reopened"],
            launched=claim["launch_state"] in ("launching", "launched"),
            started_epoch=claim.get("launched_epoch"), frozen_epoch=time.time(), snapshot=save,
            session_state=save.get("session"), saved_blend=save.get("saved_blend"), readback=save.get("readback"),
            reader_receipt=save.get("reader_receipt"), scene=save.get("scene"), operation=save.get("operation"),
            initial_blend=save.get("initial_blend"), initial_readback=save.get("initial_readback"),
            consumer=identity(folder / "CONSUMER.json"), claim=identity(folder / "CLAIM.json"),
            model_usage=record.get("usage"), tool_counts=record["tool_responses_by_kind"], model_wall_s=record.get("wall_s"))
        write(folder / "FINAL_DECISION.json", decision)
    print(json.dumps({key:record.get(key) for key in ("cell_id","status","wall_s","usage","tool_count","safe_to_continue")}), flush=True)
    return record


def preflight():
    started = time.perf_counter()
    config, seq = valid_plan()
    directory = HERE / "private/runner_preflight"
    directory.mkdir(parents=True, exist_ok=True)
    work = directory / "work"
    work.mkdir(exist_ok=True)
    def cli_call(name, options):
        result = subprocess.run([str(CLI), *options], cwd=work, env=environment(), capture_output=True,
                                timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        (directory / (name + ".stdout")).write_bytes(result.stdout)
        (directory / (name + ".stderr")).write_bytes(result.stderr)
        return result
    version = cli_call("cli_version", ["--version"])
    help_text = cli_call("cli_exec_help", ["exec", "--help"])
    auth = cli_call("cli_login_status", ["login", "status"])
    catalog = cli_call("cli_bundled_catalog", ["debug", "models", "--bundled"])
    commands = {}
    for row in seq:
        _, tools, settings = command_for(row["cell_id"], row["route"], directory, config, work)
        commands[row["cell_id"]] = dict(tools=list(tools), settings=settings)
    checks = dict(CLI_exists=CLI.is_file(), CLI_version_exit_zero=version.returncode == 0,
        CLI_existing_ChatGPT_auth=auth.returncode == 0 and b"ChatGPT" in auth.stdout + auth.stderr,
        CLI_required_exec_flags=help_text.returncode == 0 and all(flag in help_text.stdout for flag in (
            b"--ephemeral",b"--ignore-user-config",b"--ignore-rules",b"--strict-config",b"--json",b"--skip-git-repo-check")),
        same_common_tools_and_only_P_suggestion=all(entry["tools"] == list(COMMON_TOOLS) + (["suggestion"] if row["route"]=="P" else [])
            for row,entry in zip(seq,commands.values())),
        same_model_budget_effort=True, only_bound_MCP_server=all([key for key in entry["settings"] if key.startswith("mcp_servers.")] == ["mcp_servers."+SERVER] for entry in commands.values()),
        shell_view_browser_apps_disabled=all(not entry["settings"]["features."+feature]
            for entry in commands.values() for feature in ("shell_tool","view_image","browser_use","computer_use","apps")),
        all_cells_prompt_is_same=True, no_model_or_shell_tools_registered_by_preflight=True)
    options = json.loads(catalog.stdout) if catalog.returncode == 0 else {}
    advertised = [row for row in options.get("models", []) if row.get("slug") == MODEL]
    prior = HERE.parent/"m6_calibration_transfer_007/private/consumers/raw/sample_07/facts/CONSUMER.json"
    prior_result = read(prior)
    checks["same_previously_observed_model_medium_transport"] = (prior_result["model"] == MODEL
        and prior_result["reasoning_effort"] == EFFORT and prior_result["status"] == "completed")
    prior_audit = dict(observed_model=prior_result["model"], observed_effort=prior_result["reasoning_effort"],
                      evidence=identity(prior))
    write("CLI_PREFLIGHT.json", dict(cycle_id=CYCLE,status="pass" if all(checks.values()) else "fail",
        checks=checks,CLI=identity(CLI),version=version.stdout.decode().strip(),existing_authentication="ChatGPT" if auth.returncode == 0 else None,
        requested_model=MODEL,requested_effort=EFFORT,configured_tools=commands,
        bundled_catalog_requested_model_advertised=bool(advertised),prior_actual_session=prior_audit,
        model_availability_scope="Bundled local catalog and previous actual login-backed execution. Current provider acceptance is established by the actual first cell.",
        prompt_sha256=hashlib.sha256(PROMPT).hexdigest(),prompt_bytes=len(PROMPT),max_tool_calls=TOOL_LIMIT,
        max_session_seconds=DEADLINE_SECONDS,claimed_model_sessions=0,Bpy=0,wall_s=time.perf_counter()-started))
    print(dict(status="pass" if all(checks.values()) else "fail", checks=sum(checks.values()), total=len(checks), models_launched=0), flush=True)
    if not all(checks.values()):
        raise SystemExit(1)


def execute_cell(case_id, recover):
    config, sequence = valid_plan()
    if read("CLI_PREFLIGHT.json")["status"] != "pass":
        raise ValueError("real_CLI_transport_preflight_required")
    frozen = frozen_files(HERE / "EXECUTION_FREEZE.json")
    if frozen["status"] != "ready" or frozen["sequence"] != sequence:
        raise ValueError("approved_execution_freeze_or_order_missing")
    cell_inputs = frozen_files(HERE / "CONSUMER_INPUT_FREEZE.json")
    batch = HERE / "private/consumers"
    batch.mkdir(parents=True, exist_ok=True)
    target = next(row for row in sequence if row["cell_id"] == case_id)
    rank = sequence.index(target)
    with (batch / "launch.lock").open("a+b") as handle:
        if handle.seek(0,2)==0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            prior_threads = set()
            for row in sequence[:rank]:
                prior_decision = batch / row["cell_id"] / "FINAL_DECISION.json"
                if not prior_decision.is_file():
                    raise ValueError("fixed_cell_order_requires_prior_frozen_decisions")
                prior = read(verified(read(prior_decision)["consumer"]))
                if prior.get("thread_id"):
                    prior_threads.add(prior["thread_id"])
            if any((batch / row["cell_id"] / "CLAIM.json").exists() for row in sequence[rank+1:]):
                raise ValueError("future_cell_already_claimed")
            folder = batch / case_id
            if (folder / "FINAL_DECISION.json").exists():
                raise ValueError("cell_already_frozen_no_model_replay")
            if recover:
                claim = read(folder/"CLAIM.json")
                if owned_processes(case_id):
                    raise RuntimeError("cell_process_still_live_never_replay")
                record = read(folder/"CONSUMER.json")
                record["errors"].append(dict(type="Interrupted", message="Original cell was not replayed; actual saved state retained."))
                finish_record(folder, claim, record, interrupted=True)
            else:
                if owned_processes(case_id):
                    raise RuntimeError("active_cell_owned_process_before_launch")
                initial = next(item for item in cell_inputs["cells"] if item["cell_id"] == case_id)
                state = read(verified(initial["initial_state"]))
                if state["version"] != 0 or state["operations"] or state.get("pending"):
                    raise ValueError("cell_no_longer_at_frozen_initial_state")
                run_attempt(case_id, target["route"], config, prior_threads)
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK,1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--execute", action="store_true")
    mode.add_argument("--recover", action="store_true")
    p.add_argument("--cell")
    a = p.parse_args()
    if a.preflight:
        preflight()
    else:
        if not a.cell:
            p.error("--cell is required for one measured launch or recovery")
        execute_cell(a.cell, a.recover)


if __name__ == "__main__":
    main()
