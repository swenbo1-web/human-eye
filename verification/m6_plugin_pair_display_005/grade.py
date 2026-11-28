"""Blind visible text, then score exact requested-pair evidence and answer timing."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import importlib.util
from math import isclose
from pathlib import Path
from statistics import median
import sys

from prepare import HERE, RAW, SEQUENCE, TRIAL, checked, pin, read, require, save

helper = HERE.parent / "m6_plugin_nearest_guidance_003/audit/verdict.py"
spec = importlib.util.spec_from_file_location("_pair_evidence_proofs", helper)
prior = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = prior
spec.loader.exec_module(prior)


def key(slot):
    return "q_" + sha256(f"{RAW.name}/{slot}".encode()).hexdigest()[:12]


def messages(row):
    return sorted((m for m in row["streams"] if m["complete"]),
                  key=lambda msg: msg["complete"]["rx_frame_index"])


def blind(transport):
    cells = read(transport)["slots"]
    rows = []
    for entry in read(TRIAL)["slots"]:
        slot = entry["slot"]
        streams = messages(cells[slot]) if slot in cells else []
        visible = [{"index": i, "phase": m["complete"]["phase"], "text": m["complete"]["text"]}
                   for i, m in enumerate(streams, 1)]
        rows.append({"blind_id": key(slot), "case_id": entry["case_id"], "messages": visible})
    return save(RAW / "audit/BLIND_STREAMS.json", {
        "source": pin(transport), "slots": sorted(rows, key=lambda row: row["blind_id"]),
    })


def minimum_pair_distance(call, spec, case):
    if not prior.usable(call):
        return None
    objects = frozenset(spec["objects"])
    body = call["reply_body"]
    for pair, value in prior.exact_pair_facts(call):
        if pair == objects:
            return value
    if body.get("result_kind") == "surface_nearest":
        focus = (body.get("focal") or {}).get("name")
        if focus in objects:
            peer, = objects - {focus}
            for witness in body.get("best_known_evidence", []):
                if witness["candidate"]["name"] == peer and witness["witness_status"] == "measured":
                    return body["best_known_distance_m"]
    if body.get("result_kind") == "surface_scan":
        native = read(checked(case["native"]))["geometry"]
        count = sum(obj.get("type", "MESH") == "MESH" for obj in native.values())
        measured = prior.scan_facts(call, count)
        if measured:
            return measured[0].get(objects)
    return None


def marked_answer(streams, selection):
    if selection is None:
        return None
    picked = streams[selection["index"] - 1]
    text = picked["complete"]["text"]
    excerpt = selection["excerpt"]
    require(bool(excerpt) and excerpt in text, "score quote is not a literal received answer")
    if not picked["stream_reconstructable"]:
        return {"selection": selection, "at_ns": None, "rx_frame_index": None}
    prefix = ""
    for frame in picked["chunks"]:
        prefix += frame["text"]
        if excerpt in prefix:
            return {"selection": selection, "at_ns": frame["at_ns"], "rx_frame_index": frame["rx_frame_index"],
                    "prefix_through_answer": prefix}
    raise ValueError("literal answer not recovered from a complete wire message")


def cell(entry, row, case, spec, text):
    if not row:
        return dict(entry, execution_state="unrun", first_explicit_correct=False, final_correct=False)
    frames = messages(row)
    evidence = []
    for call in row["calls"]:
        measured = minimum_pair_distance(call, spec, case)
        if type(measured) in (float, int) and isclose(measured, spec["distance_m"], rel_tol=1e-12, abs_tol=1e-14):
            evidence.append(call)
    evidence.sort(key=lambda reply: reply["client_received_ns"])
    first_fact = evidence[0] if evidence else None
    enough_at = first_fact["client_received_ns"] if first_fact else None
    first = marked_answer(frames, text["first"])
    first_correct = marked_answer(frames, text["first_correct"])
    first_at = first["at_ns"] if first else None
    correct_at = first_correct["at_ns"] if first_correct else None
    final_at, posted = row["final_answer_ns"], row["posted_ns"]
    grounded_correct_time = (correct_at if correct_at is not None and enough_at is not None and enough_at <= correct_at else None)
    final_correct = (text["final_status"] == "correct" and enough_at is not None
                     and final_at is not None and enough_at <= final_at)
    actual_displays = [c for c in evidence if c.get("extra_distance_mm") is not None]
    first_display = actual_displays[0] if actual_displays else None
    before_visible = (grounded_correct_time is not None and first_display is not None
                      and first_display["client_received_ns"] <= grounded_correct_time)
    spent = lambda mark: mark-posted if mark is not None and posted is not None else None
    actual = [c for c in row["calls"] if c.get("production_started_ns") is not None]
    return {
        **entry, "execution_state": row["status"], "fit_domain": bool(first_fact),
        "first_explicit_correct": bool(first and first["selection"]["status"] == "correct"
                                       and first_at is not None and enough_at is not None and enough_at <= first_at),
        "first_explicit": first, "first_correct_literal": first_correct,
        "first_explicit_backed": first_at is not None and enough_at is not None and enough_at <= first_at,
        "final_correct": final_correct, "final_status": text["final_status"], "final_reason": text["final_reason"],
        "first_request_ns": spent(row["first_scene_ns"]), "first_evidence_ns": spent(enough_at),
        "first_explicit_ns": spent(first_at), "first_readable_correct_ns": spent(grounded_correct_time),
        "final_ns": spent(final_at), "through_close_ns": spent(row["slot_ended_ns"]),
        "tool_routes": [{"request_id": c["request_id"], "tool": c["tool"],
                         "query_mode": c["ordinary_query_mode"], "error": c["error"],
                         "wire_bytes": c.get("wire_bytes"), "receipt_ns": spent(c["client_received_ns"])}
                        for c in row["calls"]],
        "evidence_request": first_fact["request_id"] if first_fact else None,
        "actual_pair_task_requests": sum(bool(c.get("reply_body") and c["ordinary_query_mode"] == "task") for c in actual),
        "derived_field_receipts": len(actual_displays), "derived_before_readable_correct": before_visible,
        "m_mm_from_client": first_display.get("extra_distance_mm") if first_display else None,
        "received_m_only": bool(first_fact and first_fact.get("extra_distance_mm") is None),
        "usage": row["usage"], "result": row["result_ref"], "provider_amount": None,
    }


def equal_pair_geometry(left, right, transport):
    rows = [transport.get(slot["slot"]) for slot in (left, right)]
    if not all(row and row["native_readback"]["status"] == "pass" for row in rows):
        return False
    both = []
    for row, score in zip(rows, (left, right), strict=True):
        found = [c for c in row["calls"] if c["request_id"] == score["evidence_request"]]
        if len(found) != 1:
            return False
        call, = found
        args = deepcopy(call["arguments"])
        if (args.get("query") or {}).get("mode") == "task":
            # Ordinary task responses default to full representation in stock 002.
            args.setdefault("response_detail", "full")
        body = deepcopy(call["reply_body"])
        body.pop("trace_id", None)
        for dynamic in ("scene_revision", "scene_fingerprint"):
            body["binding"].pop(dynamic, None)
        both.append((call["tool"], args, body, row["native_readback"]["actual_business_reads"]))
    return both[0] == both[1]


def score(transport, blind_review, engineering):
    descriptions = read(TRIAL)
    truth_path = RAW / "private_score/TRUTH.json"
    require(pin(truth_path)["sha256"] == descriptions["truth_sha256"], "truth changed")
    truth = {r["case_id"]: r for r in read(truth_path)["cases"]}
    cases = {r["case_id"]: r for r in descriptions["cases"]}
    assessed = {r["blind_id"]: r for r in read(blind_review)["slots"]}
    raw = read(transport)
    all_slots = {}
    for slot in descriptions["slots"]:
        name = slot["slot"]
        row = raw["slots"].get(name)
        review = assessed[key(name)]
        require(review["case_id"] == slot["case_id"], "arm-blind review case differs")
        all_slots[name] = cell(slot, row, cases[slot["case_id"]], truth[slot["case_id"]], review)
    pairs = []
    for case, order in SEQUENCE:
        a, b = (next(row for row in all_slots.values() if row["case_id"] == case and row["arm"] == arm) for arm in "AB")
        same = a["final_correct"] and b["final_correct"]
        technical = equal_pair_geometry(a, b, raw["slots"])
        gains = {}
        for k in ("first_evidence_ns", "first_readable_correct_ns", "final_ns"):
            av, bv = a.get(k), b.get(k)
            gains[k] = av-bv if same and av is not None and bv is not None else None
        convert_errors = {"conversion_error", "unit_error", "rounding_error"}
        first_status = (a.get("first_explicit") or {}).get("selection", {}).get("status")
        a_known_wrong = a.get("fit_domain") and ((a.get("first_explicit_backed") and first_status in convert_errors)
                                                 or a["final_status"] in convert_errors)
        improved = bool(technical and a_known_wrong and b["first_explicit_correct"] and b["final_correct"]
                        and b.get("derived_before_readable_correct"))
        pairs.append({"case_id": case, "order": order, "A": a["slot"], "B": b["slot"],
                      "same_request_semantics_geometry_and_native_read_count": technical,
                      "same_grounded_final_quality": same, "A_minus_B_ns": gains,
                      "A_conversion_or_unit_error_with_evidence": a_known_wrong, "paired_improvement_observed": improved})
    b_pass = all(row["first_explicit_correct"] and row["final_correct"] for row in all_slots.values() if row["arm"] == "B")
    wins = sum(1 for row in pairs if row["paired_improvement_observed"])
    proof = read(engineering)
    require(proof["status"] == "pass" and proof["extra_scene_reads"] == 0, "formal result lacks real zero-extra-read qualification")
    technical_pass = all(row["same_request_semantics_geometry_and_native_read_count"] for row in pairs)
    count = sum(row["final_correct"] for row in all_slots.values())
    return save(RAW / "audit/VERDICT.json", {
        "transport": pin(transport), "private_truth": pin(truth_path), "blind_text_review": pin(blind_review),
        "engineering": pin(engineering), "slots": all_slots, "pairs": pairs,
        "actual_prompts": raw["actual_prompts"], "unrun": raw["unrun"], "correct_grounded_finals": count,
        "B_all_first_and_final_correct_grounded": b_pass, "paired_improvements": wins, "formal_technical_parity": technical_pass,
        "paired_correct_median_gain_ns": {k: median([p["A_minus_B_ns"][k] for p in pairs
                                                    if p["A_minus_B_ns"][k] is not None])
                                         if any(p["A_minus_B_ns"][k] is not None for p in pairs) else None
                                         for k in ("first_evidence_ns", "first_readable_correct_ns", "final_ns")},
        "disposition": ("paired_improvement_observed" if wins and b_pass and technical_pass else
                        "engineering_correct_answers_tied" if count == 8 and b_pass and technical_pass else
                        "engineering_only_answer_gate_not_met"),
    })


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("blind", "score"))
    cli.add_argument("--transport", type=Path, default=RAW / "audit/TRANSPORT.json")
    cli.add_argument("--blind-review", type=Path, default=RAW / "audit/BLIND_TEXT_REVIEW.json")
    cli.add_argument("--engineering", type=Path, default=RAW / "relay/qualification_001/RESULT.json")
    args = cli.parse_args()
    print(blind(args.transport) if args.phase == "blind" else score(args.transport, args.blind_review, args.engineering))
