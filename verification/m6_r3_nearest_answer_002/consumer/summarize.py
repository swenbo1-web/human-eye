"""Reconcile terminal model clocks, usage, connected service lifetimes, and router evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics

from app import RAW, ROOT, need, pin, read, save


def records(path):
    return [json.loads(line) for line in Path(path).read_bytes().splitlines() if line]


def stderr_rows(slot):
    folder = slot / "app_protocol"
    file = folder / "STDERR.bin"
    timing = folder / "STDERR_TIMES.jsonl"
    if not file.is_file() or not timing.is_file():
        return []
    raw = file.read_bytes()
    rows = []
    for mark in records(timing):
        start = mark["offset"]
        line = raw[start:start + mark["bytes"]]
        try:
            item = json.loads(line)
        except ValueError:
            continue
        rows.append(dict(at_ns=mark["at_ns"], target=item.get("target"),
                         level=item.get("level"), fields=item.get("fields", {})))
    return rows


def service_lifetimes(slot):
    results = []
    for folder in sorted(slot.glob("scene_link_*")):
        start = folder / "SPAWN.json"
        finish = folder / "CLOSE.json"
        if start.is_file() and finish.is_file():
            opened, closed = read(start), read(finish)
            results.append(dict(pid=opened["pid"], open_ns=opened["at_ns"], eof_begin_ns=closed["close_begin_ns"],
                                end_ns=closed["end_ns"], forced=closed["forced"],
                                exit=closed["service_exit_code"], proof=pin(finish)))
    return results


def summarize_slot(folder, data):
    result = read(folder / "RESULT.json")
    std = stderr_rows(folder)
    pid_evidence = service_lifetimes(folder)
    turns = []
    prior = {}
    for i, turn in enumerate(result["turns"], 1):
        starts, ends = turn["posted_ns"], turn.get("turn_terminal_ns")
        notes = [row for row in std if starts <= row["at_ns"] <= (ends or turn["controller_end_ns"])
                 and row["target"] == "codex_core::tools::router"]
        total = (turn["token_usage_notifications"][-1]["tokenUsage"]["total"]
                 if turn["token_usage_notifications"] else None)
        delta = {k: v - prior.get(k, 0) for k, v in total.items()} if total is not None else None
        if total is not None:
            prior = total
        turns.append(dict(index=i, transport_status=turn["status"], user_ns=turn.get("wall_ns"),
                          requested_ns=starts, final_ns=turn.get("final_ns"), terminal_ns=ends,
                          ordinary_app_tool_items=len(turn["tools"]),
                          tool_wait_ns=turn.get("mcp_tool_wait_union_ns"), other_turn_ns=turn.get("wall_minus_tool_wait_ns"),
                          token_total=total, per_turn_token_delta=delta,
                          code_mode_host_disabled=sum(row["fields"].get("error") == "code-mode host is disabled"
                                                      for row in notes), router_events=notes))
    first = turns[0]["requested_ns"] if turns else None
    final = turns[-1]["terminal_ns"] if turns else None
    all_span = [row for row in pid_evidence if first is not None and final is not None
                and row["open_ns"] < first and row["eof_begin_ns"] >= final]
    return {
        "slot": data["neutral_slot"], "arm": data["arm"], "pair": data["pair"], "family": data["family"],
        "result": pin(folder / "RESULT.json"), "protocol": pin(folder / "app_protocol" / "RX.jsonl"),
        "stderr": pin(folder / "app_protocol" / "STDERR.bin"), "turns": turns,
        "launch_to_model_ready_ns": result["ready_ns"] - result["began_ns"] if result.get("ready_ns") else None,
        "application_then_GUI_cleanup_ns": result["ended_ns"] - final if final is not None else None,
        "full_original_ns": result.get("full_original_ns"), "full_minus_driver_gap_ns": result.get("full_minus_driver_gap_ns"),
        "driver_gap_ns": sum(result.get("between_turn_driver_ns", [])),
        "scene_commands_reached_original_tool": sum(len(item["business"]) for item in result.get("business_relay_links", [])),
        "connected_stdio_service_spans": pid_evidence, "single_service_process_spanning_all_turns": len(all_span) == 1,
        "gui_cleanup": result.get("GUI_closed", {}).get("status"),
        "owned_app_process_tree_empty": result.get("app_closed", {}).get("pids") == [],
        "observed_total_token_usage": prior or None,
        "provider_reported_fee": None,
    }


def summarize(run, output):
    plan = read(ROOT / "STUDY_PLAN.json")
    sealed = read(run / "SEALED_ANSWERS.json")
    slots = []
    for data in plan["consumer"]["slots"]:
        folder = run / data["neutral_slot"]
        if (folder / "RESULT.json").is_file():
            slots.append(summarize_slot(folder, data))
    pairs = []
    for i in range(1, 5):
        group = {x["arm"]: x for x in slots if x["pair"] == i}
        if set(group) != {"A", "B"}:
            continue
        a, b = [group[k]["full_minus_driver_gap_ns"] for k in ("A", "B")]
        pair = dict(pair=i, first_query_target=group["A"]["family"], A_ns=a, B_ns=b,
                    A_first_ns=group["A"]["turns"][0]["user_ns"] if group["A"]["turns"] else None,
                    B_first_ns=group["B"]["turns"][0]["user_ns"] if group["B"]["turns"] else None,
                    delta_ns=a-b if a is not None and b is not None else None,
                    relative=1-b/a if a and b is not None else None)
        pairs.append(pair)
    relative = [r["relative"] for r in pairs if r["relative"] is not None]
    total_tools = sum(r["scene_commands_reached_original_tool"] for r in slots)
    data = dict(status="recorded", gate=pin(ROOT / "LIVE_GATE.json"), source=pin(__file__),
                frozen_answer_index=pin(run / "SEALED_ANSWERS.json"), blind_index=sealed["blind_index"],
                slots=slots, pairs=pairs, explicit_unrun_slots=sealed["unrun"], model_sessions_started=len([s for s in slots if s["turns"]]),
                model_turns=sum(len(s["turns"]) for s in slots), total_forwarded_scene_tool_calls=total_tools,
                pair_median_time_delta_fraction=statistics.median(relative) if relative else None,
                tool_route_status="host_qualification_failed" if not total_tools and any(
                    t["code_mode_host_disabled"] for s in slots for t in s["turns"]) else "inspect_tool_output",
                latency_without_blind_quality_is_descriptive_only=True, extra_model_or_provider_fallback_invocations=0)
    save(output, data)
    print({"slots": len(slots), "turns": data["model_turns"], "calls": total_tools,
           "route": data["tool_route_status"], "evidence": pin(output)})
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("attempt", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    need(a.attempt.resolve().parent == a.output.resolve().parent == RAW.resolve(), "experiment scope")
    summarize(a.attempt.resolve(), a.output.resolve())

