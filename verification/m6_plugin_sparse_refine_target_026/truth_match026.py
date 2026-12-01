"""Recompute the same-total fixed brush comparator from frozen native geometry."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from truth026 import ERROR_MM, details, pin, read, statistics, write


def compare(sparse_file, fixed_file, output):
    sparse, fixed = read(sparse_file), read(fixed_file)
    assert sparse["before_input"] == fixed["before_input"] and sparse["healthy_truth"] == fixed["healthy_truth"]
    fixture = read(sparse["before_input"]["path"])
    before_pin = fixture["native_before"]["arrays"]
    truth_pin = fixture["score_truth"]
    for src in (before_pin, truth_pin, sparse["pointwise_arrays"]):
        assert pin(src["path"]) == src
    registration = details(fixture["native_before"])["registration"]
    units_mm = 1000 * registration["units_m"]
    axis = np.asarray(registration["view_direction_outward"], dtype=np.float64)
    axis /= np.linalg.norm(axis)
    sparse_total_mm = sparse["movement"]["total_axial_mm"]
    assert sparse_total_mm > 0 and sparse["movement"]["maximum_tangential_mm"] <= ERROR_MM
    with np.load(before_pin["path"], allow_pickle=False) as source, \
            np.load(truth_pin["path"], allow_pickle=False) as healthy, \
            np.load(sparse["pointwise_arrays"]["path"], allow_pickle=False) as stratification:
        weights = source["weights"]
        level = sparse_total_mm / float(weights.sum())
        assert 0 < level <= 1.02 + ERROR_MM
        original = source["world"]
        matrix = source["matrix"]
        mm_offsets = (weights*level)[:,None]*axis
        local_offsets = mm_offsets @ np.linalg.inv(matrix[:3, :3]).T / units_mm
        plan = (source["local"].astype(np.float64)+local_offsets).astype(np.float32)
        result = plan @ matrix[:3,:3].T + matrix[:3,3]
        matched_step = (result-original)*units_mm
        matched_axial = matched_step @ axis
        matched_total_mm = float(matched_axial.sum())
        rounding_bound_mm = len(np.flatnonzero(weights)) * ERROR_MM
        assert abs(matched_total_mm-sparse_total_mm) <= rounding_bound_mm
        matching_movement = np.linalg.norm(matched_step,axis=1)
        residual = (healthy["world"] - result) * units_mm
        signed = residual @ axis
        transverse = np.linalg.norm(residual-signed[:,None]*axis, axis=1)
        comparisons = {}
        for key in sparse["end"]:
            selection = stratification[key]
            s, f = sparse["end"][key], fixed["end"][key]
            matched = statistics(selection, signed, transverse, matching_movement, stratification["area_mm2"])
            difference = (matched["mean_absolute_mm"] - s["mean_absolute_mm"] if selection.any() else None)
            comparisons[key] = {"candidate_observed":s, "fixed_full_moderate_observed":f,
                                "fixed_same_total_counterfactual":matched,
                                "mean_absolute_candidate_improvement_mm":difference,
                                "above_paired_measurement_error":(difference > 2*ERROR_MM if difference is not None else False)}
        expected_edges = source["edges"]
        original_edge_mm = np.maximum(source["edge_lengths_m"]*1000, 1e-9)
        slope = (np.linalg.norm(matched_step[expected_edges[:,1]]-matched_step[expected_edges[:,0]],axis=1)
                 /original_edge_mm)
        choose = {"method":"Scale the already approved fixed brush weights to the measured sparse displacement total, without estimating a new target. Recreate actual float32 coordinate rounding.",
                  "contact_and_blender_delivery_of_matched_amount":"not_run_counterfactual",
                  "measured_sparse_endpoint":pin(sparse_file), "measured_original_fixed_endpoint":pin(fixed_file),
                  "fixed_moderate_total_mm":fixed["movement"]["total_axial_mm"],
                  "matched_unrounded_total_mm":sparse_total_mm,
                  "matched_float32_total_mm":matched_total_mm,
                  "matched_unit_brush_strength_mm":level,
                  "matched_max_slope":float(slope.max(initial=0)),
                  "independent_paired_uncertainty_margin_mm":2*ERROR_MM,
                  "zone_results":comparisons}
    out = write(output, choose)
    print(json.dumps({"output":out, "matched_total_mm":matched_total_mm,
        "unmarked":comparisons["unmarked_comparable_brush_vertices"]["mean_absolute_candidate_improvement_mm"]}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(__doc__)
    cli.add_argument("--sparse", required=True, type=Path)
    cli.add_argument("--fixed", required=True, type=Path)
    cli.add_argument("--output", required=True, type=Path)
    inputs = cli.parse_args()
    compare(inputs.sparse, inputs.fixed, inputs.output)
