"""Independently replay 057 point positions from the fixed Blender archives."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from math import isclose, isfinite
from pathlib import Path
import json
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_paired_review_entry_055"))
from geometry055 import ROOT as REVIEW055
from geometry055 import assets, check_pin, intake, pin, put, read, require
from audit053 import (OLD, Registration, THRESHOLD_MM, correspondence_check,
                      nominal_stage, same_patch_ref)

ROOT = REVIEW055.with_name("M6-PLUGIN-REFINE-PAIRED-POINT-DETAIL-057")
CONTRACT = "8b0c11afc1dfc07cc8b348ef1cee8ae19628488e"
CONTRACT_BLOB = "fae3fe8c0818eb111828a7f3d29d14c14200f04a"
CONTROL_PRODUCT = "d97baaebf2398c9a0d1c40da42271f50a811ce0e"
POINT_TOLERANCE_MM = 1e-8
UNKNOWN = {"V": "missing_same_layer_or_visibility", "R": "reference_locus_changed",
           "E": "missing_same_row_endpoints"}
PAIRS = {
    "base_to_subtle": ("base", "subtle", "numbers"),
    "base_to_light": ("base", "light", "numbers_and_photos"),
    "same_light": ("light", "light", None),
    "same_base": ("base", "base", None),
}
HISTORY = (("s01", 5, "base_to_subtle"), ("s02", 1, "base_to_subtle"), ("s03", 1, "base_to_light"))


def point_class(value):
    if value > THRESHOLD_MM:
        return "closer"
    if value < -THRESHOLD_MM:
        return "farther"
    return "within_numeric_resolution"


def extract_wire_line(path, expected_id):
    with path.open("rb") as source:
        while line := source.readline():
            row = json.loads(line)
            if str(row.get("id", "")) == expected_id:
                return row, {"file": str(path), "offset": source.tell() - len(line),
                             "wire_bytes": len(line), "wire_sha256": sha256(line).hexdigest()}
    raise ValueError(f"historical wire frame absent: {path}/{expected_id}")


def historical():
    archived = []
    for slot, sequence, case in HISTORY:
        audit = REVIEW055 / "audit" / f"{slot.upper()}_ASSOCIATED_001.json"
        call = read(audit)["actual_calls"][sequence - 1]
        packet = call["packet"]
        wire = REVIEW055 / "formal/formal_001" / slot / "service_wire" / str(packet["wrapper_pid"])
        tx, tx_pin = extract_wire_line(wire / "IN.jsonl", packet["request_id"])
        rx, rx_pin = extract_wire_line(wire / "OUT.jsonl", packet["request_id"])
        conditions = tx.get("method") == "tools/call" and tx["params"]["name"] == call["tool"]
        require(conditions and tx["params"]["arguments"] == call["args"]
                and call["reason"] == "local_refine_operation_arguments_invalid"
                and tx["params"]["arguments"]["measurement_detail"] == "points"
                and tx["params"]["arguments"]["profile_detail"] == "opposite_eye_change"
                and rx["result"]["isError"] is True
                and "local_refine_operation_arguments_invalid" in rx["result"]["content"][0]["text"],
                f"wrong recorded denial selected: {slot}#{sequence}")
        archived.append({"slot": slot, "sequence": sequence, "case": case, "source_audit": pin(audit),
                         "request": tx_pin, "response": rx_pin, "original_args": call["args"],
                         "tool": call["tool"], "reason": call["reason"]})
    return archived


def source_at(stage, row, column):
    probes = stage["native_probes"][row]
    return {key: probes[index] for key, index in (("sample", column), ("nose_endpoint", 0),
                                                  ("temple_endpoint", len(probes) - 1))}


def witnesses(geometry_a, geometry_b, row, column):
    return {"before_target": source_at(geometry_a["target"], row, column),
            "current_target": source_at(geometry_b["target"], row, column),
            "before_reference": source_at(geometry_a["reference"], row, column),
            "current_reference": source_at(geometry_b["reference"], row, column)}


def compare_pair(axes, before, current, source, old_summary):
    visible = np.logical_and.reduce([view[side]["same_layer"]
                                    for view in (before, current) for side in ("target", "reference")])
    shared_locus = same_patch_ref(before["reference"], current["reference"])
    heights_verified = np.logical_and.reduce([
        *(np.isfinite(view[side]["sag"]) for view in (before, current) for side in ("target", "reference")),
    ])
    available = visible & shared_locus & shared_locus[:, :1] & shared_locus[:, -1:] & heights_verified
    sag_before, sag_current = (view["target"]["sag"] for view in (before, current))
    sag_reference = before["reference"]["sag"]
    before_gap, current_gap = abs(sag_before - sag_reference), abs(sag_current - sag_reference)
    signed_change = before_gap - current_gap
    rows, tally, categories = [], Counter(), Counter()
    for r, line in enumerate(signed_change):
        values = []
        for c, difference in enumerate(line):
            if not available[r, c]:
                code = "V" if not visible[r, c] else "R" if not shared_locus[r, c] else "E"
                tally[code] += 1
                values.append({"status": "unknown", "code": code, "reason": UNKNOWN[code]})
                continue
            kind = point_class(difference)
            categories[kind] += 1
            values.append({"status": "measured", "class": kind,
                           "before_target_sag_mm": float(sag_before[r, c]),
                           "current_target_sag_mm": float(sag_current[r, c]),
                           "reference_sag_mm": float(sag_reference[r, c]),
                           "before_absolute_difference_mm": float(before_gap[r, c]),
                           "current_absolute_difference_mm": float(current_gap[r, c]),
                           "change_toward_reference_mm": float(difference)})
        rows.append(values)
    totals = {"valid": int(available.sum()), "total": int(available.size),
              "missing_same_layer_or_visibility": tally["V"] + tally["R"],
              "missing_same_row_endpoints": tally["E"], "fraction": float(available.mean())}
    require(totals["valid"] + sum(tally.values()) == totals["total"] == 377 and
            totals["valid"] == sum(categories.values()), "point denominator or reason partition changed")
    require((totals["valid"], tally["V"] + tally["R"], tally["E"]) == (251, 91, 35), "scope geometry changed")

    representatives = {}
    if old_summary:
        require(old_summary["nominal_mask"] == available.tolist(), "new point grid differs from independently frozen grid")
        for old_key, new_key in (("center", "center"), ("noncenter", "largest_nominal_decline")):
            point = old_summary[old_key]
            r, c = point["row"], point["column"]
            require(isclose(rows[r][c]["change_toward_reference_mm"], point["nominal"]["signed_improvement_mm"],
                            rel_tol=0., abs_tol=POINT_TOLERANCE_MM), f"old private representative differs: {old_key}")
            representatives[new_key] = {"row": r, "column": c,
                                        "alignment_status": point["alignment"]["status"],
                                        "alignment_interval_mm": point["alignment"]["raw_range_mm"],
                                        "alignment_valid": point["alignment"]["valid"],
                                        "point": rows[r][c]}
    else:
        require(np.all(signed_change[available] == 0), "same-draft valid grid contains a nonzero measurement")
        representatives["center"] = {"row": 6, "column": 14, "point": rows[6][14]}
    counts = {"common": totals,
              "nominal": {name: categories[name] for name in ("closer", "farther", "within_numeric_resolution")}}
    result = {"native_pair_identity": source, "axes": axes, "rows": rows, "counts": counts,
              "representatives": representatives, "unknown_code_counts": {key: tally[key] for key in UNKNOWN}}
    if old_summary:
        for old_count, new_count in (("improved", "closer"), ("worse", "farther"),
                                     ("within_resolution", "within_numeric_resolution")):
            require(old_summary["counts"][old_count] == categories[new_count], "old representative summary counts differ")
    return result


def selected_points(light, before, current):
    selected = {}
    for key, u, v in (("lower", .5, -.5), ("upper", .5, 1.25)):
        row = light["axes"]["up_mm"].index(v)
        col = light["axes"]["toward_temple_mm"].index(u)
        selected[key] = {"row": row, "column": col, "toward_temple_mm": u, "up_mm": v,
                         **light["rows"][row][col], "witnesses": witnesses(before, current, row, col),
                         "perturbations": "unmeasured_at_this_location"}
    require(selected["lower"]["status"] == "measured"
            and selected["lower"]["class"] in {"closer", "farther"}
            and selected["upper"]["status"] == "unknown", "pre-registered contrast is not geometrically supported")
    return selected


def freeze(out):
    start = perf_counter_ns()
    previous_truth_path = REVIEW055 / "geometry/TRUTH.json"
    previous = read(previous_truth_path)
    require(pin(previous_truth_path)["sha256"] == "d40e57c6f45f508a31e64eca42e9b0d28ae8a602c6aff7b094b2c0b9f2abbf5d",
            "055 prior independent evidence changed")
    prior_inputs = read(check_pin(previous["sources"]))
    fixed = assets()
    sources = intake(fixed)
    require(prior_inputs["stages"] == sources["stages"] and prior_inputs["dossier"] == sources["dossier"],
            "saved draft custody differs from 055")
    reg = Registration(OLD)
    match = {name: nominal_stage(reg, fixed[name][0]) for name in ("base", "subtle", "light")}
    axes = {"toward_temple_mm": reg.offsets[0].tolist(), "up_mm": reg.offsets[1].tolist()}
    cases = {}
    for name, (a, b, old_case) in PAIRS.items():
        derived = compare_pair(axes, match[a], match[b], correspondence_check(fixed[a], fixed[b], reg),
                               previous["cases"][old_case] if old_case else None)
        cases[name] = {"before": a, "current": b, **derived}
    cases["base_to_light"]["selected"] = selected_points(cases["base_to_light"], match["base"], match["light"])
    arithmetic = [(float(value), point_class(value)) for value in
                  (np.nextafter(-THRESHOLD_MM, -np.inf), -THRESHOLD_MM, 0.,
                   THRESHOLD_MM, np.nextafter(THRESHOLD_MM, np.inf))]
    require([label for _, label in arithmetic] == ["farther", "within_numeric_resolution",
                                                  "within_numeric_resolution", "within_numeric_resolution", "closer"],
            "classification resolution boundary wrong")
    result = {"contract": CONTRACT, "contract_blob": CONTRACT_BLOB, "product_control": CONTROL_PRODUCT,
              "source_input_pin": previous["sources"], "prior_truth_pin": pin(previous_truth_path),
              "registry": sources["dossier"], "profile_registration": sources["profile_registration"],
              "origins": {side: reg.centers[side].tolist() for side in ("target", "reference")},
              "front_world_camera": reg.camera["front"]["world_camera"], "native_stages": sources["stages"],
              "unknown_codes": UNKNOWN, "numeric_resolution_mm": THRESHOLD_MM, "classification_controls_mm": arithmetic,
              "interpretation": "Nominal absolute change in bilateral row-chord height gap on the existing registration. Positive means nearer. Unknown stays unevaluated. No local vertex displacement, ideal correction, or additional alignment robustness inferred.",
              "historical_denials": historical(), "native_probe_witnesses": {
                  stage: {side: view["native_probes"] for side, view in evidence.items()}
                  for stage, evidence in match.items()},
              "cases": cases, "elapsed_ns": perf_counter_ns() - start}
    out.mkdir(parents=True, exist_ok=True)
    put(out / "POINT_TRUTH_001.json", result)


def check_reply(body, case, *, detail=True):
    report = body["bilateral_change"]
    patch = report["patch"]
    require(report["status"] == "sampled" and report["writes"] == 0 and
            patch["common"] == case["counts"]["common"] and patch["nominal"] == case["counts"]["nominal"] and
            patch["numeric_resolution_mm"] == THRESHOLD_MM, "ordinary paired summary differs from native truth")
    for name, expected in case["representatives"].items():
        row = report["representatives"][name]
        require(row["status"] == "nominal_measured"
                and row["toward_temple_mm"] == case["axes"]["toward_temple_mm"][expected["column"]]
                and row["up_mm"] == case["axes"]["up_mm"][expected["row"]],
                "ordinary representative is a different source location")
        for key in ("before_absolute_difference_mm", "current_absolute_difference_mm", "change_toward_reference_mm"):
            require(isclose(row["nominal"][key], expected["point"][key], rel_tol=0., abs_tol=POINT_TOLERANCE_MM),
                    f"ordinary representative {key} differs from native truth")
        if "alignment_status" in expected:
            expected_status = {"stable_nearer": "stable_closer", "stable_further": "stable_farther",
                               "alignment_sensitive": "alignment_sensitive"}[expected["alignment_status"]]
            source = row["perturbations"]
            require(source["status"] == expected_status and source["qualified"] == expected["alignment_valid"]
                    and all(isclose(a, b, rel_tol=0., abs_tol=POINT_TOLERANCE_MM)
                            for a, b in zip(source["raw_sampled_change_mm"], expected["alignment_interval_mm"], strict=True)),
                    "ordinary representative alignment differs from independent perturbation truth")
    points = report.get("point_detail")
    if not detail:
        require(points is None, "default ordinary result unexpectedly exposed points")
        return {"summary": "pass"}
    require(points["unit"] == "mm" and set(points["unknown_codes"]) == set(UNKNOWN)
            and all(points[key] == axis for key, axis in case["axes"].items()), "ordinary point axes or reason legend differ")
    max_error, counted = 0., Counter()
    for index, (actual_row, expected_row) in enumerate(zip(points["rows"], case["rows"], strict=True)):
        for column, (received, expected) in enumerate(zip(actual_row, expected_row, strict=True)):
            location = f"row {index}, column {column}"
            if expected["status"] == "unknown":
                require(received == expected["code"], f"ordinary unknown reason differs at {location}")
                counted[received] += 1
                continue
            exact = expected["change_toward_reference_mm"]
            require(type(received) in (int, float) and isfinite(received), f"non-numeric ordinary value at {location}")
            error = abs(received - exact)
            require(error <= POINT_TOLERANCE_MM and (exact != 0. or received == 0.)
                    and point_class(received) == expected["class"], f"ordinary point disagrees at {location}")
            max_error = max(max_error, error)
            counted[expected["class"]] += 1
    return {"summary": "pass", "point_detail": "pass", "positions": counted.total(),
            "counts": dict(counted), "max_abs_error_mm": max_error}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "geometry")
    arguments = parser.parse_args()
    freeze(arguments.out)
