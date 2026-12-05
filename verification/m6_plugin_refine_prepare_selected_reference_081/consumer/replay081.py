"""Freeze 081 wording and replay unchanged admission on exact 080 provider/App frames."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_concise_reference_review_080" / "consumer"))
import app080 as last
from replay080 import provider_requests
import meter078
import relay081 as relay

old = last.old
need, pin, put, read, checked = last.need, last.pin, last.put, last.read, last.checked
ROOT = last.ROOT.parent / "M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081"
ORDER = ("artec_B", "artec_A", "wind_B")
PLANNING_CHECK = ("17fd0ed06af5d8197e91d79be29e372028d08ed4:"
                  "verification/m6_refine_prepare_selected_reference_081_preflight/CHECK.json")


def replay(source, out):
    out.mkdir(parents=True, exist_ok=False)
    for n in (1, 2):
        (out / f"turn_{n}").mkdir()
    window = read(source / "MODEL_WINDOW.json")
    first = read(source / "turn_1/TURN.json")
    second = read(source / "turn_2/TURN.json")
    submit = read(source / "SECOND_QUESTION_WRITE_WINDOW.json")
    put(out / "MODEL_WINDOW.json", window)
    put(out / "turn_1/TURN.json", {k: first[k] for k in ("status", "turn_id", "turn_terminal_ns")})
    put(out / "turn_2/PROMPT.json", read(source / "turn_2/PROMPT.json"))
    attempts, frames = provider_requests(source)
    expected = {row["execution_id"]: row for row in attempts}
    raw = source / "app_protocol/RX.jsonl"
    times = {row["offset"]: row["at_ns"] for _, row in old.old.stream(raw.with_name("RX_TIMES.jsonl"))}
    counter = relay.counter
    dbfile = old.old.APP.SERVICE.SETUP.new(out / "BUDGET.sqlite", "081-recorded-080", relay.CAP)
    actual, rejected = {}, None
    with patch.object(counter, "CAP", relay.CAP), patch.object(meter078, "QUESTIONS", old.ARTEC):
        relay.inherited.init(dbfile)
        relay.inherited.bind_operator(dbfile, window["thread_id"])
        counter.bind_thread(dbfile, window["thread_id"])
        relay.prepare_questions(dbfile)
        old.old.APP.arm(dbfile, window["begin_ns"], window["absolute_deadline_ns"])
        relay.inherited.transition(dbfile, "setup", "formal")
        watch = meter078.SecondTurnObserver(out, counter.observe)
        for offset, frame in old.old.stream(raw):
            stamp = times[offset]
            if frame.get("id") == submit["turn_start_transport_id"]:
                relay.allow_second_question(dbfile, submit["posted_ns"])
                watch.posted(submit)
            watch(dbfile, stamp, frame)
            row = counter.app_execution(frame)
            if not row:
                continue
            identity, thread, turn, _, kind, _ = row
            count = expected[identity]["ordinal"]
            previous = expected[identity]["provider"]
            if kind == "item/completed" and count == 19:
                rejected = frame["params"]["item"]["result"]["content"][0]["text"]
            if kind != "item/started" or previous is None:
                continue
            path, wire_offset, wire, request = frames[identity]
            need(sha256(wire).hexdigest() == previous["sha256"] and
                 counter.relay_identity(request)[:3] == (identity, thread, turn), "Prior 080 provider frame changed")
            with counter.connect(dbfile) as db, patch.object(counter, "perf_counter_ns", return_value=previous["decided_ns"]):
                _, response, deadline = counter.admit(db, previous["namespace"], request, wire, allowed=True)
            need(response == previous["reason"] and deadline == window["absolute_deadline_ns"],
                 "Existing shared meter or absolute deadline changed")
            actual[count] = {"execution_id": identity, "turn_id": turn, "app_offset": offset, "provider_raw": {
                "path": str(path), "offset": wire_offset, "sha256": sha256(wire).hexdigest()},
                "routing": response, "old_sent": previous.get("wire_sent_ns"),
                "old_returned": previous.get("wire_returned_ns"), "operation": request["params"]["arguments"].get("op"),
                "display": relay.denial(dbfile, request["id"], response)["result"]["content"][0]["text"]
                if response == "budget" else None}
    need(watch.advanced and actual[18]["routing"] == "admitted" and actual[18]["old_returned"] and
         actual[19]["routing"] == "budget" and actual[19]["old_sent"] is None and actual[19]["old_returned"] is None
         and actual[18]["turn_id"] == actual[19]["turn_id"] == second["turn_id"] and
         rejected == actual[19]["display"] == "The 18-call review budget has been used. No downstream tool was called.",
         "True Q2 nth boundary or existing exact denial text not reproduced")
    return put(out / "RESULT.json", {"status": "passed", "ordinal_18_19": {key: actual[key] for key in (18, 19)},
              "all_actual_tasks": actual, "actual_original_app": pin(raw), "original_ledger": pin(source / "COMBINED_BUSINESS_ATTEMPTS.json"),
              "actual_q2_advance": pin(out / "METER_ADVANCE_AFTER_FIRST_TURN.json"), "new_model_turns": 0})


def freeze(out):
    raw = subprocess.check_output(["git", "show", PLANNING_CHECK])
    expected = json.loads(raw)
    codes = {slot: [sha256(t.encode("utf8")).hexdigest() for t in old.QUESTIONS[slot.split("_")[0]]] for slot in ORDER}
    need(codes == expected["formal_prompt_sha256"] and
         expected["unchanged_budget"] == {"calls": relay.CAP, "shared_ns": old.WINDOW_NS},
         "081 prompt bytes or shared limits differ from fixed contract")
    previous = last.ROOT / "consumer/formal_001"
    attempts, requests = provider_requests(previous / "artec_B")
    chosen = next(task for task in attempts if task["ordinal"] == 13)
    path, offset, content, frame = requests[chosen["execution_id"]]
    args = frame["params"]["arguments"]
    need(set(args) == {"op", "session_id", "target", "reference", "preserve", "feature"} and
         args["op"] == "compare_reference" and chosen["provider"]["wire_returned_ns"]
         and sha256(content).hexdigest() == chosen["provider"]["sha256"], "Historical actual public point choice changed")
    sections = {slot: replay(previous / slot, out / slot) for slot in ("artec_A", "artec_B")}
    return put(out / "SUMMARY.json", {"status": "passed", "planning_object": PLANNING_CHECK, "planning_sha256": sha256(raw).hexdigest(),
              "order": list(ORDER), "frozen_prompt_sha": codes, "counter_replay": sections,
              "public_engineering_point_choice": {"source": pin(path), "offset": offset, "original_app_execution": chosen["execution_id"],
                   "comparison_args": args, "preparation_args": {**args, "op": relay.PREPARE, "strength": "moderate"},
                   "strength_origin": "Explicit 081 operator control. 080 ordinal 13 did not choose strength."},
              "router": pin(Path(relay.__file__)), "new_model_turns": 0, "new_blender": 0})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    print(freeze(ROOT / "consumer" / cli.parse_args().generation))
