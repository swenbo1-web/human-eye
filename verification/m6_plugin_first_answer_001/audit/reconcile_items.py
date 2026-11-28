"""Bind asynchronous app tool completion content to each exact relay packet."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("_pfa_recompute", Path(__file__).with_name("recompute.py"))
recompute = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recompute)
checked, pin, read, require, rx_events = (
    recompute.checked, recompute.pin, recompute.read, recompute.require, recompute.rx_events
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    audit = read(args.audit)
    stages = [*audit["preflights"], *([audit["formal"]] if audit["formal"] else [])]
    rows = []
    for stage in stages:
        for row in stage["rows"]:
            if not row["actual_calls"]:
                continue
            folder = checked(row["result"]).parent
            events = rx_events(folder)
            completed = [(at, packet["params"]["item"]) for at, packet in events
                         if packet.get("method") == "item/completed"
                         and packet["params"].get("turnId") == row["turn"]["turn_id"]
                         and packet["params"].get("threadId") == row["thread_id"]
                         and packet["params"]["item"]["type"] == "mcpToolCall"]
            used = set()
            for call in row["actual_calls"]:
                ref = call["wire"]["RELAY_RX.bin"]
                relay = read(checked(ref))["result"]["content"]
                matching = [(at, item) for at, item in completed
                            if item["server"] == "current_scene" and item["tool"] == call["tool"]
                            and item["arguments"] == call["input_arguments"]
                            and (item.get("result") or {}).get("content") == relay]
                require(len(matching) == 1, "relay reply does not bind to a unique app content event")
                at, item = matching[0]
                key = item["id"]
                require(key not in used, "two relay calls bind the same client event")
                used.add(key)
                timing = read(checked(call["wire"]["TIMING.json"]))
                require(at >= timing["monotonic_before_write_ns"], "client completion precedes emitted relay result")
                started = row["turn"]["app_tool_items"][key].get("started_ns")
                rows.append({"stage": stage["name"], "slot": row["slot"], "tool": call["tool"], "item_id": key,
                             "relay_request_id": call["request_id"], "relay_reply": ref,
                             "app_rx": pin(folder/"app_protocol/RX.jsonl"),
                             "app_rx_clock": pin(folder/"app_protocol/RX_TIMES.jsonl"),
                             "same_tool_args_and_completed_content": True,
                             "relay_received_ns": call["received_ns"],
                             "app_started_notification_received_ns": started, "app_completed_received_ns": at,
                             "started_notification_after_relay_receive_ns": started-call["received_ns"]
                             if started and started > call["received_ns"] else None})
    result = {"status": "pass", "source_final_audit": pin(args.audit), "distinct_bound_calls": len(rows),
              "starts_delivered_after_relay_received": sum(
                  row["started_notification_after_relay_receive_ns"] is not None for row in rows),
              "calls": rows}
    with args.output.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps(pin(args.output)))


if __name__ == "__main__":
    main()

