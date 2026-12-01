"""A bounded lift inferred from sparse registered design targets."""

from time import perf_counter_ns

import numpy as np

from .local_refine_measure import _bounded_change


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
        lo, hi = point["interval_mm"]
        result.append({
            **point,
            "axial_change_mm": axial_mm,
            "lateral_change_mm": lateral_mm,
            "remaining_target_interval_mm": [lo - axial_mm, hi - axial_mm],
        })
    return result


def propose(evidence, world, direction, brush, edges, lengths, metres, cap_m,
            maximum_gradient, coordinate_reserve_m):
    """Interpolate target amplitudes over the original permitted brush envelope.

    The three-dimensional distances only guide interpolation on the already
    connected and registered writable surface. This estimates no healthy mesh.
    Positive barycentric weights let each marker upper bound be enforced by a
    monotone reduction before the common edge limiter is run.
    """
    started = perf_counter_ns()
    detail = {
        "method": "sparse_brush_amplitude",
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

    points = evidence["points"]
    ids = np.asarray([point["vertices"] for point in points], dtype=np.int64)
    barycentric = np.asarray([point["barycentric"] for point in points], dtype=np.float64)
    if not np.all(brush[ids] > 0):
        return result(None, "insufficient_evidence", "sparse_target_outside_writable_brush")

    permitted = np.maximum(0., np.asarray([point["interval_mm"][0] for point in points]) / 1000
                           - coordinate_reserve_m)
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
    delta = bounded[:, None] * direction / metres
    detail.update(
        estimated_total_displacement_mm=float(bounded.sum() * 1000),
        estimated_fixed_lift_match_mm=float(bounded.sum() * 1000 / brush.sum()),
        marked_target_estimate=target_residuals(points, world, world + delta, direction, metres),
        gradient_limited_vertices=int(np.count_nonzero(bounded < desired)),
        proposed_vertices=int(np.count_nonzero(bounded)),
    )
    return result(delta, "proposed")
