"""Forward and meter the production candidate's real child M4 stdio calls."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
import budget083

M4_ACTIONS = {
    "native_appearance", "registered_frame_pick", "source_region",
}
M4_TOOL = "human_eye_scene_observe"


def emit(data):
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def denial(ident, reason):
    result = {"isError": True, "content": [{"type": "text", "text": json.dumps(
        {"status": "unknown", "reason": reason, "writes": 0}, separators=(",", ":"))}]}
    return json.dumps({"jsonrpc": "2.0", "id": ident, "result": result}, separators=(",", ":")).encode("utf8") + b"\n"


def run(spec):
    pid = os.getpid()
    root = Path(spec["root"]) / str(pid)
    root.mkdir(parents=True, exist_ok=False)
    now = perf_counter_ns()
    with (root / "STDERR.bin").open("xb") as error:
        process = subprocess.Popen(spec["argv"], cwd=spec["cwd"], env={**os.environ, **spec["environment"]},
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=error)
        (root / "SPAWN.json").write_text(json.dumps(
            {"wrapper_pid": pid, "stock_pid": process.pid, "argv": spec["argv"], "started_ns": now}), encoding="utf8")
        issue = None
        try:
            with (root / "APP_TO_METER.jsonl").open("xb") as outer, \
                 (root / "STOCK_TX.jsonl").open("xb") as tx, (root / "STOCK_RX.jsonl").open("xb") as rx, \
                 (root / "METER_TO_APP.jsonl").open("xb") as back:
                for line in iter(sys.stdin.buffer.readline, b""):
                    outer.write(line)
                    outer.flush()
                    request = json.loads(line)
                    method, ident = request.get("method"), request.get("id")
                    if method == "tools/call":
                        params = request.get("params") or {}
                        args = (params.get("arguments") or {}).get("query") or {}
                        mode = args.get("mode")
                        allowed = params.get("name") == M4_TOOL and isinstance(mode, str) and mode in M4_ACTIONS
                        ordinal, deadline, reason = budget083.reserve(
                            spec["ledger"], spec["route"], line, pid, ident, str(mode), allowed)
                        if reason == "admitted" and not budget083.sent(spec["ledger"], ordinal, deadline):
                            reason = "deadline"
                        if reason != "admitted":
                            reply = denial(ident, reason)
                            back.write(reply)
                            back.flush()
                            emit(reply)
                            continue
                    elif method not in {"initialize", "notifications/initialized", "tools/list"}:
                        raise ValueError("Unexpected child stock protocol request")
                    else:
                        ordinal = None
                    tx.write(line)
                    tx.flush()
                    process.stdin.write(line)
                    process.stdin.flush()
                    if ident is None:
                        continue
                    while reply := process.stdout.readline():
                        rx.write(reply)
                        rx.flush()
                        parsed = json.loads(reply)
                        if parsed.get("id") != ident:
                            if parsed.get("id") is None:
                                continue
                            raise ValueError("Child M4 returned a different JSON-RPC request identity")
                        if ordinal is not None:
                            budget083.returned(spec["ledger"], ordinal, reply)
                        back.write(reply)
                        back.flush()
                        emit(reply)
                        break
                    else:
                        raise EOFError("Child M4 closed before the actual reply")
        except (OSError, ValueError, EOFError) as exc:
            issue = str(exc)
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=5)
                issue = issue or "Owned child stock process survived stdio EOF"
            (root / "CLOSE.json").write_text(json.dumps(
                {"stock_exit": process.returncode, "issue": issue, "closed_ns": perf_counter_ns()}), encoding="utf8")
    if issue:
        print(issue, file=sys.stderr)
    return 1 if issue else process.returncode


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--spec", required=True, type=Path)
    raise SystemExit(run(json.loads(cli.parse_args().spec.read_bytes())))
