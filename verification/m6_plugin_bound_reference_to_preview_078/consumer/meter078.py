"""Move the inherited single-turn meter to the acknowledged second turn in place."""
from argparse import ArgumentParser
import json
from pathlib import Path
from threading import Lock
from time import perf_counter_ns, sleep

from app078 import QUESTIONS, ROOT, pin, put, read, relay


def acknowledgement(path, wanted, deadline):
    with path.open("rb") as stream:
        while perf_counter_ns() < deadline:
            offset = stream.tell()
            line = stream.readline()
            if not line.endswith(b"\n"):
                stream.seek(offset)
                sleep(.025)
                continue
            row = json.loads(line)
            if row.get("id") == wanted:
                return {"offset": offset, "frame": row}
    raise TimeoutError("No actual second-turn acknowledgement before its unchanged deadline")


def recover(leaf, deadline):
    second = leaf / "SECOND_QUESTION_WRITE_WINDOW.json"
    result = leaf / "RESULT.json"
    while not second.is_file() and not result.is_file() and perf_counter_ns() < deadline:
        sleep(.03)
    if not second.is_file() or result.is_file():
        return None
    submitted = read(second)
    window = read(leaf / "MODEL_WINDOW.json")
    first = read(leaf / "turn_1/TURN.json")
    deadline = window["absolute_deadline_ns"]
    request_id = submitted["turn_start_transport_id"]
    ack = acknowledgement(leaf / "app_protocol/RX.jsonl", request_id, deadline)
    return advance(leaf, window, first, submitted, ack)


def advance(leaf, window, first, submitted, ack):
    prompt = read(leaf / "turn_2/PROMPT.json")
    deadline = window["absolute_deadline_ns"]
    result = leaf / "RESULT.json"
    if not (prompt["input"] == [{"type": "text", "text": QUESTIONS[1], "text_elements": []}]
            and prompt["threadId"] == window["thread_id"] and first["status"] == "pass"
            and first["turn_terminal_ns"] < submitted["posted_ns"] < deadline
            and ack["frame"]["id"] == submitted["turn_start_transport_id"]
            and submitted["same_deadline_ns"] == deadline):
        raise ValueError("The submitted second question is outside the originally admitted model thread")
    next_turn = ack["frame"]["result"]["turn"]["id"]
    if not next_turn or next_turn == first["turn_id"]:
        raise ValueError("The ordinary second-turn acknowledgement does not identify a fresh turn")
    with relay.counter.connect(leaf / "BUDGET.sqlite") as db, relay.counter._transaction(db):
        gate_before = tuple(db.execute("SELECT cap,begin_ns,deadline_ns,closed_ns FROM gate").fetchone())
        old = tuple(db.execute("SELECT thread_id,turn_id FROM r1_thread").fetchone())
        attempts = [tuple(x) for x in db.execute("SELECT ordinal,execution_id,relay_sequence FROM attempts_r1 ORDER BY ordinal")]
        if (gate_before != (window["both_questions_share_limit"], window["begin_ns"], deadline, None)
                or old[0] != window["thread_id"] or old[1] not in (None, first["turn_id"])
                or result.exists() or (leaf / "turn_2/TURN.json").exists()):
            raise ValueError("The existing formal slot can no longer be safely advanced in place")
        db.execute("UPDATE r1_thread SET turn_id=?", (next_turn,))
        gate_after = tuple(db.execute("SELECT cap,begin_ns,deadline_ns,closed_ns FROM gate").fetchone())
        preserved = attempts == [tuple(x) for x in db.execute(
            "SELECT ordinal,execution_id,relay_sequence FROM attempts_r1 ORDER BY ordinal")]
        if gate_before != gate_after or not preserved:
            raise ValueError("Retaining the exact prior execution ledger failed")
    path = leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json"
    put(path, {"actual_transport_ack": ack, "previous_turn_id": old[1], "second_turn_id": next_turn,
               "thread_id": old[0], "previous_execution_ordinals_and_ids": attempts,
               "cap_begin_deadline_closed_before": gate_before, "cap_begin_deadline_closed_after": gate_after,
               "first_budget_consumed_preserved": preserved, "observed_ns": perf_counter_ns()})
    return pin(path)


class SecondTurnObserver:
    """Bind a second turn before admitting its first business event on the same pipe."""

    def __init__(self, leaf, observe):
        self.leaf = leaf
        self.observe_one = observe
        self.lock = Lock()
        self.first_terminal = None
        self.outstanding = None
        self.acks = {}
        self.advanced = False

    def posted(self, receipt):
        with self.lock:
            if self.outstanding is not None or self.advanced:
                raise ValueError("A second-turn transport submission is already recorded")
            self.outstanding = receipt
            self._advance_when_acknowledged()

    def __call__(self, ledger, stamp, frame):
        with self.lock:
            if frame.get("method") == "turn/completed":
                details = frame["params"]
                active = details["turn"]
                if self.first_terminal is None and active["status"] == "completed":
                    self.first_terminal = (details["threadId"], active["id"])
            reply = frame.get("result")
            if "id" in frame and isinstance(reply, dict) and "turn" in reply:
                self.acks[frame["id"]] = {"at_ns": stamp, "frame": frame}
            self._advance_when_acknowledged()
        self.observe_one(ledger, stamp, frame)

    def _advance_when_acknowledged(self):
        if self.outstanding is None or self.advanced:
            return
        received = self.acks.get(self.outstanding["turn_start_transport_id"])
        if received is None:
            return
        window = read(self.leaf / "MODEL_WINDOW.json")
        first = read(self.leaf / "turn_1/TURN.json")
        if self.first_terminal != (window["thread_id"], first["turn_id"]):
            raise ValueError("The ordinary App's preceding actual terminal was not observed")
        advance(self.leaf, window, first, self.outstanding, received)
        self.advanced = True


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    args = cli.parse_args()
    formal = ROOT / "consumer" / args.generation
    for slot in ("artec_B", "wind_B"):
        try:
            print(slot, recover(formal / slot, perf_counter_ns() + 600_000_000_000), flush=True)
        except (KeyError, OSError, TimeoutError, ValueError) as exc:
            if (formal / slot).is_dir():
                put(formal / slot / "METER_ADVANCE_FAILURE.json",
                    {"reason": str(exc), "observed_ns": perf_counter_ns(), "no_retry_or_turn_submission": True})
            print(slot, str(exc), flush=True)
