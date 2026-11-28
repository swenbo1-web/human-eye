"""Reconcile sealed PFA invocation order, evidence transport, clocks and cost."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-FIRST-ANSWER-001")
COMMON = {"get_scene_info", "get_object_info", "human_eye_scene_observe"}
SHORT = "human_eye_surface_nearest"
OBSERVE = "human_eye_scene_observe"
SOURCE = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
WHEEL = "308dd624cb4916b28bbe2decae87ac0a80d05dfad793da5afecebc65ac698964"
SCHEDULE = ("X1 AB", "Y1 BA", "X2 BA", "Y2 AB", "X3 BA", "Y3 AB", "X4 AB", "Y4 BA", "C1 AB", "C2 BA")
TOKENS = ("totalTokens", "inputTokens", "cachedInputTokens", "cacheWriteInputTokens",
          "outputTokens", "reasoningOutputTokens")
spec = importlib.util.spec_from_file_location(
    "_pfa_prior_audit", HERE.parents[1] / "m6_r3_nearest_answer_002_r1/audit/recompute.py"
)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
read, lines, pin, checked, require = prior.read, prior.lines, prior.pin, prior.checked, prior.require
spec = importlib.util.spec_from_file_location(
    "_pfa_r2_audit", HERE.parents[1] / "m6_r3_nearest_answer_002_r2/audit/recompute.py"
)
r2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r2)


def expected_tools(arm):
    return COMMON if arm == "A" else COMMON | {SHORT}


def expected_schedule(phase):
    if phase == "preflight":
        return [("p01", "A"), ("p02", "B")]
    return [(f"s{index:02}", f"{case} {arm}") for index, (case, arm) in enumerate(
        ((case, arm) for case, order in (row.split() for row in SCHEDULE) for arm in order), 1
    )]


def rx_events(folder):
    raw = folder / "app_protocol/RX.jsonl"
    timeline = folder / "app_protocol/RX_TIMES.jsonl"
    if not raw.is_file():
        require(not timeline.is_file(), "clock file without app bytes")
        return []
    data = raw.read_bytes()
    offset, previous, events = 0, 0, []
    for stamp in lines(timeline):
        start, length, at = stamp["offset"], stamp["bytes"], stamp["at_ns"]
        require(start == offset and at >= previous and length > 0, "app RX clock/offset order")
        event = json.loads(data[start:start+length])
        events.append((at, event))
        previous, offset = at, start + length
    require(offset == len(data), "app RX bytes have no clock index")
    return events


def phase_replies(tx, rx):
    by_id = {row["id"]: row["result"] for _, row in rx if "id" in row and "result" in row}
    response = {}
    for row in tx:
        if "method" in row and row.get("id") in by_id:
            response.setdefault(row["method"], []).append(by_id[row["id"]])
    return response


def policy_check(folder, arm, tx, rx, catalogs):
    replies = phase_replies(tx, rx)
    old_tools = prior.TOOLS
    try:
        prior.TOOLS = expected_tools(arm)
        result = prior.isolation_policy(folder, [row for _, row in rx], host_enabled=True)
    finally:
        prior.TOOLS = old_tools
    if "checks" in result:
        checks = result["checks"]
        checks["exact_allowed_read_only_tools_no_resources"] = checks.pop("exact_three_read_only_tools_no_resources")
    configs = replies.get("config/read", [])
    if not configs:
        return {"observed": False}
    config = configs[-1]["config"]
    current = config["mcp_servers"]["current_scene"]
    names = expected_tools(arm)
    matching = (set(current["enabled_tools"]) == names
                and {name: tool["approval_mode"] for name, tool in current["tools"].items()}
                == {name: "approve" for name in names}
                and all(name == "current_scene" or not server.get("enabled", True)
                        for name, server in config["mcp_servers"].items()))
    identity = replies.get("account/read", [])
    prose = folder / "VISIBLE_CATALOG.json"
    catalog_exact = prose.is_file() and read(prose) == catalogs[arm]
    return {"observed": True, "approved_exact_readonly_tools": matching,
            "old_isolation_checks": result, "frozen_visible_catalog": catalog_exact,
            "provider_reports_pro": any((row.get("account") or {}).get("planType") == "pro" for row in identity)}


def source_processes(folder):
    processes = []
    for link in sorted(folder.glob("scene_link_*")):
        startup = link / "SPAWN.json"
        if not startup.is_file():
            continue
        started = read(startup)
        config = checked(started["config"], link / "service.json")
        receiver = read(config)
        require(receiver["expected_identity"]["source_sha256"] == SOURCE, "ordinary request source changed")
        handshakes = []
        for path in sorted(link.glob("rpc_*/IDENTITY.json")):
            identity = read(path)
            require(identity["source_sha256"] == SOURCE and identity["production_mode"] is True
                    and identity["distribution_version"] == "9.7.2+k049final", "wrong running distribution")
            handshakes.append(pin(path))
        closing = link / "CLOSE.json"
        closure = read(closing) if closing.is_file() else None
        if closure:
            require(closure["service_process"] == started["pid"], "ordinary receiver closure PID mismatch")
        processes.append({"link": link.name, "pid": started["pid"], "started": pin(startup), "config": pin(config),
                          "handshakes": handshakes, "close_receipt": pin(closing) if closure else None,
                          "ordinary_exit_0_unforced": closure["service_exit_code"] == 0 and not closure["forced"]
                          if closure is not None else None})
    return processes


def finite_tool_calls(folder, arm):
    calls = []
    for link in sorted(folder.glob("scene_link_*")):
        audit = lines(link / "AUDIT.jsonl")
        startup = link / "SPAWN.json"
        ordinary_launcher_pid = read(startup)["pid"] if startup.is_file() else None
        for path in sorted(link.glob("rpc_*/TIMING.json")):
            time = read(path)
            if time["method"] != "tools/call":
                continue
            files = path.parent
            tx = read(files / "RELAY_TX.bin")
            rx = prior.read_packet(files / "RELAY_RX.bin")
            tool, args = tx["params"]["name"], tx["params"].get("arguments", {})
            received, sent = time["monotonic_received_ns"], time["monotonic_sent_ns"]
            require(received <= time["monotonic_before_write_ns"] <= sent and
                    (not rx or tx["id"] == rx.get("id")), "relay request ID or clock order")
            require(tool in expected_tools(arm), "foreign scene request")
            out, incoming = files / "ORDINARY_TX.bin", files / "ORDINARY_RX.bin"
            validation = files / "ALIAS_VALIDATION.json"
            alias_validation = read(validation) if validation.is_file() else None
            returned = {}
            trace = body = ordinary_elapsed = None
            if out.is_file():
                ordinary = read(out)
                returned = prior.read_packet(incoming)
                target = ordinary["params"].get("arguments", {})
                require(ordinary["id"] == tx["id"] and
                        (not returned or returned.get("id") == tx["id"]) and
                        ordinary["params"]["name"] == OBSERVE, "ordinary request mapping or ID mismatch")
                if tool == SHORT:
                    v = alias_validation
                    require(v["valid"] and target == {"query": v["query"], "include_image": False,
                            "session_id": "current-scene"}
                            and v["query"] == {"mode": "surface_nearest", "objects": [args["target"]]},
                            "short mapping is not the installed name/ID query")
                else:
                    bound = files / "SESSION_BINDING.json"
                    expected = {**args, "session_id": "current-scene"} if bound.is_file() else args
                    require(target == expected, "unplanned common argument rewrite")
                t = time["ordinary"]
                if t and t["reply_complete_ns"] is not None:
                    require(received <= t["first_write_ns"] <= t["reply_complete_ns"] <= sent, "ordinary wire clock")
                    ordinary_elapsed = t["reply_complete_ns"] - t["first_write_ns"]
                source_trace = [row for row in audit if row.get("event") == "request_trace"
                                and str(row["trace"]["annotations"].get("mcp_request_id")) == str(tx["id"])]
                if source_trace:
                    require(len(source_trace) == 1 and source_trace[0]["identity_check"]["compatible"] is True
                            and source_trace[0]["identity_check"]["actual"]["source_sha256"] == SOURCE,
                            "unbound ordinary runtime trace")
                    trace = prior.trace_for_call(audit, tx["id"])
                    body = prior.response_body(returned)
            public = prior.response_body(rx)
            measured = False
            if public and public.get("result_kind") == "surface_nearest":
                require(body and trace and public["trace_id"] == trace["trace_id"] == body["trace_id"]
                        and body["binding"]["runtime_source_sha256"] == SOURCE, "unproven measurement")
                measured = True
            native = files / "BLENDER_RX.bin"
            errors = r2.packet_errors(returned) + r2.packet_errors(rx)
            invalid = ((alias_validation is not None and alias_validation["valid"] is False)
                       or (returned.get("error") or {}).get("code") == -32602
                       or any(r2.INVALID.search(error) for error in errors))
            call = {"tool": tool, "request_id": tx["id"], "input_arguments": args, "received_ns": received,
                    "sent_ns": sent, "ordinary_request": out.is_file(), "native_request": (files/"BLENDER_TX.bin").is_file(),
                    "native_read_success": native.is_file() and read(native).get("status") == "success",
                    "surface_measurement_bound": measured, "measurement_status": public.get("status") if measured else None,
                    "error": not rx or "error" in rx or (rx.get("result") or {}).get("isError") is True,
                    "parameter_rejection": invalid, "tool_error_messages": errors,
                    "ordinary_wall_ns": ordinary_elapsed, "trace": trace, "link": link.name,
                    "ordinary_launcher_pid": ordinary_launcher_pid,
                    "wire": {leaf: pin(files / leaf) for leaf in
                        ("RELAY_TX.bin", "RELAY_RX.bin", "ORDINARY_TX.bin", "ORDINARY_RX.bin", "BLENDER_TX.bin",
                         "BLENDER_RX.bin", "TIMING.json", "ALIAS_VALIDATION.json", "SESSION_BINDING.json")
                        if (files / leaf).is_file()}}
            calls.append(call)
        active = {call["trace"]["pid"] for call in calls if call["link"] == link.name and call["trace"]}
        require(len(active) <= 1, "one ordinary stdio link reported multiple actual service PIDs")
    return sorted(calls, key=lambda r: r["received_ns"])


def account_tools(rx, thread, turn, arm):
    rows = {}
    for at, event in rx:
        method, params = event.get("method"), event.get("params") or {}
        if (method not in ("item/started", "item/completed") or params.get("turnId") != turn
                or params.get("threadId") != thread):
            continue
        item = params["item"]
        require(item["type"] not in {"commandExecution", "fileChange", "webSearch", "collabAgentToolCall", "imageView"},
                "unexpected user-level side capability")
        if item["type"] != "mcpToolCall":
            continue
        require(item["server"] == "current_scene" and item["tool"] in expected_tools(arm), "foreign app tool")
        row = rows.setdefault(item["id"], {"name": item["tool"], "arguments": item.get("arguments")})
        row["started_ns" if method.endswith("/started") else "completed_ns"] = at
        if method.endswith("/completed"):
            row.update(application_status=item.get("status"), application_error=item.get("error"))
    return rows


def app_turn(folder, result, case, spec, tx, rx, turn_row, calls):
    requests = [x for x in tx if x.get("method") == "turn/start"]
    thread, turn = result["thread_id"], turn_row["turn_id"]
    request, = requests
    prompt = {"threadId": thread, "input": [{"type": "text", "text": case["prompt"], "text_elements": []}],
              "model": spec["model"], "effort": spec["effort"]}
    require(request["params"] == prompt and read(folder / "turn_1/PROMPT.json") == prompt,
            "wire did not deliver the one frozen prompt")
    require(request["id"] == turn_row["request_id"], "turn transaction mismatch")
    submitted = [(at, row) for at, row in rx if row.get("id") == request["id"] and "result" in row]
    if turn is not None:
        require(len(submitted) == 1 and submitted[0][1]["result"]["turn"]["id"] == turn,
                "app submission does not bind the recorded turn")
    start, final = turn_row["posted_ns"], turn_row["final_ns"]
    end = turn_row.get("turn_terminal_ns")
    terminal = [(at, row["params"]["turn"]["status"]) for at, row in rx if row.get("method") == "turn/completed"
                and row["params"]["threadId"] == thread and row["params"]["turn"]["id"] == turn]
    if end:
        require(len(terminal) == 1 and terminal[0][0] == end and start <= end, "terminal clock mismatch")
    if final is not None:
        saved = turn_row["final"]
        final_file = checked(saved["artifact"], folder/"turn_1/FINAL.txt")
        finals = [(at, row["params"]["item"]) for at, row in rx if row.get("method") == "item/completed"
                  and row["params"].get("turnId") == turn and row["params"].get("threadId") == thread
                  and row["params"]["item"]["id"] == saved["item_id"]]
        require(len(finals) == 1 and finals[0][1]["type"] == "agentMessage"
                and finals[0][1]["text"].encode("utf-8") == final_file.read_bytes()
                and start <= finals[0][0] <= final <= end and turn_row["wall_ns"] == final - start,
                "final text or answer clock mismatch")
        require(final == (finals[0][0] if saved["phase"] == "final_answer" else end), "final clock rule mismatch")
    usage = prior.usage_for_turn([row for _, row in rx], thread, turn) if turn else None
    reported = turn_row.get("token_usage_notifications", [])
    if usage:
        require(reported and all(reported[-1]["tokenUsage"]["total"].get(k) == v for k, v in usage.items()),
                "controller token usage inconsistent with app-server")
    cutoff = end or turn_row.get("controller_end_ns")
    require(all(start <= row["received_ns"] <= cutoff for row in calls), "relay call outside the one turn")
    wait = prior.relay_wall_union(calls, start, final)
    app_items = account_tools(rx, thread, turn, spec["arm"])
    for call in calls:
        call["matched_app_item_ids"] = [key for key, row in app_items.items()
                                       if row["name"] == call["tool"] and row["arguments"] == call["input_arguments"]
                                       and row.get("started_ns") is not None and row.get("completed_ns") is not None
                                       and row["started_ns"] <= call["received_ns"] <= call["sent_ns"]
                                       <= row["completed_ns"]]
    deadline = read(folder / "FIRST_PROMPT_MARK.json")
    require(deadline["clock"] == "perf_counter_ns" and 0 < deadline["deadline_ns"] - deadline["before_submit_ns"]
            <= spec["session_seconds"] * 10**9 and deadline["before_submit_ns"] <= start, "client deadline changed")
    return {"turn_id": turn, "posted_ns": start, "final_ns": final, "terminal_ns": end,
            "terminal_status": terminal[0][1] if terminal else None, "prompt_exact": True,
            "prompt_to_final_ns": final-start if final is not None else None,
            "prompt_to_terminal_or_failure_ns": cutoff-start,
            "relay_wait_to_final_union_ns": wait, "remaining_wait_ns": final-start-wait if wait is not None else None,
            "usage": usage, "app_tool_items": app_items,
            "approval_denials": len(prior.actual_approval_denials([row for _, row in rx], thread, turn))}


def cleanup(folder, row, processes):
    app, gui = row.get("app_closed"), row.get("GUI_closed")
    native = folder / "native/TERMINAL_OWNERSHIP.json"
    if gui is not None:
        require(native.is_file() and read(native)["pid"] == gui["pid"], "missing owned GUI terminal receipt")
    app_clean = (app["pids"] == [] and app["exit_code"] == 0 and app["readers_joined"] and not app["forced"]
                 if app is not None else None)
    gui_clean = (gui["status"] == "pass" and gui["process_reaped"] and gui["source_unchanged"]
                 and gui["owned_copy_unchanged"] and gui["released_port"]["any_listener"] is False
                 and gui["forced"] is None if gui is not None else None)
    return {"app_and_owned_job": {"observed": app is not None, "clean": app_clean, "receipt": app},
            "Blender_and_private_port": {"observed": gui is not None, "clean": gui_clean,
                                         "terminal_receipt": pin(native) if native.is_file() else None},
            "ordinary_services": processes}


def native_binding(folder, case, processes):
    ready_path = folder / "native/READY.json"
    owner_path = folder / "native/OWNERSHIP.json"
    before_path, after_path = folder / "BEFORE.json", folder / "AFTER.json"
    if not all(path.is_file() for path in (ready_path, owner_path, before_path)):
        return None
    ready, owner, before = [read(path) for path in (ready_path, owner_path, before_path)]
    endpoint = owner["port_ownership"]
    require(ready["background"] is False and ready["pid"] == before["pid"] == endpoint["expected_pid"]
            and ready["host"] == endpoint["host"] == "127.0.0.1"
            and ready["port"] == endpoint["port"] and endpoint["owned_listener"],
            "wrong native runtime or private TCP binding")
    for key in ("frame", "subframe", "scale"):
        require(key not in case or case[key] == before[key], "native frame or scale diverged")
    for proc in processes:
        receiver = read(checked(proc["config"]))["blender"]
        require(receiver["host"] == ready["host"] and receiver["port"] == ready["port"],
                "ordinary stdio uses a different private Blender")
    after = read(after_path) if after_path.is_file() else None
    fields = ("geometry", "pid", "scene", "layer", "frame", "subframe", "scale", "asset")
    return {"before": pin(before_path), "after": pin(after_path) if after is not None else None,
            "live_PID": ready["pid"], "owned_loopback": pin(owner_path), "ready": pin(ready_path),
            "unchanged_fields": all(before[key] == after[key] for key in fields) if after is not None else None}


def cell(folder, spec, case, ref, scope, catalogs):
    result_path = checked(ref["result"], folder / "RESULT.json")
    row = read(result_path)
    require(row["slot"] == spec["slot"] == ref["slot"] and row["case_id"] == case["case_id"]
            and row["family"] == case["family"] and row["status"] == ref["status"], "raw slot diverges")
    tx = lines(folder/"app_protocol/TX.jsonl")
    rx = rx_events(folder)
    requested = sum(item.get("method") == "turn/start" for item in tx)
    require(requested <= 1 and len(row["turns"]) <= requested <= ref["turn_requests"] == row["science_invocations"] <= 1,
            "unexpected repeat or omitted prompt")
    process = source_processes(folder)
    calls = finite_tool_calls(folder, spec["arm"])
    counter_path = folder / "call_counter.txt"
    counter = int(counter_path.read_text(encoding="ascii")) if counter_path.is_file() else 0
    require(sum(call["ordinary_request"] or call["native_request"] for call in calls) <= counter <= scope["tool_limit"],
            "actual forwarding exceeded its shared lane budget")
    turn = (app_turn(folder, row, case, {**scope, **spec}, tx, rx, row["turns"][0], calls)
            if row["turns"] else {})
    policy = policy_check(folder, spec["arm"], tx, rx, catalogs)
    if requested:
        require(policy["observed"] and policy["approved_exact_readonly_tools"]
                and policy["old_isolation_checks"]["outcome"] == "pass"
                and policy["frozen_visible_catalog"] and policy["provider_reports_pro"],
                "actual app scope drifted from the frozen trial")
        require(any(p["handshakes"] for p in process), "no official initialized runtime")
        asset = pin(folder / "native/input.blend")
        require(asset["sha256"] == case["asset"]["sha256"] and asset["bytes"] == case["asset"]["bytes"],
                "actual Blender asset differs from assigned source")
    else:
        asset = None
    start, finish = row["began_ns"], row["ended_ns"]
    posted, final, ready = turn.get("posted_ns"), turn.get("final_ns"), row.get("ready_ns")
    native = native_binding(folder, case, process)
    if row.get("geometry_unchanged"):
        require(native and native["unchanged_fields"], "independent same-scene after read differs")
    return {"slot": spec["slot"], "case_id": case["case_id"], "family": case["family"], "arm": spec["arm"],
            "status": row["status"], "result": pin(result_path), "thread_id": row["thread_id"],
            "actual_wire_prompt_delivered": requested > 0, "controller_science_invocation": row["science_invocations"],
            "asset": asset, "native_binding": native, "policy": policy, "cleanup": cleanup(folder, row, process),
            "actual_geometry_unchanged": row.get("geometry_unchanged"),
            "actual_calls": calls, "budget_counter": counter,
            "counter_receipt": pin(counter_path) if counter_path.is_file() else None,
            "turn": turn, "began_ns": start, "ended_ns": finish,
            "slot_wall_ns": finish-start, "slot_to_ready_ns": ready-start if ready else None,
            "slot_to_prompt_ns": posted-start if posted else None,
            "final_to_close_ns": finish-final if final else None, "provider_fees": None}

def stage(folder, phase, catalogs, scope):
    seal_path = folder / "SEALED_ANSWERS.json"
    freeze_path = folder / "FREEZE.json"
    seal, freeze = read(seal_path), read(freeze_path)
    trial_path = checked(freeze["trial"])
    gate_path = checked(freeze["gate"])
    gate = read(gate_path)
    require(gate["status"] == "pass" and gate["phase"] == phase
            and checked(gate["trial"]) == trial_path, "host invocation not bound to its frozen release")
    trial = read(trial_path)
    plan = trial["slots"]
    actual = [(row["slot"], row["arm"] if phase == "preflight" else f'{row["case_id"]} {row["arm"]}')
              for row in plan]
    require(actual == expected_schedule(phase) and freeze["slots"] == plan, "fixed schedule changed")
    checked(freeze["scope"], ROOT/"SCOPE.json")
    checked(freeze["installed"], Path(scope["official_049"]["path"]))
    require(all(freeze[key] == scope[key] == trial[key] for key in
                ("model", "effort", "session_seconds", "tool_limit")), "model or trial budget changed")
    refs, unrun = seal["slots"], seal["unrun"]
    require([row["slot"] for row in refs] + unrun == [row[0] for row in actual], "slot prefix/suffix differs")
    require(not seal["scores_accessed"], "scores were open during execution")
    require(not seal.get("stop_reason") or (refs and seal["stop_reason"]["slot"] == refs[-1]["slot"]),
            "a slot was used after a stop")
    cases = {row["case_id"]: row for row in trial["cases"]}
    rows = [cell(folder / row["slot"], row, cases[row["case_id"]], ref, scope, catalogs)
            for row, ref in zip(plan, refs)]
    require(all(left["ended_ns"] <= right["began_ns"] for left, right in zip(rows, rows[1:])),
            "slot time order is not serial")
    require(seal["model_turn_requests"] == sum(row["controller_science_invocation"] for row in rows),
            "turn count disagree with original seal")
    if any(row["actual_wire_prompt_delivered"] for row in rows):
        for key in ("source", "relay", "cli", "R2_driver", "R1_driver", "qualification"):
            checked(freeze[key])
    return {"name": folder.name, "phase": phase, "original_status": seal["status"],
            "seal": pin(seal_path), "frozen_plan": pin(trial_path), "freeze": pin(freeze_path), "gate": pin(gate_path),
            "rows": rows, "unrun": unrun, "stop_reason": seal["stop_reason"],
            "wall_span_from_first_setup_to_last_close_ns": rows[-1]["ended_ns"] - rows[0]["began_ns"]
            if rows else None}


def totals(rows):
    delivered = [row for row in rows if row["actual_wire_prompt_delivered"]]
    finals = [row for row in delivered if row["turn"].get("final_ns") is not None]
    calls = [call for row in rows for call in row["actual_calls"]]
    with_tokens = [row["turn"]["usage"] for row in delivered if row["turn"].get("usage")]
    values = [("all_slot_wall", [row["slot_wall_ns"] for row in rows]),
              ("setup_until_ready", [row["slot_to_ready_ns"] for row in delivered]),
              ("setup_until_prompt", [row["slot_to_prompt_ns"] for row in delivered]),
              ("prompt_to_final", [row["turn"]["prompt_to_final_ns"] for row in finals]),
              ("prompt_to_terminal_or_failure", [row["turn"].get("prompt_to_terminal_or_failure_ns") for row in delivered]),
              ("final_to_slot_close", [row["final_to_close_ns"] for row in finals]),
              ("relay_wait_union_until_final", [row["turn"]["relay_wait_to_final_union_ns"] for row in finals]),
              ("final_wait_outside_relay", [row["turn"]["remaining_wait_ns"] for row in finals])]
    call_spans = {"ordinary_wire": [call["ordinary_wall_ns"] for call in calls]}
    traces = {call["trace"]["trace_id"]: call["trace"] for call in calls if call["trace"]}
    for key in ("solver_wrapper_elapsed_ns", "host_capture_elapsed_ns"):
        call_spans[key] = [trace[key] for trace in traces.values()]
    visible = [(row, call) for row in finals for call in row["actual_calls"]
               if call["surface_measurement_bound"] and call["sent_ns"] <= row["turn"]["final_ns"]]
    return {"slots_with_receipt": len(rows), "delivered_once_on_wire": len(delivered),
            "finals_with_raw_text_and_clock": len(finals),
            "successful_transport": sum(row["status"] == "pass" for row in delivered),
            "setup_or_submission_failure_without_wire_prompt": len(rows)-len(delivered),
            "raw_app_tool_items": sum(len(row["turn"].get("app_tool_items", {})) for row in rows),
            "raw_app_approval_denials": sum(row["turn"].get("approval_denials", 0) for row in rows),
            "relay_business_calls": len(calls), "short_alias_calls": sum(call["tool"] == SHORT for call in calls),
            "ordinary_calls": sum(call["ordinary_request"] for call in calls),
            "native_calls": sum(call["native_request"] for call in calls),
            "tool_error_replies": sum(call["error"] for call in calls),
            "parameter_rejections_from_relay_or_ordinary": sum(call["parameter_rejection"] for call in calls),
            "bound_nearest_replies_before_final": len(visible),
            "app_jobs_reaped_cleanly": sum(row["cleanup"]["app_and_owned_job"]["clean"] is True for row in rows),
            "GUI_reaped_cleanly": sum(row["cleanup"]["Blender_and_private_port"]["clean"] is True for row in rows),
            "scope_and_source_unchanged": sum(row["actual_geometry_unchanged"] is True for row in rows),
            "ns": {key: {"sum": sum(v for v in vals if v is not None),
                         "observed_slots": sum(v is not None for v in vals)} for key, vals in values},
            "call_spans_ns": {key: {"sum": sum(v for v in vals if v is not None),
                                    "spans_observed": sum(v is not None for v in vals)}
                              for key, vals in call_spans.items()},
            "usage": {field: {"total": sum(row[field] for row in with_tokens if row[field] is not None),
                              "observed_slots": sum(row[field] is not None for row in with_tokens)} for field in TOKENS},
            "provider_fee": None}


def qualification(qual_path, scope):
    manifest = read(qual_path)
    require(manifest["status"] == "pass" and manifest["model_turns"] == 0 and manifest["blender_started"] == 0,
            "actual installed catalog not qualified")
    checked(manifest["installed"], Path(scope["official_049"]["path"]))
    catalogs = read(checked(manifest["catalogs"]))
    require(set(catalogs["A"]) == COMMON and set(catalogs["B"]) == COMMON | {SHORT}
            and all(catalogs["A"][name] == catalogs["B"][name] for name in COMMON),
            "catalog differs beyond the allowed alias")
    reports = {}
    for arm, ref in manifest["variants"].items():
        path = checked(ref)
        rx, tx = rx_events(path.parent), lines(path.parent/"app_protocol/TX.jsonl")
        require(not any(row.get("method") == "turn/start" for row in tx), "model turn consumed in qualification")
        raw = read(path)
        process = source_processes(path.parent)
        require(any(row["handshakes"] for row in process), "no actual ordinary initialized")
        reports[arm] = {"receipt": pin(path), "policy": policy_check(path.parent, arm, tx, rx, catalogs),
                        "closure": raw["cleanup"], "ordinary_processes": process}
    return catalogs, {"result": pin(qual_path), "reports": reports}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", type=Path, required=True, action="append", help="Each sealed attempt in order")
    parser.add_argument("--formal", type=Path, help="Formal generation path. It is read only once its seal exists.")
    parser.add_argument("--qualification", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    scope_path = ROOT / "SCOPE.json"
    scope = read(scope_path)
    require(scope["source_sha256_both_arms"] == SOURCE and scope["wheel_sha256_both_arms"] == WHEEL,
            "official pin differs")
    wheel = read(checked(scope["official_049"]))["wheel"]
    require(wheel["sha256"] == WHEEL, "installed pin refers to another wheel")
    checked(wheel)
    catalogs, zero_model_report = qualification(args.qualification, scope)
    preflights = [stage(path, "preflight", catalogs, scope) for path in args.preflight]
    formal = stage(args.formal, "formal", catalogs, scope) if args.formal else None
    attempts = [*preflights, *([formal] if formal else [])]
    seen = set()
    for phase in attempts:
        for row in phase["rows"]:
            track = row["thread_id"]
            if track is not None:
                require(track not in seen, "one app thread was reused across independent slots")
                seen.add(track)
        phase["cost"] = totals(phase["rows"])
        phase["by_arm"] = {arm: totals([row for row in phase["rows"] if row["arm"] == arm]) for arm in "AB"}
    if formal is not None:
        require(all(row["actual_wire_prompt_delivered"] and row["status"] == "pass"
                    for row in preflights[-1]["rows"]) and len(preflights[-1]["rows"]) == 2
                and not preflights[-1]["unrun"], "formal preceded both actual preflights")
    result = {"scope": pin(scope_path), "wheel": wheel, "catalog_qualification": zero_model_report,
              "preflights": preflights, "formal": formal,
              "formal_not_evaluated": 20 if formal is None else len(formal["unrun"]),
              "cumulative_this_study": totals([row for phase in attempts for row in phase["rows"]]),
              "paired_finals_are_not_graded_here": True}
    with args.out.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps(pin(args.out)))


if __name__ == "__main__":
    main()

