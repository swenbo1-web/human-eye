"""Replay 079's real admitted, rejected and acknowledged same-thread frames."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_regional_reference_check_079" / "consumer"))
import app079 as prior
from audit_q2_079 import attest
import meter078
import relay080 as relay

counter = relay.counter
need, pin, put, read, old = prior.need, prior.pin, prior.put, prior.read, prior.old
ROOT = prior.ROOT.parent / "M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080"


def provider_requests(leaf):
    attempts = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")["attempts"]
    paths = {row["provider"]["wrapper_pid"] for row in attempts if row.get("provider")}
    decoded = {}
    for pid in paths:
        path = leaf / "service_wire" / str(pid) / "IN.jsonl"
        with path.open("rb") as wire:
            while line := wire.readline():
                offset = wire.tell() - len(line)
                frame = json.loads(line)
                bound = counter.relay_identity(frame) if frame.get("method") == "tools/call" else None
                if bound:
                    key = bound[0]
                    need(key not in decoded, "Original wrapper attempted the same execution twice")
                    decoded[key] = (path, offset, line, frame)
    return attempts, decoded


def same_thread(source, dst, case):
    dst.mkdir(parents=True, exist_ok=False)
    for n in (1, 2):
        (dst / f"turn_{n}").mkdir()
    first = read(source / "turn_1/TURN.json")
    second = read(source / "turn_2/TURN.json")
    submitted = read(source / "SECOND_QUESTION_WRITE_WINDOW.json")
    window = read(source / "MODEL_WINDOW.json")
    put(dst / "MODEL_WINDOW.json", window)
    put(dst / "turn_1/TURN.json", {k: first[k] for k in ("status", "turn_id", "turn_terminal_ns")})
    put(dst / "turn_2/PROMPT.json", read(source / "turn_2/PROMPT.json"))
    attempts, streams = provider_requests(source)
    expected = {row["execution_id"]: row for row in attempts}
    rx = source / "app_protocol/RX.jsonl"
    offsets = {x["offset"]: x["at_ns"] for _, x in old.stream(rx.with_name("RX_TIMES.jsonl"))}
    ledger = old.APP.SERVICE.SETUP.new(dst / "BUDGET.sqlite", "080-previous-actual", relay.CAP)
    seen, old_labels, ack = {}, {}, None
    with patch.object(counter, "CAP", relay.CAP), patch.object(meter078, "QUESTIONS", prior.QUESTIONS[case]):
        relay.inherited.init(ledger)
        relay.inherited.bind_operator(ledger, window["thread_id"])
        counter.bind_thread(ledger, window["thread_id"])
        relay.prepare_questions(ledger)
        old.APP.arm(ledger, window["begin_ns"], window["absolute_deadline_ns"])
        relay.inherited.transition(ledger, "setup", "formal")
        meter = meter078.SecondTurnObserver(dst, counter.observe)
        for offset, frame in old.stream(rx):
            stamp = offsets[offset]
            if frame.get("id") == submitted["turn_start_transport_id"]:
                relay.allow_second_question(ledger, submitted["posted_ns"])
                meter.posted(submitted)
                ack = {"frame": frame, "offset": offset, "at_ns": stamp}
            meter(ledger, stamp, frame)
            row = counter.app_execution(frame)
            if row is None:
                continue
            identifier, thread, turn, tool, kind, _ = row
            provider = expected[identifier].get("provider")
            if not provider:
                continue
            if kind == "item/completed" and provider["reason"] == "budget":
                old_labels[expected[identifier]["ordinal"]] = frame["params"]["item"]["result"]["content"][0]["text"]
            if kind != "item/started":
                continue
            path, at, line, incoming = streams[identifier]
            need(sha256(line).hexdigest() == provider["sha256"] and
                 counter.relay_identity(incoming)[:3] == (identifier, thread, turn), "Original app, relay, frame hash mismatch")
            with counter.connect(ledger) as db, patch.object(counter, "perf_counter_ns", return_value=provider["decided_ns"]):
                _, reason, resolved_deadline = counter.admit(db, provider["namespace"], incoming, line, allowed=True)
            need(reason == provider["reason"] and resolved_deadline == window["absolute_deadline_ns"],
                 "Strict historical admission or deadline changed")
            value = relay.denial(ledger, incoming["id"], reason) if reason == "budget" else None
            seen[expected[identifier]["ordinal"]] = {
                "execution_id": identifier, "turn_id": turn, "business_route": reason, "original_app_offset": offset,
                "original_provider_frame": {"file": str(path), "offset": at, "sha256": sha256(line).hexdigest()},
                "original_forwarded": provider["wire_sent_ns"] is not None,
                "original_returned": provider["wire_returned_ns"] is not None,
                "new_denial_text": None if value is None else value["result"]["content"][0]["text"],
            }
    need(ack is not None and meter.advanced and seen[18]["business_route"] == "admitted" and
         seen[18]["original_forwarded"] and seen[18]["original_returned"] and seen[19]["business_route"] == "budget"
         and not seen[19]["original_forwarded"] and not seen[19]["original_returned"]
         and seen[20]["turn_id"] == second["turn_id"] and not seen[20]["original_forwarded"] and
         sorted(set(old_labels.values())) == ["The 12-call review budget has been used. No downstream tool was called."] and
         all(row["new_denial_text"] == "The 18-call review budget has been used. No downstream tool was called."
             for k, row in seen.items() if k >= 19),
         "18th business, 19th rejected or actual Q2 carry-over proof invalid")
    return put(dst / "RESULT.json", {"status": "passed", "source_app": pin(rx), "source_attempts": pin(source / "COMBINED_BUSINESS_ATTEMPTS.json"),
              "q2_ack": ack, "budget_transitions": seen, "original_actual_app_text": old_labels,
              "first_turn": first["turn_id"], "second_turn": second["turn_id"], "window": window,
              "same_thread_meter_advance": pin(dst / "METER_ADVANCE_AFTER_FIRST_TURN.json"),
              "new_blender": 0, "new_model": 0})


def verify(out):
    old_real_q2 = prior.ROOT / "consumer/q2_smoke_001"
    original = read(old_real_q2 / "QUALIFIED_RECOVERED.json")
    need(attest(old_real_q2) == original and len(original["second_turn_exact_receipts"]) >= 1
         and original["second_turn_exact_receipts"][0]["reply_text_bytes"] == 4800,
         "Unchanged inherited two-turn real App qualification could not be reproduced")
    paths = {s: same_thread(prior.ROOT / "consumer/formal_001" / s, out / s, "artec")
             for s in ("artec_A", "artec_B")}
    return put(out / "SUMMARY.json", {"status": "passed", "historical_cap_replay": paths,
              "inherited_real_q2_no_new_turn": pin(old_real_q2 / "QUALIFIED_RECOVERED.json"),
              "display_change_only": pin(Path(relay.__file__)), "model_calls": 0, "blender_started": 0})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    print(verify(ROOT / "consumer" / cli.parse_args().generation))
