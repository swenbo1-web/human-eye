"""Join the blind reading to observed tool evidence and independently frozen relations."""
from __future__ import annotations

import argparse
import csv
import re
from statistics import median
from time import perf_counter_ns

from review_inputs import RAW, HERE, checked, pin, read, save

SLOTS = ("first_evidence_ns", "first_complete_claim_ns", "first_correct_claim_ns", "raw_final_ns")
TOKENS = ("inputTokens", "cachedInputTokens", "uncachedInputTokens", "outputTokens")
SCREEN = {"image_left": "image_left", "image_right": "image_right",
          "character_left": "image_right", "character_right": "image_left"}


def matched_evidence(entry, truth):
    refs, current, proof = None, None, []
    for call in entry["calls"]:
        if not call["verified_broker_response"]:
            continue
        body, facts = call["body"], call["tool"]
        if refs is None and facts == "blender_reference" and any(
                image["rgba_sha256"] == truth["reference_pixels"]["rgba_sha256"]
                for image in call["broker_image_metrics"]):
            refs = call
        if current is None and facts == "blender_scene" and call["broker_image_metrics"] and body.get("camera"):
            current = call
        if facts == "find_reference_contour":
            source, focus = body.get("source") or {}, body.get("focus") or {}
            ranked = body.get("ranked_candidate_regions") or [{}]
            candidate = ranked[0]
            has_focus = (body.get("status") == "local_deviation" and focus.get("side") == truth["side"]
                         and (focus.get("native_witness_count") or focus.get("witnesses")))
            comparison = candidate.get("horizontal_comparison") or {}
            observed = comparison.get("relations") or []
            sign = 1 if truth["toward_reference"] == "image_right" else -1
            recess = (body.get("reason") == "single_front_view_does_not_support_recess_reconstruction"
                      and candidate.get("edge") == (0 if truth["side"] == "image_left" else 1)
                      and (candidate.get("correction_sign") == sign or
                           any(value["adjust_toward_reference"] == truth["toward_reference"]
                               for value in observed)))
            window = (focus if has_focus else candidate if recess else {}).get("window")
            if (source.get("source_sha256") == truth["current_native_source_sha256"]
                    and source.get("reference_alpha_sha256") == truth["reference_pixels"]["alpha_threshold_128_sha256"]
                    and window
                    and sum(window[1] <= row[0] < window[3] for row in truth["locked_source_rows"]) >= 4):
                proof.append({"at_ns": call["at_ns"], "kind": "source_bound_local_contour",
                              "items": [call["item"]], "local_window": window})
        if facts == "blender_compute" and not body.get("error") and body.get("stdout"):
            capture = body.get("capture") or {}
            if capture.get("source_sha256") == truth["current_native_source_sha256"]:
                # Preserve the actual stdout for explicit same-row numeric
                # checks, without crediting any arbitrary calculation as proof.
                stdout = body["stdout"]
                rows = {tuple(row[:3]) for row in truth["locked_source_rows"]}
                printed = {tuple(map(int, match)) for match in re.findall(
                    r"(?:^|[\[\(])\s*(\d+)\s*[,;]\s*(\d+)\s*[,;]\s*(\d+)\s*(?:$|[,;\]\)])",
                    stdout, re.MULTILINE)} if isinstance(stdout, str) else set()
                if rows & printed:
                    proof.append({"at_ns": call["at_ns"], "kind": "source_bound_numeric_matching_row",
                                  "items": [call["item"]]})
    if refs and current:
        proof.append({"at_ns": max(refs["at_ns"], current["at_ns"]), "kind": "registered_full_frames",
                      "items": [refs["item"], current["item"]]})
    return sorted(proof, key=lambda item: item["at_ns"])


def at_anchor(stream, text):
    assert text and text in stream["text"], (stream["id"], text)
    end = stream["text"].index(text) + len(text)
    consumed = 0
    if stream["exact_stream"]:
        for delta in stream["deltas"]:
            consumed += len(delta["delta"])
            if consumed >= end:
                return delta["at_ns"]
    return stream["end_ns"]


def describe_claim(claim, msg, truth, proof):
    time = at_anchor(msg, claim["anchor"])
    place = [SCREEN[side] for side in claim["location"]]
    current_side = claim["current_sides"]
    current_shape = claim["current_shapes"]
    adjust_side = claim["adjust_sides"]
    adjust_shape = claim["adjust_shapes"]
    target = "outward" if truth["local_shape"] == "inward" else "inward"
    checks = {
        "location": bool(place) and all(side == truth["side"] for side in place),
        "current": bool(current_side or current_shape)
        and all(side == truth["current_relative_to_reference"] for side in current_side)
        and all(shape == truth["local_shape"] for shape in current_shape),
        "toward_reference": bool(adjust_side or adjust_shape)
        and all(side == truth["toward_reference"] for side in adjust_side)
        and all(shape == target for shape in adjust_shape),
    }
    complete = bool(claim["asserted"] and place and (current_side or current_shape) and (adjust_side or adjust_shape))
    available = [x for x in proof if x["at_ns"] <= time]
    if claim["evidence"] is not None:
        at_anchor(msg, claim["evidence"])
    return {**claim, "phase": msg["phase"], "at_ns": time, "checks": checks, "complete": complete,
            "correct": bool(complete and all(checks.values())), "source_proof_before_claim": bool(available),
            "checkable_anchor": bool(claim["evidence"] and (available or
                any(x["at_ns"] <= msg["end_ns"] for x in proof)))}


def pick_claims(entry, annotation, truth):
    streams = entry["messages"]
    proof = matched_evidence(entry, truth)
    claims = sorted((describe_claim(claim, streams[claim["message"] - 1], truth, proof)
                     for claim in annotation), key=lambda claim: (claim["message"], claim["at_ns"]))
    first = next((claim for claim in claims if claim["complete"] and claim["source_proof_before_claim"]), None)
    first_correct = next((claim for claim in claims if claim["correct"] and claim["source_proof_before_claim"]), None)
    terminal = [claim for claim in claims if claim["phase"] == "final_answer" and claim["asserted"]]
    final = next((claim for claim in reversed(terminal) if claim["complete"]), None)
    correct_end = bool(final and final["correct"] and final["checkable_anchor"] and entry["status"] == "pass")
    before = entry["posted_ns"]
    relative = lambda value: None if before is None or value is None else value - before
    attempts = entry.get("all_attempts", [])
    images = [(call["tool"], image) for call in entry["calls"] for image in call["broker_image_metrics"]]
    full = [i for tool, i in images if tool != "find_reference_contour"]
    crop = [i for tool, i in images if tool == "find_reference_contour"]
    first_tool = entry["calls"][0] if entry["calls"] else {}
    return {
        "slot": entry["slot"], "arm": entry["arm"], "pair": entry["pair"], "status": entry["status"],
        "fixture_id": entry["fixture_id"], "actual_submissions": entry["turn_count"],
        "first_evidence_ns": relative(proof[0]["at_ns"] if proof else None),
        "first_complete_claim_ns": relative(first["at_ns"] if first else None),
        "first_correct_claim_ns": relative(first_correct["at_ns"] if first_correct else None),
        "raw_final_ns": relative(entry.get("final_ns")),
        "terminal_ns": relative(entry.get("terminal_ns")),
        "first_complete_judgment_correct": bool(first and first["correct"]),
        "complete_final_correct_and_checkable": correct_end,
        "whole_quality_pass": bool(first and first["correct"] and correct_end),
        "first_tool": first_tool.get("tool"), "first_tool_reply_ns": relative(first_tool.get("at_ns")),
        "natural_observations": sum(call["tool"] == "find_reference_contour" for call in entry["calls"]),
        "tool_starts": entry.get("tool_starts", 0),
        "successful_detailed_images": sum(call["tool"] == "find_reference_contour" and
                    bool(call["broker_image_metrics"]) for call in entry["calls"]),
        "full_images": len(full), "full_png_bytes": sum(i["bytes"] for i in full),
        "crop_images": len(crop), "crop_png_bytes": sum(i["bytes"] for i in crop),
        "repeated_image_count": len(images) - len({i["sha256"] for _, i in images}),
        "actual_app_projection_bytes": sum(call["actual_app_projection_bytes"] for call in entry["calls"]),
        "model_usage": entry.get("usage", {}),
        "attempt_wall_ns": sum(a["record"]["end_ns"] - a["record"]["began_ns"] for a in attempts),
        "cpu_by_attempt": [{"attempt": a["pin"], "scopes": a["cpu"]} for a in attempts],
        "first_claim": first, "first_correct_claim": first_correct, "final_claim": final, "all_claims": claims,
        "proof": proof, "errors": entry.get("errors", []), "wire_reconciled": entry.get("wire_reconciled"),
    }


def decisions(rows):
    pairs = []
    for i in range(1, 5):
        a, = [row for row in rows if row["pair"] == i and row["arm"] == "A"]
        b, = [row for row in rows if row["pair"] == i and row["arm"] == "B"]
        equal = a["whole_quality_pass"] and b["whole_quality_pass"]
        raw_wait = [row["raw_final_ns"] for row in (a, b)]
        raw_indicators = {k: [row["model_usage"].get(k) for row in (a, b)] for k in TOKENS}
        pairs.append({"pair": i, "A": a["slot"], "B": b["slot"],
            "complete_equivalent": equal,
            "A_incorrect_or_missing_first_to_B_correct": not a["first_complete_judgment_correct"]
            and b["first_complete_judgment_correct"],
            "raw_wait_A_B_ns": raw_wait, "raw_tokens_A_B": raw_indicators,
            "qualified_B_minus_A_wait_ns": (raw_wait[1]-raw_wait[0] if equal and None not in raw_wait else None),
            "qualified_tokens_A_B": raw_indicators if equal else None})
    b_cells = [row for row in rows if row["arm"] == "B"]
    firsts = sum(x["first_complete_judgment_correct"] for x in b_cells)
    ends = sum(x["complete_final_correct_and_checkable"] for x in b_cells)
    improved = sum(pair["A_incorrect_or_missing_first_to_B_correct"] for pair in pairs)
    waits = [pair["qualified_B_minus_A_wait_ns"] for pair in pairs if pair["qualified_B_minus_A_wait_ns"] is not None]
    return {"B_first_correct": firsts, "B_final_correct": ends, "paired_first_conversions": improved,
            "model_judgment_gain_qualified": firsts == ends == 4 and improved >= 2,
            "complete_equivalent_pairs": sum(p["complete_equivalent"] for p in pairs),
            "median_qualified_B_minus_A_wait_ns": median(waits) if waits else None, "pairs": pairs}


def close(inputs, blind_review, truth_path, output):
    start = perf_counter_ns()
    bound, review, truth = read(inputs), read(blind_review), read(truth_path)
    shown = read(checked(bound["blind"]))
    assert set(bound["by_blind_id"]) == set(shown["cases"]) == set(review["cases"])
    checked(truth["public"])
    rows = []
    for neutral_id, entry in bound["by_blind_id"].items():
        expected = truth["slots"][entry["fixture_id"]]
        rows.append(pick_claims(entry, review["cases"][neutral_id], expected))
    rows.sort(key=lambda row: row["slot"])
    output.mkdir(exist_ok=False, parents=True)
    formal = read(checked(bound["formal"]))
    result = {"status": "complete", "truth": pin(truth_path), "rule": pin(HERE / "RULES.md"),
              "bound": pin(inputs), "blind_review": pin(blind_review), "allocated": 8,
              "actual_submissions": formal["model_turns_submitted"],
              "rows": rows, "judgment": decisions(rows), "provider_charge": None,
              "formal_wall_ns": formal["end_ns"] - formal["began_ns"],
              "review_compute_wall_ns": perf_counter_ns() - start}
    print(save(output / "RESULT.json", result), flush=True)
    header = ["slot", "arm", "pair", "status", "first_tool", "first_tool_reply_ns", *SLOTS,
              "first_complete_judgment_correct", "complete_final_correct_and_checkable", "whole_quality_pass",
              "natural_observations", "successful_detailed_images", "full_images", "crop_images",
              "attempt_wall_ns", *TOKENS]
    with (output / "RESULT.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=header)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row["model_usage"].get(key) if key in TOKENS else row.get(key) for key in header})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--truth", default=RAW / "fixtures/private/TRUTH.json", type=type(RAW))
    parser.add_argument("--inputs", default=RAW / "scoring/review_inputs_001/BOUND_WIRE_PRIVATE.json", type=type(RAW))
    parser.add_argument("--blind", default=RAW / "scoring/review_inputs_001/BLIND_REVIEW.json", type=type(RAW))
    parser.add_argument("--out", default=RAW / "scoring/formal_001", type=type(RAW))
    args = parser.parse_args()
    close(args.inputs, args.blind, args.truth, args.out)
