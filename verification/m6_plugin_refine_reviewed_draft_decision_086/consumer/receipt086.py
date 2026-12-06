"""Read closed formal stock calls and distinguish product completion from terminal text."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from app086 import checked, need, pin, put, read


def read_wire(path, ident):
    if not path.is_file():
        return None
    wanted = json.loads(ident)
    with path.open("rb") as stream:
        for line in stream:
            frame = json.loads(line)
            if frame.get("id") == wanted:
                return frame, sha256(line).hexdigest()
    return None


def operation(leaf, row, start):
    folder = leaf / "service_wire" / str(row["wrapper_pid"])
    request = read_wire(folder / "IN.jsonl", row["request_id"])
    response = read_wire(folder / "OUT.jsonl", row["request_id"])
    if row["wire_sent_ns"] is not None:
        need(request is not None, "Admitted dispatch lacks its actual stock request")
    entry = {name: row[name] for name in ("sequence", "namespace", "tool", "reason", "admitted")}
    entry.update(wire_sent_ns=row["wire_sent_ns"], wire_returned_ns=row["wire_returned_ns"],
                 sent_since_model_ns=row["wire_sent_ns"] - start if row["wire_sent_ns"] else None,
                 returned_since_model_ns=row["wire_returned_ns"] - start if row["wire_returned_ns"] else None)
    if request:
        frame, digest = request
        args = frame.get("params", {}).get("arguments", {})
        entry.update(request_sha256=digest, request_path=str(folder / "IN.jsonl"),
                     op=args.get("op"), decision=args.get("decision"), view_set=args.get("view_set"))
    if response:
        frame, digest = response
        content = frame.get("result", {}).get("content", [])
        body = {}
        if content and content[0]["type"] == "text":
            try:
                decoded = json.loads(content[0]["text"])
            except ValueError:
                decoded = None
            if isinstance(decoded, dict):
                body = decoded
        entry.update(response_sha256=digest, response_path=str(folder / "OUT.jsonl"), status=body.get("status"),
                     error=body.get("error") or body.get("reason"), actual_png_blocks=sum(p["type"] == "image" for p in content),
                     decision_stages=body.get("decision_stages"), operation_id=body.get("operation_id"),
                     saved=body.get("saved"), verified=body.get("verified"))
    return entry


def tally(leaf, result):
    window_file = leaf / "MODEL_WINDOW.json"
    if not window_file.is_file():
        return {"started_model_window": False, "stored_result": pin(leaf / "RESULT.json")}
    window = read(window_file)
    start = window["begin_ns"]
    with sqlite3.connect((leaf / "BUDGET.sqlite").resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        requests = [dict(row) for row in db.execute("SELECT * FROM requests ORDER BY sequence")]
    requests = [operation(leaf, row, start) for row in requests]
    setup = [x for x in requests if x["reason"] == "operator_setup"]
    formal = [x for x in requests if x["reason"] != "operator_setup"]
    meter = read(checked(result["native_business"]))
    terminal = [read(checked(stage["receipt"])) for stage in result["turns"]]
    need(sum(x["admitted"] and x["reason"] == "admitted" for x in formal) == meter["formal_outer_admitted"],
         "Frozen ordinary cap ledger did not match the raw cost join")
    late = [row["sequence"] for row in formal if row["wire_sent_ns"] is not None
            and row["wire_sent_ns"] >= window["absolute_deadline_ns"]]
    return {"window": pin(window_file), "actual_prompts": result["count_actual_turns"], "operator_setup": setup,
            "formal_requests": formal, "formal_outer_admitted": meter["formal_outer_admitted"],
            "formal_outer_sent": sum(row["wire_sent_ns"] is not None for row in formal),
            "formal_outer_returned": sum(row["wire_returned_ns"] is not None for row in formal),
            "formal_nested_sent": meter["formal_nested_sent"], "formal_nested_replied": meter["formal_nested_replied"],
            "late_stock_dispatches": late,
            "terminal": [{"status": t["status"], "turn_terminal_ns": t["turn_terminal_ns"], "final_ns": t["final_ns"]}
                         for t in terminal],
            "released_owner_port": pin(leaf / "OWNER_EXIT.json"),
            "saved_blends": [pin(path) for path in sorted((leaf / "delivery").glob("*.blend"))]}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("formal_generation", type=Path)
    directory = cli.parse_args().formal_generation
    summary_path = directory / "SUMMARY.json"
    summary = read(summary_path)
    slots = {slot: tally(directory / slot, read(checked(receipt))) for slot, receipt in summary["slots"].items()}
    print(put(directory / "FORMAL_STOCK_AND_CLOCKS.json", {"iteration": pin(summary_path), "slots": slots}))
