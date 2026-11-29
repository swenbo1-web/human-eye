"""Recompute the 015 directional comparison from registered PNGs and Blender faces."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_primitives import (INT_RULE, PIXEL_TOL, SIDES, outline_at, signed_relation, verify_witness)


THRESHOLD_PX = 3.0


def remove_direction(a, b):
    """Restore the previous body from B by admitting exactly its declared field substitution."""
    restored = deepcopy(b)
    if a["status"] == "local_deviation" and a.get("focus"):
        assert "direction" not in restored["focus"] and "horizontal_comparison" in restored["focus"]
        restored["focus"].pop("horizontal_comparison")
        restored["focus"]["direction"] = a["focus"]["direction"]
        changed = True
    elif a["reason"] == "single_front_view_does_not_support_recess_reconstruction":
        restored["ranked_candidate_regions"][0].pop("horizontal_comparison")
        changed = True
    else:
        assert not (restored.get("focus") or {}).get("horizontal_comparison")
        assert all("horizontal_comparison" not in item for item in restored.get("ranked_candidate_regions", []))
        changed = False
    if changed:
        prior = a.get("ranked_candidate_regions", [])
        for old, new in zip(prior, restored.get("ranked_candidate_regions", []), strict=True):
            assert "correction_sign" not in new
            new["correction_sign"] = old["correction_sign"]
    return restored


def verify_focused(surface, native, comparison, current_frame, reference_frame):
    focus = native["focus"]
    region = native["top_candidates"][0]
    side = focus["side"]
    assert side == SIDES[region["edge"]] and focus["window"] == region["window"]
    assert comparison["x_increases"] == "image_right"
    assert comparison["scope"] == "native_witnessed_rows_of_the_same_outer_edge"
    samples = {}
    for witness in focus["witnesses"]:
        row_y = witness["pixel"][1]
        row = int(row_y)
        if not region["begin"] <= row < region["end"]:
            continue
        assert row not in samples
        accuracy, raster, reference = outline_at(surface, side, row, current_frame, reference_frame)
        witness_errors = verify_witness(surface, witness, row, side)
        inset = (witness["pixel"][0] - accuracy) * (1 if side == "image_left" else -1)
        assert min(abs(inset - allowed) for allowed in (1.25, 2.5, 4)) <= PIXEL_TOL
        delta = accuracy - reference
        assert abs(accuracy - raster) <= 2, [row, accuracy, raster]
        if abs(delta) >= THRESHOLD_PX:
            assert raster != reference and np.sign(raster-reference) == np.sign(delta)
        samples[row] = {"row": row, "x_from_native_faces_px": accuracy, "registered_current_png_edge_x_px": raster,
                        "reference_png_edge_x_px": reference, "continuous_delta_px": delta,
                        "integer_delta_px": raster-reference,
                        "source_triangle": witness["source_triangle"], "source_polygon": witness["source_polygon"],
                        "witness_inset_px": inset, "witness_errors": witness_errors}

    status = "observed"
    groups = {}
    for sign in (-1, 1):
        records = [e for e in samples.values() if e["continuous_delta_px"] * sign >= THRESHOLD_PX]
        if records:
            groups[sign] = records
    possible = ("insufficient_direction_evidence", status, "varies_by_witnessed_row")
    assert comparison["status"] == possible[len(groups)]

    actual_relations = []
    for direction, (sign, members) in zip(comparison["relations"], groups.items(), strict=True):
        direction_of_current, direction_to_goal, shape = signed_relation(sign, side)
        assert direction["current_relative_to_reference"] == (
            "left_of_reference" if direction_of_current == "image_left" else "right_of_reference")
        assert direction["adjust_toward_reference"] == direction_to_goal and direction["shape"] == shape
        assert direction["witnessed_row_count"] == len(members)
        row_numbers = [record["row"] for record in members]
        assert direction["witnessed_row_span"] == [min(row_numbers), max(row_numbers)]
        sample = direction["sample"]
        matched = samples[sample["row"]]
        assert matched["row"] in row_numbers
        max_abs = max(abs(row["continuous_delta_px"]) for row in members)
        assert abs(abs(matched["continuous_delta_px"])-max_abs) <= PIXEL_TOL
        assert type(sample["reference_alpha_edge_x_px"]) is int
        assert sample["reference_alpha_edge_x_px"] == matched["reference_png_edge_x_px"]
        assert abs(sample["current_projected_x_px"]-matched["x_from_native_faces_px"]) <= PIXEL_TOL
        assert abs(sample["current_minus_reference_px"]-matched["continuous_delta_px"]) <= PIXEL_TOL
        assert abs(sample["current_projected_x_px"]-sample["reference_alpha_edge_x_px"]-sample["current_minus_reference_px"]) <= 1e-4
        assert sample["source_polygon"] == matched["source_polygon"] and sample["source_triangle"] == matched["source_triangle"]
        actual_relations.append({"direction_of_current": direction_of_current, "direction_to_goal": direction_to_goal,
                                 "shape": shape, "sample": sample, "independent": matched, "supported_rows": row_numbers})

    return {"left_or_right_outer_edge": side, "status": comparison["status"], "representative": actual_relations,
            "threshold": THRESHOLD_PX, "rendered_edge_rule": INT_RULE, "native_witness_rows": list(samples.values())}
