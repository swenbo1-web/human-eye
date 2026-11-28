"""Rebuild R1 costs and tool-chain evidence from sealed local wire receipts only."""
from __future__ import annotations

import argparse
from decimal import Decimal
from fractions import Fraction
from hashlib import file_digest, sha256
import json
import re
from pathlib import Path

OLD = Path("D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002")
R1 = OLD.with_name(OLD.name + "-R1")
STUDY_SHA = "f9ee0971160e81ea6b703e790fe2715328f2c8387327ee953f9208677033cee5"
OBSERVE = "human_eye_scene_observe"
TOOLS = {OBSERVE, "get_scene_info", "get_object_info"}
SOURCE = {
    "A": "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c",
    "B": "3cbff5e191efcd7ef58c9e154afd2780e64615f2e2637c25075b4d8dd8473be6",
}
DENY_FEATURES = ("hooks", "apps", "memories", "multi_agent", "multi_agent_v2", "goals", "remote_plugin",
                 "plugins", "shell_tool", "view_image", "browser_use", "browser_use_external",
                 "browser_use_full_cdp_access", "computer_use", "in_app_browser", "image_generation",
                 "code_mode", "skill_search", "tool_suggest", "workspace_dependencies",
                 "standalone_web_search", "skill_mcp_dependency_install")
TOKEN_FIELDS = ("totalTokens", "inputTokens", "cachedInputTokens", "cacheWriteInputTokens",
                "outputTokens", "reasoningOutputTokens")


def require(check, name):
    if not check:
        raise ValueError(name)


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(v) for v in path.read_bytes().splitlines() if v] if path.is_file() else []


def pin(path):
    path = path.resolve(strict=True)
    with path.open("rb") as handle:
        sha = file_digest(handle, "sha256").hexdigest()
    return {"path": path.as_posix(), "sha256": sha, "bytes": path.stat().st_size}


def checked(ref, path=None):
    target = Path(ref["path"]) if path is None else path
    actual = pin(target)
    require(actual["sha256"] == ref["sha256"] and actual["bytes"] == ref["bytes"],
            f"frozen bytes changed: {target}")
    return target


def read_packet(path):
    if not path.is_file() or not path.stat().st_size:
        return {}
    try:
        return read(path)
    except ValueError:
        return {}


def response_body(packet):
    result = packet.get("result")
    if not isinstance(result, dict) or result.get("isError"):
        return None
    structured = result.get("structuredContent")
    if isinstance(structured, dict) and ("result_kind" in structured or "facts" in structured):
        return structured
    for item in result.get("content", []):
        if item.get("type") == "text":
            try:
                value = json.loads(item["text"])
            except ValueError:
                continue
            if isinstance(value, dict):
                return value
    return None


def span_sum(spans, names):
    values = [s["duration_ns"] for s in spans if s["name"] in names]
    return sum(values) if values else None


def trace_for_call(audit, packet_id):
    requests = [event for event in audit if event.get("event") == "request_trace"
                and str(event["trace"].get("annotations", {}).get("mcp_request_id")) == str(packet_id)]
    if len(requests) != 1:
        return None
    event = requests[0]
    trace = event["trace"]
    rows = [item for item in audit if item.get("event") == "observe"
            and item.get("request_id") == trace.get("request_id") and item.get("task_work") is not None]
    work = rows[0]["task_work"] if len(rows) == 1 else {}
    spans = trace.get("spans", [])
    return {
        "trace_id": trace.get("trace_id"), "request_id": trace.get("request_id"),
        "pid": trace.get("pid", event.get("pid")), "outcome": trace.get("outcome"),
        "solver_wrapper_elapsed_ns": span_sum(spans, {"observation.surface_nearest", "observation.task_facts"}),
        "host_capture_elapsed_ns": span_sum(spans, {"host.capture"}),
        "actual_work": {key: work[key] for key in (
            "kernel_calls", "result_cache_hit", "surface_pair_count", "surface_pair_cache_hit",
            "exact_pair_count", "pair_cache_hit") if key in work},
    }


def identity_for_relay(folder, arm):
    identities = [(path, read(path)) for path in folder.glob("rpc_*/IDENTITY.json")]
    if not identities:
        return None
    require(all(item.get("source_sha256") == SOURCE[arm] and item.get("production_mode") is True
                for _, item in identities), f"wrong installed source for {folder.name}")
    return pin(identities[0][0])


def tool_audit(folder, arm):
    calls, lives = [], []
    for link in sorted(folder.glob("scene_link_*")):
        identity = identity_for_relay(link, arm)
        opened = read(link / "SPAWN.json") if (link / "SPAWN.json").is_file() else None
        closed = read(link / "CLOSE.json") if (link / "CLOSE.json").is_file() else None
        if opened:
            lives.append({"pid": opened["pid"], "opened_ns": opened["at_ns"],
                          "eof_begin_ns": closed.get("close_begin_ns") if closed else None,
                          "exit_receipt": pin(link / "CLOSE.json") if closed else None})
        raw_audit = lines(link / "AUDIT.jsonl")
        for timing_file in sorted(link.glob("rpc_*/TIMING.json")):
            timing = read(timing_file)
            if timing["method"] != "tools/call":
                continue
            rpc = timing_file.parent
            request = read(rpc / "RELAY_TX.bin")
            reply = read_packet(rpc / "RELAY_RX.bin")
            name = request["params"]["name"]
            require(not reply or request["id"] == reply.get("id"), "relay response ID mismatch")
            sent, received = timing["monotonic_sent_ns"], timing["monotonic_received_ns"]
            require(received <= timing["monotonic_before_write_ns"] <= sent, "relay clock ordering")
            trace = raw = None
            if name == OBSERVE and (rpc / "ORDINARY_TX.bin").is_file():
                packet = read(rpc / "ORDINARY_TX.bin")
                ordinary_reply, meta = read_packet(rpc / "ORDINARY_RX.bin"), timing["ordinary"]
                require(packet == request and (not ordinary_reply or packet["id"] == ordinary_reply.get("id")),
                        "ordinary wire mismatch")
                if meta is not None and meta["reply_complete_ns"] is not None:
                    require(received <= meta["first_write_ns"] <= meta["reply_complete_ns"] <= sent,
                            "ordinary request outside relay interval")
                    trace = trace_for_call(raw_audit, packet["id"])
                    raw = response_body(ordinary_reply)
            public = response_body(reply)
            bound_observation = (raw and public and trace and identity and raw.get("trace_id") == trace["trace_id"]
                                 and public.get("trace_id") == trace["trace_id"]
                                 and raw.get("binding", {}).get("runtime_source_sha256") == SOURCE[arm])
            call = {
                "name": name, "request_id": request["id"], "received_ns": received, "sent_ns": sent,
                "allowed_name": name in TOOLS,
                "relay_failed": timing["failed"], "reply_returned_error": (not reply or
                    "error" in reply or (reply.get("result") or {}).get("isError") is True),
                "ordinary_transport_ns": (timing["ordinary"]["reply_complete_ns"]
                                          - timing["ordinary"]["first_write_ns"]) if trace else None,
                "bound_ordinary_observation": bool(bound_observation),
                "identity": identity, "trace": trace, "wire": pin(timing_file),
                "model_requested_arguments": request["params"].get("arguments", {}),
                "relay_process_folder": link.name,
                "proof": [pin(rpc / filename) for filename in (
                    "RELAY_TX.bin", "RELAY_RX.bin", "ORDINARY_TX.bin", "ORDINARY_RX.bin")
                          if (rpc / filename).is_file()],
            }
            if bound_observation:
                call["live_result_kind"] = raw.get("result_kind")
                call["live_result_status"] = raw.get("status")
                call["live_current_facts"] = {key: raw[key] for key in (
                    "focal", "nearest_objects", "distance_m", "unit", "coverage", "best_known_evidence", "binding"
                    ) if key in raw}
            calls.append(call)
    return sorted(calls, key=lambda x: x["received_ns"]), lives


def process_events(folder):
    return lines(folder / "app_protocol" / "RX.jsonl")


def isolation_policy(folder, events, host_enabled):
    sent = lines(folder / "app_protocol" / "TX.jsonl")
    by_id = {r["id"]: r["result"] for r in events if "id" in r and "result" in r}

    def replies(method):
        return [by_id[r["id"]] for r in sent if r.get("method") == method and r.get("id") in by_id]

    setup = replies("initialize")
    configurations = replies("config/read")
    threads = replies("thread/start")
    catalogs = replies("mcpServerStatus/list")
    if not configurations:
        return {"outcome": "not_observed"}
    config = configurations[-1]["config"]
    flags = config["features"]
    catalog = catalogs[-1].get("data", []) if catalogs else []
    active = [item for item in catalog if item.get("tools") or item.get("resources") or
              item.get("resourceTemplates")]
    observed = {item["name"]: sorted(item.get("tools", [])) for item in active}
    thread = threads[-1] if threads else {}
    scope = {
        "cli_0_152_1_observed": bool(setup and "0.152.1" in setup[-1]["userAgent"]),
        "code_mode_host_only_toggle": flags.get("code_mode_host") is host_enabled
        and all(flags.get(key) is False for key in DENY_FEATURES),
        "Pro_login_route": config.get("forced_login_method") == "chatgpt"
        and config.get("model_provider") == "nearest_study_chatgpt",
        "model_scope_identical": thread.get("model") == "gpt-5.6-sol"
        and thread.get("reasoningEffort") == "medium" and thread.get("serviceTier") == "default",
        "read_only_no_network_no_approval_or_profile": config.get("sandbox_mode") == "read-only"
        and thread.get("sandbox") == {"type": "readOnly", "networkAccess": False}
        and thread.get("approvalPolicy") == "never" and thread.get("activePermissionProfile") is None,
        "empty_thread_no_instruction_sources": bool(threads and thread["thread"]["ephemeral"]
                                                   and not thread["thread"]["turns"]
                                                   and not thread["instructionSources"]),
        "exact_three_read_only_tools_no_resources": observed == {"current_scene": sorted(TOOLS)}
        and not any(item.get("resources") or item.get("resourceTemplates") for item in active),
    }
    return {"outcome": "pass" if all(scope.values()) else "not_all_observed_or_match", "checks": scope,
            "observed_tools": observed, "actual_code_mode": flags.get("code_mode"),
            "actual_code_mode_host": flags.get("code_mode_host")}


def usage_for_turn(events, thread, turn_id):
    notes = [e["params"]["tokenUsage"]["total"] for e in events
             if e.get("method") == "thread/tokenUsage/updated" and e["params"]["threadId"] == thread
             and e["params"]["turnId"] == turn_id]
    if not notes:
        return None
    answer = {key: notes[-1].get(key) for key in TOKEN_FIELDS}
    require(all(value is None or isinstance(value, int) and value >= 0 for value in answer.values()),
            "unexpected token counter")
    require(answer["inputTokens"] + answer["outputTokens"] == answer["totalTokens"]
            and answer["cachedInputTokens"] <= answer["inputTokens"]
            and answer["reasoningOutputTokens"] <= answer["outputTokens"], "token totals inconsistent")
    return answer


def disabled_router_events(folder, open_ns, close_ns):
    stderr = folder / "app_protocol" / "STDERR.bin"
    marks = folder / "app_protocol" / "STDERR_TIMES.jsonl"
    if close_ns is None or not stderr.is_file() or not marks.is_file():
        return []
    raw = stderr.read_bytes()
    proof = []
    for item in lines(marks):
        if not open_ns <= item["at_ns"] <= close_ns:
            continue
        try:
            v = json.loads(raw[item["offset"]:item["offset"] + item["bytes"]])
        except ValueError:
            continue
        if (v.get("target") == "codex_core::tools::router"
                and v.get("fields", {}).get("error") == "code-mode host is disabled"):
            proof.append({k: item[k] for k in ("at_ns", "offset", "bytes")})
    return proof


def actual_approval_denials(events, thread, turn_id):
    findings = []
    for index, row in enumerate(events, 1):
        params = row.get("params", {})
        item = params.get("item", {})
        if (row.get("method") == "item/completed" and params.get("turnId") == turn_id
                and params.get("threadId") == thread and item.get("type") == "mcpToolCall"
                and item.get("status") == "failed" and item.get("result") is None
                and item.get("durationMs") == 0
                and (item.get("error") or {}).get("message") == "MCP tool call requires approval, but approval policy is never"):
            findings.append({"app_RX_line": index, "turn_id": turn_id, "item_id": item["id"],
                             "server": item["server"], "tool": item["tool"],
                             "error": item["error"]["message"], "duration_ms": 0,
                             "arguments": item["arguments"]})
    return findings


def relay_wall_union(calls, start, end):
    if end is None:
        return None
    total, through = 0, start
    for call in calls:
        a, b = max(through, call["received_ns"]), min(call["sent_ns"], end)
        total += max(0, b - a)
        through = max(through, b)
    return total


def one_cell(folder, spec, ref):
    result_path = checked(ref["result"], folder / "RESULT.json")
    result = read(result_path)
    require(result["slot"] == spec["neutral_slot"] and result.get("pair") == spec.get("pair")
            and result["family"] == spec["family"], "frozen slot identity changed")
    thread = result.get("thread_id")
    calls, lives = tool_audit(folder, spec["arm"])
    events = process_events(folder)
    tx_path = folder / "app_protocol" / "TX.jsonl"
    tx_calls = lines(tx_path)
    expected = [spec["initial_prompt"]]
    if spec.get("followup_after_real_first_final") is not None:
        expected.append(spec["followup_after_real_first_final"])
    turns, prior, complete_tokens = [], None, bool(result["turns"])
    for index, turn in enumerate(result["turns"], start=1):
        raw_dir = folder / f"turn_{index}"
        prompt_path = raw_dir / "PROMPT.json"
        prompt = read(prompt_path)
        prompt_rpc = [message for message in tx_calls if message.get("method") == "turn/start"
                      and message.get("id") == turn["request_id"]]
        require(len(prompt_rpc) == 1 and prompt_rpc[0]["params"] == prompt and prompt["threadId"] == thread,
                "saved prompt does not match app transmission and thread")
        if expected[0] is not None:
            require(prompt["input"][0]["text"] == expected[index - 1], "delivered prompt changed")
        posted, final = turn["posted_ns"], turn.get("final_ns")
        terminal = turn.get("turn_terminal_ns")
        turn_id = turn.get("turn_id")
        if index > 1:
            require(turns[-1]["final_ns"] and posted > turns[-1]["final_ns"], "early follow-up")
        bound_events = [row for row in events if row.get("method") == "turn/completed"
                        and row["params"]["threadId"] == thread and row["params"]["turn"]["id"] == turn_id]
        if final is not None:
            final_ref = turn["final"]["artifact"]
            checked(final_ref, raw_dir / "FINAL.txt")
            finals = [row["params"]["item"] for row in events if row.get("method") == "item/completed"
                      and row["params"].get("turnId") == turn_id and row["params"].get("threadId") == thread
                      and row["params"]["item"].get("id") == turn["final"]["item_id"]]
            require(len(finals) == 1 and finals[0]["type"] == "agentMessage"
                    and sha256(finals[0]["text"].encode("utf8")).hexdigest() == final_ref["sha256"],
                    "final text does not match paired app response")
            require(len(bound_events) == 1 and posted <= final <= terminal, "turn/thread completion binding")
            require(turn["wall_ns"] == final - posted, "saved wall does not equal clocks")
        usage = usage_for_turn(events, thread, turn_id) if thread and turn_id else None
        if usage is None:
            complete_tokens = False
        else:
            notes = turn.get("token_usage_notifications", [])
            last = notes[-1]["tokenUsage"]["total"] if notes else {}
            require(all(usage[key] == last.get(key) for key in TOKEN_FIELDS), "controller/RX token mismatch")
            if prior:
                require(all(usage[key] >= prior[key] for key in TOKEN_FIELDS if usage[key] is not None
                            and prior[key] is not None), "thread cumulative usage went backward")
            prior = usage
        end = terminal or turn.get("controller_end_ns")
        part_calls = [call for call in calls if end is not None and posted <= call["received_ns"] <= end]
        relay_ns = relay_wall_union(part_calls, posted, final)
        turns.append({
            "turn": index, "turn_id": turn_id, "posted_ns": posted, "final_ns": final, "terminal_ns": terminal,
            "reply_wait_ns": final - posted if final is not None else None,
            "until_final_or_failure_ns": (final or end) - posted if end is not None else None,
            "router_disabled_events": disabled_router_events(folder, posted, end),
            "app_approval_denials_observed": actual_approval_denials(events, thread, turn_id),
            "tool_calls": [dict(call, returned_before_final=final is not None and call["sent_ns"] <= final)
                           for call in part_calls],
            "relay_wait_interval_union_ns": relay_ns,
            "remaining_visible_wait_ns": final - posted - relay_ns if relay_ns is not None else None,
            "app_reported_tool_wait_ns": turn.get("mcp_tool_wait_union_ns"),
            "app_tool_item_count": len(turn.get("tools", [])),
            "embedded_tool_notifications": len(turn.get("embedded_tool_events", [])),
            "prompt": pin(prompt_path), "app_request_id": turn["request_id"],
            "thread_cumulative_reported_tokens": usage, "terminal_transport": turn.get("status"),
            "final_artifact": turn.get("final", {}).get("artifact") if turn.get("final") else None,
            "infrastructure_error": turn.get("infrastructure_error"),
        })
    bundle = folder / "FIRST_PROMPT_MARK.json"
    if result["turns"]:
        budget = read(bundle)
        # The launcher stamps a common absolute deadline from the first task launch.
        require(budget["clock"] == "perf_counter_ns" and budget["before_submit_ns"] <= turns[0]["posted_ns"]
                and 0 < budget["deadline_ns"] - budget["before_submit_ns"] <= 600_000_000_000,
                "missing 600-second original absolute task cap")
    active = sum(turn["reply_wait_ns"] for turn in turns) if turns and all(
        turn["reply_wait_ns"] is not None for turn in turns) else None
    full = turns[-1]["final_ns"] - turns[0]["posted_ns"] if active is not None else None
    started = result["science_invocations"] > 0
    require(result["science_invocations"] == len(turns) <= len(expected), "unexpected extra or uncounted Pro turn")
    if active is not None and result.get("full_minus_driver_gap_ns") is not None:
        require(active == result["full_minus_driver_gap_ns"] and full == result["full_original_ns"],
                "turn/whole-request wall mismatch")
    if started:
        require(thread, "Pro slot lacks thread identity")
    ready_asset = folder / "native" / "READY.json"
    copied_asset = folder / "native" / "input.blend"
    asset = pin(copied_asset) if copied_asset.is_file() else None
    source_match = (asset is not None and asset["sha256"] == spec.get("asset_sha256"))
    if started:
        require(source_match and ready_asset.is_file(), "actual private Blender copy differs from frozen asset")
    native = read(ready_asset) if ready_asset.is_file() else {}
    before = folder / "BEFORE.json"
    after = folder / "AFTER.json"
    before_after = [pin(path) for path in (before, after) if path.is_file()]
    policy = isolation_policy(folder, events, folder.resolve().is_relative_to(R1.resolve()))
    first = turns[0]["posted_ns"] if turns else None
    last_end = turns[-1]["terminal_ns"] if turns else None
    live_spans = [row for row in lives if first is not None and last_end is not None
                  and row["eof_begin_ns"] is not None and row["opened_ns"] < first
                  and row["eof_begin_ns"] >= last_end]
    return {
        "slot": spec["neutral_slot"], "pair": spec.get("pair"), "arm": spec["arm"], "family": spec["family"],
        "status": result["status"], "thread_id": thread, "model_requested": started, "turns": turns,
        "active_reply_wait_ns": active, "full_reply_wait_including_driver_ns": full,
        "driver_gap_ns": full - active if active is not None else None,
        "observed_prompt_to_end_ns": sum(t["until_final_or_failure_ns"] for t in turns)
        if turns and all(t["until_final_or_failure_ns"] is not None for t in turns) else None,
        "service_lifetimes": lives, "same_pid_lifetime_proof": live_spans[0] if len(live_spans) == 1 else None,
        "scene_tools_attempted": len(calls), "scene_tools_bound_observation": sum(c["bound_ordinary_observation"] for c in calls),
        "all_tool_relay_details": calls,
        "effective_runtime_policy_from_config_RX": policy,
        "processes_with_original_service_trace_by_turn": [
            sorted({call["trace"]["pid"] for call in turn["tool_calls"]
                    if call["bound_ordinary_observation"] and call["returned_before_final"]
                    and call["trace"]["pid"] is not None})
            for turn in turns
        ],
        "startup_ns": (result["ready_ns"] - result["began_ns"]) if result.get("ready_ns") is not None else None,
        "cleanup_ns": result["ended_ns"] - last_end if last_end else None,
        "closure_after_last_final_ns": result["ended_ns"] - turns[-1]["final_ns"]
        if turns and turns[-1]["final_ns"] is not None else None,
        "complete_slot_controller_elapsed_ns": result["ended_ns"] - result["began_ns"],
        "pro_app_process_closure": result.get("app_closed"),
        "owned_GUI_shutdown_receipt": pin(folder / "native" / "TERMINAL_OWNERSHIP.json")
        if (folder / "native" / "TERMINAL_OWNERSHIP.json").is_file() else None,
        "private_asset_copy": asset, "asset_sha_matches_frozen_source": source_match,
        "first_prompt_deadline": pin(bundle) if bundle.is_file() else None,
        "app_transmission_log": pin(tx_path) if tx_path.is_file() else None,
        "app_response_log": pin(folder / "app_protocol" / "RX.jsonl")
        if (folder / "app_protocol" / "RX.jsonl").is_file() else None,
        "live_Blender_ready_receipt": pin(ready_asset) if native else None,
        "live_Blender_pid": native.get("pid"), "ordinary_GUI_mode": native.get("background") is False,
        "real_native_snapshots": before_after,
        "owned_child_job_empty": result.get("app_closed", {}).get("pids") == [],
        "geometry_unchanged": result.get("geometry_unchanged"),
        "controller_preflight_gate": result.get("fixture_gate"),
        "infrastructure_error": result.get("infrastructure_error"),
        "owned_gui_closed": result.get("GUI_closed", {}).get("status"),
        "thread_cumulative_reported_tokens": prior, "all_turns_reported_tokens": complete_tokens,
        "provider_fee": None, "receipt": pin(result_path),
    }


def stage(root, specs):
    path = root / "SEALED_ANSWERS.json"
    planned = [spec["neutral_slot"] for spec in specs]
    if not path.is_file():
        require(not root.is_dir(), f"stage exists without sealed denominator: {root}")
        return {"status": "unrun", "seal": None, "stop_reason": None, "slots": [], "unrun": planned}
    sealed = read(path)
    refs, unrun = sealed["slots"], sealed["unrun"]
    if sealed.get("stop_reason"):
        require(refs[-1]["slot"] == sealed["stop_reason"]["slot"], "controller consumed a slot after its stop")
    actual = [row["slot"] for row in refs]
    require(actual + unrun == planned, "stage differs from frozen prefix/suffix order")
    rows = [one_cell(root / spec["neutral_slot"], spec, ref) for spec, ref in zip(specs, refs)]
    ids = [row["thread_id"] for row in rows if row["model_requested"]]
    require(len(ids) == len(set(ids)), "Pro thread reused across independent cells")
    require(not any(row["infrastructure_error"] for row in rows[:-1]),
            "a later slot was consumed after an infrastructure failure")
    return {"status": sealed["status"], "seal": pin(path), "stop_reason": sealed.get("stop_reason"),
            "qualification_pass": sealed.get("qualification_pass"), "slots": rows, "unrun": unrun}


def exact_fixture_oracle(frozen):
    native = read(checked(frozen["native_readback"]))
    truth = read(checked(frozen["driver_truth"]))
    source = pin(checked(frozen["asset"]))
    require(truth["asset"]["sha256"] == source["sha256"], "fixture truth asset mismatch")
    pieces = native["objects"]
    focal = pieces[truth["focal"]]
    # All triangles have the same planar projected triangle. A pair has a
    # shared projected vertex, so its minimum is exactly the plane separation.
    match = frozenset(tuple(v[:2]) for v in focal["vertices_world"])
    separation = {}
    for name, item in pieces.items():
        rows = item["vertices_world"]
        require(item["visible"] and len(rows) == 3 and len(item["triangles"]) == 1
                and frozenset(tuple(v[:2]) for v in rows) == match
                and len({v[2] for v in rows}) == 1, "fixture not conjugate triangles in constant-z planes")
        if name != truth["focal"]:
            separation[name] = abs(Fraction(rows[0][2]) - Fraction(focal["vertices_world"][0][2]))
    best = min(separation.values())
    nearest = sorted(name for name, dist in separation.items() if dist == best)
    require(nearest == sorted(truth["nearest_all"]) and best == Fraction(truth["distance_fraction_m"])
            and best**2 == Fraction(truth["distance_squared_m"]), "independent saved Blender truth mismatch")
    return source, native, truth, best


def text_has_rounded_measurement(answer, expected_mm):
    unit_mm = {
        "mm": Decimal(1), "毫米": Decimal(1), "millimeter": Decimal(1), "millimeters": Decimal(1),
        "m": Decimal(1000), "米": Decimal(1000), "meter": Decimal(1000), "meters": Decimal(1000),
        "cm": Decimal(10), "厘米": Decimal(10), "centimeter": Decimal(10), "centimeters": Decimal(10),
    }
    pattern = r"(?<![\d.])(\d+(?:\.\d+)?)\s*(毫米|厘米|米|millimeters?|centimeters?|meters?|mm|cm|m)(?![a-z])"
    return any((Decimal(value) * unit_mm[unit.lower()]).quantize(Decimal("0.001")) == Decimal(expected_mm)
               for value, unit in re.findall(pattern, answer.replace("**", "").replace("`", ""), re.IGNORECASE))


def preflight_check(preflight, frozen):
    if preflight["seal"] is None:
        return {"state": "unrun"}
    asset, native, oracle, best = exact_fixture_oracle(frozen)
    rows = []
    for slot in preflight["slots"]:
        case = {"slot": slot["slot"], "arm": slot["arm"], "result_receipt": slot["receipt"],
                "current_fixture_sha256": asset["sha256"], "turn_proof": []}
        before = Path(slot["receipt"]["path"]).parent / "BEFORE.json"
        if slot["model_requested"]:
            actual = read(before)
            fresh = {name: row for name, row in actual["geometry"].items() if row["type"] == "MESH"}
            require(actual["pid"] == slot["live_Blender_pid"] and set(fresh) == set(native["geometry"])
                    and all(fresh[name][key] == value for name, row in native["geometry"].items()
                            for key, value in row.items()), "fresh preflight Blender geometry differs")
            require(all(actual[key] == native[key] for key in ("frame", "subframe", "scale")),
                    "fresh preflight frame or units differ")
        for t in slot["turns"]:
            candidates = []
            for call in t["tool_calls"]:
                facts = call.get("live_current_facts", {})
                witness = facts.get("best_known_evidence", [])
                match = (call["bound_ordinary_observation"] and call["returned_before_final"]
                         and call.get("live_result_kind") == "surface_nearest"
                         and call.get("live_result_status") == "complete"
                         and facts.get("focal", {}).get("name") == oracle["focal"]
                         and facts.get("unit") == "m"
                         and Fraction(facts["distance_m"]) == best
                         and sorted(r["name"] for r in facts["nearest_objects"]) == sorted(oracle["nearest_all"])
                         and facts["coverage"]["targets_excluding_focal"] == oracle["expected_other_objects"]
                         and facts["coverage"]["unresolved"] == 0
                         and len(witness) == len(oracle["nearest_all"])
                         and all(w.get("witness_status") == "measured" for w in witness))
                if match:
                    candidates.append({"wire": call["wire"], "trace_id": call["trace"]["trace_id"],
                                       "ordinary_process_pid": call["trace"]["pid"], "identity": call["identity"]})
            final = t["final_artifact"]
            answer = checked(final).read_text(encoding="utf8") if final else ""
            case["turn_proof"].append({
                "turn_id": t["turn_id"], "final_artifact": final, "matching_live_observations": candidates,
                "final_contains_all_winner_names": all(winner in answer for winner in oracle["nearest_all"]),
                "final_contains_correct_rounded_distance_and_unit": text_has_rounded_measurement(answer, oracle["rounded_mm"]),
            })
        rows.append(case)
    return {"state": "independently_checked", "fixture_asset": asset,
            "native_readback": frozen["native_readback"], "withheld_truth": frozen["driver_truth"],
            "checks": rows, "final_text_semantics_require_review": True}


def totals(stages):
    rows = [row for value in stages for row in value["slots"] if row["model_requested"]]
    known_tokens = [row["thread_cumulative_reported_tokens"] for row in rows
                    if row["thread_cumulative_reported_tokens"] is not None]
    spans = {
        key: {"sum_ns_when_observed": sum(row[key] for row in rows if row[key] is not None),
              "observed": sum(row[key] is not None for row in rows)}
        for key in ("startup_ns", "active_reply_wait_ns", "full_reply_wait_including_driver_ns",
                    "observed_prompt_to_end_ns", "cleanup_ns", "complete_slot_controller_elapsed_ns",
                    "closure_after_last_final_ns")
    }
    token_total = {key: sum(row[key] for row in known_tokens if row[key] is not None) for key in TOKEN_FIELDS}
    complete = sum(row["all_turns_reported_tokens"] for row in rows)
    return {"sessions_requested": len(rows), "turns_requested": sum(len(row["turns"]) for row in rows),
            "finals_received": sum(turn["final_ns"] is not None for row in rows for turn in row["turns"]),
            "scene_tool_calls": sum(row["scene_tools_attempted"] for row in rows),
            "bound_observations": sum(row["scene_tools_bound_observation"] for row in rows),
            "raw_role_mcp_approval_denials": sum(len(t["app_approval_denials_observed"])
                                                  for row in rows for t in row["turns"]),
            "time_by_scope": spans, "tokens_observed": token_total, "slots_with_any_usage": len(known_tokens),
            "slots_with_all_turns_usage": complete, "provider_fees": None}


def compare_pairs(formal, plan):
    by_slot = {row["slot"]: row for row in formal["slots"]}
    pairs = []
    for planned in plan["pairs"]:
        arms = {arm: by_slot.get(slot) for arm, slot in zip(planned["order"], planned["slots"])}
        a, b = (arms[arm]["active_reply_wait_ns"] if arms[arm] else None for arm in "AB")
        pairs.append({"pair": planned["pair"], "family": planned["family"], "order": planned["order"],
                      "slots": planned["slots"], "A_elapsed_ns": a, "B_elapsed_ns": b,
                      "B_relative_saving_before_quality_check": (a - b) / a if a and b is not None else None,
                      "same_quality_signal_requires_blind_score": True})
    return pairs


def run(baseline_only=False, preflight_only=False):
    planpath = OLD / "STUDY_PLAN.json"
    require(pin(planpath)["sha256"] == STUDY_SHA, "old frozen task plan changed")
    study = read(planpath)
    plan = study["consumer"]
    formal_specs = [dict(spec, asset_sha256=study["ordinary"]["families"][spec["family"]]["asset_sha256"])
                    for spec in plan["slots"]]
    original = stage(OLD / "consumer" / "attempt_001", formal_specs)
    original_totals = totals([original])
    require((original_totals["sessions_requested"], original_totals["turns_requested"],
             original_totals["finals_received"], original_totals["scene_tool_calls"]) == (8, 10, 10, 0),
            "original 002 denominator mismatch")
    require({key: original_totals["tokens_observed"][key] for key in (
        "inputTokens", "cachedInputTokens", "outputTokens", "reasoningOutputTokens")} == {
        "inputTokens": 194131, "cachedInputTokens": 149760, "outputTokens": 4423, "reasoningOutputTokens": 2696},
        "original 002 token totals mismatch")
    require(all(row["effective_runtime_policy_from_config_RX"]["outcome"] == "pass" for row in original["slots"]),
            "old isolation policy evidence differs")
    require(sum(len(turn["router_disabled_events"]) for row in original["slots"] for turn in row["turns"]) == 15,
            "original 002 router failure total mismatch")
    result = {"old_002": original, "old_002_totals": original_totals,
              "old_study_plan": pin(planpath), "score_opened_by_this_audit": False}
    if baseline_only:
        return result
    fixture_freeze = R1 / "fixture" / "FREEZE.json"
    fixture = read(fixture_freeze) if fixture_freeze.is_file() else None
    public = read(checked(fixture["public_spec"])) if fixture else {}
    preflight_specs = [{"neutral_slot": f"p{number:02d}", "arm": arm, "pair": 0,
                        "family": "preflight", "initial_prompt": public.get("prompt"),
                        "asset_sha256": fixture["asset"]["sha256"] if fixture else None}
                       for number, arm in enumerate("AB", 1)]
    preflight = stage(R1 / "runtime" / "preflight_001", preflight_specs)
    geometry = preflight_check(preflight, fixture)
    if preflight_only:
        result.update(preflight=preflight, preflight_totals=totals([preflight]), preflight_source_geometry=geometry)
        return result
    formal = stage(R1 / "runtime" / "formal_001", formal_specs)
    denials = [row for row in preflight["slots"] if any(
        t["app_approval_denials_observed"] for t in row["turns"])]
    if denials:
        require(preflight["slots"][-1]["slot"] == denials[0]["slot"] and not formal["slots"]
                and preflight["qualification_pass"] is not True,
                "new slot attempted after deterministic preflight approval denial")
        result["pro_route_finding"] = {"kind": "blocked_by_effective_never_approval_gate",
                                      "source": "raw completed app MCP events, contemporaneous relay count",
                                      "stop_slot": denials[0]["slot"],
                                      "app_event_count": sum(len(t["app_approval_denials_observed"])
                                                             for t in denials[0]["turns"]),
                                      "relay_business_count": denials[0]["scene_tools_attempted"]}
    if formal["slots"]:
        require(preflight["qualification_pass"] is True and len(preflight["slots"]) == 2
                and all(row["status"] == "pass" for row in preflight["slots"]),
                "formal attempts bypassed both-live-arm qualification")
    all_rows = [row for group in (original, preflight, formal) for row in group["slots"] if row["model_requested"]]
    require(len({row["thread_id"] for row in all_rows}) == len(all_rows), "cross-stage Pro thread reuse")
    result.update(preflight=preflight, preflight_totals=totals([preflight]),
                  preflight_source_geometry=geometry,
                  formal=formal, formal_totals=totals([formal]), formal_pairs=compare_pairs(formal, plan),
                  accumulated_totals=totals([original, preflight, formal]))
    return result


def save(output, result):
    output = output.resolve()
    require(output.is_relative_to(R1.resolve()), "evidence writes must stay in the R1 raw directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(result, handle, ensure_ascii=False, allow_nan=False, indent=2)
        handle.write("\n")
    return pin(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--baseline-only", action="store_true")
    mode.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(save(args.output, run(args.baseline_only, args.preflight_only))))

