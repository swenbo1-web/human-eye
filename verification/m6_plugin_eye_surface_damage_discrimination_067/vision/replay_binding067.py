"""Recheck previous actual App executions with the old failure and fixed ordered binding."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns as now
from unittest.mock import patch

from binding_vision067 import SecondTurnBinding, counter, controller
from run_vision067 import APP, SERVICE, ROOT, SLOTS, need, pin, prior, put, read


OLD = ROOT.parents[1] / "M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/formal/compare_001"


def raw_lines(path):
    for row in path.read_bytes().splitlines(keepends=True):
        yield row, json.loads(row)


def old_execution(slot):
    parent = OLD / slot
    app = parent / "app_protocol"
    tx = [(raw, row) for raw, row in raw_lines(app / "TX.jsonl") if row.get("method") == "turn/start"]
    original = tx[1][1]
    thread = original["params"]["threadId"]
    rx = list(raw_lines(app / "RX.jsonl"))
    result = next(value for _, value in rx if value.get("id") == original["id"] and "result" in value)
    turn = result["result"]["turn"]["id"]
    request = None
    for source in (parent / "service_wire").glob("*/IN.jsonl"):
        for payload, row in raw_lines(source):
            if row.get("method") == "tools/call" and row["params"]["name"] == prior.TOOL:
                identity = counter.relay_identity(row)
                if identity is not None and identity[1:3] == (thread, turn) and prior.relay.read_only(row["params"]):
                    request = source, payload, row, identity[0]
                    break
        if request:
            break
    need(request is not None, "No genuine unbound old evidence call found")
    source, payload, model, call = request
    events = []
    for _, row in rx:
        candidate = counter.app_execution(row)
        if candidate is not None and candidate[0] == call:
            events.append(row)
    need([row["method"] for row in events] == ["item/started", "item/completed"], "Old App lacks ordered real item execution")
    return parent, original, thread, turn, result, events, source, payload, model


def fresh(out):
    db = APP.SERVICE.SETUP.new(out, out.stem, prior.CAP)
    controller.init(db)
    return db


def decision(db, row, payload):
    with counter.connect(db) as conn, patch.object(controller, "formal_read", prior.relay.read_only):
        return controller.request(conn, SERVICE, row, payload)[1]


def apply(output, slot):
    parent, old_request, thread, turn, ack, events, source, payload, original = old_execution(slot)
    stale = fresh(output / f"{slot}_old.sqlite")
    controller.bind_operator(stale, thread)
    APP.arm(stale, now(), now()+10_000_000_000)
    controller.transition(stale, "setup", "formal")
    refusal = decision(stale, original, payload)
    APP.close(stale)

    fixed = fresh(output / f"{slot}_fixed.sqlite")
    controller.bind_operator(fixed, thread)
    APP.arm(fixed, now(), now()+10_000_000_000)
    early = decision(fixed, original, payload)
    controller.transition(fixed, "setup", "formal")
    binding = SecondTurnBinding(fixed, thread)
    binding.arm(old_request["id"])
    # Admit neither an arbitrary actual first notification nor a second-looking relay metadata item.
    # A real item can be received before its acknowledgement when the startup group is sent early.
    binding.observe(now(), events[0])
    need(binding.turn is None and len(binding.pending) == 1, "Premature second-turn business admission")
    binding.observe(now(), ack)
    need(binding.turn == turn, "Explicit binding does not match original App acknowledged second turn")
    wrong = deepcopy(original)
    wrong["params"]["_meta"]["x-codex-turn-metadata"]["turn_id"] = "incorrect_turn"
    foreign = decision(fixed, wrong, json.dumps(wrong).encode())
    allowed = decision(fixed, original, payload)
    repeated = decision(fixed, original, payload)
    binding.observe(now(), events[1])
    APP.close(fixed)
    need((refusal, early, foreign, allowed, repeated) ==
         ("unbound_execution","readonly_policy","unbound_execution","admitted","duplicate_execution"),
         "The old and corrected 066 admission semantics differ from their test")
    return {"old_result": refusal, "pre-second": early, "foreign_turn": foreign, "same_actual_request": allowed,
            "duplicate": repeated, "original_app_sent": pin(parent / "app_protocol/TX.jsonl"),
            "original_app_received": pin(parent / "app_protocol/RX.jsonl"), "original_relay": pin(source),
            "actual_request_sha": sha256(payload).hexdigest(), "recorded_binding": binding.events,
            "model_calls": 0, "ordinary_provider_not_executed_during_replay": True}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    rows = {slot: apply(args.output, slot) for slot in SLOTS}
    put(args.output / "REPLAY.json", {"status": "pass", "actual_prior_executions": rows,
                                     "models": 0, "all_exact_same_request_positive": True})
