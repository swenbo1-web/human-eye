"""Verify the acknowledged same-thread meter advance on archived real App frames."""
from argparse import ArgumentParser
from pathlib import Path
from unittest.mock import patch

from app078 import ROOT, need, old, pin, put, read, relay
from meter078 import SecondTurnObserver


def replay(source, leaf):
    leaf.mkdir(parents=True, exist_ok=False)
    first_path = source / "turn_1/TURN.json"
    second_path = source / "turn_2/TURN.json"
    first, second = read(first_path), read(second_path)
    receipt = read(source / "SECOND_QUESTION_WRITE_WINDOW.json")
    window = read(source / "MODEL_WINDOW.json")
    for n in ("turn_1", "turn_2"):
        (leaf / n).mkdir()
    put(leaf / "MODEL_WINDOW.json", window)
    put(leaf / "turn_1/TURN.json", {k: first[k] for k in ("status", "turn_id", "turn_terminal_ns")})
    put(leaf / "turn_2/PROMPT.json", read(source / "turn_2/PROMPT.json"))
    raw = source / "app_protocol/RX.jsonl"
    times = {row["offset"]: row["at_ns"] for _, row in old.stream(source / "app_protocol/RX_TIMES.jsonl")}
    ledger = old.APP.SERVICE.SETUP.new(leaf / "BUDGET.sqlite", "recorded-meter-frame-check", relay.CAP)
    with patch.object(relay.counter, "CAP", relay.CAP):
        relay.inherited.init(ledger)
        relay.inherited.bind_operator(ledger, window["thread_id"])
        relay.counter.bind_thread(ledger, window["thread_id"])
        relay.prepare_questions(ledger)
        old.APP.arm(ledger, window["begin_ns"], window["absolute_deadline_ns"])
        relay.inherited.transition(ledger, "setup", "formal")
        meter = SecondTurnObserver(leaf, relay.counter.observe)
        acknowledged, rejected, replayed = None, None, None
        for offset, frame in old.stream(raw):
            stamp = times[offset]
            if frame.get("id") == receipt["turn_start_transport_id"]:
                acknowledged = {"offset": offset, "stamp": stamp, "transport_id": frame["id"]}
                relay.allow_second_question(ledger, receipt["posted_ns"])
                # Same ordering is allowed if the acknowledgement arrived just
                # before send_request returned to the caller.
                meter(ledger, stamp, frame)
                meter.posted(receipt)
                continue
            caught = relay.counter.app_execution(frame)
            if caught is not None and caught[2] == second["turn_id"]:
                need(acknowledged and meter.advanced and meter.first_terminal[1] == first["turn_id"],
                     "Q2 arrived without a genuine prior terminal and acknowledgement")
                with relay.counter.connect(ledger) as db:
                    actual = db.execute("SELECT ordinal,execution_id FROM attempts_r1 ORDER BY ordinal").fetchall()
                rejected = read(source / "COUNTER_OBSERVER_ERROR.json")["reason"]
                need("r1_app_exec_outside_bound_turn" in rejected, "The replay did not target the original real failure")
                meter(ledger, stamp, frame)
                with relay.counter.connect(ledger) as db:
                    final = db.execute("SELECT ordinal,execution_id FROM attempts_r1 ORDER BY ordinal").fetchall()
                    active = db.execute("SELECT thread_id,turn_id FROM r1_thread").fetchone()
                need(final[:-1] == actual and final[-1] == (len(actual) + 1, caught[0])
                     and tuple(active) == (window["thread_id"], second["turn_id"]),
                     "Accepting the authentic Q2 frame changed prior execution accounting")
                replayed = {"actual_offset": offset, "actual_stamp_ns": stamp, "execution_id": caught[0],
                            "old_attempts": len(actual), "ordinal_after_advance": final[-1][0]}
                break
            meter(ledger, stamp, frame)
        need(replayed is not None and acknowledged and rejected, "Missing authentic Q2 evidence")
    report = {"status": "passed", "zero_model": True, "zero_Blender": True,
              "actual_first_and_second_source": [pin(first_path), pin(second_path)], "actual_ack": acknowledged,
              "original_failure": rejected, "actual_q2_business_frame": replayed,
              "window": window, "verified_replay_binding": pin(leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json")}
    put(leaf / "RESULT.json", report)
    return pin(leaf / "RESULT.json")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--output", default="meter_regression")
    args = cli.parse_args()
    raw = ROOT / "consumer" / args.generation
    out = ROOT / "consumer" / args.output
    for key in ("artec_A", "artec_B"):
        print(key, replay(raw / key, out / key), flush=True)
