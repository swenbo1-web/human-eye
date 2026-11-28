"""Join the direct client's original tool receipt to production audit and frozen truth."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sys

from prepare import HERE, RAW, checked, pin, read, require, save

sys.path.insert(0, str(HERE.parent / "m6_plugin_first_answer_001"))
from reconstruct import body_from, received, text_streams

SHORT = "human_eye_surface_nearest"
OBSERVE = "human_eye_scene_observe"
LIVE_NAMES = {SHORT, OBSERVE, "human_eye_connection_status", "human_eye_transform",
              "human_eye_clearance_segment", "human_eye_arm_twist_observe"}


def name_set(value):
    return sorted(item["name"] for item in (value or []))


def matches_truth(body, truth):
    if not body or body.get("result_kind") != "surface_nearest" or body.get("status") != "complete":
        return False
    coverage = body["coverage"]
    return (body.get("unit") == "m" and body["focal"]["name"] == truth["focal"]
            and name_set(body["nearest_objects"]) == truth["nearest_all"]
            and coverage["targets_excluding_focal"] == truth["expected_other_objects"]
            and coverage["unresolved"] == 0
            and coverage["distance_valid"] + coverage["strictly_excluded"] == truth["expected_other_objects"]
            and math.isclose(body["distance_m"], truth["distance_m"], rel_tol=1e-12, abs_tol=1e-14))


def read_audit(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]


def result_text(timeline, thread, turn):
    parts = text_streams(timeline, thread, turn)
    finals = [msg for msg in parts if msg["complete"] and msg["complete"]["phase"] == "final_answer"]
    return finals[-1] if finals else None


def compare(folder, audit_path, candidate_source, output):
    plan = read(RAW / "CONSUMER_PLAN.json")
    score = RAW / "private_score" / "TRUTH.json"
    require(pin(score)["sha256"] == plan["truth_sha256"], "private exact answer changed")
    truth = read(score)
    rx, rx_refs = received(folder / "app_protocol")
    tx_path = folder / "app_protocol/TX.jsonl"
    issued = [row for row in read_audit(tx_path) if row.get("method") == "turn/start"]
    require(len(issued) == 1 and issued[0]["params"]["input"][0]["text"] == plan["prompt"],
            "direct client did not issue exactly one frozen prompt")
    thread = issued[0]["params"]["threadId"]
    accepted = [f for f in rx if f["message"].get("id") == issued[0]["id"]]
    if not accepted or accepted[0]["message"].get("error"):
        return save(output, {"status": "turn_not_accepted", "actual_turn_start_requests": len(issued),
                             "tx": pin(tx_path), "received": rx_refs, "submission": accepted})
    turn_id = accepted[0]["message"]["result"]["turn"]["id"]
    within = [f for f in rx if (f["message"].get("params") or {}).get("threadId") == thread
              and (f["message"].get("params") or {}).get("turnId") == turn_id]
    origins = read_audit(audit_path)
    actual_names = set()
    for f in rx:
        row = f["message"]
        for server in (row.get("result") or {}).get("data", []) if isinstance(row.get("result"), dict) else []:
            if isinstance(server, dict) and server.get("name") == "current_scene" and isinstance(server.get("tools"), dict):
                actual_names.update(server["tools"])
    require(actual_names == LIVE_NAMES, "app receipt did not expose the full production catalog")
    starts, calls = {}, []
    for f in within:
        row = f["message"]
        item = row["params"].get("item", {})
        if item.get("type") != "mcpToolCall":
            continue
        require(item["server"] == "current_scene" and item["tool"] in actual_names, "unexpected business tool")
        if row["method"] == "item/started":
            starts[item["id"]] = f["at_ns"]
        elif row["method"] == "item/completed":
            body = body_from(item.get("result"))
            trace_id = (body or {}).get("trace_id")
            tied = [x for x in origins if x.get("event") == "request_trace" and trace_id is not None
                    and x["trace"].get("trace_id") == trace_id]
            good = (item.get("status") == "completed" and matches_truth(body, truth)
                    and (body.get("binding") or {}).get("runtime_source_sha256") == candidate_source
                    and len(tied) == 1 and tied[0].get("identity_check", {}).get("compatible") is True)
            calls.append({"tool": item["tool"], "arguments": item["arguments"], "body": body,
                          "status": item.get("status"), "error": item.get("error"),
                          "rx_frame_index": f["index"], "start_ns": starts.get(item["id"]),
                          "complete_ns": f["at_ns"], "matches_frozen_truth_with_live_source": good,
                          "trace": tied[0] if len(tied) == 1 else None})
    calls.sort(key=lambda c: c["start_ns"] if c["start_ns"] is not None else c["complete_ns"])
    final = result_text(within, thread, turn_id)
    text = (final or {}).get("complete", {}).get("text", "")
    display = re.escape(truth["display_mm"])
    correct_text = (all(re.search(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", text)
                        for name in truth["nearest_all"])
                    and bool(re.search(r"(?<![\d.])"+display+r"\s*(?:毫米|mm)(?![A-Za-z0-9_])", text, re.I)))
    good_calls = [call for call in calls if call["matches_frozen_truth_with_live_source"] and final
                  and call["complete_ns"] <= final["complete"]["at_ns"]]
    # Keep the raw route even if the natural model selects an alternative or gives an incorrect answer.
    return save(output, {
        "status": "actual_candidate_read_and_answer_bound" if good_calls and correct_text else "needs_semantic_review",
        "thread_id": thread, "turn_id": turn_id, "actual_turn_start_requests": len(issued),
        "model_tools": sorted(actual_names), "calls": calls, "first_tool": calls[0]["tool"] if calls else None,
        "first_call_sufficient": bool(calls and calls[0] in good_calls),
        "effective_short_tool_calls": sum(c["tool"] == SHORT for c in good_calls),
        "answer_contains_frozen_value": correct_text, "final": final,
        "audit": pin(audit_path), "tx": pin(tx_path), "received": rx_refs,
        "private_truth": pin(score), "candidate_source": candidate_source,
    })


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cell", type=Path, required=True)
    cli.add_argument("--audit", type=Path, required=True)
    cli.add_argument("--candidate-source", required=True)
    cli.add_argument("--output", type=Path, default=RAW / "CONSUMER_SCORE.json")
    args = cli.parse_args()
    print(compare(args.cell, args.audit, args.candidate_source, args.output))
