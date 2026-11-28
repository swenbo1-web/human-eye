"""Independently unpack the sealed client and production relay protocol."""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-GUIDANCE-003")
DIRS = ("client_tx", "service_tx", "service_rx", "client_rx")
OBSERVE = "human_eye_scene_observe"
ALIAS = "human_eye_surface_nearest"
READS = {OBSERVE, ALIAS, "human_eye_connection_status", "human_eye_arm_twist_observe"}
WRITES = {"human_eye_transform", "human_eye_clearance_segment"}
SEQUENCE = (("X1", "AB"), ("B02_007", "BA"), ("X3", "BA"), ("B02_018", "AB"), ("X1_pair", "AB"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


pfa = load("_guidance_pfa_audit", VERIFY / "m6_plugin_first_answer_001/audit/recompute.py")
pfa_folder = VERIFY / "m6_plugin_first_answer_001"
load("study", pfa_folder / "study.py")
old = load("_guidance_old_timing", pfa_folder / "reconstruct.py")
pin, read, require, checked, lines = pfa.pin, pfa.read, pfa.require, pfa.checked, pfa.lines


def save(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(record, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    return pin(path)


def references(directory, clock):
    return {direction: pin(directory / (direction.upper() + ".bin")) for direction in DIRS} | {"clock": pin(clock)}


def read_relay(clock):
    directory = clock.parent
    payloads = {name: (directory / (name.upper() + ".bin")).read_bytes() for name in DIRS}
    offsets = dict.fromkeys(DIRS, 0)
    streams = {name: [] for name in DIRS}
    for row in lines(clock):
        name = row["direction"]
        offset, size = offsets[name], row["nbytes"]
        at, previous = row["at_ns"], streams[name]
        require(row["offset"] == offset and size > 0 and row["sequence"] == len(previous)+1
                and (not previous or previous[-1]["at_ns"] <= at), "archive clock is not contiguous")
        chunk = payloads[name][offset:offset+size]
        require(len(chunk) == size, "archived range beyond original bytes")
        data = json.loads(chunk)
        # Retain both representations so unchanged business is exact bytes.
        previous.append({**row, "data": data, "raw": chunk})
        offsets[name] += size
    require(all(offsets[key] == len(payloads[key]) for key in DIRS), "archive contains unclocked bytes")
    return streams, references(directory, clock)


def results_by_request(archive):
    result = {}
    for row in archive:
        oid = row["data"].get("id")
        if oid is not None:
            require(oid not in result, "duplicate JSON-RPC id on private stream")
            result[oid] = row
    return result


def attest(body, oid, audit, source):
    trace_id = body.get("trace_id") if body else None
    traces = [row for row in audit if row.get("event") == "request_trace"
              and row["trace"].get("annotations", {}).get("mcp_request_id") == oid
              and (not trace_id or row["trace"]["trace_id"] == trace_id)]
    if len(traces) != 1:
        return None
    event = traces[0]
    tr = event["trace"]
    require(event["identity_check"]["compatible"] and event["identity_check"]["actual"]["source_sha256"] == source
            and event["pid"] == tr["pid"], "ordinary trace has wrong installed identity")
    observed = [row for row in audit if row.get("event") == "observe" and row.get("request_id") == tr["request_id"]]
    return {"trace_id": tr["trace_id"], "request_id": tr["request_id"], "pid": tr["pid"], "operation": tr["operation"],
            "duration_ns": tr.get("duration_ns"), "spans": tr.get("spans", []), "correlation": tr["correlation"],
            "work": observed[0].get("task_work") if len(observed) == 1 else None,
            "scene_revision": observed[0].get("scene_revision") if len(observed) == 1 else None}


def changes_only_description(original, client, hint):
    want = deepcopy(original)
    tool, = [tool for tool in want["result"]["tools"] if tool["name"] == OBSERVE]
    tool["description"] = hint + tool["description"]
    require(want == client, "relay modified more than fixed description")


def production_calls(folder, arm, scope):
    clocks = sorted(folder.glob("relay/relay_*/CLOCKS.jsonl"))
    audit_path = folder / "AUDIT.jsonl"
    audit = lines(audit_path)
    source = scope["candidate_source_sha256"]
    constructors = {row["pid"] for row in audit if row.get("event") == "request_trace"
                    and row["trace"]["operation"] == "startup.service_construct"
                    and row["identity_check"]["compatible"] is True
                    and row["identity_check"]["actual"]["source_sha256"] == source
                    and row["runtime_identity"]["build_id"] == "sha256:"+source}
    calls, closure = [], []
    for clock in clocks:
        streams, refs = read_relay(clock)
        require(all(not r.get("modified", False) for d in DIRS if d != "client_rx" for r in streams[d]),
                "unexpected mutation marker")
        tx, tx2 = streams["client_tx"], streams["service_tx"]
        for a, b in zip(tx, tx2):
            require(a["raw"] == b["raw"] and a["at_ns"] <= b["at_ns"], "request changed through display relay")
        require(len(tx2) <= len(tx), "orphan production request")
        sent, actual, returned = (results_by_request(streams[key]) for key in ("service_tx", "service_rx", "client_rx"))
        for oid, packet in returned.items():
            rpc, native = sent[oid], actual[oid]
            require(native["at_ns"] <= packet["at_ns"], "reply came before production")
            modified = arm == "B" and rpc["data"]["method"] == "tools/list" and "result" in native["data"]
            if modified:
                changes_only_description(native["data"], packet["data"], scope["settings"]["prepended_B"])
            else:
                require(native["raw"] == packet["raw"], "relay modified a non-presentation reply")
            require(packet["modified"] is modified, "wrong relay modification flag")
        for request in tx:
            req = request["data"]
            if req["method"] != "tools/call":
                continue
            oid = req.get("id")
            tool = req["params"]["name"]
            require(tool in READS, "write or foreign call reached read-only relay")
            rpc, native, delivered = (bank.get(oid) for bank in (sent, actual, returned))
            raw = native["data"] if native else {}
            body = old.body_from(raw)
            trace = attest(body, oid, audit, source) if native else None
            if trace:
                require(trace["pid"] in constructors, "trace PID has no matching initialized runtime")
            binding = (body or {}).get("binding") or (body or {}).get("context") or {}
            fact_source = binding.get("runtime_source_sha256")
            if fact_source is not None:
                require(fact_source == source, "fact names an unexpected implementation")
            failure = not native or "error" in raw or raw.get("result", {}).get("isError") is True
            errors = pfa.r2.packet_errors(raw)
            args = req["params"].get("arguments")
            pair = args.get("query") if isinstance(args, dict) else None
            calls.append({"request_id": clock.parent.name + ":" + str(oid), "relay_rpc_id": oid, "tool": tool,
                          "arguments": args, "request_ns": request["at_ns"],
                          "relay_reply_ns": delivered["at_ns"] if delivered else None,
                          "production_started_ns": rpc["at_ns"] if rpc else None,
                          "production_replied_ns": native["at_ns"] if native else None,
                          "client_received_ns": None, "reply_body": body,
                          "relay_content": raw.get("result", {}).get("content"),
                          "scope_confirmed": bool(body and trace and fact_source == source),
                          "production_trace": trace, "gateway_denied": False, "error": failure,
                          "parameter_error": (raw.get("error") or {}).get("code") == -32602
                          or any(pfa.r2.INVALID.search(s) for s in errors), "error_messages": errors,
                          "ordinary_query_mode": pair.get("mode") if isinstance(pair, dict) else None,
                          "refs": refs, "app_item_id": None})
        terminal = clock.parent / "RESULT.json"
        closure.append({"pid_directory": clock.parent.name, "receipt": pin(terminal) if terminal.is_file() else None,
                        "clean": read(terminal).get("clean") if terminal.is_file() else None})
    return calls, closure, constructors, pin(audit_path) if audit_path.is_file() else None


def joined_calls(relay, frames, thread, turn):
    app_items = {}
    for frame in frames:
        packet = frame["message"]
        p = packet.get("params") or {}
        item = p.get("item") or {}
        if p.get("threadId") != thread or p.get("turnId") != turn or item.get("type") != "mcpToolCall":
            continue
        require(item["server"] == "current_scene" and item["tool"] in READS | WRITES, "foreign tool action observed")
        key = item["id"]
        app = app_items.setdefault(key, {"started": None, "completed": None, "item": item})
        if packet["method"] == "item/started":
            app["started"] = frame["at_ns"]
        elif packet["method"] == "item/completed":
            app.update(completed=frame["at_ns"], item=item)
    used = set()
    for key, app in app_items.items():
        item, ended = app["item"], app["completed"]
        completed_content = (item.get("result") or {}).get("content")
        possible = [call for call in relay if call["app_item_id"] is None and call["tool"] == item["tool"]
                    and call["arguments"] == item.get("arguments") and call["relay_reply_ns"] is not None
                    and ended is not None and call["request_ns"] <= ended
                    and call["relay_content"] is not None and call["relay_content"] == completed_content]
        if possible:
            found = min(possible, key=lambda call: call["request_ns"])
            found.update(client_received_ns=ended, app_item_id=key, app_started_ns=app["started"],
                         app_status=item.get("status"), content_join_options=len(possible))
            used.add(key)
    loose = [data for key, data in app_items.items() if key not in used]
    extra = []
    for app in loose:
        item, end = app["item"], app["completed"]
        at = app["started"] if app["started"] is not None else end
        error = (item.get("error") or {}).get("message") or ""
        # An unanswered forwarded request is already logged and is not counted
        # twice if it is the unique typed in-flight match that was not consumed.
        partial = [c for c in relay if c["app_item_id"] is None and c["tool"] == item["tool"]
                   and c["arguments"] == item.get("arguments") and c["request_ns"] <= (end or at)]
        if len(partial) == 1:
            partial[0].update(app_item_id=item["id"], app_started_ns=app["started"], app_status=item.get("status"))
            continue
        extra.append({"request_id": "app:"+item["id"], "relay_rpc_id": None, "tool": item["tool"],
                      "arguments": item.get("arguments"), "request_ns": at, "client_received_ns": end,
                      "production_started_ns": None, "production_replied_ns": None, "relay_reply_ns": None,
                      "app_item_id": item["id"], "reply_body": None, "scope_confirmed": False,
                      "production_trace": None, "error": True, "error_messages": [error] if error else [],
                      "gateway_denied": "approval" in error.lower(), "parameter_error": bool(pfa.r2.INVALID.search(error)),
                      "ordinary_query_mode": None, "refs": {}})
    return sorted(relay + extra, key=lambda c: c["request_ns"] if c["request_ns"] is not None else float("inf"))


def interval_union(ranges):
    total, edge = 0, 0
    for a, b in sorted(ranges):
        total += max(0, b - max(a, edge))
        edge = max(edge, b)
    return total



def audit_effective(folder, frames, tx, scope, arm, expected_catalogs):
    replies = pfa.phase_replies(tx, [(f["at_ns"], f["message"]) for f in frames])
    if not replies.get("config/read"):
        return None
    config = replies["config/read"][-1]["config"]
    names = set(scope["settings"]["model_tools"])
    tools = config["mcp_servers"]["current_scene"]
    permission = {key: value["approval_mode"] for key, value in tools["tools"].items()}
    returned = replies.get("mcpServerStatus/list", [])
    if not returned:
        return None
    rows = returned[-1]["data"]
    current, = [server for server in rows if server["name"] == "current_scene"]
    require(set(current["tools"]) == names == READS | WRITES and set(tools["enabled_tools"]) == names,
            "formal app did not see all six tested tools")
    require(current["tools"] == expected_catalogs[arm] and read(folder / "VISIBLE_CATALOG.json") == current["tools"],
            "actual catalog differs from exact A/B validation")
    require(not any(s.get("resources") or s.get("resourceTemplates")
                    or s["name"] != "current_scene" and s.get("tools") for s in rows), "unexpected app resources")
    require(permission == scope["settings"]["permissions"], "actual app permissions different from the lock")
    pfa.prior.TOOLS = names
    isolation = pfa.prior.isolation_policy(folder, [f["message"] for f in frames], True)
    require(isolation["outcome"] == "pass", "configuration, ephemeral history or availability differs")
    account = replies.get("account/read", [])
    require(any((row.get("account") or {}).get("planType") == "pro" for row in account), "provider login not Pro")
    return {"catalog": pin(folder / "VISIBLE_CATALOG.json"), "permission": permission,
            "formal_app_catalog_matches": True, "isolated_empty_ephemeral_thread": True, "Pro_binding": True}


def native_check(folder, case, result):
    reference = pin(folder / "native/input.blend") if (folder / "native/input.blend").is_file() else None
    if reference:
        require(reference["sha256"] == case["asset"]["sha256"], "wrong private scene bytes")
    before = folder / "BEFORE.json"
    geom = folder / "AFTER.json"
    proof = pfa.native_binding(folder, case, [])
    if before.is_file():
        expected = read(checked(case["native"]))["geometry"]
        native = read(before)["geometry"]
        got = {k: row for k, row in native.items() if row.get("type") == "MESH"}
        need = {k: row for k, row in expected.items() if row.get("type", "MESH") == "MESH"}
        require(set(got) == set(need) and all(all(got[n].get(k) == v for k,v in row.items())
                    for n, row in need.items()), "owned Blender differs from frozen native geometry")
        cfg = folder / "LIVE_SERVICE.json"
        if proof and cfg.is_file():
            ready = read(checked(proof["ready"]))
            loop = read(cfg)["blender"]
            require(loop["host"] == ready["host"] and loop["port"] == ready["port"], "different production host")
        if geom.is_file():
            require(proof["unchanged_fields"], "scene changed during read-only model turn")
    if result.get("geometry_unchanged"):
        require(proof and proof["unchanged_fields"], "claimed unchanged state lacks native reread")
    return {"asset": reference, "owned": proof}


def one_slot(ref, slot, case, scope, catalogs):
    path = checked(ref)
    folder = path.parent
    result = read(path)
    require(all(result[k] == slot[k] for k in ("slot", "arm", "case_id")), "actual slot order drift")
    tx_path = folder / "app_protocol/TX.jsonl"
    tx = lines(tx_path)
    count = [row for row in tx if row.get("method") == "turn/start"]
    require(len(count) <= 1 and len(result["turns"]) <= 1, "slot repeated a prompt")
    frames, inbound = old.received(folder / "app_protocol") if (folder/"app_protocol/RX.jsonl").is_file() else ([], {})
    grants = audit_effective(folder, frames, tx, scope, slot["arm"], catalogs)
    native = native_check(folder, case, result)
    relay, close, constructors, audit = production_calls(folder, slot["arm"], scope)
    source_ok = bool(constructors)
    app_cleanup = pfa.cleanup(folder, result, []) if result.get("GUI_closed") or result.get("app_closed") else None
    posted = final = terminal = thread = turn = final_ref = usage = None
    streams, calls = [], []
    cutoff = result["ended_ns"]
    if count:
        request, = count
        params = request["params"]
        thread = params["threadId"]
        require(params == {"threadId": result["thread_id"], "input": [{"type": "text", "text": case["prompt"],
                    "text_elements": []}], "model": scope["model"], "effort": scope["effort"]},
                "on-wire user prompt, model or history differs")
        require(grants and source_ok and native["asset"] and native["owned"], "turn lacked authorized scene and host")
        ack = [frame["message"]["result"]["turn"]["id"] for frame in frames
               if frame["message"].get("id") == request["id"] and "result" in frame["message"]]
        turn = ack[0] if len(ack) == 1 else None
        if result["turns"]:
            recorded = result["turns"][0]
            posted = recorded.get("posted_ns")
            terminal = recorded.get("turn_terminal_ns")
            final = recorded.get("final_ns")
            require(request["id"] == recorded["request_id"] and turn == recorded["turn_id"],
                    "actual turn receipt is differently bound")
            require(read(folder / "turn_1/PROMPT.json") == params, "original prompt bytes diverged")
            time_doc = read(folder / "FIRST_PROMPT_MARK.json")
            time_cap = scope["session_seconds"]*1000000000
            require(time_doc["clock"] == "perf_counter_ns" and time_doc["before_submit_ns"] <= posted
                    and 0 < time_doc["deadline_ns"]-time_doc["before_submit_ns"] <= time_cap,
                    "turn absolute deadline drift")
            cutoff = terminal or recorded.get("controller_end_ns") or cutoff
        if turn:
            events = [f for f in frames if (f["message"].get("params") or {}).get("threadId") == thread]
            terminals = [f["at_ns"] for f in events if f["message"].get("method") == "turn/completed"
                         and f["message"]["params"]["turn"]["id"] == turn]
            if terminal is not None:
                require(terminals == [terminal], "terminal clock unbound")
            streams = old.text_streams(events, thread, turn)
            if final is not None:
                artifact = recorded["final"]
                text, = [msg["complete"] for msg in streams if msg["item_id"] == artifact["item_id"]]
                final_ref = pin(checked(artifact["artifact"], folder / "turn_1/FINAL.txt"))
                require(text["text"].encode() == Path(final_ref["path"]).read_bytes()
                        and final == (text["at_ns"] if artifact["phase"] == "final_answer" else terminal)
                        and final-posted == recorded["wall_ns"], "final not bound to actual bytes and receipt")
            usage = pfa.prior.usage_for_turn([f["message"] for f in events], thread, turn)
            if posted is not None:
                calls = joined_calls([c for c in relay if posted <= c["request_ns"] <= cutoff], events, thread, turn)
    first = next((c["request_ns"] for c in calls if c["request_ns"] is not None), None)
    relay_union = (interval_union([(max(posted, c["request_ns"]), min(final, c["relay_reply_ns"])) for c in calls
                                  if c["relay_reply_ns"] is not None]) if final is not None else None)
    client_union = (interval_union([(max(posted, c["request_ns"]), min(final, c["client_received_ns"]))
                                    for c in calls if c["client_received_ns"] is not None])
                    if final is not None else None)
    return {**slot, "status": result["status"], "result_ref": pin(path), "actual_prompt_submissions": len(count),
            "began_ns": result["began_ns"], "ready_ns": result.get("ready_ns"), "posted_ns": posted,
            "first_scene_ns": first, "turn_terminal_ns": terminal, "final_answer_ns": final,
            "slot_ended_ns": result["ended_ns"], "thread_id": thread, "turn_id": turn, "final_ref": final_ref,
            "streams": streams, "calls": calls, "all_actual_relay_requests": len(relay),
            "wire_provenance": {"app_tx": pin(tx_path) if tx_path.is_file() else None, **inbound, "audit": audit},
            "grants": grants, "native": native, "owned_app_and_gui": app_cleanup,
            "relay_cleanup": close, "ordinary_constructor_pids": sorted(constructors), "usage": usage,
            "relay_wait_ns": relay_union, "client_tool_wait_ns": client_union,
            "user_wait_outside_relay_ns": final-posted-relay_union if relay_union is not None else None,
            "provider_fee": None, "failures": result["failures"]}


def summary(rows):
    slots = list(rows)
    calls = [call for row in slots for call in row["calls"]]
    windows = {
        "complete_slot_wall": [r["slot_ended_ns"]-r["began_ns"] for r in slots],
        "setup_through_prompt": [r["posted_ns"]-r["began_ns"] for r in slots if r["posted_ns"] is not None],
        "prompt_through_final": [r["final_answer_ns"]-r["posted_ns"] for r in slots if r["final_answer_ns"] is not None],
        "final_through_close": [r["slot_ended_ns"]-r["final_answer_ns"] for r in slots if r["final_answer_ns"] is not None],
        "relay_tool_union": [r["relay_wait_ns"] for r in slots if r["relay_wait_ns"] is not None],
        "client_tool_union": [r["client_tool_wait_ns"] for r in slots if r["client_tool_wait_ns"] is not None],
        "visible_wait_outside_relay_tool_union": [r["user_wait_outside_relay_ns"] for r in slots if r["user_wait_outside_relay_ns"] is not None],
        "ordinary_wire": [c["production_replied_ns"]-c["production_started_ns"] for c in calls
                          if c["production_replied_ns"] is not None and c["production_started_ns"] is not None],
    }
    token_notes = [r["usage"] for r in slots if r["usage"] is not None]
    return {"slots": len(slots), "actual_prompt_submissions": sum(r["actual_prompt_submissions"] for r in slots),
            "finals": sum(r["final_answer_ns"] is not None for r in slots),
            "calls": len(calls), "production_receipts": sum(c["production_replied_ns"] is not None for c in calls),
            "scope_confirmed_replies": sum(c["scope_confirmed"] for c in calls),
            "actual_short_calls": sum(c["tool"] == ALIAS and c["production_started_ns"] is not None for c in calls),
            "actual_directory_calls": sum(c["ordinary_query_mode"] == "directory" for c in calls),
            "parameter_errors": sum(c["parameter_error"] for c in calls),
            "approval_denials": sum(c["gateway_denied"] for c in calls),
            "usage": {k: {"observed": sum(n.get(k) is not None for n in token_notes),
                          "total": sum(n[k] for n in token_notes if n.get(k) is not None)} for k in pfa.TOKENS},
            "time_ns": {k: {"observed": len(v), "sum": sum(v)} for k,v in windows.items()},
            "provider_fee": None}


def run(stage):
    seal_path = stage / "SEALED_ANSWERS.json"
    require(seal_path.is_file(), "formal evidence must be sealed before audit")
    seal = read(seal_path)
    opening = read(checked(seal["open"]))
    plan = read(checked(opening["trial"], ROOT / "TRIAL_PLAN.json"))
    scope = read(checked(plan["scope"], ROOT/"SCOPE.json"))
    installed = read(checked(scope["installed"]))
    require(installed["source_sha256"] == scope["candidate_source_sha256"]
            and installed["wheel"]["sha256"] == scope["wheel_sha256"], "wrong package in trial")
    checked(installed["wheel"])
    cases = {case["case_id"]: case for case in plan["cases"]}
    expected = [(case, arm) for case, order in SEQUENCE for arm in order]
    require([(x["case_id"], x["arm"]) for x in plan["slots"]] == expected, "thawed scientific order")
    require(seal["planned_slots"] == len(expected) and len(seal["slots"]) <= len(expected), "different formal denominator")
    require(opening["slot_order"] == [x["slot"] for x in plan["slots"]], "changed slot IDs")
    qualified = read(checked(opening["qualification"]))
    catalogs = read(checked(qualified["catalogs"]))
    b = deepcopy(catalogs["A"])
    b[OBSERVE]["description"] = scope["settings"]["prepended_B"] + b[OBSERVE]["description"]
    require(b == catalogs["B"], "A/B qualified differ beyond one prescribed prefix")
    slots = {row["slot"]: one_slot(ref, row, cases[row["case_id"]], scope, catalogs)
             for row, ref in zip(plan["slots"], seal["slots"])}
    seen = [x["thread_id"] for x in slots.values() if x["thread_id"] is not None]
    require(len(seen) == len(set(seen)), "thread reused across two slots")
    return {"status": "formal_transport_reconciled", "formal_seal": pin(seal_path), "plan": opening["trial"],
            "scope": plan["scope"], "truth_sha256": plan["truth_sha256"], "grants_qualification": opening["qualification"],
            "slots": slots, "unrun": [r["slot"] for r in plan["slots"] if r["slot"] not in slots],
            "cost": summary(slots.values()), "arm_cost": {arm: summary([r for r in slots.values() if r["arm"] == arm])
                                                        for arm in "AB"}}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage", type=Path, default=ROOT/"runtime/formal_001")
    p.add_argument("--out", type=Path, default=ROOT/"audit/TRANSPORT.json")
    p_args = p.parse_args()
    print(json.dumps(save(p_args.out, run(p_args.stage))))

