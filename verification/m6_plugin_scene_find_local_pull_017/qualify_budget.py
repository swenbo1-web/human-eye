"""Exercise the 30-call wire boundary across two concurrent server processes."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

from budget import CAP, DURATION_NS, arm, close, new, snapshot

HERE = Path(__file__).resolve().parent


def save(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(value, file, ensure_ascii=False, indent=2)
        file.write("\n")


def wire_sample(out):
    out.mkdir(parents=True, exist_ok=False)
    marker = out / "echo"
    marker.write_text("""
import json, sys
for line in sys.stdin.buffer:
    request = json.loads(line)
    print(json.dumps({"jsonrpc":"2.0","id":request["id"],
         "result":{"received":line.decode("utf-8")}}), flush=True)
""", encoding="utf-8")
    ledger = new(out / "gate.sqlite", "wire_control")
    children = []
    for name in ("native", "optional"):
        folder = out / name
        folder.mkdir()
        cfg = folder / "CONFIG.json"
        save(cfg, {"root": str(folder), "ledger": str(ledger), "server": name, "cwd": str(out),
                   "downstream": [sys.executable, "-B", str(marker)]})
        children.append(subprocess.Popen([sys.executable, "-B", str(HERE/"budget_relay.py"), "--config", str(cfg)],
                         cwd=out, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)))

    def call(proc, method, ordinal):
        raw = (json.dumps({"jsonrpc": "2.0", "id": ordinal, "method": method,
               "params": {"name": "control", "arguments": {"n": ordinal}}}, indent=None) + "\n").encode()
        proc.stdin.write(raw)
        proc.stdin.flush()
        reply = json.loads(proc.stdout.readline())
        forwarded = reply["result"].get("received")
        if forwarded is not None:
            assert forwarded.encode() == raw
        return forwarded is not None

    try:
        assert call(children[0], "tools/list", 0)
        assert not call(children[0], "tools/call", 1)
        start = perf_counter_ns()
        arm(ledger, start, start + DURATION_NS)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(lambda proc: sum(call(proc, "tools/call", n) for n in range(2, 20)), child)
                       for child in children]
            both = [result.result(timeout=12) for result in futures]
        assert sum(both) == CAP
        close(ledger)
        assert not call(children[1], "tools/call", 21)
    finally:
        for child in children:
            if child.stdin and not child.stdin.closed:
                child.stdin.close()
            try:
                child.wait(timeout=12)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=3)
    proof = snapshot(ledger)
    assert proof["forwarded"] == proof["returned"] == CAP and proof["budget_rejects"] == 6
    assert all(child.returncode == 0 for child in children)
    assert [r["reason"] for r in proof["requests"]].count("not_open") == 1
    assert [r["reason"] for r in proof["requests"]].count("closed") == 1
    return {"forwarded_by_process": both, "raw_requests_and_closure": proof, "child_clean": True}


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("out", type=Path)
    parsed = args.parse_args()
    result = wire_sample(parsed.out.resolve())
    save(parsed.out / "RESULT.json", {"status": "pass", "model_calls": 0, **result})
    print(str(parsed.out / "RESULT.json"))
