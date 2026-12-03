"""Attach the original execution-id counter to already-frozen real second-turn App frames."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns as now, sleep

from relay_vision066 import controller


counter = controller.counter


def complete_lines(path):
    for line in path.read_bytes().splitlines(keepends=True):
        if line.endswith(b"\n"):
            yield json.loads(line)


def activate(slot, log, seen):
    db = slot / "BUDGET.sqlite"
    app = slot / "app_protocol"
    sent, got, times = (app / name for name in ("TX.jsonl", "RX.jsonl", "RX_TIMES.jsonl"))
    if not (slot / "FIRST_DECISION_FROZEN.json").is_file() or not all(path.is_file() for path in (db, sent, got, times)):
        return
    turns = [row for row in complete_lines(sent) if row.get("method") == "turn/start"]
    if len(turns) != 2:
        return
    thread = turns[1]["params"]["threadId"]
    received = list(complete_lines(got))
    response = next((row for row in received if row.get("id") == turns[1]["id"] and "result" in row), None)
    if not response:
        return
    turn = response["result"]["turn"]["id"]
    if slot not in seen:
        with counter.connect(db) as stream, counter._transaction(stream):
            phase, expected, _ = stream.execute("SELECT * FROM phase063").fetchone()
            bound = stream.execute("SELECT thread_id,turn_id FROM r1_thread").fetchone()
            closed, = stream.execute("SELECT closed_ns FROM gate").fetchone()
        if closed is not None:
            seen[slot] = None
            return
        counter.require(phase == "formal" and expected == thread and bound == (None, None),
                        "Existing counter observer or wrong actual second-turn identity")
        counter.bind_thread(db, thread)
        seen[slot] = set()
        log.write(json.dumps({"event": "bound_existing_app", "slot": slot.name, "thread": thread,
                              "turn": turn, "at_ns": now()})+"\n")
        log.flush()
    if seen[slot] is None:
        return
    stamps = list(complete_lines(times))
    for index, (frame, clock) in enumerate(zip(received, stamps)):
        execution = counter.app_execution(frame)
        if index in seen[slot] or execution is None or execution[1] != thread or execution[2] != turn:
            continue
        counter.observe(db, clock["at_ns"], frame)
        seen[slot].add(index)
        log.write(json.dumps({"event": "observed_real_app_frame", "slot": slot.name, "input_offset": clock["offset"],
                              "actual_ns": clock["at_ns"], "observed_ns": now(), "execution": execution}) + "\n")
        log.flush()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("formal", type=Path)
    cli.add_argument("journal", type=Path)
    args = cli.parse_args()
    limit = now() + 600_000_000_000
    seen = {}
    with args.journal.open("x", encoding="utf8") as log:
        while not (args.formal / "SUMMARY.json").is_file() and now() < limit:
            for slot in sorted(args.formal.glob("s[0-9][0-9]")):
                activate(slot, log, seen)
            sleep(.08)
