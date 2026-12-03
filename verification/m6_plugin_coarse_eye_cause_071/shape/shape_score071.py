"""Score all frozen proposals on separately opened withheld healthy source geometry."""

from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

from fixture071 import NEUTRAL, ROOT, SOURCE_SHA, need, pin, put, read, worker
from surface_score066 import angles, normals_at, open_arrays, residual_stats, seams


def score(directory, pre_score):
    start = perf_counter_ns()
    directory.mkdir(parents=True, exist_ok=False)
    proposals, pre_file = read(pre_score), pin(pre_score)
    method = read(read(proposals["frozen_inputs"]["path"])["method"]["path"])
    bounds = method["distance_mm"]
    raw = open_arrays(proposals["current_arrays"])
    comparison = open_arrays(proposals["proposals"])
    need(pin(NEUTRAL)["sha256"] == SOURCE_SHA, "Withheld neutral identity mismatch")
    native, process = worker(directory / "native_healthy", NEUTRAL, "snapshot", with_arrays=True)
    known = open_arrays(native["capture"])
    for name in ("matrix", "authored", "material", "faces", "loops", "polygons"):
        need(np.array_equal(raw[name], known[name]), f"Native source mapping changed at {name}")
    old, truth, faces = raw["world"], known["world"], known["faces"]
    axis = raw["frame_axis"][:, 2]
    recorded_step = (old - truth) @ axis * 1000
    need(np.max(np.linalg.norm((old - truth) * 1000 - recorded_step[:, None] * axis, axis=1)) <= 1e-6,
         "Manufactured truth is not geometry-only along frozen direction")
    damage = np.any(old != truth, axis=1)
    old_depth = recorded_step
    unmarked = ~np.isin(np.arange(len(old)), faces[int(raw["nominated_triangle"])])
    affected = damage[faces].any(axis=1)
    area = .5 * 1e6 * np.linalg.norm(np.cross(truth[faces[:, 1]]-truth[faces[:, 0]],
                                               truth[faces[:, 2]]-truth[faces[:, 0]]), axis=1)
    groups = {
        "all_natively_affected_faces": affected,
        "affected_faces_without_nomination_corners": affected & unmarked[faces].all(axis=1),
        "affected_fully_inside_nominal_aperture": affected & raw["considered"][faces].all(axis=1),
        "affected_without_any_verified_writable_corner": affected & ~raw["aperture"][faces].any(axis=1),
        "formerly_healthy_faces_inside_nominal_aperture": ~affected & raw["considered"][faces].all(axis=1),
        "formerly_healthy_faces_incident_to_verified_aperture": ~affected & raw["aperture"][faces].any(axis=1),
    }
    anchor = faces[int(raw["nominated_triangle"])]
    w = raw["nominated_weights"]
    healthy_n = normals_at(truth, faces)
    report = {}
    for label in proposals["candidate_metrics"]:
        candidate = comparison[label]
        residual = (candidate - truth) @ axis * 1000
        normal_error = angles(np.stack((normals_at(candidate, faces), healthy_n), axis=1))
        moved = np.any(candidate != old, axis=1)
        report[label] = {
            "assessed_nomination_initial_residual_mm": float(w @ old_depth[anchor]),
            "assessed_nomination_final_residual_mm": float(w @ residual[anchor]),
            "damage_vertices_improved": int((damage & (np.abs(old_depth) - np.abs(residual) > bounds["evaluation_repeat"])).sum()),
            "damage_vertices_worsened": int((damage & (np.abs(residual) - np.abs(old_depth) > bounds["evaluation_repeat"])).sum()),
            "previously_healthy_vertices_moved": int((moved & ~damage).sum()),
            "previously_healthy_abs_motion_max_mm": float(np.abs(residual[~damage]).max(initial=0.)),
            "protected_or_outside_vertices_moved": int((moved & (~raw["aperture"] | raw["keepout"])).sum()),
            "unmarked_damaged_normal_rmse_deg": float(np.sqrt(np.average(np.square(normal_error[groups["affected_faces_without_nomination_corners"]]),
                weights=area[groups["affected_faces_without_nomination_corners"]]))),
            "independent_seam_truth": seams(old, candidate, faces, raw["aperture"], moved, axis, truth),
            "integrated_depth": {group: residual_stats(area[selection], residual[faces[selection]], bounds["evaluation_threshold"])
                                 for group, selection in groups.items()},
        }
    ring = raw["ring"]
    coverage = int((ring & damage).sum())
    untouched_fit_independent = {}
    if "target_nominal_mm" in comparison:
        values = (truth - raw["nominated_center"]) @ axis * 1000
        for name, selected in {"verified_aperture": raw["aperture"],
                               "unmarked_damaged_inside": raw["aperture"] & damage & unmarked}.items():
            if not selected.any():
                untouched_fit_independent[name] = {"points": 0, "status": "empty"}
                continue
            error = (comparison["target_nominal_mm"] - values)[selected]
            supported = ((values >= comparison["target_low_mm"]) & (values <= comparison["target_high_mm"]))[selected]
            untouched_fit_independent[name] = {"points": int(selected.sum()), "rmse_mm": float(np.sqrt(np.mean(error**2))),
                                    "mean_error_mm": float(np.mean(error)), "max_error_mm": float(np.abs(error).max()),
                                    "empirical_interval_includes_healthy": int(supported.sum())}
    put(directory / "SCORE.json", {"pre_score": pre_file, "healthy": native, "processing": process,
         "native_registration_and_authored_custom_normals_unchanged": True, "damage_vertices": int(damage.sum()),
         "damage_faces": int(affected.sum()), "measured_ring_native_points": int(ring.sum()),
         "ring_points_tiny_or_larger_damage": coverage,
         "ring_points_damaged_beyond_repeat_limit": int((ring & (np.abs(old_depth) > bounds["evaluation_repeat"])).sum()),
         "points_verified_inside_both_damage_and_aperture": int((damage & raw["aperture"]).sum()),
         "independent_scores": report, "target_prediction_checks": untouched_fit_independent,
         "threshold_mm": bounds["evaluation_threshold"], "depth_repeat_floor_mm": bounds["evaluation_repeat"],
         "side_from_eye_corners_only": proposals["native_evidence"]["side"], "wall_ns": perf_counter_ns() - start})


if __name__ == "__main__":
    score(ROOT / sys.argv[1], Path(sys.argv[2]))
