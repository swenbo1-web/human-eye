"""Verify 082 actual carrier evidence and the 083 mixed business boundary without models."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from app083 import CAP, CASEBOOK, ROOT, budget083, checked, need, pin, prior, production, put, read, relay


def actual_082():
    qualified = prior.ROOT / "consumer/auxiliary_001/QUALIFIED_RECOVERED.json"
    earlier = read(qualified)
    need(pin(qualified)["sha256"] == CASEBOOK["engineering_only"]["qualified_stock_comparison_082_sha256"] and
         earlier["status"] == "passed" and earlier["actual_auxiliary_two_turns"] == 2
         and earlier["same_thread_observer"] and earlier["actual_m4_model_image"],
         "The original actual two-turn App carrier witness changed")
    replay = prior.ROOT / "consumer/replay_003/SUMMARY.json"
    previous_absolute = read(replay)
    need(previous_absolute["status"] == "passed" and previous_absolute["mixed_namespace_test"]["crossed_namespace_refused"] == "unbound_execution",
         "The existing mixed direct namespace witness changed")
    roles = ROOT / "scoring/REPLAY_082_LIVE_IMAGE_ROLES.json"
    corrected = read(roles)
    matches = corrected["corrected_before_portrait_matches"]
    for key in ("artec_A", "artec_B"):
        checked(matches[key]["prior_raw_app_input"])
        proof, = matches[key]["actual_model_role_gate"]
        receipt = {row["role"]: row for row in proof["roles"]}
        need(set(receipt) == {"closeup_before", "closeup_preview", "portrait_before", "portrait_preview"}
             and all(row["sha256"] and row["bytes"] for row in receipt.values())
             and receipt["portrait_before"].get("published_same_role") in (False, None),
             "Frozen actual four-role model picture proof no longer separates unpublished portrait")
    return {"carrier": pin(qualified), "previous_direct_meter": pin(replay), "both_artec_actual_roles": pin(roles)}


def counter_control(out):
    ledger = production.APP.SERVICE.SETUP.new(out / "BUDGET.sqlite", "083-offline-meter-regression", CAP)
    with patch.object(relay.counter, "CAP", CAP):
        relay.initialize(ledger)
    thread = "083-offline-only-thread"
    relay.inherited.bind_operator(ledger, thread)
    relay.counter.bind_thread(ledger, thread)
    relay.prior.prepare_questions(ledger)
    now = perf_counter_ns()
    deadline = now + 30_000_000_000
    production.APP.arm(ledger, now, deadline)
    relay.inherited.transition(ledger, "setup", "formal")
    nested_frame = b'{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"human_eye_scene_observe"}}\n'
    nested_reply = b'{"jsonrpc":"2.0","id":2,"result":{}}\n'

    def direct(number):
        app_identity = "exec-00000000-0000-0000-0000-" + ("%012d" % number)
        namespace = relay.NATIVE if number % 2 == 0 else relay.COMPANION
        tool = relay.prior.m6.TOOL if namespace == relay.NATIVE else relay.M4_TOOL
        arguments = {"op": relay.REINSPECT} if number == 16 else {}
        frame = {"id": number, "params": {"name": tool, "arguments": arguments, "_meta": {"callId": app_identity,
                 "itemId": f"ctc-{number}", "threadId": thread, "x-codex-turn-metadata": {"turn_id": "turn-1"}}}}
        raw = (str(frame) + "\n").encode()
        observed = {"method": "item/started", "params": {"threadId": thread, "turnId": "turn-1",
                    "item": {"id": app_identity, "type": "mcpToolCall", "tool": tool, "server": namespace, "status": "inProgress"}}}
        relay.prior.app_observe(ledger, perf_counter_ns(), observed, {relay.NATIVE, relay.COMPANION})
        with relay.counter.connect(ledger) as db, patch.multiple(relay.counter, CAP=CAP, SERVER=namespace, _state=relay.state):
            sequence, state, same_deadline = relay.counter.admit(db, namespace, frame, raw, allowed=True)
        need(same_deadline == deadline, "Cost check renewed the original deadline")
        return sequence, state, raw

    with patch.object(relay.counter, "CAP", CAP):
        for number in range(1, 16):
            need(direct(number)[1] == "admitted", "Unexpected direct mixed traffic denial")
        sequence, decision, raw = direct(16)
        need(decision == "admitted", "M6 live operation fell outside combined cap too early")
        with budget083.parent(ledger, "owned-b-route", raw, deadline) as parent:
            need(parent == sequence, "Wrong actual parent for nested native business")
            blocked = False
            try:
                budget083.reserve(ledger, "another-route", nested_frame, 301, 1, "native_appearance", True)
            except ValueError:
                blocked = True
            need(blocked, "Unbound nested request received authority")
            inner = []
            for number in (1, 2, 3):
                ordinal, actual_deadline, result = budget083.reserve(
                    ledger, "owned-b-route", nested_frame, 301, number, "native_appearance", True)
                need(actual_deadline == deadline, "Nested native business minted a new deadline")
                inner.append(result)
                if result == "admitted":
                    need(budget083.sent(ledger, ordinal, deadline), "Simulated legal reservation failed")
                    budget083.returned(ledger, ordinal, nested_reply)
            last_direct = direct(17)[1]
        all_rows = budget083.snapshot(ledger)
    need(inner == ["admitted", "admitted", "budget"] and last_direct == "budget"
         and all_rows["formal_outer_admitted"] == 16 and all_rows["formal_nested_admitted"] == 2,
         "Nested child requests did not share the original combined ceiling")
    return {"status": "passed", "offline_control_only": True, "direct_after_nested": last_direct,
            "child_decisions": inner, "combined": all_rows, "raw_parent_sha256": sha256(raw).hexdigest(),
            "unchanged_absolute_deadline_ns": deadline, "no_blender_or_child_process_started": True}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    args = cli.parse_args()
    need(args.generation.isidentifier(), "Replay generation stayed outside its private leaf")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    record = {"status": "passed", "historical_actual": actual_082(), "controlled_cost_boundary": counter_control(out),
              "source": {path.name: pin(path) for path in (Path(__file__), Path(budget083.__file__), Path(relay.__file__))},
              "new_model_turns": 0, "new_blender": 0}
    print(put(out / "SUMMARY.json", record))
