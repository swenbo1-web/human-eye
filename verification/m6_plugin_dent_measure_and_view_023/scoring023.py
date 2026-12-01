"""Bind blinded human reading of model text to streamed words and exact image arrivals."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from statistics import median

import run023 as run


def phrase_at(visible, marker):
    if not marker:
        return None
    accumulated = {}
    for event in visible:
        if event["event"] == "item/agentMessage/delta":
            thought = accumulated.get(event["item"], "") + event["text"]
        else:
            thought = event["text"]
        accumulated[event["item"]] = thought
        if marker in thought:
            return event["ms"]
    raise ValueError(f"Quoted phrase was not in the actual visible stream: {marker}")


def required_views(case):
    if case == "far":
        return ("portrait_before", "portrait_preview")
    if case in {"same", "wind"}:
        return tuple(f"{v}_{s}" for v in ("front", "target_angle", "portrait") for s in ("before", "preview"))
    return tuple(f"{v}_{s}" for v in ("front", "target_angle") for s in ("before", "preview"))


def metrics(row, marker):
    x = row.get("audit", {})
    if not marker:
        return {"grade": "ungraded", "reason": "no available anonymous completed statement",
                "post_count": row["observed_turn_submissions"], "case": row["case"], "arm": row["arm"]}
    role_times = x.get("images_first_received_ms", {})
    views = required_views(row["case"])
    ready = max((role_times[role] for role in views), default=None) if all(role in role_times for role in views) else None
    images = [c for c in x.get("actual_calls", []) if c["pictures"]]
    summaries = [c for c in x.get("actual_calls", []) if c["status"] != "completed"]
    final = x.get("final_ms")
    lead = phrase_at(x["decision_stream"], marker.get("verifiable_text"))
    choice = phrase_at(x["decision_stream"], marker.get("decision_text"))
    later = max(lead, choice) if lead is not None and choice is not None else None
    witness = (ready is not None and later is not None and ready <= min(lead, choice))
    confirmed = witness and marker["scene_read"] == "correct" and x["state"] == "pass"
    usage = x.get("usage") or {}
    final_usage = usage.get("total") or {}
    return {"case":row["case"], "arm":row["arm"], "anonymous":row["anonymous"],
            "post_count":row["observed_turn_submissions"], "grade":"verified_correct" if confirmed else marker["scene_read"],
            "evidence_before_words":witness, "decision_complete_and_correct_ms":later if confirmed else None,
            "first_verifiable_text_ms":lead,"first_decision_ms":choice, "final_ms":final,"turn_end_ms":x.get("turn_end_ms"),
            "window_ms":x["total_ms"],"required_images_ms":ready,"control":marker,
            "full_face_received_ms":role_times.get("portrait_preview"), "photo_calls":len(images),
            "first_photo_set":images[0]["view_set"] if images else None,
            "photo_bytes":sum(c["image_bytes"] for c in images),
            "tool_calls":len(x.get("actual_calls",[])),"tool_errors":len(summaries),
            "input_tokens":final_usage.get("inputTokens"),"cached_input_tokens":final_usage.get("cachedInputTokens"),
            "output_tokens":final_usage.get("outputTokens"),"reasoning_tokens":final_usage.get("reasoningOutputTokens", final_usage.get("reasoningTokens")),
            "total_tokens":final_usage.get("totalTokens"),"raw_qualifying_image_calls":sum(c.get("model_content") is not None for c in images)}


def summarize(audit_path, scores_path, output):
    audit = run.read(audit_path)
    scores = run.read(scores_path)
    answers = {r["id"]:r for r in scores["marks"]}
    rows = [dict(metrics(x,answers.get(x["anonymous"])),slot=x["id"]) for x in audit["rows"]]
    pairs = []
    for case in run.SCORING:
        a,b = (next(r for r in rows if r["case"]==case and r["arm"]==arm) for arm in "AB")
        q = a["grade"]==b["grade"]=="verified_correct" and "decision_complete_and_correct_ms" in a and "decision_complete_and_correct_ms" in b
        pair = {"case":case,"A":a["slot"],"B":b["slot"],"matched_correct":q,
                "reference_to_b_first_correct_delta_ms": (b["decision_complete_and_correct_ms"]-
                    a["decision_complete_and_correct_ms"] if q else None)}
        pairs.append(pair)
    wins = [x["reference_to_b_first_correct_delta_ms"] for x in pairs if x["matched_correct"]]
    run.put(output, {"model_audit":run.pin(audit_path),"reading":run.pin(scores_path),"rows":rows,
         "pairs":pairs,"matched_pairs":len(wins),"median_b_minus_a_correct_ms":median(wins) if wins else None,
         "observed_grades":dict(Counter(x["grade"] for x in rows)),
         "billing":{"source":"existing Pro","new_paid_api_calls":0,"currency_actual_from_app":None}})


if __name__ == "__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("audit", type=Path)
    cli.add_argument("scores", type=Path)
    cli.add_argument("output", type=Path)
    args=cli.parse_args()
    summarize(args.audit,args.scores,args.output)
