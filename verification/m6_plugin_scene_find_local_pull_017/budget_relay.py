"""Keep the real server wire unchanged for admitted requests and fail closed."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sqlite3
import sys
import threading
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from budget import admit, connect, record_wire


def write_json(stream, value):
    stream.write(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
    stream.flush()


def denials(ident, reason):
    explanations = {
        "budget": "The common 30-call budget has been used. No downstream tool was called.",
        "deadline": "The common tool deadline has passed. No downstream tool was called.",
        "closed": "This private session has closed. No downstream tool was called.",
        "not_open": "The private experiment has not opened tool execution.",
    }
    return {"jsonrpc": "2.0", "id": ident, "result": {"isError": True, "content": [
        {"type": "text", "text": explanations[reason]}]}}


def relay(config):
    root = Path(config["root"]).resolve(strict=True)
    path = Path(config["ledger"]).resolve(strict=True)
    run = root / str(os.getpid())
    run.mkdir(exist_ok=False)
    argv = config["downstream"]
    proc = subprocess.Popen(argv, cwd=config["cwd"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, env={**os.environ, **config.get("environment", {})},
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    with (run / "SPAWN.json").open("xb") as f:
        write_json(f, {"wrapper": os.getpid(), "downstream": proc.pid, "argv": argv, "at_ns": perf_counter_ns()})
    wire_lock = threading.Lock()
    pending_lock = threading.Lock()
    pending = {}
    errors = []

    def request_pipe():
        try:
            with connect(path) as db, (run / "IN.jsonl").open("xb") as arc, (run / "ROUTE.jsonl").open("xb") as log:
                for line in iter(sys.stdin.buffer.readline, b""):
                    offset = arc.tell()
                    arc.write(line)
                    arc.flush()
                    value = json.loads(line)
                    if not isinstance(value, dict):
                        raise ValueError("single_mcp_json_rpc_frame_required")
                    seq = None
                    if value.get("method") == "tools/call":
                        ident = value["id"]
                        seq, decision, deadline = admit(db, config["server"], value, line)
                        if decision == "admitted" and perf_counter_ns() >= deadline:
                            decision = "deadline"
                        write_json(log, {"offset": offset, "bytes": len(line), "request": seq,
                                         "tool": value["params"]["name"], "routing": decision})
                        if decision != "admitted":
                            with wire_lock:
                                write_json(sys.stdout.buffer, denials(ident, decision))
                            continue
                        with pending_lock:
                            if ident in pending:
                                raise ValueError("duplicate_in_flight_request_id")
                            pending[ident] = seq
                        if perf_counter_ns() >= deadline:
                            with pending_lock:
                                pending.pop(ident)
                            write_json(log, {"request": seq, "routing": "deadline_after_reservation"})
                            with wire_lock:
                                write_json(sys.stdout.buffer, denials(ident, "deadline"))
                            continue
                    sent = perf_counter_ns()
                    proc.stdin.write(line)
                    proc.stdin.flush()
                    if seq is not None:
                        record_wire(db, seq, sent, sent=True)
        except (OSError, sqlite3.Error, KeyError, ValueError) as error:
            errors.append(str(error))
        finally:
            proc.stdin.close()

    def response_pipe():
        try:
            with connect(path) as db, (run / "OUT.jsonl").open("xb") as arc:
                for line in iter(proc.stdout.readline, b""):
                    arc.write(line)
                    arc.flush()
                    ident = json.loads(line).get("id")
                    with pending_lock:
                        seq = pending.pop(ident, None)
                    with wire_lock:
                        sys.stdout.buffer.write(line)
                        sys.stdout.buffer.flush()
                    if seq is not None:
                        record_wire(db, seq, perf_counter_ns())
        except (OSError, sqlite3.Error, ValueError) as error:
            errors.append(str(error))

    def stderr_pipe():
        with (run / "STDERR.bin").open("xb") as arc:
            for line in iter(proc.stderr.readline, b""):
                arc.write(line)
                sys.stderr.buffer.write(line)
                sys.stderr.buffer.flush()

    threads = [threading.Thread(target=operation, daemon=True)
               for operation in (request_pipe, response_pipe, stderr_pipe)]
    for thread in threads:
        thread.start()
    code = proc.wait()
    for thread in threads[1:]:
        thread.join(timeout=5)
    with (run / "CLOSE.json").open("xb") as f:
        write_json(f, {"downstream_exit": code, "readers_finished": all(not t.is_alive() for t in threads[1:]),
                      "pending_tool_ids": list(pending), "issues": errors, "at_ns": perf_counter_ns()})
    return code if not errors else (code or 3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(relay(json.loads(args.config.read_bytes())))
