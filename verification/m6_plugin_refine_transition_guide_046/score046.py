"""Private 046 scoring on fixed original-identity native triangles."""
from __future__ import annotations

import argparse
from fractions import Fraction
from hashlib import file_digest
import json
from math import fsum, isfinite, pi, sqrt
from pathlib import Path
from time import perf_counter_ns

import numpy as np

TOLERANCE_MM = 0.105
AREA_SUBDIVISION_DEPTH = 10
FLOAT_GUARD_MULTIPLIER = 128
RMS_NUMERIC_FLOOR_MM = 1e-10
RUNS = Path("D:/HumanEye/runs")
PRIOR = RUNS / "M6-PLUGIN-JOINT-REFINE-TARGET-027"


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "sha256": digest, "bytes": path.stat().st_size}


def verified(artifact):
    if isinstance(artifact, dict):
        path = Path(artifact["path"]).resolve(strict=True)
        check(pin(path) == artifact, "A frozen native input no longer matches its receipt")
        return path
    return Path(artifact).resolve(strict=True)


def put(path, data):
    with Path(path).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def native(artifact):
    path = verified(artifact)
    with np.load(path, allow_pickle=False) as data:
        arrays = {key: data[key] for key in data.files}
    world, faces = arrays["world"], arrays["triangles"]
    check(world.ndim == faces.ndim == 2 and world.shape[1] == faces.shape[1] == 3
          and np.issubdtype(world.dtype, np.floating) and np.issubdtype(faces.dtype, np.integer)
          and len(world) > 0 and len(faces) > 0 and faces.min() >= 0 and faces.max() < len(world),
          "Invalid original-identity native mesh arrays")
    return path, arrays


def same_identity(base, state):
    check(base["world"].shape == state["world"].shape
          and base["world"].dtype == state["world"].dtype
          and base["triangles"].tobytes() == state["triangles"].tobytes()
          and base["triangles"].dtype == state["triangles"].dtype
          and base["triangles"].shape == state["triangles"].shape, "Native vertex order or topology changed")
    for field in ("matrix", "loops", "polygons"):
        if field in base:
            check(field in state and state[field].tobytes() == base[field].tobytes()
                  and state[field].dtype == base[field].dtype and state[field].shape == base[field].shape,
                  f"Original pose or topology changed in {field}")


def ids(rows, length, label):
    check(isinstance(rows, list) and len(rows) == len(set(rows))
          and all(type(row) is int and 0 <= row < length for row in rows), f"Invalid {label}")
    return np.array(sorted(rows), dtype=np.int64)


def denominator(triangles, truth, candidate_faces, marks, guide_faces, scale):
    mark_faces = ids(marks, len(triangles), "native marked faces")
    guide = ids(guide_faces, len(triangles), "native line-supported faces")
    candidates = ids(candidate_faces, len(triangles), "private scoring seed faces")
    excluded_faces = np.union1d(mark_faces, guide)
    excluded_vertices = np.unique(triangles[excluded_faces].ravel())
    # A face uses its entire affine interpolation. Dropping every incident
    # face keeps the specifically supplied corner movement out of that integral.
    removed = np.isin(candidates, excluded_faces) | np.isin(triangles[candidates], excluded_vertices).any(axis=1)
    retained = candidates[~removed]
    check(len(retained) > 0, "The hidden face denominator is empty after deducting all disclosed inputs")
    xyz = truth[triangles[retained]]
    e1 = (xyz[:, 1] - xyz[:, 0]) * scale
    e2 = (xyz[:, 2] - xyz[:, 0]) * scale
    areas = 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1)
    check(np.isfinite(areas).all() and np.all(areas > 0), "Invalid target area on fixed native faces")
    points = np.unique(triangles[retained].ravel())
    return {"face_ids": retained.tolist(), "vertex_ids": points.tolist(),
            "excluded_input_faces": excluded_faces.tolist(), "excluded_input_corners": excluded_vertices.tolist(),
            "excluded_seed_faces": candidates[removed].tolist(), "initial_face_count": len(candidates),
            "areas_mm2": areas.tolist(), "area_mm2": fsum(areas), "face_count": len(retained),
            "vertex_count": len(points), "area_reference": "same independent target coordinates, fixed for every arm"}


def exact_mean_squared(nodes):
    """Analytic normalized integral of |sum(lambda_i * e_i)|² over each triangle."""
    norms = np.einsum("fij,fij->f", nodes, nodes)
    vectors = nodes.sum(axis=1)
    return (norms + np.einsum("fi,fi->f", vectors, vectors)) / 12


def splits(nodes):
    a, b, c = np.moveaxis(nodes, 1, 0)
    ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
    return np.concatenate(tuple(np.stack(x, axis=1) for x in (
        (a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))))


def excess_bounds(nodes, areas, threshold):
    """Conservatively enclose strict excess area of the continuous vector field."""
    definite, pending = [], []
    if len(nodes) == 0:
        return 0.0, 0.0
    invariant = np.max(np.abs(nodes), axis=(1, 2))
    guard = FLOAT_GUARD_MULTIPLIER * np.finfo(np.float64).eps * max(1.0, threshold, float(invariant.max()))
    squared_tolerance = Fraction.from_float(float(threshold)) ** 2
    for depth in range(AREA_SUBDIVISION_DEPTH + 1):
        if len(nodes) == 0:
            break
        # Norm is convex, so the largest vertex norm is an upper bound.
        # Each coordinate of the field lies in the min/max interval of its
        # vertices. Its distance-to-box gives a conservative lower bound.
        high = np.linalg.norm(nodes, axis=2).max(axis=1)
        low = np.linalg.norm(np.maximum(np.maximum(nodes.min(axis=1), -nodes.max(axis=1)), 0.0), axis=1)
        over = low - guard > threshold
        safe = high + guard <= threshold
        if depth == 0:
            flat_ambiguous = np.all(nodes == nodes[:, :1], axis=(1, 2)) & ~over & ~safe
            for index in np.flatnonzero(flat_ambiguous):
                squared = sum(Fraction.from_float(float(v)) ** 2 for v in nodes[index, 0])
                over[index] = squared > squared_tolerance
                safe[index] = not over[index]
        remains = ~(over | safe)
        definite.append(fsum(areas[over]))
        nodes, areas = nodes[remains], areas[remains]
        if depth == AREA_SUBDIVISION_DEPTH:
            pending.append(fsum(areas))
        elif len(nodes):
            nodes, areas = splits(nodes), np.tile(areas / 4, 4)
    return fsum(definite), fsum((*definite, *pending))


def area_metrics(errors, triangles, domain, toler, uncertainty, *, known=None):
    face_ids = np.asarray(domain["face_ids"])
    face_vertices = triangles[face_ids]
    areas = np.asarray(domain["areas_mm2"])
    actual_known = np.isfinite(errors).all(axis=1)
    if known is not None:
        actual_known &= known
    included = actual_known[face_vertices].all(axis=1)
    unknown_area = fsum(areas[~included])
    matched_area = areas[included]
    nodes = errors[face_vertices[included]]
    tri_mean = exact_mean_squared(nodes)
    total = domain["area_mm2"]
    rms_lower = sqrt(fsum(tri_mean * matched_area) / total)
    signal = excess_bounds(nodes, matched_area, toler)
    conservative_min = excess_bounds(nodes, matched_area, toler + uncertainty)[0]
    # A negative threshold means even a measured zero could exceed the band
    # after uncertainty, so leave all known and unknown area in the upper bound.
    if toler - uncertainty < 0:
        conservative_max = fsum(matched_area)
    else:
        conservative_max = excess_bounds(nodes, matched_area, toler - uncertainty)[1]
    domain_points = np.asarray(domain["vertex_ids"])
    observed_points = domain_points[actual_known[domain_points]]
    observed_norms = np.linalg.norm(errors[observed_points], axis=1)
    answer = {
        "area_mm2": total, "known_area_mm2": total - unknown_area, "unknown_area_mm2": unknown_area,
        "unknown_face_ids": face_ids[~included].tolist(), "unknown_vertex_count": len(domain_points) - len(observed_points),
        "rms_mm": rms_lower if not unknown_area else None,
        "rms_measured_contribution_lower_mm": rms_lower,
        "rms_lower_with_metrology_mm": max(0.0, rms_lower - uncertainty),
        "rms_upper_with_metrology_mm": rms_lower + uncertainty if not unknown_area else None,
        "observed_excess_area_bounds_mm2": list(signal),
        "excess_area_bounds_with_metrology_mm2": [conservative_min, min(total, conservative_max + unknown_area)],
        "worst_observed_native_vertex_error_mm": float(observed_norms.max()) if len(observed_norms) else None,
        "observed_vertices_over_tolerance": int((observed_norms > toler).sum()),
        "known_face_rms_mm": {str(f): float(v) for f, v in zip(face_ids[included], np.sqrt(tri_mean), strict=True)},
    }
    return answer


def unit_axis(value):
    axis = np.asarray(value, dtype=np.float64)
    check(axis.shape == (3,) and np.isfinite(axis).all() and np.linalg.norm(axis) > 0,
          "Missing independent registered outward axis")
    return axis / np.linalg.norm(axis)


def mark_readback(points, state, triangles, scale, tol, uncertainty, known=None):
    results = []
    for mark in points:
        row = mark["triangle"]
        corners = triangles[row]
        bary, target = (np.asarray(mark[key], dtype=np.float64) for key in ("barycentric", "target_world"))
        check(bary.shape == target.shape == (3,) and np.isfinite(bary).all() and np.isfinite(target).all()
              and np.all(bary >= 0) and abs(float(bary.sum()) - 1) < 1e-12,
              "Missing or invalid independent mark target")
        actual = bary @ state[corners]
        error = (float(np.linalg.norm((actual - target) * scale))
                 if known is None or known[corners].all() else float("nan"))
        results.append({"triangle": row, "error_mm": error if np.isfinite(error) else None,
                        "entire_error_bound_within_tolerance": bool(error + uncertainty <= tol)})
    return results


def line_faces(guide, triangles):
    vertices, faces = guide["vertices"], guide["faces"]
    check(isinstance(vertices, list) and isinstance(faces, list) and len(vertices) >= 2
          and len(faces) == len(vertices) - 1, "Need one original native face per public guide segment")
    check(all(type(v) is int and 0 <= v <= triangles.max() for v in vertices), "Invalid public guide vertex")
    check(all(type(face) is int and 0 <= face < len(triangles) for face in faces), "Invalid public guide face")
    for left, right, face in zip(vertices[:-1], vertices[1:], faces, strict=True):
        check(left != right and {left, right} <= set(triangles[face]), "Public line edge is absent from the stated source face")
    return sorted(set(faces))


def repeat_bound(group, base, scale):
    known = []
    motions = []
    for row in group:
        path, item = native(row)
        same_identity(base, item)
        check(np.isfinite(item["world"]).all(), "Nonfinite independent repeat sample")
        motions.append(item["world"])
        known.append(pin(path))
    check(len(motions) >= 2 and len({r["path"] for r in known}) == len(motions),
          "One physical array copy cannot establish cross-process repeatability")
    maximum = max(float(np.linalg.norm((a - b) * scale, axis=1).max()) for i, a in enumerate(motions)
                  for b in motions[i+1:])
    return {"measurements": known, "max_vertex_difference_mm": maximum}


def freeze(spec_path, output):
    source = read(spec_path)
    before, base = native(source["before"])
    reference, truth = native(source["truth"])
    same_identity(base, truth)
    check("matrix" in base and np.isfinite(base["world"]).all() and np.isfinite(truth["world"]).all(),
          "Before and private truth require a verified pose and finite full matched native positions")
    unit = source["units_m"]
    check(type(unit) in (float, int) and isfinite(unit) and unit > 0, "Missing verified scene units")
    scale = unit * 1000
    marks = source["marks"]
    check(bool(marks), "Need a genuine predefined independent marker target")
    mark_faces = sorted({mark["triangle"] for mark in marks})
    guide = source.get("public_transition_guide")
    if guide is not None:
        check(line_faces(guide, base["triangles"]) == sorted(source["guide_face_ids"]),
              "Scoring deduction does not include every face disclosed by the public guide")
    marked_faces = denominator(base["triangles"], truth["world"], source["score_seed_face_ids"],
                               mark_faces, source["guide_face_ids"], scale)
    fixed = ids(source["fixed_vertices"], len(base["world"]), "fixed native vertices")
    axis = unit_axis(source["outward_world"])
    repeats = [repeat_bound(rows, base, scale) for rows in source["same_state_repeat_groups"]]
    check(len(repeats) > 0, "A native repeatability bound must be frozen before candidate runs")
    extra = source.get("independent_single_state_floor_mm", 0.0)
    check(type(extra) in (float, int) and isfinite(extra) and extra >= 0 and
          (extra == 0 or source.get("metrology_floor_source")), "Unqualified independent metrology floor")
    bound = max(RMS_NUMERIC_FLOOR_MM, extra, *(row["max_vertex_difference_mm"] for row in repeats))
    mark_readback(marks, base["world"], base["triangles"], scale, TOLERANCE_MM, bound)
    original = area_metrics((base["world"] - truth["world"]) * scale, base["triangles"], marked_faces,
                            TOLERANCE_MM, bound)
    signed = ((base["world"] - truth["world"]) * scale) @ axis
    # Keep the original data and entire denominator private. This file is
    # consumed by an independent scorer after the two arms have closed.
    put(output, {"status": "frozen_private_scoring", "id": source["id"], "definition": pin(spec_path),
                 "metric_source": pin(__file__), "before": pin(before), "truth": pin(reference), "domain": marked_faces,
                 "normalized_outward_world": axis.tolist(), "units_m": unit, "marks": marks,
                 "fixed_vertices": fixed.tolist(), "same_state_repeats": repeats, "metrology_mm": bound,
                 "rms_numeric_floor_mm": RMS_NUMERIC_FLOOR_MM,
                 "metrology_floor_source": source.get("metrology_floor_source"),
                 "pairwise_rms_guard_mm": 2 * bound,
                 "old_027_0_006_mm_is_at_least_new_empirical_guard": 2 * bound <= 0.006,
                 "threshold_mm": TOLERANCE_MM, "area_cut_depth": AREA_SUBDIVISION_DEPTH,
                 "initial_underfill_points": int((signed[np.asarray(marked_faces["vertex_ids"])] < -TOLERANCE_MM).sum()),
                 "initial": original})


def compare(frozen, arms, output):
    artifact = read(frozen)
    check(artifact["status"] == "frozen_private_scoring" and artifact["metric_source"] == pin(__file__),
          "The current metric was not the one frozen before candidate runs")
    _, before = native(artifact["before"])
    _, target = native(artifact["truth"])
    domain = artifact["domain"]
    scale, tol, bound = artifact["units_m"] * 1000, artifact["threshold_mm"], artifact["metrology_mm"]
    axis = np.asarray(artifact["normalized_outward_world"])
    triangles = before["triangles"]
    face_ids, vertex_ids = (np.asarray(domain[k]) for k in ("face_ids", "vertex_ids"))
    areas = np.asarray(domain["areas_mm2"])
    fixed = np.asarray(artifact["fixed_vertices"], dtype=np.int64)
    before_error = (before["world"] - target["world"]) * scale
    original_normal = np.linalg.norm(before_error, axis=1) <= bound + 1e-9
    states, errors = {}, {}
    for name, child in arms.items():
        path, state = native(child)
        same_identity(before, state)
        error = errors[name] = (state["world"] - target["world"]) * scale
        flags = state.get("known_vertices")
        if flags is not None:
            check(flags.dtype == np.dtype("bool") and flags.shape == (len(error),), "Invalid explicit unknown mask")
            # Use the mask to surface unknowns, never to remove them from the denominator.
            error[~flags] = np.nan
        result = area_metrics(error, triangles, domain, tol, bound, known=flags)
        movement = np.linalg.norm((state["world"] - before["world"]) * scale, axis=1)
        changed_exact = np.any(state["world"] != before["world"], axis=1)
        states[name] = {"native": pin(path), "surface": result,
                        "mark_readback": mark_readback(artifact["marks"], state["world"], triangles, scale, tol, bound, flags),
                        "fixed_moved_vertices": fixed[changed_exact[fixed]].tolist(),
                        "known_normal_vertices_moving_above_repeat": np.flatnonzero(original_normal & (movement > bound)).tolist(),
                        "actual_moved_vertex_count": int(changed_exact.sum()),
                        "actual_total_displacement_mm": fsum(movement) if np.isfinite(movement).all() else None,
                        "actual_peak_displacement_mm": float(movement.max()) if np.isfinite(movement).all() else None}
    a, b = (states[name]["surface"] for name in ("A", "B"))
    comparable = (a["unknown_area_mm2"] == b["unknown_area_mm2"] == 0 and
                  a["rms_mm"] is not None and b["rms_mm"] is not None)
    point_a, point_b = (np.linalg.norm(errors[k][vertex_ids], axis=1) for k in ("A", "B"))
    more = point_a - point_b
    axial_a, axial_b = (errors[k][vertex_ids] @ axis for k in ("A", "B"))
    overshoot = vertex_ids[(axial_a <= tol) & (axial_b > tol)]
    rms_gain = a["rms_mm"] - b["rms_mm"] if comparable else None
    area_gain = a["excess_area_bounds_with_metrology_mm2"][0] - b["excess_area_bounds_with_metrology_mm2"][1]
    fa, fb = (np.array([states[k]["surface"]["known_face_rms_mm"].get(str(i), np.nan) for i in face_ids])
              for k in ("A", "B"))
    per_face_gain = fa - fb
    improved = per_face_gain > 2 * bound
    worsened = per_face_gain < -2 * bound
    improved_faces, worsened_faces = face_ids[improved], face_ids[worsened]
    dose_a, dose_b = states["A"], states["B"]
    totals = (dose_a["actual_total_displacement_mm"], dose_b["actual_total_displacement_mm"],
              dose_a["actual_peak_displacement_mm"], dose_b["actual_peak_displacement_mm"])
    within_actual_a = bool(None not in totals and totals[1] <= totals[0] + 1e-9 and totals[3] <= totals[2] + 1e-9)
    marks_pass = all(item["entire_error_bound_within_tolerance"] for k in ("A", "B") for item in states[k]["mark_readback"])
    measures_pass = bool(comparable and rms_gain is not None and rms_gain > 2 * bound and
                         area_gain > 0 and len(improved_faces) and marks_pass)
    same_dose = None
    if "A_same_dose_control" in states:
        control = states["A_same_dose_control"]
        raw = control["surface"]
        dose_delta = (control["actual_total_displacement_mm"] - totals[1]
                      if control["actual_total_displacement_mm"] is not None and totals[1] is not None else None)
        same_dose = {"actual_total_displacement_delta_mm": dose_delta,
                     "actual_peak_displacement_control_mm": control["actual_peak_displacement_mm"],
                     "rms_gain_relative_to_control_mm": raw["rms_mm"] - b["rms_mm"]
                     if raw["rms_mm"] is not None and b["rms_mm"] is not None else None,
                     "minimum_excess_area_reduction_mm2":
                         raw["excess_area_bounds_with_metrology_mm2"][0] - b["excess_area_bounds_with_metrology_mm2"][1]}
    put(output, {"status": "read_only_scored", "private_freeze": pin(frozen), "states": states,
                 "same_dose_control": same_dose, "comparable_full_domain": comparable,
                 "A_to_B": {"rms_gain_mm": rms_gain, "rms_gain_required_above_mm": 2 * bound,
                            "minimum_excess_area_reduction_mm2": area_gain,
                            "proved_local_face_rms_improvements": improved_faces.tolist(),
                            "proved_local_face_rms_worsenings": worsened_faces.tolist(),
                            "improved_face_area_mm2": fsum(areas[improved]), "worsened_face_area_mm2": fsum(areas[worsened]),
                            "point_improvements_over_metrology": vertex_ids[more > 2 * bound].tolist(),
                            "point_worsenings_over_metrology": vertex_ids[more < -2 * bound].tolist(),
                            "new_observed_axial_overshoot_vertices": overshoot.tolist(),
                            "both_arms_mark_targets_met": marks_pass, "B_within_A_actual_total_and_peak": within_actual_a,
                            "surface_metric_gate": measures_pass,
                            "distribution_claim_requires_dose_and_native_safety": True},
                 "fixed_full_domain": {"faces": domain["face_count"], "vertices": domain["vertex_count"],
                                       "area_mm2": domain["area_mm2"]}})


def archived_027(output):
    """Recompute an archival regression only; this has no new semantic guide."""
    started = perf_counter_ns()
    score_path = PRIOR / "scoring/face/native/INDEPENDENT_SCORE.json"
    old = read(score_path)
    private = read(verified(old["before_input"]))
    before, base = native(private["native_before"]["arrays"])
    healthy, truth = native(private["score_truth"])
    actual, sample = native(old["independent_reopen"]["arrays"])
    same_identity(base, truth)
    same_identity(base, sample)
    original = read(verified(private["native_before"]["proof"]))
    scale = original["units_m"] * 1000
    with np.load(verified(old["pointwise_arrays"]), allow_pickle=False) as data:
        old_mask = data["unmarked_comparable_brush_vertices"]
        old_measured = data["unmarked_measurably_damaged_brush_vertices"]
    seed = np.flatnonzero(old_mask[base["triangles"]].all(axis=1)).tolist()
    marks = [item["triangle"] for item in private["valid_target_intent"]["points"]]
    bias = old["score_bands"]["metrology_error_mm"]
    domain = denominator(base["triangles"], truth["world"], seed, marks, [], scale)
    states = {name: area_metrics((surface["world"] - truth["world"]) * scale, base["triangles"],
                                 domain, TOLERANCE_MM, bias) for name, surface in (("before", base), ("027_saved", sample))}
    check(int(old_mask.sum()) == 138 and int(old_measured.sum()) == 135 and bias == 0.003, "Archival Face source drift")
    put(output, {"status": "history_only_no_qualified_semantic_line", "metric_source": pin(__file__),
                 "027_independent_score": pin(score_path), "before": pin(before), "healthy_private": pin(healthy),
                 "reopened_027": pin(actual), "preexisting_native_marks": marks,
                 "old_unmarked_point_count": 138, "old_measurably_damaged_unmarked_point_count": 135,
                 "old_metrology_guard_mm_per_state": bias, "strict_face_domain": domain, "states": states,
                 "models": 0, "blender_processes": 0, "wall_ns": perf_counter_ns() - started})


def math_controls(output):
    area = np.array([2.0])
    ramp = np.array([[[0., 0., 0.], [1., 0., 0.], [0., 0., 0.]]])
    check(abs(exact_mean_squared(ramp)[0] - 1 / 6) < 1e-15, "One affine barycentric vector integral")
    r = np.array([[[1., 3., 0.], [-1., -3., 0.], [0., 0., 0.]]])
    check(abs(exact_mean_squared(r)[0] - 10 / 6) < 1e-15, "Cancellation must affect vector interpolation")
    absolute_area = 2 * 0.5 ** 2
    bounds = excess_bounds(ramp, area, 0.5)
    check(bounds[0] <= absolute_area <= bounds[1] and bounds[1] - bounds[0] < 0.004,
          "The analytic straight-line tolerance area escaped the frozen enclosure")
    quarter_disk = np.array([[[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]]])
    disk_excess = 0.5 - pi * (0.25 ** 2) / 4
    disk_bounds = excess_bounds(quarter_disk, np.array([0.5]), 0.25)
    check(disk_bounds[0] <= disk_excess <= disk_bounds[1] and disk_bounds[1] - disk_bounds[0] < 0.002,
          "The analytic circular tolerance area escaped the frozen enclosure")
    constant = np.full((1, 3, 3), 0.0)
    constant[..., 0] = TOLERANCE_MM
    check(excess_bounds(constant, area, TOLERANCE_MM) == (0.0, 0.0), "Tolerance equality must not exceed")
    constant[..., 0] = np.nextafter(TOLERANCE_MM, 1.0)
    check(excess_bounds(constant, area, TOLERANCE_MM) == (2.0, 2.0), "Next representable strict excess missed")
    triangles = np.array([[0, 1, 2], [2, 3, 4], [5, 6, 7], [7, 8, 9], [10, 11, 12]])
    world = np.asarray([[i % 3, i % 2, 0] for i in range(13)], dtype=float)
    domain = denominator(triangles, world, list(range(5)), [0], [2], 1.0)
    check(domain["face_ids"] == [4] and domain["excluded_seed_faces"] == [0, 1, 2, 3],
          "Guide and target face corners were not both subtracted")
    error = np.ones((13, 3))
    error[11] = np.nan
    unknown = area_metrics(error, triangles, domain, TOLERANCE_MM, 0.0)
    check(unknown["rms_mm"] is None and unknown["unknown_area_mm2"] == domain["area_mm2"]
          and unknown["excess_area_bounds_with_metrology_mm2"] == [0.0, domain["area_mm2"]],
          "Missing coverage must remain in the full spatial denominator")
    put(output, {"status": "pass", "metric_source": pin(__file__), "checks": 8,
                 "analytic_strict_excess_area_mm2": absolute_area, "analytic_area_found_bounds_mm2": bounds,
                 "analytic_circular_excess_area_mm2": disk_excess, "circular_area_found_bounds_mm2": disk_bounds,
                 "depth": AREA_SUBDIVISION_DEPTH, "unknown_coverage_preserved": True})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    command = cli.add_subparsers(dest="phase", required=True)
    command.add_parser("controls").add_argument("output", type=Path)
    command.add_parser("history027").add_argument("output", type=Path)
    p = command.add_parser("freeze")
    p.add_argument("spec", type=Path)
    p.add_argument("output", type=Path)
    p = command.add_parser("score")
    p.add_argument("freeze", type=Path)
    p.add_argument("a", type=Path)
    p.add_argument("b", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--matched-a", type=Path)
    args = cli.parse_args()
    if args.phase == "controls":
        math_controls(args.output)
    elif args.phase == "history027":
        archived_027(args.output)
    elif args.phase == "freeze":
        freeze(args.spec, args.output)
    else:
        arms = {"A": args.a, "B": args.b}
        if args.matched_a:
            arms["A_same_dose_control"] = args.matched_a
        compare(args.freeze, arms, args.output)


if __name__ == "__main__":
    main()
