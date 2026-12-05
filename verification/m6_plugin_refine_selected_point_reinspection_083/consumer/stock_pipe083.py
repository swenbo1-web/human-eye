"""Keep stock stdio bytes and serialize paired business around private Blender optics."""
from argparse import ArgumentParser
from contextlib import nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from threading import Thread
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_m4_guided_refine_082"))
from m4_runtime import front_alignment, route_call
import budget083


def archive_json(path, data):
    with path.open("x", encoding="utf8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)


def identify_deadline(spec):
    ledger = Path(spec["ledger"])
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True, timeout=5) as db:
        start, end, stopped = db.execute("SELECT begin_ns, deadline_ns, closed_ns FROM gate").fetchone()
        if stopped is not None or start is None:
            return stopped
        return end


def append_alignment(reply, current):
    if current is None:
        return reply, False
    frame = json.loads(reply)
    payload = frame.get("result") or {}
    if payload.get("isError") or not payload.get("content"):
        return reply, False
    first = payload["content"][0]
    if first.get("type") != "text":
        return reply, False
    evidence = front_alignment(json.loads(first["text"]), current)
    if evidence is None:
        return reply, False
    payload["content"].append({"type": "text", "text": json.dumps(
        {"registered_1440_user_front_alignment": evidence},
        ensure_ascii=False, separators=(",", ":"))})
    return json.dumps(frame, ensure_ascii=False, separators=(",", ":")).encode("utf8") + b"\n", True


def failure(ident, error):
    value = {"status": "unknown", "reason": "paired_private_optics_or_deadline",
             "detail": str(error)[:240], "writes": 0, "execution_authority": False}
    result = {"isError": True, "content": [{"type": "text", "text": json.dumps(value, separators=(",", ":"))}]}
    return json.dumps({"jsonrpc": "2.0", "id": ident, "result": result}, separators=(",", ":")).encode() + b"\n"


def drive(spec):
    m4 = spec["server"] == "m4"
    log = Path(spec["m4_binding"]["path"]).parent / "stock_wire" / f'{spec["server"]}_{os.getpid()}'
    log.mkdir(parents=True, exist_ok=False)
    current = {"units_m": 1.0, "views": {"front": json.loads(Path(spec["m4_binding"]["path"]).read_bytes())["view"]}} if m4 else None
    argv = spec["stock_downstream"]
    proc = subprocess.Popen(argv, cwd=spec["cwd"], env={**os.environ, **spec["environment"]},
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    archive_json(log / "STOCK_SPAWN.json", {"wrapper": os.getpid(), "stock_pid": proc.pid, "argv": argv})

    def stderr():
        with (log / "STDERR.bin").open("xb") as output:
            for line in iter(proc.stderr.readline, b""):
                output.write(line)
                output.flush()
                sys.stderr.buffer.write(line)
                sys.stderr.buffer.flush()

    reader = Thread(target=stderr, daemon=True)
    reader.start()

    def send(data):
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()

    def stock_rpc(line, ident, tx, rx, *, business):
        tx.write(line)
        tx.flush()
        proc.stdin.write(line)
        proc.stdin.flush()
        if ident is None:
            return None
        while response := proc.stdout.readline():
            rx.write(response)
            rx.flush()
            obj = json.loads(response)
            if obj.get("id") == ident:
                return response
            if business:
                raise ValueError("Stock provider reply id changed during serialized business")
            send(response)
        raise EOFError("Stock ordinary server closed without its actual reply")

    issue = None
    try:
        with (log / "STOCK_TX.jsonl").open("xb") as tx, (log / "STOCK_RX.jsonl").open("xb") as rx, \
             (log / "BUSINESS.jsonl").open("x", encoding="utf8") as marks:
            for line in iter(sys.stdin.buffer.readline, b""):
                request = json.loads(line)
                ident = request.get("id")
                if request.get("method") != "tools/call":
                    raw = stock_rpc(line, ident, tx, rx, business=False)
                    if raw is not None:
                        send(raw)
                    continue
                start = perf_counter_ns()
                ends = identify_deadline(spec)
                mark = {"request_id": ident, "started_ns": start, "deadline_ns": ends,
                        "parameter_sha256": sha256(line).hexdigest(), "stock_sent": False, "stock_returned": False}
                try:
                    nested = spec.get("reinspection_route") if (request.get("params") or {}).get(
                        "arguments", {}).get("op") == "reinspect_reference_point" else None
                    with route_call(spec, m4=m4 or bool(nested), deadline_ns=ends):
                        if ends is not None and perf_counter_ns() >= ends:
                            raise TimeoutError("Original common deadline elapsed before stock send")
                        custody = budget083.parent(spec["ledger"], nested, line, ends) if nested else nullcontext()
                        with custody as parent:
                            mark["reinspection_parent_sequence"] = parent
                            mark["stock_sent"] = True
                            mark["stock_sent_ns"] = perf_counter_ns()
                            raw = stock_rpc(line, ident, tx, rx, business=True)
                            mark["stock_returned"] = True
                            mark["stock_returned_ns"] = perf_counter_ns()
                            mark["stock_reply_sha256"] = sha256(raw).hexdigest()
                    raw, mark["appended_verified_alignment"] = append_alignment(raw, current)
                except (OSError, ValueError, EOFError, TimeoutError) as exc:
                    mark["route_failure"] = str(exc)
                    raw = failure(ident, exc)
                mark["published_ns"] = perf_counter_ns()
                mark["client_reply_sha256"] = sha256(raw).hexdigest()
                marks.write(json.dumps(mark, ensure_ascii=False) + "\n")
                marks.flush()
                send(raw)
    except (OSError, ValueError, EOFError) as exc:
        issue = str(exc)
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=5)
            issue = issue or "Private stock server did not close by stdin EOF"
        reader.join(timeout=2)
        archive_json(log / "STOCK_CLOSE.json", {"stock_exit": proc.returncode, "stderr_finished": not reader.is_alive(),
                     "issue": issue, "closed_ns": perf_counter_ns()})
    return 1 if issue else proc.returncode


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("spec", type=Path)
    raise SystemExit(drive(json.loads(cli.parse_args().spec.read_bytes())))
