"""Check the actual relay policy at both unchanged shared budget boundaries."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from app086 import ROOT, need, pin, production, put, relay


def policy(out, cap):
    mode = "prepared" if cap == 6 else "end_to_end"
    path = out / f"BUDGET_{cap}.sqlite"
    ledger = production.APP.SERVICE.SETUP.new(path, f"086-private-policy-{cap}", cap)
    draft = "local-refine-preview:" + "7" * 30
    record = {"op": relay.DECIDE, "session_id": "scope-086", "preview_ref": draft,
              "decision_ref": "reviewed-draft:" + "8" * 30, "decision": "retain"}
    packet = {"name": relay.TOOL, "arguments": record}
    ops = {relay.DECIDE, "view_preview", "prepare_reference_trial", "preview", "commit", "revert"}
    with patch.object(relay.counter, "CAP", cap):
        relay.initialize(ledger)
        relay.stock.prepare_questions(ledger)
        if mode == "prepared":
            relay.prepared_identity(ledger, draft)
        now = perf_counter_ns()
        with relay.counter.connect(ledger) as db:
            before = {"prepare_permitted": relay.permitted(db, {**packet, "arguments": {
                "op": "prepare_reference_trial"}}, ops, mode),
                "actual_decision_authority": relay.permitted(db, packet, ops, mode),
                "wrong_preview_accepted": relay.permitted(db, {**packet, "arguments": {
                    **record, "preview_ref": "another"}}, ops, mode),
                "wind_decision_authority": relay.permitted(db, packet, ops, "wind")}
        if mode == "prepared":
            need(before == {"prepare_permitted": False, "actual_decision_authority": True,
                            "wrong_preview_accepted": False, "wind_decision_authority": False}, "Prepared authority broadened")
        else:
            need(not any(before.values()), "Readonly Q1 or Wind gained authority")
            relay.stock.allow_second_question(ledger, now)
            with relay.counter.connect(ledger) as db:
                need(relay.permitted(db, packet, ops, mode), "Accepted second question cannot use exact same ordinary decision")
        thread, turn = "086-synthetic-ledger", "086-synthetic-actual-policy-caller"
        relay.counter.bind_thread(ledger, thread)
        deadline = perf_counter_ns() + 28_000_000_000
        production.APP.arm(ledger, perf_counter_ns(), deadline)
        actual = []
        for i in range(1, cap+2):
            execution = "exec-00000000-0000-0000-0000-" + f"{i:012d}"
            event = {"method": "item/started", "params": {"threadId": thread, "turnId": turn, "item": {
                "id": execution, "type": "mcpToolCall", "server": relay.NATIVE, "tool": relay.TOOL, "status": "inProgress"}}}
            relay.stock.app_observe(ledger, perf_counter_ns(), event, {relay.NATIVE})
            send = {"id": i, "params": {**packet, "_meta": {"callId": execution, "threadId": thread,
                    "itemId": f"ctc-{i}", "x-codex-turn-metadata": {"turn_id": turn}}}}
            with relay.counter.connect(ledger) as db, patch.multiple(relay.prior, CAP=cap), patch.object(relay.counter, "_state", relay.prior.state):
                _, admitted, observed = relay.counter.admit(db, relay.NATIVE, send, bytes(str(send), "utf8"), allowed=True)
            need(observed == deadline, "Prepared or discovery outer cap renewed its original deadline")
            actual.append(admitted)
        need(actual[:-1] == ["admitted"]*cap and actual[-1] == "budget", "Wrong actual admission cutoff")
    return {"mode": mode, "initial_actual_policy": before, "cutoff_sequence": actual, "captured_db": pin(path)}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    args = cli.parse_args()
    need(args.generation.isidentifier(), "Keep independent relay replay")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    print(put(out / "SUMMARY.json", {"status": "passed", "controlled_actual_relay_policy": [policy(out, cap) for cap in (6, 18)],
                                     "new_model_turns": 0, "new_scene_calls": 0, "synthetic_ledger_only": True}))
