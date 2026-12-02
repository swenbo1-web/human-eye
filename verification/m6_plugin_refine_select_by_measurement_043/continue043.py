"""Recover live first-turn App evidence and run only the untouched 043 suffix."""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import model043 as model

APP = model.APP
wire = model.wire
run = model.run
need, read, pin, checked, put, now = model.need, model.read, model.pin, model.checked, model.put, model.now
OriginalApp = APP.ctl.r1.App
SUFFIX = ("s03", "s04")


class LiveApp(OriginalApp):
    """Keep the same archived App frames visible before they enter the queue."""

    def _read(self, stream, leaf, listen):
        if not listen:
            return super()._read(stream, leaf, listen)
        offset = 0
        with (self.archive / leaf).open("xb", buffering=0) as raw:
            with (self.archive / "RX_TIMES.jsonl").open("xb", buffering=0) as timing:
                for line in iter(stream.readline, b""):
                    stamp = now()
                    clock = {"at_ns": stamp, "bytes": len(line), "offset": offset}
                    mark = (json.dumps(clock, separators=(",", ":")) + "\n").encode("utf8")
                    need(raw.write(line) == len(line) and timing.write(mark) == len(mark),
                         "Could not archive the exact App frame before delivery")
                    offset += len(line)
                    self.messages.put((stamp, line))
        self.messages.put((now(), None))


def prefix(path, thread_id, turn_id, terminal_ns):
    """Use only contiguous, complete bytes through this terminal receipt."""
    clock_bytes = (path / "RX_TIMES.jsonl").read_bytes()
    clocks = clock_bytes.split(b"\n")[:-1]
    records, cursor = [], 0
    with (path / "RX.jsonl").open("rb") as raw:
        for line in clocks:
            clock = json.loads(line)
            need(clock["offset"] == cursor and clock["bytes"] > 0
                 and (not records or clock["at_ns"] >= records[-1][0]["at_ns"]),
                 "App raw clock chain is incomplete or out of order")
            cursor += clock["bytes"]
            frame = raw.read(clock["bytes"])
            need(len(frame) == clock["bytes"] and frame.endswith(b"\n"), "Incomplete App frame")
            message = json.loads(frame)
            records.append(({**clock, "sha256": sha256(frame).hexdigest()}, message))
            if message.get("method") == "turn/completed":
                params = message["params"]
                if params.get("threadId") == thread_id and params["turn"]["id"] == turn_id:
                    need(clock["at_ns"] == terminal_ns, "App first turn and live prefix timestamps disagree")
                    return records
    raise ValueError("Actual first turn terminal is missing from its live App prefix")


def check_transport(out):
    """Exercise data visibility before writer exit and ignore a torn trailing event."""
    with TemporaryDirectory(prefix="he043_transport_") as sandbox:
        path = Path(sandbox)
        host = LiveApp.__new__(LiveApp)
        host.archive, host.messages = path, Queue()
        early = b'{"id":1,"result":{}}\n'
        complete = (b'{"method":"turn/completed","params":{"threadId":"fixture-thread",'
                    b'"turn":{"id":"fixture-turn","status":"completed"}}}\n')
        late = b'{"method":"thread/tokenUsage/updated","params":{"turnId":"fixture-turn"}}\n'
        checks = {}

        class ScriptedStream(BytesIO):
            def readline(self):
                if self.tell() == len(early + complete):
                    first_stamp, first = host.messages.get_nowait()
                    terminal_stamp, terminal = host.messages.get_nowait()
                    records = prefix(path, "fixture-thread", "fixture-turn", terminal_stamp)
                    need(records[0][0]["at_ns"] == first_stamp and first == early and terminal == complete
                         and [record[0]["sha256"] for record in records]
                         == [sha256(data).hexdigest() for data in (early, complete)],
                         "Independent consumer could not read exact live frames")
                    checks["while_writer_open"] = True
                    try:
                        prefix(path, "wrong-thread", "fixture-turn", terminal_stamp)
                    except ValueError:
                        checks["foreign_thread_rejected"] = True
                    else:
                        raise AssertionError("Wrong thread passed")
                return super().readline()

        host._read(ScriptedStream(early + complete + late), "RX.jsonl", True)
        rows = (path / "RX_TIMES.jsonl").read_bytes().splitlines()
        terminal_stamp = json.loads(rows[1])["at_ns"]
        with (path / "RX_TIMES.jsonl").open("ab") as f:
            f.write(b'{"offset":')
        with (path / "RX.jsonl").open("ab") as f:
            f.write(b'{"method":')
        checks["complete_post_terminal_frame_and_torn_tail_ignored"] = len(
            prefix(path, "fixture-thread", "fixture-turn", terminal_stamp)) == 2
        need(all(checks.values()) and len(checks) == 3, "Zero-model control was incomplete")
    put(out, {"status": "pass", "models": 0, "blender_processes": 0, "checks": checks,
              "controller": pin(Path(__file__)), "checked_ns": now()})


def recover(source, gate_path, check_path, generation):
    baseline = read(source)
    old_claim = read(checked(baseline["release"]))
    need(Path(old_claim["generation"]) == source.parent and old_claim["preflight"] == pin(gate_path)
         and tuple(old_claim["order"]) == run.ORDER, "Continuation does not bind the original formal claim")
    preflight = read(gate_path)
    need(preflight["status"] == "pass" and preflight["model_turns"] == [0, 0]
         and preflight["sources"] == model.pins(), "Original ordinary App and source gates changed")
    need(read(checked(preflight["engine"]))["status"] == "pass", "Original actual delivery gate changed")
    model.verify_catalogs(preflight["gates"])
    check = read(check_path)
    need(check["status"] == "pass" and check["models"] == 0 and check["controller"] == pin(Path(__file__)),
         "Live transport controller lacks a matching zero-model check")
    rows = baseline["slots"]
    need(tuple(item["id"] for item in rows) == run.ORDER and baseline["status"] == "held",
         "Original controller has not closed at the untouched suffix")
    for item in rows[:2]:
        receipt = read(checked(item["receipt"]))
        original_leaf = Path(item["receipt"]["path"]).parent
        need(len(APP.ctl.prior.observed_transmit(original_leaf)) == item["observed_turn_submissions"]
             and item["observed_turn_submissions"] in (1, 2) and not model.unsafe(receipt),
             "Original first pair has an unsafe state or uncertain submission")
        for relay in receipt["relay_shutdown"].values():
            need(isinstance(relay, dict) and relay, "Original process closure receipts missing")
    paused = source.parent / SUFFIX[0]
    marker = paused / "CONTROLLER_HOLD.json"
    need(read(marker)["slot"] == SUFFIX[0] and "leaf mkdir" in read(marker)["blocked_before"],
         "No explicit untouched-suffix transport hold")
    held = read(checked(rows[2]["receipt"]))
    need(rows[2]["id"] == held["id"] == SUFFIX[0] and held.get("held") is True
         and "FileExistsError" in held["gui_cleanup_failure"] and not held["turns"]
         and set(p.name for p in paused.iterdir()) == {"CONTROLLER_HOLD.json", "RESULT.json"}
         and rows[3]["id"] == SUFFIX[1] and rows[3]["status"] == "unrun_custody"
         and rows[3]["observed_turn_submissions"] == 0 and not (source.parent / SUFFIX[1]).exists(),
         "Both remaining slots must be proven never started or submitted")

    begin = now()
    destination = model.destination(generation)
    claim = run.ROOT / "runtime" / "FORMAL_CONTINUATION_CLAIM.json"
    with claim.open("x", encoding="utf8", newline="\n") as out:
        json.dump({"controller": pin(Path(__file__)), "original_result": pin(source), "hold": pin(marker),
                   "original_preflight": pin(gate_path), "zero_model_check": pin(check_path),
                   "slots": SUFFIX, "began_ns": begin, "wall_seconds": 540, "business_attempts": 30,
                   "destination": str(destination)}, out, ensure_ascii=False)
        out.write("\n")

    original_gate = wire.first_turn_gate
    loader = wire.STOCK.transport.scaffold.prior.base.audit023.run.SETUP.ctl
    original_load = loader.load

    def live_gate(leaf, *, turn_path, budget_record, active_draft):
        turn = read(turn_path)
        prompt = read(turn_path.with_name("PROMPT.json"))

        def load(name, path):
            parser = original_load(name, path)
            if name == "stroke038_app_envelopes":
                parser.app_frames = lambda files: prefix(files, prompt["threadId"],
                                                          turn["turn_id"], turn["turn_terminal_ns"])
            return parser

        with patch.object(loader, "load", load):
            return original_gate(leaf, turn_path=turn_path, budget_record=budget_record,
                                 active_draft=active_draft)

    APP.ctl.r1.old_app.frozen_settings = model.prior.PREVIOUS.child_settings
    run.SERVICE.APP.old.accounting.install(SimpleNamespace(attempt=lambda: None), APP.ctl,
                                           SimpleNamespace(close_owned=lambda *_: None), put)
    combined = list(rows[:2])
    safety_hold = False
    with patch.object(APP.ctl.r1, "App", LiveApp), patch.object(wire, "first_turn_gate", live_gate):
        for slot in SUFFIX:
            arm = model.ARMS[slot]
            summary = {"id": slot, "arm": arm, "basis": model.BASES[slot], "status": "unrun_custody",
                       "observed_turn_submissions": 0, "attempts": []}
            if not safety_hold:
                leaf = destination / slot
                result = model.attempt(leaf, slot, gate=preflight["gates"][arm])
                receipt = pin(leaf / "RESULT.json")
                summary.update(status=result["status"], observed_turn_submissions=result["observed_turn_submissions"],
                               receipt=receipt, attempts=[receipt])
                safety_hold = result["held"]
            put(destination / (slot + "_STATUS.json"), summary)
            combined.append(summary)
    put(destination / "RESULT.json", {
        "status": "held" if safety_hold else "complete", "release": pin(claim), "slots": combined,
        "original_wave": pin(source), "continuation_wall_ns": now() - begin,
        "wall_ns_since_original_claim": now() - old_claim["claimed_ns"],
        "model_sessions": sum((item["observed_turn_submissions"] or 0) > 0 for item in combined),
        "model_turns": sum(item["observed_turn_submissions"] or 0 for item in combined),
        "unknown_submissions": sum(item["observed_turn_submissions"] is None for item in combined),
        "paid_api_calls": 0, "cash_billing_observed": False})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check")
    check.add_argument("--output", type=Path, required=True)
    run_more = commands.add_parser("formal-suffix")
    for name in ("original", "preflight", "check"):
        run_more.add_argument("--" + name, type=Path, required=True)
    run_more.add_argument("--generation", required=True)
    args = parser.parse_args()
    if args.command == "check":
        check_transport(args.output)
    else:
        recover(args.original, args.preflight, args.check, args.generation)


if __name__ == "__main__":
    main()
