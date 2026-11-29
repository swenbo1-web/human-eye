"""Recompute the eight actual cited evidence anchors after blind review."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from review_inputs import RAW, checked, pin, read, save
from score015 import at_anchor


def sendable(slot):
    return [call for call in slot["calls"] if call["verified_broker_response"]]


def first_contour(calls):
    return next(call for call in calls if call["tool"] == "find_reference_contour")["body"]


def compare_printed_sample(calls, truth):
    body = first_contour(calls)
    region = body.get("focus") or body["ranked_candidate_regions"][0]
    comparison = region["horizontal_comparison"]
    relation, = comparison["relations"]
    assert comparison["status"] == "observed"
    assert relation["shape"] == truth["local_shape"]
    assert relation["adjust_toward_reference"] == truth["toward_reference"]
    sample = relation["sample"]
    row, = [row for row in truth["locked_source_rows"] if row[0] == sample["row"]]
    y, actual_current, actual_reference, actual_delta = row
    assert actual_reference == sample["reference_alpha_edge_x_px"]
    assert abs(actual_current - sample["current_projected_x_px"]) < 1
    assert abs(actual_delta - sample["current_minus_reference_px"]) < 1
    return {"type": "printed_native_witness_row", "sample": sample, "independent_alpha_threshold_row": row}


def min_positive_alpha(path, y):
    with Image.open(checked(path)) as image:
        return int(np.flatnonzero(np.asarray(image.getchannel("A"))[y] > 0)[0])


def verify_final_citation(entry, visible, truth):
    calls = sendable(entry)
    body = first_contour(calls)
    case = entry["slot"]
    if entry["arm"] == "B":
        answer = compare_printed_sample(calls, truth)
        assert str(answer["sample"]["row"]) in visible
        assert str(answer["sample"]["reference_alpha_edge_x_px"]) in visible
        return answer
    if case == "s08":
        numeric = next(call for call in calls if call["tool"] == "blender_compute"
                       and "read_image_rgba" in call["args"]["code"])
        assert "a[y,:,3]>0.5" in numeric["args"]["code"]
        pixels = [min_positive_alpha(truth[role]["frame"], 340) for role in ("target_source", "current_source")]
        assert pixels == [305, 319]
        assert all(str(v) in visible for v in [340, *pixels])
        assert f"340 ({pixels[0]}," in numeric["body"]["stdout"]
        assert f"340 ({pixels[1]}," in numeric["body"]["stdout"]
        return {"type": "actual_numeric_rgba_tool_and_independent_alpha_gt_zero",
                "row": 340, "reference_x": pixels[0], "current_x": pixels[1],
                "current_minus_reference_px": pixels[1] - pixels[0],
                "actual_tool": numeric["service_receipt"]}
    if case == "s04":
        detail = next(call["body"] for call in calls if (call["body"].get("focus") or {}).get("witnesses"))
        face = next(w for w in detail["focus"]["witnesses"] if w["source_polygon"] == 29065
                    and set(w["vertex_ids"]) == {27282, 27284, 27286})
        assert all(str(v) in visible for v in [face["source_polygon"], *face["vertex_ids"]])
        return {"type": "actual_original_native_face_citation", "witness": face}
    region = body.get("focus") or body["ranked_candidate_regions"][0]
    assert all(str(v) in visible for v in region["window"])
    return {"type": "actual_registered_window_citation", "window": region["window"], "peak_px": region["peak_px"]}


def audit(results, inputs, truth_path, out):
    scores, bound, truth = read(results), read(inputs), read(truth_path)["slots"]
    by_slot = {entry["slot"]: entry for entry in bound["by_blind_id"].values()}
    rows = []
    for score in scores["rows"]:
        entry = by_slot[score["slot"]]
        claim = score["final_claim"]
        msg = entry["messages"][claim["message"] - 1]
        checked_answer = verify_final_citation(entry, claim["evidence"], truth[entry["fixture_id"]])
        quoted_evidence = at_anchor(msg, claim["evidence"]) - entry["posted_ns"]
        rows.append({"slot": score["slot"], "status": "pass", "visible_evidence_quote": claim["evidence"],
                     "first_correct_signed_statement_ns": score["first_correct_claim_ns"],
                     "final_evidence_quote_complete_ns": quoted_evidence, "verification": checked_answer})
    print(save(out, {"status": "pass", "scores": pin(results), "inputs": pin(inputs),
                    "truth": pin(truth_path), "source": pin(Path(__file__)), "rows": rows}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=RAW / "scoring/formal_001/CITATION_AUDIT.json")
    args = parser.parse_args()
    audit(RAW / "scoring/formal_001/RESULT.json",
          RAW / "scoring/review_inputs_001/BOUND_WIRE_PRIVATE.json",
          RAW / "fixtures/private/TRUTH.json", args.out)
