"""Describe the observed horizontal difference and the inverse adjustment."""
from __future__ import annotations

from copy import deepcopy
from math import isfinite


def comparison(region, focus, reference_edges, current_edges):
    side = region["edge"]
    expected_side = ("image_left", "image_right")[side]
    if focus["side"] != expected_side or focus["window"] != region["window"]:
        raise ValueError("observation_witness_and_candidate_do_not_match")
    buckets = {-1: [], 1: []}
    for witness in focus["witnesses"]:
        y = int(witness["pixel"][1])
        if not region["begin"] <= y < region["end"]:
            continue
        reference_x, current_x = float(reference_edges[y, side]), float(current_edges[y, side])
        delta = current_x - reference_x
        # Use the existing observation's 3 px threshold. Small gaps within a
        # connected candidate do not independently establish a direction.
        if not isfinite(delta) or abs(delta) < 3 or reference_x != int(reference_x):
            continue
        buckets[-1 if delta < 0 else 1].append((y, reference_x, current_x, delta, witness))
    relations = []
    for sign, rows in buckets.items():
        if not rows:
            continue
        y, reference_x, current_x, delta, witness = max(rows, key=lambda row: (abs(row[3]), -row[0]))
        current_side = "image_left" if sign < 0 else "image_right"
        other_side = "image_right" if sign < 0 else "image_left"
        relations.append({
            "current_relative_to_reference": "left_of_reference" if sign < 0 else "right_of_reference",
            "shape": "outward" if current_side == expected_side else "inward",
            "adjust_toward_reference": other_side,
            "witnessed_row_count": len(rows), "witnessed_row_span": [min(row[0] for row in rows),
                                                                      max(row[0] for row in rows)],
            "sample": {"row": y, "current_projected_x_px": round(current_x, 4),
                       "reference_alpha_edge_x_px": int(reference_x),
                       "current_minus_reference_px": round(delta, 4),
                       "source_triangle": witness["source_triangle"], "source_polygon": witness["source_polygon"]},
        })
    return {"x_increases": "image_right", "scope": "native_witnessed_rows_of_the_same_outer_edge",
            "status": ("observed" if len(relations) == 1 else
                       "varies_by_witnessed_row" if relations else "insufficient_direction_evidence"),
            "relations": relations}


def express(body, measured):
    if measured is None:
        return body
    focus = body.get("focus")
    ranked = body.get("ranked_candidate_regions") or []
    visible_deviation = body.get("status") == "local_deviation" and focus
    observed_recess = (body.get("reason") == "single_front_view_does_not_support_recess_reconstruction"
                       and not focus and ranked)
    if not visible_deviation and not observed_recess:
        return body
    result = deepcopy(body)
    observed = result["focus"] if visible_deviation else result["ranked_candidate_regions"][0]
    observed.pop("direction", None)
    observed["horizontal_comparison"] = measured
    for row in result.get("ranked_candidate_regions", []):
        row.pop("correction_sign", None)
    return result
