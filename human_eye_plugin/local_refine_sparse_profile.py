"""A bounded lift inferred from sparse registered design targets."""

from fractions import Fraction
from itertools import combinations
from math import nextafter
from time import perf_counter_ns

import numpy as np

from .local_refine_measure import _bounded_change
from .local_refine_sparse import ARRIVAL_TOLERANCE_MM


# Solver arithmetic uses millimetres. Its tolerance is tighter than the
# existing 0.002 mm native coordinate reserve and 0.105 mm intent tolerance.
_SOLVE_TOL_MM = 1e-9
_MAX_DUAL_SWEEPS = 512



def dose_lower_bound(points, coordinate_reserve_m):
    """Certify a lower bound on the sum of vertex motion needed by all targets.

    Sparse marker rows are positive barycentric weights on shared columns.
    For nonnegative multipliers y with A.T @ y <= 1, the weighted minimum
    residual requirements give a lower bound on the sum of displacement
    norms. This also holds for a rounded write with signed axial motion.
    Float enumeration proposes a witness; exact arithmetic then certifies it.
    """
    ids = np.asarray([p["vertices"] for p in points], dtype=np.int64)
    barycentric = np.asarray([p["barycentric"] for p in points], dtype=np.float64)
    width = len(points)
    targets = np.maximum(0., np.asarray([p["interval_mm"][0] for p in points])/1000
                         - coordinate_reserve_m) * 1000
    vertices = np.unique(ids)
    a = np.zeros((width, len(vertices)))
    np.add.at(a, (np.arange(width)[:, None], np.searchsorted(vertices, ids)), barycentric)

    inequalities = np.vstack((a.T, -np.eye(width)))
    right = np.concatenate((np.ones(len(vertices)), np.zeros(width)))
    best = np.zeros(width)
    objective = 0.
    for rows in combinations(range(len(inequalities)), width):
        indices = list(rows)
        try:
            candidate = np.linalg.solve(inequalities[indices], right[indices])
        except np.linalg.LinAlgError:
            continue
        if not np.isfinite(candidate).all():
            continue
        candidate = np.maximum(0., candidate)
        factor = max(1., float(np.max(a.T @ candidate)))
        if not np.isfinite(factor):
            continue
        candidate /= factor
        score = float(candidate @ targets)
        if score > objective:
            best, objective = candidate, score

    y = [Fraction(float(weight)) for weight in best]
    columns = dict.fromkeys((int(vertex) for vertex in vertices), Fraction(0))
    # Use uncombined inputs to certify the actual stored positive weights.
    for corners, weights, multiplier in zip(ids, barycentric, y, strict=True):
        for vertex, coefficient in zip(corners, weights, strict=True):
            vertex = int(vertex)
            columns[vertex] = columns[vertex] + multiplier * Fraction(float(coefficient))
    exact_ceiling = max(Fraction(1), *columns.values())
    y = [weight / exact_ceiling for weight in y]
    target_fractions = [Fraction(float(target)) for target in targets]
    solver_slack = Fraction(_SOLVE_TOL_MM)
    native_slack = Fraction(coordinate_reserve_m * 1000) + solver_slack

    def lower_bound(slack):
        value = sum(weight * (target - slack) for weight, target in zip(y, target_fractions, strict=True))
        return max(0., nextafter(float(value), 0.))

    return {"required_solver_total_at_least_mm": lower_bound(solver_slack),
            "required_native_total_at_least_mm": lower_bound(native_slack),
            "native_marker_slack_mm": float(native_slack),
            "nonnegative_marker_multipliers": [[weight.numerator, weight.denominator] for weight in y],
            "conservative_target_mm": targets.tolist()}


def target_residuals(points, before, after, direction, metres):
    """Measure the original registered native face points on an evaluated draft."""
    result = []
    displacement = after - before
    for point in points:
        vertices = point["vertices"]
        weights = np.asarray(point["barycentric"], dtype=np.float64)
        change_mm = (weights @ displacement[vertices]) * metres * 1000
        axial_mm = float(change_mm @ direction)
        lateral_mm = float(np.linalg.norm(change_mm - axial_mm * direction))
        measured = {**point, "axial_change_mm": axial_mm, "lateral_change_mm": lateral_mm}
        if "interval_mm" in point:
            remaining = [bound - axial_mm for bound in point["interval_mm"]]
            measured.update(remaining_target_interval_mm=remaining,
                            target_interval_within_arrival_tolerance=bool(
                                max(abs(v) for v in remaining) <= ARRIVAL_TOLERANCE_MM))
        result.append(measured)
    return result


def _limited_projection(normals, limits):
    """Project the origin onto half-spaces in the equality null space.

    Solve the nonnegative dual by coordinate ascent. A returned displacement
    must satisfy primal feasibility and dual complementarity. An iteration
    limit or ill-conditioned constraints cannot certify infeasibility.
    """
    norms = np.linalg.norm(normals, axis=1)
    if np.any((norms == 0.) & (limits < -_SOLVE_TOL_MM)):
        return None, 0
    keep = norms > 0.
    a, b = normals[keep] / norms[keep, None], limits[keep] / norms[keep]
    if len(b) == 0:
        return np.zeros(normals.shape[1]), 0
    z, dual = np.zeros(a.shape[1]), np.zeros(len(a))
    for sweep in range(1, _MAX_DUAL_SWEEPS + 1):
        for idx, (row, limit) in enumerate(zip(a, b, strict=True)):
            coefficient = max(0., dual[idx] + (row @ z - limit))
            z -= (coefficient - dual[idx]) * row
            dual[idx] = coefficient
        residual = a @ z - b
        if (np.max(residual) <= _SOLVE_TOL_MM
                and np.max(np.abs(residual[dual > 0.]), initial=0.) <= _SOLVE_TOL_MM):
            # Reconstruct the dual's primal point to limit update accumulation.
            return -(dual @ a), sweep
    return None, _MAX_DUAL_SWEEPS


def _joint_marked_lift(prior, ids, barycentric, target_mm, brush, edges, lengths,
                       cap_m, maximum_gradient, reserve_m):
    """Change only marker corners, with one scalar per original vertex."""
    vertices = np.unique(ids)
    count = len(vertices)
    columns = np.searchsorted(vertices, ids)
    a = np.zeros((len(ids), count))
    np.add.at(a, (np.arange(len(ids))[:, None], columns), barycentric)
    start_mm = prior[vertices] * 1000
    measure = {
        "marker_vertices": vertices.tolist(),
        "original_marker_lift_mm": (a @ start_mm).tolist(),
        "conservative_target_mm": target_mm.tolist(),
        "original_total_mm": float(prior.sum() * 1000),
    }

    # Condense every edge with a fixed neighbour to a bound on its moving
    # endpoint. Both-moving edges stay as coupled inequalities.
    index = np.full(len(prior), -1, dtype=np.int64)
    index[vertices] = np.arange(count)
    ends = index[edges]
    edge_mm = np.maximum(0., np.maximum(lengths, 1e-12) * maximum_gradient - 2 * reserve_m) * 1000
    lower = np.zeros(count)
    upper = np.full(count, max(0., cap_m - reserve_m) * 1000)
    stay = np.ones(len(prior), dtype=bool)
    stay[vertices] = False
    for variable, fixed in ((0, 1), (1, 0)):
        mixed = (ends[:, variable] >= 0) & (ends[:, fixed] < 0)
        column = ends[mixed, variable]
        fixed_mm = prior[edges[mixed, fixed]] * 1000
        np.maximum.at(lower, column, fixed_mm - edge_mm[mixed])
        np.minimum.at(upper, column, fixed_mm + edge_mm[mixed])
    if (np.any(lower > upper + _SOLVE_TOL_MM) or np.any(a @ lower > target_mm + _SOLVE_TOL_MM)
            or np.any(a @ upper < target_mm - _SOLVE_TOL_MM)):
        return None, measure, "sparse_joint_infeasible_marker_bounds"

    for first in range(len(a)):
        for second in range(first):
            row = a[first] - a[second]
            positive, negative = np.maximum(row, 0.), np.minimum(row, 0.)
            minimum = positive @ lower + negative @ upper
            maximum = positive @ upper + negative @ lower
            requested = target_mm[first] - target_mm[second]
            if requested < minimum - _SOLVE_TOL_MM or requested > maximum + _SOLVE_TOL_MM:
                measure["infeasible_shared_vertex_difference_mm"] = {
                    "marker_indices": [first, second], "requested": float(requested),
                    "possible": [float(minimum), float(maximum)],
                }
                return None, measure, "sparse_joint_infeasible_shared_vertices"

    coupled = (ends >= 0).all(axis=1)
    edge_cols = ends[coupled]
    edge_rows = np.zeros((len(edge_cols), count))
    row_indices = np.arange(len(edge_rows))
    np.add.at(edge_rows, (row_indices, edge_cols[:, 0]), 1.)
    np.add.at(edge_rows, (row_indices, edge_cols[:, 1]), -1.)
    n_reserved = np.count_nonzero(prior[stay]) + count
    dose_cap = (cap_m * brush.sum() - reserve_m * n_reserved - prior[stay].sum()) * 1000
    if lower.sum() > dose_cap + _SOLVE_TOL_MM:
        return None, measure, "sparse_joint_infeasible_available_dose"
    eye = np.eye(count)
    g = np.vstack((eye, -eye, edge_rows, -edge_rows, np.ones((1, count))))
    h = np.concatenate((upper, -lower, edge_mm[coupled], edge_mm[coupled], [dose_cap]))

    # In weighted coordinates x = old + sqrt(brush) * y, this is a Euclidean
    # least-change problem. Rank-aware equality projection shares one column
    # at a shared control point and accepts compatible dependent rows.
    roots = np.sqrt(brush[vertices])
    u, sigma, vt = np.linalg.svd(a * roots, full_matrices=True)
    rank = int(np.count_nonzero(sigma > sigma[0] * max(a.shape) * np.finfo(float).eps))
    measure["marker_rank"] = rank
    if rank == 0 or sigma[rank - 1] < sigma[0] * 1e-8:
        return None, measure, "sparse_joint_numerically_unreliable"
    origin = start_mm + roots * (vt[:rank].T @ ((u[:, :rank].T @ (target_mm - a @ start_mm)) / sigma[:rank]))
    if np.max(np.abs(a @ origin - target_mm)) > _SOLVE_TOL_MM:
        return None, measure, "sparse_joint_incompatible_marked_equalities"
    if np.max(g @ origin - h) > _SOLVE_TOL_MM:
        if rank == count:
            return None, measure, "sparse_joint_infeasible_unique_solution"
        null = roots[:, None] * vt[rank:].T
        correction, sweeps = _limited_projection(g @ null, h - g @ origin)
        measure["bounded_projection_sweeps"] = sweeps
        if correction is None:
            return None, measure, "sparse_joint_feasibility_unconfirmed"
        origin += null @ correction
    # Tiny negative roundoff at a zero lift cannot affect original coordinates.
    origin = np.maximum(0., origin)
    if (not np.isfinite(origin).all() or np.max(np.abs(a @ origin - target_mm)) > _SOLVE_TOL_MM
            or np.max(g @ origin - h) > _SOLVE_TOL_MM):
        return None, measure, "sparse_joint_numerically_unreliable"

    lift = prior.copy()
    lift[vertices] = origin / 1000
    measure["joint_marker_lift_mm"] = (a @ origin).tolist()
    measure["outside_marker_vector_unchanged"] = bool(np.array_equal(lift[stay], prior[stay]))
    return lift, measure, None


def half_stroke_eligible(evidence):
    return (evidence["status"] == "qualified" and len(evidence["points"]) == 2
            and all(point.get("classification") == "outward_interval"
                    for point in evidence["points"]))


def half_stroke_progress(half_stroke, measured, minimum_mm):
    return all(minimum_mm < marker["axial_change_mm"] <= target
               and marker["lateral_change_mm"] <= minimum_mm
               for marker, target in zip(
                   measured, half_stroke["original_conservative_axial_mm"], strict=True))


def propose(evidence, world, direction, brush, edges, lengths, metres, cap_m,
            maximum_gradient, coordinate_reserve_m, *, half_step=False):
    """Keep the 026 lift outside marker corners and jointly align registered points."""
    started = perf_counter_ns()
    detail = {
        "method": "joint_sparse_brush_amplitude",
        "evidence": evidence,
        "strength_cap_mm": cap_m * 1000,
        "slope_limit": maximum_gradient,
        "coordinate_rounding_reserve_mm": coordinate_reserve_m * 1000,
        "registered_brush_vertices": int(np.count_nonzero(brush)),
        "fixed_lift_budget_mm": float(cap_m * brush.sum() * 1000),
    }

    def result(delta, status, reason=None):
        detail.update(status=status, solve_wall_ns=perf_counter_ns() - started)
        if reason is not None:
            detail["reason"] = reason
        return delta, detail

    if evidence["status"] != "qualified":
        return result(None, evidence["status"], evidence.get("reason"))

    if half_step and not half_stroke_eligible(evidence):
        return result(None, "insufficient_evidence", "sparse_half_requires_two_resolved_outward_targets")

    points = evidence["points"]
    ids = np.asarray([point["vertices"] for point in points], dtype=np.int64)
    barycentric = np.asarray([point["barycentric"] for point in points], dtype=np.float64)
    if not np.all(brush[ids] > 0):
        return result(None, "insufficient_evidence", "sparse_target_outside_writable_brush")

    permitted = np.maximum(0., np.asarray([point["interval_mm"][0] for point in points]) / 1000
                           - coordinate_reserve_m)
    if half_step:
        original_permitted = permitted
        permitted = original_permitted * .5
        detail["half_stroke"] = {
            "fraction_of_original_conservative_target": .5,
            "original_conservative_axial_mm": (original_permitted * 1000).tolist(),
            "partial_step_target_axial_mm": (permitted * 1000).tolist(),
            "original_target_complete": False,
        }
        # Each marked point must be able to advance beyond the native error reserve.
        if np.any(permitted <= coordinate_reserve_m):
            return result(None, "unchanged", "sparse_half_at_or_below_coordinate_resolution")
    if not np.any(permitted):
        return result(None, "unchanged", "no_resolvable_outward_target")

    active = brush > 0
    samples = np.einsum("ij,ijk->ik", barycentric, world[ids])
    brush_at_samples = np.sum(barycentric * brush[ids], axis=1)
    amplitude = permitted / brush_at_samples
    d2 = np.sum((world[active, None] - samples[None]) ** 2, axis=-1) * metres ** 2
    # The native position tolerance sets the finite length scale at a marked point.
    influence = 1. / (d2 + coordinate_reserve_m ** 2)
    interpolated = (influence @ amplitude) / np.sum(influence, axis=1)
    safe_cap = max(0., cap_m - coordinate_reserve_m)
    desired = np.zeros_like(brush)
    desired[active] = np.minimum(brush[active] * interpolated, safe_cap)

    reduction = np.ones_like(brush)
    for corners, weights, limit in zip(ids, barycentric, permitted, strict=True):
        achieved = float(weights @ desired[corners])
        if achieved > limit:
            reduction[corners] = np.minimum(reduction[corners], limit / achieved)
    desired *= reduction

    bounded = _bounded_change(desired, edges, lengths, maximum_gradient, coordinate_reserve_m)
    # Match the available sum of displacement to one native fixed-lift stroke.
    # Reserve for native write rounding at each actually proposed control point.
    budget = cap_m * brush.sum() - coordinate_reserve_m * np.count_nonzero(bounded)
    total = float(bounded.sum())
    if budget <= 0 or not total:
        return result(None, "unchanged", "no_motion_within_transition_constraints")
    if total > budget:
        bounded *= budget / total
    prior = bounded
    try:
        bounded, joint, reason = _joint_marked_lift(
            prior, ids, barycentric, permitted * 1000, brush, edges, lengths,
            cap_m, maximum_gradient, coordinate_reserve_m)
    except np.linalg.LinAlgError:
        return result(None, "insufficient_evidence", "sparse_joint_numerically_unreliable")
    if reason is not None:
        detail["joint"] = joint
        return result(None, "insufficient_evidence", reason)
    delta = bounded[:, None] * direction / metres
    detail.update(
        joint=joint,
        estimated_total_displacement_mm=float(bounded.sum() * 1000),
        estimated_fixed_lift_match_mm=float(bounded.sum() * 1000 / brush.sum()),
        marked_target_estimate=target_residuals(points, world, world + delta, direction, metres),
        gradient_limited_vertices=int(np.count_nonzero(prior < desired)),
        proposed_vertices=int(np.count_nonzero(bounded)),
    )
    return result(delta, "proposed")
