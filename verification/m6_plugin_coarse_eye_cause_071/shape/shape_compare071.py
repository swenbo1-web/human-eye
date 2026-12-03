"""Freeze a damaged, local smoothing, and observed-ring comparison before scoring."""

import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

from fixture071 import HERE, ROOT, need, pin, put, read, worker
from surface_score066 import open_arrays, seams


def estimate(features, truth, max_error, iterations, max_condition):
    singular = np.linalg.svd(features, compute_uv=False)
    condition = singular[0] / max(singular[-1], 1e-18)
    if features.shape[0] < features.shape[1] or condition > max_condition:
        return None, condition
    weights = np.ones(len(features))
    for _ in range(iterations):
        beta, *_ = np.linalg.lstsq(features * weights[:, None], truth * weights, rcond=None)
        residual = np.abs(features @ beta - truth)
        weights = np.sqrt(np.minimum(1., max_error / np.maximum(residual, 1e-18)))
    return beta, condition


def predictions(xy, depth, ring, design):
    config = design["annulus_fit"]
    bounds = design["distance_mm"]
    part = np.floor((np.arctan2(xy[:, 1], xy[:, 0]) + np.pi) * config["sector_count"] / (2 * np.pi))
    part = part.astype(np.int64) % config["sector_count"]
    counts = np.bincount(part[ring], minlength=config["sector_count"])
    report = {"sectors": counts.tolist(), "ring_points": int(ring.sum())}
    if ring.sum() < config["minimum_unique_vertices"] or counts.min() < config["minimum_per_sector"]:
        return None, {**report, "status": "unknown_ring_coverage"}
    x, y = xy.T / config["xy_scale_mm"]
    design_matrix = np.stack((np.ones(len(x)), x, y, x*x, x*y, y*y), axis=1)
    settings = (bounds["huber_residual"], config["reweight_passes"], config["maximum_condition_number"])
    beta, condition = estimate(design_matrix[ring], depth[ring], *settings)
    if beta is None:
        return None, {**report, "status": "unknown_ring_geometry", "condition": float(condition)}
    fits = [beta]
    holdout = []
    cond = [condition]
    for sector in range(config["sector_count"]):
        hold = ring & (part == sector)
        train = ring & ~hold
        coefficients, condition = estimate(design_matrix[train], depth[train], *settings)
        if coefficients is None:
            return None, {**report, "status": "unknown_sector_instability", "failed_sector": sector,
                          "condition": float(condition)}
        cond.append(condition)
        fits.append(coefficients)
        holdout.extend(np.abs(design_matrix[hold] @ coefficients - depth[hold]))
    all_fits = design_matrix @ np.asarray(fits).T
    error = max(float(np.percentile(holdout, 90)), bounds["evaluation_repeat"])
    lower, upper = all_fits.min(axis=1) - error, all_fits.max(axis=1) + error
    center = np.asarray(fits)[:, 0]
    interval = [float(center.min() - error), float(center.max() + error)]
    usable = (error <= bounds["ring_holdout_error_p90_limit"]
              and interval[1] - interval[0] <= bounds["center_prediction_range_limit"])
    return (all_fits[:, 0], lower, upper), {**report, "status": "ring_predicts_with_held_sector_error" if usable
                else "unknown_prediction_dispersion", "coefficients": beta.tolist(), "condition_max": float(max(cond)),
                "abs_held_sector_error_p90_mm": error, "center_prediction_interval_mm": interval,
                "center_unconstrained_fit_mm": float(beta[0]), "interval_is_empirical": True}


def compare(folder, source, framing, nomination):
    folder.mkdir(parents=True, exist_ok=False)
    start = perf_counter_ns()
    method = pin(HERE / "FROZEN_METHOD.json")
    freeze = put(folder / "INPUTS.json", {"source": pin(source), "framing": pin(framing),
                 "nomination": pin(nomination), "method": method, "truth_path_loaded_during_fit": False})
    evidence, lifecycle = worker(folder / "native", source, "support", framing=pin(framing),
                                 nomination=pin(nomination), method=method)
    data = open_arrays(evidence["capture"])
    settings = read(method["path"])
    limits = settings["distance_mm"]
    proposed, faces = data["aperture"], data["faces"]
    n = len(data["world"])
    axis = data["frame_axis"][:, 2]
    old = data["world"]
    depth = (old - data["nominated_center"]) @ axis * 1000
    pairs = np.unique(np.sort(faces[:, ((0, 1), (1, 2), (2, 0))].reshape(-1, 2), axis=1), axis=0)
    pair = np.concatenate((pairs, pairs[:, ::-1]), axis=0)
    degree = np.bincount(pair[:, 0], minlength=n)
    mean = np.bincount(pair[:, 0], weights=depth[pair[:, 1]], minlength=n) / np.maximum(degree, 1)
    taper = np.maximum(1 - np.square(data["radius"] / limits["aperture_radius"]), 0.) ** 2
    taper[~proposed] = 0.
    cap = limits["response_cap"]
    step_smooth = taper * np.clip(mean - depth, 0, cap)
    fit, observed = predictions(data["xy"], depth, data["ring"], settings)
    step_ring = np.zeros(n)
    if observed["status"] == "ring_predicts_with_held_sector_error":
        step_ring = taper * np.clip(fit[1] - depth, 0, cap)
    movement = {"unmodified": np.zeros(n), "local_smoothing": step_smooth, "visible_ring_fit": step_ring}
    aperture_faces = int(np.any(proposed[faces], axis=1).sum())
    distance = data["radius"]
    visual = np.maximum(1 - np.square(distance / limits["aperture_radius"]), 0.) ** 2
    visual[~proposed] = 0.
    difference = 2 * limits["unseen_center_offset_demo"] * visual
    archive = {}
    statuses = {}
    for name, step in movement.items():
        candidate = old + step[:, None] * axis / 1000
        changed = np.any(candidate != old, axis=1)
        need(not np.any(changed & (~proposed | data["keepout"])), "Candidate outside strictly verified aperture")
        corner_step = data["nominated_weights"] @ step[faces[int(data["nominated_triangle"])]]
        statuses[name] = {"moved_points": int(changed.sum()), "out_of_scope_moves": int((changed & ~proposed).sum()),
                          "hard_keepout_moves": int((changed & data["keepout"]).sum()),
                          "max_step_mm": float(step.max()), "sum_step_mm": float(step.sum()),
                          "nomination_material_point_step_mm": float(corner_step),
                          "edge": seams(old, candidate, faces, proposed, changed, axis)}
        archive[name] = candidate
    if fit is not None:
        for i, key in enumerate(("target_nominal_mm", "target_low_mm", "target_high_mm")):
            archive[key] = fit[i]
    archive.update(taper=taper, alternate_continua_separation_mm=difference)
    proposal = folder / "FROZEN_PROPOSALS.npz"
    with proposal.open("xb") as stream:
        np.savez_compressed(stream, **archive)
    result = put(folder / "PRE_SCORE.json", {"status": observed["status"], "frozen_inputs": freeze,
                   "proposals": pin(proposal), "native_evidence": evidence, "current_arrays": evidence["capture"],
                   "independent_process": lifecycle, "candidate_metrics": statuses, "ring_fit": observed,
                   "within_aperture_points": int(data["considered"].sum()), "verified_candidate_aperture": int(proposed.sum()),
                   "within_aperture_faces": aperture_faces,
                   "ambiguity": {"analytic_center_separation_mm": 2 * limits["unseen_center_offset_demo"],
                                 "sampled_max_separation_mm": float(difference.max()), "agrees_in_ring_exactly": True,
                                 "continuous_rim_c1": "Analytic radial polynomial on an uninterrupted aperture only.",
                                 "claim": "Finite annulus observations do not bound truth uniquely. Native sampled construction also fixes all unverifiable/protected controls."},
                   "file_writes_other_than_numerical_evidence": 0, "actual_preview": False,
                   "wall_ns": perf_counter_ns() - start})
    print(json.dumps(result))


if __name__ == "__main__":
    _, folder, source, framing, nomination = sys.argv
    compare(ROOT / folder, source, framing, nomination)
