"""Reconstruct the direct 006 client's exact event clock and observed production spans."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import file_digest
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-FIRST-CALL-MODELS-008")
SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
TOOLS = {"human_eye_scene_observe", "human_eye_surface_nearest", "human_eye_connection_status",
         "human_eye_arm_twist_observe", "human_eye_clearance_segment", "human_eye_transform"}
SCENE_TOOLS = TOOLS - {"human_eye_connection_status"}
TOOL_ITEMS = {"mcpToolCall", "dynamicToolCall", "commandExecution", "fileChange", "webSearch",
              "collabAgentToolCall", "imageView"}
WRITE_EVENTS = {"transform", "commit", "execute", "clearance_execution", "transaction_commit"}
PROGRESS_FILES = re.compile(r"工作区|裝配文件|装配文件|文档|说明文件|workspace|documentation", re.I)
ROUTING_EVENTS = {"model/rerouted", "model/changed"}

sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_first_answer_001"))
from reconstruct import received, text_streams


def read(path):
    return json.loads(Path(path).read_bytes())


def lines(path):
    return [json.loads(line) for line in Path(path).read_bytes().splitlines() if line.strip()]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def checked(ref):
    path = Path(ref["path"])
    actual = pin(path)
    require(all(actual[key] == ref[key] for key in ("bytes", "sha256")), f"Artifact changed: {path}")
    return path.resolve()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
    return pin(path)


def text_body(result):
    if not isinstance(result, dict):
        return None
    if isinstance(result.get("structuredContent"), dict):
        return result["structuredContent"]
    for item in result.get("content", ()):
        if isinstance(item, dict) and item.get("type") == "text":
            try:
                row = json.loads(item["text"])
            except (KeyError, TypeError, ValueError):
                continue
            if isinstance(row, dict):
                return row
    return None


def clocks(folder):
    path = folder / "CLOCK_BRIDGE.json"
    if not path.is_file():
        return None, None
    value = read(path)
    samples = value if isinstance(value, list) else value.get("samples", [])
    good = [row for row in samples if all(type(row.get(k)) is int for k in
                                        ("perf_before_ns", "utc_ns", "perf_after_ns"))
            and row["perf_before_ns"] <= row["perf_after_ns"]]
    if not good:
        return None, pin(path)
    return (min(row["utc_ns"] - row["perf_after_ns"] for row in good),
            max(row["utc_ns"] - row["perf_before_ns"] for row in good)), pin(path)


def utc_ns(value):
    if not value:
        return None
    when = datetime.fromisoformat(value).astimezone(timezone.utc)
    delta = when - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86_400 + delta.seconds) * 10**9 + delta.microseconds * 1000


def bridge(utc, offsets):
    if utc is None or offsets is None:
        return None
    # Production timestamps are quantized to microseconds. Across two local
    # clocks this range expresses observed offsets, not an exact transport stamp.
    return [utc - offsets[1] - 1000, utc - offsets[0] + 1000]


def summarize_trace(record, offsets):
    item = record["trace"]
    start_utc = item.get("started_at_utc")
    start = utc_ns(start_utc)
    spans = item.get("spans", [])
    captures = [row for row in spans if row["name"].startswith("host.capture")]
    publications = [row for row in spans if row["name"] == "mcp.stdio_write"]
    publisher = max(publications, key=lambda s: s["start_offset_ns"] + s["duration_ns"],
                    default=None)
    if publisher:
        reply_offset = publisher["start_offset_ns"] + publisher["duration_ns"]
    else:
        reply_offset = None
    return {
        "trace_id": item["trace_id"], "request_id": item.get("request_id"),
        "mcp_id": item.get("annotations", {}).get("mcp_request_id"),
        "pid": item.get("pid"), "operation": item["operation"],
        "outcome": item.get("outcome"), "error_type": item.get("error_type"),
        "service_start_utc": start_utc, "service_started_qpc_estimate_ns": bridge(start, offsets),
        "exact_service_inbound_qpc_ns": None,
        "production_wall_ns": item.get("duration_ns"),
        "production_stdio_written_qpc_estimate_ns": bridge(start + reply_offset, offsets)
        if start is not None and reply_offset is not None else None,
        "production_delivery": item.get("annotations", {}).get("delivery"),
        "host_captures": captures,
        "host_capture_wall_ns": sum(row["duration_ns"] for row in captures),
        "host_capture_count": len(captures),
        "host_capture_successes": sum(row.get("outcome") == "completed" for row in captures),
        "successful_reply_spans": len([row for row in publications if row.get("outcome") == "completed"]),
    }


def scoped(frames, thread, turn, opened, closed):
    return [frame for frame in frames if opened <= frame["at_ns"] <= closed
            and (frame["message"].get("params") or {}).get("threadId") == thread
            and ((frame["message"].get("params") or {}).get("turnId") == turn
                 or ((frame["message"].get("params") or {}).get("turn") or {}).get("id") == turn)]


def scene_items(frames):
    states, any_tools, filesystem = {}, [], []
    for frame in frames:
        message = frame["message"]
        method = message.get("method")
        item = message.get("params", {}).get("item", {})
        kind = item.get("type")
        if kind not in TOOL_ITEMS or method not in {"item/started", "item/completed"}:
            continue
        point = {"at_ns": frame["at_ns"], "rx_frame_index": frame["index"], "item": item}
        if method == "item/started":
            any_tools.append(point)
            if kind in {"commandExecution", "fileChange"}:
                filesystem.append(point)
        if kind != "mcpToolCall" or item.get("server") != "current_scene":
            continue
        saved = states.setdefault(item["id"], {"id": item["id"], "tool": item.get("tool"),
                                                "start": None, "end": None})
        phase = "start" if method == "item/started" else "end"
        require(saved[phase] is None, "Duplicate current_scene lifecycle frame")
        saved[phase] = point
    return list(states.values()), any_tools, filesystem


def failed_call(complete, body):
    if complete is None:
        return None, None
    result = complete.get("result") or {}
    good = (complete.get("status") == "completed" and not complete.get("error")
            and not result.get("isError") and (body or {}).get("status") not in
            {"error", "disabled", "blocked", "unavailable", "disconnected"})
    if good:
        return False, None
    error = complete.get("error") or (body or {}).get("error") or (body or {}).get("reason")
    return True, error


def error_kind(error):
    value = json.dumps(error, ensure_ascii=False).lower()
    if "permission" in value or "approval" in value or "denied" in value:
        return "permission"
    # Known ordinary errors and validator diagnostics; retain exact original text too.
    if re.search(r"-32602|invalid (?:parameters?|params|arguments?)|unexpected tool arguments|"
                 r"requires session_id|query accepts only|surface_nearest accepts|"
                 r"must be .*|acquisition_.*(?:selector|focal_id|object_coverage)", value):
        return "arguments"
    return "other"


def bind_scene(states, events, offsets, expected_source):
    starts = [row for row in events if row.get("event") == "request_trace"
              and row["trace"].get("operation") == "startup.service_construct"]
    pids = {row["pid"] for row in starts if row.get("identity_check", {}).get("compatible") is True
            and row["identity_check"].get("actual", {}).get("source_sha256") == expected_source}
    traces = {row["trace"]["trace_id"]: row for row in events if row.get("event") == "request_trace"
              and row["trace"].get("operation", "").startswith("mcp.") and row.get("pid") in pids
              and row.get("identity_check", {}).get("compatible") is True
              and row["identity_check"].get("actual", {}).get("source_sha256") == expected_source}
    observed = {row.get("request_id"): row for row in events if row.get("event") == "observe"}
    matched, calls = set(), []
    for state in states:
        start, end = state["start"], state["end"]
        first = (start or end)["item"]
        last = end["item"] if end else None
        tool = (last or first).get("tool")
        body = text_body(last.get("result")) if last else None
        trace_id = ((body or {}).get("trace_id")
                    or ((body or {}).get("request_trace") or {}).get("trace_id"))
        source = traces.get(trace_id)
        failed, failure = failed_call(last, body)
        if source:
            require(trace_id not in matched, "A production trace binds multiple app replies")
            matched.add(trace_id)
        production = summarize_trace(source, offsets) if source else None
        work_row = observed.get(production["request_id"]) if production else None
        scene = tool in SCENE_TOOLS
        good = bool(scene and failed is False and isinstance(body, dict) and production
                    and production["production_delivery"] == "stdio_write_completed"
                    and production["host_capture_successes"])
        calls.append({
            "item_id": state["id"], "tool": tool, "scene_tool": scene,
            "start_arguments": first.get("arguments") if start else None,
            "arguments": (last or first).get("arguments"),
            "app_started_ns": start["at_ns"] if start else None,
            "app_started_frame": start["rx_frame_index"] if start else None,
            "app_completed_ns": end["at_ns"] if end else None,
            "app_completed_frame": end["rx_frame_index"] if end else None,
            "application_status": last.get("status") if last else None,
            "application_error": failure, "error": failed,
            "error_kind": error_kind(failure) if failed else None,
            "body": body, "successful_scene_read": good, "production": production,
            "task_work": work_row.get("task_work") if work_row else None,
            "engine_invoked": work_row.get("engine_invoked") if work_row else None,
        })
    calls.sort(key=lambda row: (row["app_started_ns"] or row["app_completed_ns"],
                                row["app_started_frame"] or row["app_completed_frame"]))
    unused = [summarize_trace(row, offsets) for key, row in traces.items() if key not in matched]
    for call in calls:
        begin, end = call["app_started_ns"], call["app_completed_ns"]
        if call["error"] and begin is not None and end is not None:
            call["possible_unbound_error_trace_ids_by_clock"] = [
                trace["trace_id"] for trace in unused if trace["service_started_qpc_estimate_ns"]
                and trace["production_stdio_written_qpc_estimate_ns"]
                and trace["service_started_qpc_estimate_ns"][1] >= begin - 1_000_000
                and trace["production_stdio_written_qpc_estimate_ns"][0] <= end + 1_000_000]
    # Errors may omit trace_id. Preserve unbound actual trace frames independently
    # instead of inventing a one-to-one join from wall-clock coincidence.
    return calls, unused, sorted(pids)


def complete_text(streams):
    completed = [row for row in streams if row["complete"]]
    final = [row for row in completed if row["complete"]["phase"] == "final_answer"]
    fallback = [row for row in completed if row["complete"]["phase"] is None]
    return max(final or fallback, key=lambda r: r["complete"]["rx_frame_index"], default=None)


def visible_window(stream):
    if not stream:
        return None
    completed = stream["complete"]
    start = next((chunk for chunk in stream["chunks"] if chunk["text"].strip()), completed)
    last_delta = next((chunk for chunk in reversed(stream["chunks"]) if chunk["text"].strip()), None)
    if not start:
        return None
    return {"item_id": stream["item_id"], "started_ns": start["at_ns"],
            "start_frame": start["rx_frame_index"], "completed_ns": completed["at_ns"] if completed else None,
            "completed_frame": completed["rx_frame_index"] if completed else None,
            "last_nonempty_delta_ns": last_delta["at_ns"] if last_delta else None,
            "text": completed["text"] if completed else "".join(chunk["text"] for chunk in stream["chunks"]),
            "stream_reconstructable": stream["stream_reconstructable"]}


def transport(folder, receipt, spec, case, source=SOURCE):
    protocol = folder / "app_protocol"
    if not (protocol / "TX.jsonl").is_file():
        require(receipt.get("science_invocations", 0) == 0, "Consumed slot has no request log")
        return {"turn_started": False, "receipt": pin(folder / "RESULT.json")}
    tx = lines(protocol / "TX.jsonl")
    frames, refs = received(protocol)
    refs["TX"] = pin(protocol / "TX.jsonl")
    issued = [message for message in tx if message.get("method") == "turn/start"]
    require(len(issued) <= 1, "Two actual turn/start in one frozen slot")
    if not issued:
        return {"turn_started": False, "wire": refs}
    req, = issued
    turns = receipt.get("turns", [])
    turn_rec = turns[0] if len(turns) == 1 else (
        read(folder / "turn_1/TURN.json") if (folder / "turn_1/TURN.json").is_file() else {})
    params = req["params"]
    require(params["input"][0]["text"] == case["prompt"] and params["model"] == spec["model"]
            and params["effort"] == "medium" and len(params["input"]) == 1,
            "Actual question or model differs from frozen assignment")
    thread = params["threadId"]
    require(thread == receipt.get("thread_id"), "Prompt thread differs from receipt")
    reply = [frame for frame in frames if frame["message"].get("id") == req["id"]]
    require(len(reply) <= 1, "Duplicate turn-start response")
    ack = reply[0] if reply else None
    model_turn = (((ack or {}).get("message", {}).get("result") or {}).get("turn") or {}).get("id")
    sent = turn_rec.get("posted_ns")
    closed = turn_rec.get("turn_terminal_ns") or turn_rec.get("controller_end_ns") or receipt.get("ended_ns")
    live = {"turn_started": True, "wire": refs, "thread_id": thread, "turn_id": model_turn,
            "posted_ns": sent, "turn_ack_ns": ack["at_ns"] if ack else None,
            "turn_ack_failure": ack["message"].get("error") if ack else None,
            "terminal_or_controller_end_ns": closed, "turn_request_id": req["id"],
            "model": params["model"], "effort": params["effort"]}
    if model_turn is None or sent is None or closed is None:
        return live
    require(model_turn == turn_rec.get("turn_id"), "Accepted turn differs from receipt")
    disposal_end = receipt.get("ended_ns") or closed
    within = scoped(frames, thread, model_turn, sent, max(closed, disposal_end))
    terminal = next((frame for frame in within if frame["message"].get("method") == "turn/completed"), None)
    terminal_observed_after_controller_end = bool(terminal and terminal["at_ns"] > closed)
    streams = text_streams(within, thread, model_turn)
    final = complete_text(streams)
    if turn_rec.get("final"):
        want = turn_rec["final"]
        require(final and final["item_id"] == want["item_id"]
                and final["complete"]["text"].encode("utf-8") == checked(want["artifact"]).read_bytes(),
                "Final received text differs from archived evidence")
    prose = sorted((row for stream in streams if (row := visible_window(stream))),
                   key=lambda row: (row["started_ns"], row["start_frame"]))
    commentary = next((row for row in prose if row["item_id"] in
                       {stream["item_id"] for stream in streams if stream["complete"]
                        and stream["complete"]["phase"] == "commentary"}), None)
    states, tools, filesystem = scene_items(within)
    if commentary:
        commentary["claims_file_or_docs"] = bool(PROGRESS_FILES.search(commentary["text"]))
        commentary["actual_filesystem_tool_seen"] = bool(filesystem)
    offsets, bridge_ref = clocks(folder)
    audit_path = folder / "AUDIT.jsonl"
    if receipt.get("production_audit"):
        require(checked(receipt["production_audit"]) == audit_path.resolve(), "Unbound production audit")
    audit = lines(audit_path) if audit_path.is_file() else []
    calls, unused, pids = bind_scene(states, audit, offsets, source)
    first_attempt = next((row for row in calls if row["scene_tool"] and row["app_started_ns"] is not None), None)
    if commentary:
        finish = commentary["completed_ns"]
        commentary["end_to_first_scene_attempt_ns"] = (
            first_attempt["app_started_ns"] - finish if first_attempt and finish is not None else None)
    supply = []
    errors = []
    usage = []
    for frame in within:
        message = frame["message"]
        method = message.get("method")
        if method in ROUTING_EVENTS:
            supply.append(frame)
        elif method == "error":
            errors.append(frame)
        elif method == "thread/tokenUsage/updated":
            usage.append(frame)
    # Some provider/client events omit turnId. Keep those from the single posted
    # turn's clock window without pretending the provider told us more.
    routing_ids = {row["index"] for row in supply}
    for frame in frames:
        message = frame["message"]
        params = message.get("params") or {}
        if (sent <= frame["at_ns"] <= closed and message.get("method") in ROUTING_EVENTS
                and params.get("threadId") in (None, thread) and frame["index"] not in routing_ids):
            supply.append(frame)
    ordered = sorted(supply, key=lambda frame: frame["index"])
    provider_events = []
    for frame in frames:
        message = frame["message"]
        p = message.get("params") or {}
        tag = (message.get("method") or "").lower()
        if (sent <= frame["at_ns"] <= closed and p.get("threadId") in (None, thread)
                and any(word in tag for word in ("ratelimit", "retry", "reconnect", "servicetier"))):
            provider_events.append(frame)
    live.update({
        "audit": pin(audit_path) if audit else None, "clock_bridge": bridge_ref,
        "observed_production_utc_offsets_ns": offsets, "production_pids": pids,
        "calls": calls, "unbound_production_traces": unused,
        "write_audit_events": [row for row in audit if row.get("event") in WRITE_EVENTS],
        "streams": streams, "final": final,
        "first_any_tool": tools[0] if tools else None,
        "first_scene_attempt": first_attempt, "first_visible_prose": prose[0] if prose else None,
        "first_commentary": commentary,
        "terminal_ns": terminal["at_ns"] if terminal else None,
        "terminal_status": terminal["message"]["params"]["turn"]["status"] if terminal else None,
        "terminal_observed_after_controller_end": terminal_observed_after_controller_end,
        "routing_events": ordered, "provider_status_events": provider_events, "error_events": errors,
        "token_usage": usage[-1]["message"]["params"]["tokenUsage"]["total"] if usage else None,
        "token_usage_event_frames": [row["index"] for row in usage],
    })
    return live
