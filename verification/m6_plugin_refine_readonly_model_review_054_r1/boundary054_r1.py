"""Drive the actual isolated relay with replayed App events and an inert stdio peer."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
from queue import Queue
import subprocess
import sys
from threading import Thread
from time import perf_counter_ns, sleep

sys.path.insert(0, str(Path(__file__).resolve().parent))
import counter054_r1 as counter
import relay054_r1 as relay
from budget import arm, new
from replay054_r1 import OUTPUT, frames, location, pin, read, write


def line(value):
    return (json.dumps(value, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf8")


def inert():
    """Respond only to received tool calls; no product, Blender, or Codex code runs here."""
    for raw in iter(sys.stdin.buffer.readline, b""):
        request = json.loads(raw)
        ident = request["id"]
        body = {"received": ident, "method": request["method"], "inert": True}
        result = {"jsonrpc": "2.0", "id": ident, "result": {"isError": ident == 6,
                  "content": [{"type": "text", "text": line(body).decode().strip()}]}}
        sys.stdout.buffer.write(line(result))
        sys.stdout.buffer.flush()


def templates():
    leaf = location("s01")
    started = next(frame for _, _, frame in frames(leaf / "app_protocol/RX.jsonl")
                   if frame.get("method") == "item/started" and counter.app_execution(frame) is not None)
    execution = counter.app_execution(started)[0]
    request = next(frame for folder in (leaf / "service_wire").glob("*/IN.jsonl") for _, _, frame in frames(folder)
                   if frame.get("method") == "tools/call" and counter.relay_identity(frame)[0] == execution)
    return started, request


class Pipe:
    def __init__(self, leaf, timeout_s):
        self.leaf = leaf
        leaf.mkdir(exist_ok=False)
        self.service = leaf / "service_wire"
        self.service.mkdir()
        self.ledger = new(leaf / "BUDGET.sqlite", leaf.name, counter.CAP)
        counter.initialize(self.ledger)
        self.started, self.request = templates()
        counter.bind_thread(self.ledger, self.started["params"]["threadId"])
        config = leaf / "SERVICE_WIRE.json"
        write(config, {"server": counter.SERVER, "root": str(self.service), "ledger": str(self.ledger), "cwd": str(leaf),
                       "downstream": [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), "--inert"]})
        command = relay.command(leaf, config, sys.executable)
        write(leaf / "COMMAND.json", command)
        self.stderr = (leaf / "STDERR.bin").open("xb")
        self.archive = (leaf / "APP_EVENTS.jsonl").open("xb")
        self.proc = subprocess.Popen([command["command"], *command["args"]], cwd=command["cwd"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=self.stderr, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.results = Queue()
        self.reader = Thread(target=self._read, daemon=True)
        self.reader.start()
        deadline = perf_counter_ns() + 5_000_000_000
        while not list(self.service.glob("*/SPAWN.json")) and self.proc.poll() is None and perf_counter_ns() < deadline:
            sleep(.005)
        counter.require(bool(list(self.service.glob("*/SPAWN.json"))), "real_isolated_pipe_did_not_start")
        self.origin = perf_counter_ns()
        self.deadline = self.origin + int(timeout_s * 1e9)
        arm(self.ledger, self.origin, self.deadline)

    def _read(self):
        with (self.leaf / "CLIENT_RX.jsonl").open("xb") as archive:
            for raw in iter(self.proc.stdout.readline, b""):
                archive.write(raw)
                archive.flush()
                self.results.put((perf_counter_ns(), json.loads(raw)))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.proc.stdin.close()
        try:
            status = self.proc.wait(6)
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait(3)
            self.reader.join(3)
            self.archive.close()
            self.stderr.close()
        downstream, = list(self.service.glob("*/CLOSE.json"))
        receipt = read(downstream)
        counter.require(status == 0 and not self.reader.is_alive() and receipt["downstream_exit"] == 0
                        and receipt["readers_finished"] and not receipt["pending_tool_ids"] and not receipt["issues"],
                        "isolated_relay_boundary_cleanup_failed")

    @staticmethod
    def execution(number):
        return "exec-00000000-0000-4000-9000-" + format(number, "012x")

    def app(self, number, status=None):
        event = deepcopy(self.started)
        event["params"]["item"]["id"] = self.execution(number)
        if status is not None:
            event["method"] = "item/completed"
            event["params"]["item"]["status"] = status
        stamp = perf_counter_ns()
        self.archive.write(line({"at_ns": stamp, "frame": event}))
        self.archive.flush()
        counter.observe(self.ledger, stamp, event)

    def send(self, number):
        msg = deepcopy(self.request)
        msg["id"] = number
        msg["params"]["_meta"]["callId"] = self.execution(number)
        self.proc.stdin.write(line(msg))
        self.proc.stdin.flush()

    def result(self):
        return self.results.get(timeout=4)


def one_group(leaf):
    with Pipe(leaf, 8) as pipe:
        for number in range(1, 14):
            pipe.app(number)
        for number in range(1, 14):
            pipe.send(number)
        outputs = {frame["id"]: (stamp, frame["result"]) for stamp, frame in (pipe.result() for _ in range(13))}
        for number in range(1, 14):
            pipe.app(number, "failed" if outputs[number][1]["isError"] else "completed")
        receipt = counter.accounting(pipe.ledger)
        assert receipt["unique_combined_attempts"] == 13 and receipt["forwarded"] == receipt["returned"] == 12
        assert receipt["attempts"][5]["app_status"] == "failed" and receipt["attempts"][5]["provider"]["wire_returned_ns"]
        assert receipt["attempts"][12]["provider"]["reason"] == "budget" and outputs[13][1]["isError"]
        assert not outputs[12][1]["isError"] and outputs[12][0] < pipe.deadline
        assert len({row["model_group_id"] for row in receipt["attempts"]}) == 1
        receipt["app_received_twelfth_ns"] = outputs[12][0]
    return receipt


def arrival_and_app_only(leaf):
    with Pipe(leaf, 8) as pipe:
        pipe.app(1)
        pipe.app(1, "failed")  # A real-shaped App-only denial, without claiming an actual App ran here.
        pipe.send(2)
        deadline = perf_counter_ns() + 2_000_000_000
        while not any(path.stat().st_size for path in pipe.service.glob("*/IN.jsonl")) and perf_counter_ns() < deadline:
            sleep(.005)
        assert any(path.stat().st_size for path in pipe.service.glob("*/IN.jsonl")) and pipe.results.empty()
        assert counter.accounting(pipe.ledger)["forwarded"] == 0
        pipe.app(2)
        stamp, reply = pipe.result()
        assert reply["id"] == 2 and not reply["result"]["isError"]
        pipe.app(2, "completed")
        for number in range(3, 14):
            pipe.app(number)
            pipe.send(number)
        endings = [pipe.result()[1] for _ in range(11)]
        for record in endings:
            pipe.app(record["id"], "failed" if record["result"]["isError"] else "completed")
        receipt = counter.accounting(pipe.ledger)
        assert receipt["actual_app_only_attempts"] == [pipe.execution(1)]
        assert receipt["unique_combined_attempts"] == 13 and receipt["forwarded"] == receipt["returned"] == 11
        assert receipt["attempts"][11]["provider"]["wire_returned_ns"] and receipt["attempts"][12]["provider"]["reason"] == "budget"
        receipt["early_provider_receipt_ns"] = stamp
    return receipt


def original_deadline(leaf):
    with Pipe(leaf, .5) as pipe:
        pipe.send(1)
        stamp, reply = pipe.result()
        assert reply["result"]["isError"] and stamp >= pipe.deadline
        receipt = counter.accounting(pipe.ledger)
        request, = receipt["unbound_or_duplicate_relay_requests"]
        assert request["reason"] == "deadline" and request["wire_sent_ns"] is None and not receipt["forwarded"]
        receipt["deadline_response_ns"] = stamp
    return receipt


def main(folder, replay):
    folder.mkdir(exist_ok=False)
    cases = {}
    for label, run in (("one_group", one_group), ("arrival_and_app_only", arrival_and_app_only), ("original_deadline", original_deadline)):
        leaf = folder / label
        result = run(leaf)
        path = leaf / "RESULT.json"
        write(path, result)
        cases[label] = pin(path)
    require = counter.require
    require(read(replay)["status"] == "pass", "missing_original_four_replay")
    gate = {"status": "pass", "models": 0, "live_app": 0, "blender_started": 0,
            "counter": pin(Path(counter.__file__)), "relay": pin(Path(relay.__file__)),
            "original_four_replay": pin(replay), "cases": cases,
            "classification": "actual_python_isolated_stdio_relay_and_inert_peer_with_replayed_app_events"}
    path = folder.parent / "GATE.json"
    write(path, gate)
    print(json.dumps(pin(path)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inert", action="store_true")
    cli.add_argument("--generation", default="boundary_001")
    args = cli.parse_args()
    if args.inert:
        inert()
    else:
        main(OUTPUT / args.generation, OUTPUT / "ORIGINAL_FOUR_REPLAY.json")
