"""Summarize each actually issued prompt, user wait, tool time and slot wall cost."""
from __future__ import annotations

import json
from pathlib import Path

from analyze import selected_turn
from study import RAW, pin, read, save, verify

STAGES = ("preflight_001", "preflight_002", "formal_001")
USAGE_FIELDS = ("inputTokens", "cachedInputTokens", "cacheWriteInputTokens",
                "outputTokens", "reasoningOutputTokens", "totalTokens")
TIME_FIELDS = ("initialization_ns", "user_to_final_ns", "tool_union_ns", "user_outside_tool_ns",
               "app_tool_union_ns", "final_to_closed_ns", "whole_slot_ns")


def application_wait(turn, final):
    if not turn or final is None:
        return None
    apps = [r["app"] for r in turn["relay"] if r["app"]] + turn["upstream_or_unbound_app_calls"]
    intervals = sorted((max(row["started_ns"], turn["posted_ns"]), min(row["delivered_ns"], final))
                       for row in apps if row["started_ns"] is not None and row["delivered_ns"] is not None
                       and row["started_ns"] <= final)
    total, last = 0, turn["posted_ns"]
    for start, end in intervals:
        total += max(0, end - max(start, last))
        last = max(last, end)
    return total


def slot_cost(entry):
    result = Path(verify(entry["result"])["path"])
    d = read(result)
    name = entry["slot"]
    tx = result.parent / "app_protocol/TX.jsonl"
    sent = sum(json.loads(line).get("method") == "turn/start" for line in tx.read_bytes().splitlines()) if tx.exists() else 0
    if sent not in (0, 1):
        raise ValueError(f"{name}: duplicate actual prompt submission")
    turn = selected_turn(result.parent, d) if sent else None
    began, ready, ended = (d.get(key) for key in ("began_ns", "ready_ns", "ended_ns"))
    posted = turn["posted_ns"] if turn else None
    final = turn["final_ns"] if turn else None
    wait = turn["tool_wait_ns"] if turn else None
    window = final - posted if final is not None else None
    return {
        "slot": name, "result": pin(result), "actual_prompt_requests": sent,
        "actual_prompt_request_source": pin(tx) if tx.exists() else None,
        "application_scene_attempts": (sum(r["app"] is not None for r in turn["relay"])
                                       + len(turn["upstream_or_unbound_app_calls"])) if turn else None,
        "relay_requests": len(turn["relay"]) if turn else None,
        "initialization_ns": posted - began if posted is not None else
        ready - began if ready is not None else None,
        "user_to_final_ns": window,
        "tool_union_ns": wait,
        "app_tool_union_ns": application_wait(turn, final),
        "user_outside_tool_ns": window - wait if window is not None and wait is not None else None,
        "final_to_closed_ns": ended - final if final is not None else None,
        "whole_slot_ns": ended - began if ended is not None and began is not None else None,
        "usage": turn["usage"] if turn else None,
        "whole_slot_bound": (window is not None and began <= posted <= final <= ended
                             and (posted - began) + window + (ended - final) == ended - began),
    }


def totals(rows):
    return {
        "slots_recorded": len(rows),
        "actual_prompt_requests": sum(r["actual_prompt_requests"] for r in rows),
        "usage_slots": sum(r["usage"] is not None for r in rows),
        "sums_ns": {k: sum(r[k] for r in rows if r[k] is not None) for k in TIME_FIELDS},
        "measured_ns_slots": {k: sum(r[k] is not None for r in rows) for k in TIME_FIELDS},
        "usage": {f: sum(r["usage"].get(f, 0) for r in rows if r["usage"] is not None)
                  for f in USAGE_FIELDS},
    }


def summarize():
    trial = read(RAW / "TRIAL_PLAN_002.json")
    allocate = {d["slot"]:d["arm"] for d in trial["slots"]}
    allocate.update(p01="A", p02="B")
    data = {}
    for gen in STAGES:
        path = RAW / "runtime" / gen / "SEALED_ANSWERS.json"
        if not path.exists():
            data[gen] = {"status": "unrun"}
            continue
        stage = read(path)
        rows = [dict(slot_cost(entry), arm=allocate.get(entry["slot"])) for entry in stage["slots"]]
        data[gen] = {"seal": pin(path), "slots": rows, "expenditure": totals(rows),
                     "by_arm": {arm: totals([r for r in rows if r["arm"] == arm]) for arm in "AB"}}
    return save(RAW / "evaluation/COST.json", {"stages": data, "currency_expense": None,
                "clock": "same host perf_counter_ns, summed per owned slot; no inter-slot idle attributed",
                "user_wait": "turn/start submission to final answer completion",
                "initialization": "slot start to prompt submission, includes GUI, MCP and thread startup",
                "tool_union": "original harness union of actual relay business intervals, inside user wait",
                "app_tool_union": "union of paired client MCP item start to completion spans within user wait",
                "close": "final completion to actual finished owned slot, includes after geometry check"})


if __name__ == "__main__":
    print(summarize())
