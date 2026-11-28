"""Reconcile actual app receipts with raw production and displayed pair values."""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
from math import isfinite
from pathlib import Path
import sys

from prepare import HERE, RAW, SEQUENCE, TRIAL, checked, pin, read, require, save

old_file = HERE.parent / "m6_plugin_nearest_guidance_003/audit/transport.py"
spec = importlib.util.spec_from_file_location("_pair_prior_transport", old_file)
prior = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = prior
spec.loader.exec_module(prior)
previous_join = prior.joined_calls


def exact_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def probe_pair(request):
    if request.get("method") != "tools/call" or request["params"].get("name") != prior.OBSERVE:
        return None
    q = (request["params"].get("arguments") or {}).get("query") or {}
    objects = q.get("objects")
    facts = q.get("requested_facts")
    if (q.get("mode") != "task" or not isinstance(objects, list) or len(objects) != 2
            or not isinstance(facts, list) or "surface_proximity" not in facts):
        return None
    if any(not isinstance(o, dict) or set(o) != {"name"} or type(o["name"]) is not str or not o["name"].strip()
           for o in objects):
        return None
    names = [o["name"] for o in objects]
    return names if len(set(names)) == 2 else None


def relevant_value(body, names):
    if (not isinstance(body, dict) or body.get("result_kind") != "task_query" or body.get("unit") != "m"
            or body.get("coordinate_frame") != "world" or body.get("execution_authority") is not False):
        return None
    bound = body.get("binding", {}).get("objects") or []
    if [row["name"] for row in bound] != names:
        return None
    fact = (body.get("facts") or {}).get("surface_proximity") or {}
    value = fact.get("value")
    if fact.get("status") != "measured" or not isinstance(value, dict) or "distance_mm" in value:
        return None
    d = value.get("distance_m")
    if type(d) not in (int, float) or d < 0 or type(d) is float and not isfinite(d):
        return None
    return value


def expected_display(packet, names):
    if names is None or "error" in packet or (packet.get("result") or {}).get("isError") is not False:
        return None
    candidate = deepcopy(packet)
    result = candidate.get("result") or {}
    bodies = []
    for block in result.get("content", []):
        if block.get("type") == "text":
            try:
                body = json.loads(block["text"])
            except (TypeError, ValueError):
                continue
            if isinstance(body, dict) and ("result_kind" in body or "facts" in body):
                bodies.append((block, body))
    if "structuredContent" in result:
        bodies.append((None, result["structuredContent"]))
    values = [relevant_value(body, names) for _, body in bodies]
    if not values or any(v is None for v in values):
        return None
    d = values[0]["distance_m"]
    require(all(type(v["distance_m"]) is type(d) and v["distance_m"] == d for v in values),
            "visible original representations disagree on metre value")
    mm = d * 1000
    if type(mm) is float and not isfinite(mm):
        mm = str(int(d) * 1000)
    for (block, body), value in zip(bodies, values):
        value["distance_mm"] = mm
        if block is not None:
            block["text"] = exact_json(body)
    return candidate, d, mm


def comparable(packet):
    copy = deepcopy(packet)
    for block in copy.get("result", {}).get("content", []):
        if block.get("type") == "text":
            try:
                body = json.loads(block["text"])
            except (TypeError, ValueError):
                continue
            block["text"] = exact_json(body)
    return exact_json(copy)


def remove_added_wire_fields(raw, mm):
    literal = ',"distance_mm":' + exact_json(mm)
    quoted = json.dumps(literal, ensure_ascii=True)[1:-1]
    return raw.replace(literal.encode("ascii"), b"").replace(quoted.encode("ascii"), b"")


def production_calls(folder, arm, scope):
    audit_path = folder / "AUDIT.jsonl"
    audit = prior.lines(audit_path)
    source = scope["candidate_source_sha256"]
    constructors = {row["pid"] for row in audit if row.get("event") == "request_trace"
                    and row["trace"]["operation"] == "startup.service_construct"
                    and row["identity_check"]["compatible"] is True
                    and row["identity_check"]["actual"]["source_sha256"] == source
                    and row["runtime_identity"]["build_id"] == "sha256:" + source}
    calls, closure = [], []
    for clock in sorted(folder.glob("relay/relay_*/CLOCKS.jsonl")):
        streams, refs = prior.read_relay(clock)
        require(all(not r.get("modified", False) for d in prior.DIRS if d != "client_rx" for r in streams[d]),
                "request or production response changed")
        tx, tx2 = streams["client_tx"], streams["service_tx"]
        require(len(tx2) <= len(tx), "relay made a new request")
        for a, b in zip(tx, tx2):
            require(a["raw"] == b["raw"] and a["at_ns"] <= b["at_ns"], "input bytes were changed")
        sent, actual, returned = (prior.results_by_request(streams[key]) for key in ("service_tx", "service_rx", "client_rx"))
        conversions = {}
        for oid, delivery in returned.items():
            rpc, native = sent[oid], actual[oid]
            require(native["at_ns"] <= delivery["at_ns"], "response delivered before production")
            display = expected_display(native["data"], probe_pair(rpc["data"])) if arm == "B" else None
            if display:
                expected, d, mm = display
                require(delivery["modified"] and comparable(expected) == comparable(delivery["data"]),
                        "eligible B response differs outside the derived field")
                require(remove_added_wire_fields(delivery["raw"], mm) == native["raw"],
                        "bytes outside the literal display insertion changed")
                conversions[oid] = [d, mm]
            else:
                require(not delivery["modified"] and native["raw"] == delivery["raw"],
                        "a non-display response was modified")
        for c in tx:
            req = c["data"]
            if req["method"] != "tools/call":
                continue
            oid, params = req.get("id"), req["params"]
            tool, arguments = params["name"], params.get("arguments")
            require(tool in prior.READS, "write or unrelated tool reached the trial relay")
            rpc, native, delivered = (bank.get(oid) for bank in (sent, actual, returned))
            production = native["data"] if native else {}
            display = delivered["data"] if delivered else {}
            body = prior.old.body_from(production)
            binding = (body or {}).get("binding") or (body or {}).get("context") or {}
            fact_source = binding.get("runtime_source_sha256")
            require(fact_source in (None, source), "known body supplies wrong source")
            trace = prior.attest(body, oid, audit, source) if native else None
            if trace:
                require(trace["pid"] in constructors, "tool trace PID not constructed by frozen plugin")
            errors = prior.pfa.r2.packet_errors(production)
            call = {"request_id": clock.parent.name + ":" + str(oid), "relay_rpc_id": oid, "tool": tool,
                    "arguments": arguments, "request_ns": c["at_ns"], "app_item_id": None, "client_received_ns": None,
                    "relay_reply_ns": delivered["at_ns"] if delivered else None,
                    "production_started_ns": rpc["at_ns"] if rpc else None,
                    "production_replied_ns": native["at_ns"] if native else None,
                    "reply_body": body, "display_body": prior.old.body_from(display),
                    "relay_content": display.get("result", {}).get("content"),
                    "relay_structured": display.get("result", {}).get("structuredContent"),
                    "production_trace": trace, "scope_confirmed": bool(body and trace and fact_source == source),
                    "error": not native or "error" in production or production.get("result", {}).get("isError") is True,
                    "error_messages": errors, "gateway_denied": False,
                    "parameter_error": (production.get("error") or {}).get("code") == -32602
                    or any(prior.pfa.r2.INVALID.search(s) for s in errors),
                    "ordinary_query_mode": ((arguments or {}).get("query") or {}).get("mode"),
                    "extra_distance_mm": conversions.get(oid), "refs": refs,
                    "wire_bytes": {"request": c["nbytes"], "production": native["nbytes"] if native else None,
                                   "displayed": delivered["nbytes"] if delivered else None}}
            calls.append(call)
        term = clock.parent / "RESULT.json"
        closure.append({"pid_directory": clock.parent.name, "receipt": pin(term) if term.is_file() else None,
                        "clean": read(term).get("clean") if term.is_file() else None})
    return calls, closure, constructors, pin(audit_path) if audit_path.is_file() else None


def joined_calls(relay, frames, thread, turn):
    calls = previous_join(relay, frames, thread, turn)
    completions = {}
    for frame in frames:
        row = frame["message"]
        params = row.get("params") or {}
        item = params.get("item") or {}
        if (row.get("method") == "item/completed" and params.get("threadId") == thread
                and params.get("turnId") == turn and item.get("type") == "mcpToolCall"):
            completions[item["id"]] = item
    for call in calls:
        if call.get("relay_rpc_id") is not None and call["client_received_ns"] is not None:
            actual = (completions[call["app_item_id"]].get("result") or {}).get("structuredContent")
            require(exact_json(actual) == exact_json(call["relay_structured"]),
                    "client structured representation differs from what was delivered")
    return calls


def run(stage):
    sealed = stage / "SEALED_ANSWERS.json"
    seal = read(sealed)
    opening = read(checked(seal["open"]))
    plan = read(checked(opening["trial"]))
    scope = read(checked(plan["scope"]))
    require(pin(TRIAL) == pin(checked(opening["trial"])), "trial plan differs")
    require([(r["case_id"], r["arm"]) for r in plan["slots"]] ==
            [(case, arm) for case, order in SEQUENCE for arm in order], "trial order changed")
    require(seal["planned_slots"] == 8 and len(seal["slots"]) <= 8, "wrong fixed denominator")
    require(opening["slot_order"] == [r["slot"] for r in plan["slots"]], "launch order not frozen")
    qualifying = read(checked(opening["qualification"]))
    catalog = read(checked(qualifying["catalogs"]))
    original = read(checked(scope["stock_catalog"]))
    require(catalog == {"A": original, "B": original}, "arm catalogs differ")
    cases = {case["case_id"]: case for case in plan["cases"]}
    prior.production_calls = production_calls
    prior.joined_calls = joined_calls
    slots = {row["slot"]: prior.one_slot(ref, row, cases[row["case_id"]], scope, catalog)
             for row, ref in zip(plan["slots"], seal["slots"])}
    for row, ref in zip(slots.values(), seal["native_audits"], strict=True):
        proof = read(checked(ref))
        captures = sum(span["name"] == "host.capture" for c in row["calls"]
                       if c.get("production_trace") for span in c["production_trace"]["spans"])
        row["native_readback"] = {"proof": ref, "status": proof["status"],
                                  "actual_business_reads": proof.get("actual_business_blender_reads"),
                                  "confirmed_client_capture_spans": captures}
        if proof["status"] == "pass":
            require(captures == proof["actual_business_blender_reads"], "client requests do not cover the native reads")
            checked(proof["source"])
    threads = [row["thread_id"] for row in slots.values() if row.get("thread_id")]
    require(len(threads) == len(set(threads)), "thread reused")
    submitted = sum(row["actual_prompt_submissions"] for row in slots.values())
    require(submitted <= 8, "actual model ceiling exceeded")
    return {"formal_seal": pin(sealed), "plan": pin(TRIAL), "scope": plan["scope"], "slots": slots,
            "unrun": [r["slot"] for r in plan["slots"] if r["slot"] not in slots],
            "actual_prompts": submitted, "truth_sha256": plan["truth_sha256"],
            "cost": prior.summary(slots.values()),
            "arm_cost": {arm: prior.summary(row for row in slots.values() if row["arm"] == arm) for arm in "AB"}}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--stage", type=Path, default=RAW / "runtime/formal_001")
    cli.add_argument("--out", type=Path, default=RAW / "audit/TRANSPORT.json")
    args = cli.parse_args()
    print(save(args.out, run(args.stage)))
