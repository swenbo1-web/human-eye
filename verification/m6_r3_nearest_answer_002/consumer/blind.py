"""Gather arm-neutral immutable answers, public tool bodies, and current receipts for scoring."""
from __future__ import annotations

from pathlib import Path

from app import pin, read, save
from relay import clean


def packet_data(slot, record):
    turns = []
    for n, r in enumerate(record["turns"], 1):
        folder = slot / f"turn_{n}"
        entered = read(folder / "PROMPT.json")
        turns.append({
            "turn": n, "user_text": entered["input"][0]["text"],
            "answer_text": (folder / "FINAL.txt").read_text(encoding="utf8") if r.get("final") else None,
            "status": r["status"], "posted_ns": r["posted_ns"], "final_ns": r["final_ns"],
            "terminal_ns": r.get("turn_terminal_ns"), "wall_ns": r.get("wall_ns"),
            "tool_wall_union_ns": r.get("mcp_tool_wait_union_ns"),
            "other_visible_turn_ns": r.get("wall_minus_tool_wait_ns"),
            "usage": [item["tokenUsage"] for item in r["token_usage_notifications"]],
            "tool_items": [{"name": item["item"]["tool"], "arguments": item["item"]["arguments"],
                            "status": item["item"]["status"], "begin_ns": item["begin_ns"],
                            "closed_ns": item["closed_ns"]} for item in r["tools"]],
        })
    calls = []
    for folder in sorted(slot.glob("scene_link_*")):
        audit = folder / "AUDIT.jsonl"
        lines = [read_line for line in audit.read_bytes().splitlines()
                 if line and (read_line := decode(line))] if audit.is_file() else []
        observed_all = [p for p in sorted(folder.glob("rpc_*/TIMING.json")) if read(p)["method"] == "tools/call"]
        for raw in observed_all:
            directory = raw.parent
            metadata = read(raw)
            request = read(directory / "RELAY_TX.bin")
            outgoing = (directory / "RELAY_RX.bin").read_bytes()
            response = decode(outgoing) if outgoing else None
            scope = metadata["ordinary"]
            records = []
            if (directory / "ORDINARY_TX.bin").is_file():
                ordinary_request = read(directory / "ORDINARY_TX.bin")
                id_value = str(ordinary_request.get("id"))
                trace = [a for a in lines if a.get("event") == "request_trace"
                         and str((a.get("trace") or {}).get("annotations", {}).get("mcp_request_id")) == id_value]
                for item in trace:
                    d = item["trace"]
                    work = [a["task_work"] for a in lines if a.get("event") == "observe"
                            and a.get("request_id") == d.get("request_id") and "task_work" in a]
                    records.append({"trace_id": d.get("trace_id"), "duration_ns": d.get("duration_ns"),
                                    "spans": clean(d.get("spans", [])), "work": clean(work),
                                    "outcome": d.get("outcome")})
            calls.append({"request": request["params"], "public_reply": response, "scope": scope,
                          "accepted_ns": metadata["monotonic_received_ns"], "sent_ns": metadata["monotonic_sent_ns"],
                          "real_request_traces": records, "failed": metadata["failed"],
                          "turn": next((row["turn"] for row in turns if row["posted_ns"] <=
                                        metadata["monotonic_received_ns"] <= (row["terminal_ns"] or 0)), None)})
    calls.sort(key=lambda x: x["accepted_ns"])
    return {
        "slot": record["slot"], "pair": record["pair"], "family": record["family"], "status": record["status"],
        "turns": turns, "calls": calls, "user_first_ns": record.get("user_first_ns"),
        "full_original_ns": record.get("full_original_ns"), "between_turn_driver_ns": record.get("between_turn_driver_ns"),
        "full_minus_driver_gap_ns": record.get("full_minus_driver_gap_ns"), "cleanup": record.get("app_closed"),
        "same_service_across_all_tools": record.get("same_service_across_all_tools"),
        "sources_unchanged": record.get("geometry_unchanged"),
    }


def decode(line):
    import json
    return json.loads(line)


def collect(output, slots, pending):
    target = output / "blind_packets"
    target.mkdir()
    rows = []
    for request in slots:
        slot = output / request["slot"]
        p = target / f"{request['slot']}.json"
        save(p, packet_data(slot, read(slot / "RESULT.json")))
        rows.append({"neutral_slot": request["slot"], "packet": pin(p)})
    final = target / "INDEX.json"
    save(final, {"packets": rows, "unrun": pending, "scope": "frozen before scoring; excludes arm and source identifiers"})
    return pin(final)

