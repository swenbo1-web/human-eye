"""Reconcile model-visible messages with the real service and export an arm-blind review."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from random import SystemRandom
from time import perf_counter_ns
import sys

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-DIRECTION-015")
VERIFY = HERE.parent
SOURCES = ("m6_plugin_local_recheck_014", "m6_plugin_contour_evidence_013",
           "m6_plugin_contour_edge_012", "m6_plugin_reference_contour_011")
sys.path[:0] = [str(VERIFY / source) for source in SOURCES]
from score_collect import collect_tool_activity
from score_packets import visible_messages, wire_frames
from fixture_freeze import pin, read, save
from fixture_score import checked


def cpu_receipts(leaf):
    result = {}
    for role, name in (("app_job", "APP_CPU.json"), ("blender_gui", "native/GUI_CPU.json"),
                       ("parent_controller", "CONTROLLER_CPU.json")):
        path = leaf / name
        if path.is_file():
            body = read(path)
            result[role] = {"receipt": pin(path), **body}
    return result


def collect_slot(slot, plan, task):
    attempt_ref = slot.get("receipt")
    result = {"slot": slot["id"], "arm": slot["arm"], "pair": slot["pair"],
              "fixture_id": slot["fixture_id"], "status": slot["status"],
              "turn_count": slot.get("observed_turn_submissions"), "attempt": attempt_ref,
              "messages": [], "calls": [], "posted_ns": None}
    if attempt_ref is None:
        return result
    path = checked(attempt_ref)
    receipt = read(path)
    result["all_attempts"] = [{"pin": ref, "cpu": cpu_receipts(checked(ref).parent),
                              "record": read(checked(ref))}
                             for ref in slot.get("attempts", [attempt_ref])]
    if not receipt.get("turn") or not receipt.get("operations"):
        return result
    operations = read(checked(receipt["operations"]))
    turn = read(checked(receipt["turn"]))
    thread = receipt["opened"]["thread_id"]
    request = [row["params"] for line in checked(operations["client"]["protocol_tx"]).read_bytes().splitlines()
               if (row := json.loads(line)).get("method") == "turn/start"]
    assert request == [{"threadId": thread, "model": plan["model"], "effort": plan["effort"],
                        "input": [{"type": "text", "text": task, "text_elements": []}]}]
    owned = pin(Path(receipt["owned_input"]["path"]))
    assert owned == receipt["owned_input"] and owned["sha256"] == slot["input_blend"]["sha256"]
    route = read(checked(receipt["launcher"]))
    config = read(checked(route["config"]))
    assert checked(route["broker"]) == HERE / "broker015.py" and config["variant"] == slot["arm"]
    assert config["mode"] == route["mode"] == "read_only" and config["arm"] == route["arm"] == "B"
    assert config["public_reference"] == receipt["reference"] == slot["reference"]
    checked(slot["reference"])
    list_tools = read(checked(receipt["opened"]["catalog"]))
    assert set(list_tools) == {"blender_reference", "blender_scene", "blender_compute", "find_reference_contour"}
    results = collect_tool_activity(path.parent, {"changed": True})
    frames = wire_frames(operations, turn["turn_id"], thread)
    usage_notes = turn["token_usage_notifications"]
    usage = usage_notes[-1]["tokenUsage"]["total"] if usage_notes else {}
    if "inputTokens" in usage and "cachedInputTokens" in usage:
        usage["uncachedInputTokens"] = usage["inputTokens"] - usage["cachedInputTokens"]
    result.update(posted_ns=turn["posted_ns"], final_ns=turn["final_ns"], terminal_ns=turn["turn_terminal_ns"],
                  usage=usage, calls=results["calls"], wire_reconciled=results["status"],
                  messages=visible_messages(frames), terminal=turn["terminal"],
                  model_changes=turn["model_changes"], errors=turn["errors"],
                  tool_starts=len(turn["started_tool_attempts"]))
    return result


def collect(formal_path, plan_path, output):
    start = perf_counter_ns()
    formal, plan = read(formal_path), read(plan_path)
    assert checked(formal["plan"]) == plan_path.resolve()
    assert formal["model_turns_submitted"] <= 8
    task = plan["prompt"]
    assert len(formal["slots"]) == len(plan["slots"]) == 8
    entries = []
    assert sum(slot.get("observed_turn_submissions") or 0 for slot in formal["slots"]) == formal["model_turns_submitted"]
    for slot, assigned in zip(formal["slots"], plan["slots"], strict=True):
        assert all(slot[k] == value for k, value in assigned.items())
        entries.append(collect_slot(slot, plan, task))
    labels = list(range(1, len(entries) + 1))
    SystemRandom().shuffle(labels)
    shown, mapping = {}, {}
    for label, entry in zip(labels, entries, strict=True):
        key = f"case_{label:02d}"
        shown[key] = [{"message": i, "phase": message["phase"], "text": message["text"]}
                      for i, message in enumerate(entry["messages"], 1)]
        mapping[key] = entry
    output.mkdir(parents=True, exist_ok=False)
    blind = save(output / "BLIND_TEXT.json", {"prompt": task, "cases": dict(sorted(shown.items()))})
    save(output / "BOUND_WIRE_PRIVATE.json", {"formal": pin(formal_path), "plan": pin(plan_path),
         "blind": blind, "by_blind_id": mapping, "read_and_reconcile_ns": perf_counter_ns() - start})
    print(blind, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--formal", type=Path, default=RAW / "runtime/formal_001/RESULT.json")
    parser.add_argument("--plan", type=Path, default=RAW / "runtime/PLAN.json")
    parser.add_argument("--out", type=Path, default=RAW / "scoring/review_inputs_001")
    args = parser.parse_args()
    collect(args.formal, args.plan, args.out)
