"""Bind formal native activity, production work, clocks and client costs."""
from collections import Counter
import json
from pathlib import Path
import re


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()] if path.is_file() else []


def count_pairs(observation):
    work = observation.get("task_work")
    if not isinstance(work, dict):
        return None
    pairs = work.get("pairs")
    if not isinstance(pairs, dict):
        pairs = {}
    narrow = [row.get("surface_work", {}).get("narrow_phase_pairs")
              for row in pairs.values() if not row.get("surface_pair_cache_hit")
              and isinstance(row.get("surface_work"), dict)]
    measured = work.get("pair_calls")
    measured = measured if isinstance(measured, int) else None
    return {
        "pair_calls": measured, "kernel_calls": work.get("kernel_calls"),
        "pair_cache_hits": work.get("cache_hits"), "result_cache_hit": work.get("result_cache_hit"),
        "narrow_phase_pairs_recorded": sum(n for n in narrow if isinstance(n, int)),
        "narrow_phase_reports": sum(isinstance(n, int) for n in narrow),
        "exact_rank_calls": work.get("exact_rank_calls"),
    }


def native_request_totals(workspace, need, pin):
    stdout = workspace / "GUI.stdout.txt"
    log = stdout.read_text(encoding="utf-8", errors="replace")
    commands = re.findall(r"^Queued command: ([A-Za-z_]+)\s*$", log, re.MULTILINE)
    connections = re.findall(r"^Connected to client:", log, re.MULTILINE)
    qa = [read(path)["request"]["type"] for path in sorted((workspace / "qa_wire").glob("*.json"))]
    need(len(connections) == len(commands) and all(commands.count(key) >= qa.count(key) for key in qa),
         "Native stdout and recorded QA sockets do not reconcile")
    return {"native_stdout": pin(stdout), "accepted_socket_connections": len(connections),
            "queued_commands": commands, "verified_QA_commands": qa,
            "business_native_request_count": len(commands) - len(qa)}

def audit(folder, result, need, pin):
    wire = folder / "app_protocol"
    audit_path = folder / "AUDIT.jsonl"
    audit_rows = rows(audit_path)
    traces = [row for row in audit_rows if row.get("event") == "request_trace"
              and row["trace"]["annotations"].get("request_origin") == "mcp"]
    observations = {row["request_id"]: row for row in audit_rows if row.get("event") == "observe"}
    evidence = result.get("call_evidence")
    calls = read(Path(evidence["path"])) if evidence else {}
    linked = {}
    for call in calls.get("calls", []):
        for packet in call.get("body_trace_pairs", []):
            if record := packet.get("trace"):
                linked[record["trace_id"]] = call["item_id"]
    by_trace = []
    for record in traces:
        trace = record["trace"]
        spans = trace["spans"]
        observation = observations.get(trace["request_id"], {})
        host = [span for span in spans if span["name"] == "host.capture"]
        solver = [span for span in spans if span["name"] in
                  {"observation.surface_nearest", "observation.surface_pair", "observation.surface_distance"}]
        by_trace.append({
            "pid": record["pid"], "trace_id": trace["trace_id"], "request_id": trace["request_id"],
            "app_item_id_from_response_trace": linked.get(trace["trace_id"]),
            "operation": trace["operation"], "request_status": trace["outcome"],
            "capture_spans": host, "solver_spans": solver,
            "trace_duration_ns": trace.get("total_duration_ns", trace.get("duration_ns")),
            "stdio_delivery": trace["annotations"].get("delivery"),
            "stdio_response_bytes": trace["annotations"].get("output_bytes"),
            "stdio_mcp_id": trace["annotations"].get("mcp_request_id"),
            "scene_revision": observation.get("scene_revision"), "work": count_pairs(observation),
        })
    native = folder / "native"
    counts = native_request_totals(native, need, pin) if result.get("GUI_closed") else None
    no_state_file = not (folder / "STATE.json").exists()
    need(no_state_file, "Read-only slot wrote connector state")
    turn = next(iter(result["turns"]), {})
    inbound = rows(wire / "RX.jsonl")
    method_counts = Counter(frame.get("method") for frame in inbound)
    notices = [frame["params"]["tokenUsage"]["total"] for frame in inbound
               if frame.get("method") == "thread/tokenUsage/updated"
               and frame["params"]["turnId"] == turn.get("turn_id")]
    rate = [(frame["params"].get("rateLimits") or {}).get("primary") for frame in inbound
            if frame.get("method") == "account/rateLimits/updated"]
    quota = [value["usedPercent"] for value in rate if value and "usedPercent" in value]
    current_clock = ("began_ns", "GUI_ready_ns", "ready_ns", "ended_ns")
    turn_clock = ("posted_ns", "turn_ack_ns", "turn_terminal_ns", "final_ns")
    return {
        "trace_source": pin(audit_path) if audit_path.is_file() else None, "production_trace_rows": by_trace,
        "linked_to_app_items": len(linked), "attempt_count": calls.get("started_attempt_count"),
        "scoped_state_write_absent": no_state_file, "native_totals": counts,
        "native_capture_trace_count": sum(len(row["capture_spans"]) for row in by_trace),
        "native_counts_agree_with_capture_spans": (counts["business_native_request_count"] ==
            sum(len(row["capture_spans"]) for row in by_trace)) if counts is not None else None,
        "native_counts_scope": "native accepted/queued TCP minus separately recorded QA. Per-call attribution uses matched production host spans and result trace, not guessed socket assignment.",
        "production_response_bytes": sum(row["stdio_response_bytes"] or 0 for row in by_trace),
        "client_raw_frames": {kind: pin(wire / f"{kind}.jsonl") for kind in ("RX", "TX")
                              if (wire / f"{kind}.jsonl").is_file()},
        "raw_clock": {**{name: result.get(name) for name in current_clock},
                      **{name: turn.get(name) for name in turn_clock}},
        "token_usage": notices[-1] if notices else None,
        "observed_model_route_events": {method: count for method, count in method_counts.items()
                                         if method and ("model/" in method or "serviceTier" in method)},
        "quota_percent_observations": quota,
        "provider_dollar_cost": None,
        "clock_bridge": pin(folder / "CLOCK_BRIDGE.json") if (folder / "CLOCK_BRIDGE.json").is_file() else None,
    }
