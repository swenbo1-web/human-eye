"""Distribute a confirmed restorative dose while keeping fixed boundary vertices."""
from time import perf_counter_ns

import numpy as np

from .local_refine_continuous import MAX_VERTICES, fold_limited
from .local_refine_expression_fit import _component, _edges


MAX_STEPS = 256
STEP_TOLERANCE_MM = 1e-10


def _project(values, ceiling, amount):
    """Project onto the box intersected with the prescribed total displacement."""
    low, high = float(np.min(values - ceiling)), float(np.max(values))
    for _ in range(48):
        middle = (low + high) / 2.
        if np.clip(values - middle, 0., ceiling).sum() > amount:
            low = middle
        else:
            high = middle
    return np.clip(values - high, 0., ceiling)


def transition_stroke(points, faces, axis, radial, eligible, fixed, gap, ceiling, dose, slope_limit, guard):
    started = perf_counter_ns()
    support = eligible & ~fixed
    outcome = {"method": "bounded_biharmonic_history_residual", "requested_total_mm": dose["total_mm"],
               "requested_peak_cap_mm": dose["peak_mm"]}

    def unknown(reason):
        return None, {**outcome, "reason": reason, "wall_ns": perf_counter_ns() - started}

    if not 4 <= support.sum() <= MAX_VERTICES:
        return unknown("native_transition_support_size_unverified")
    edges = _edges(faces[support[faces].any(axis=1)])
    support = _component(support, edges, radial)
    if support.sum() < 4:
        return unknown("native_transition_connected_support_unverified")
    edges = edges[support[edges].any(axis=1)]
    moving = np.flatnonzero(support)
    sites = np.unique(edges)
    edge_rows = np.searchsorted(sites, edges)
    interior = np.searchsorted(sites, moving)
    lengths = np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1)
    if np.any(~np.isfinite(lengths) | (lengths <= 0.)):
        return unknown("native_transition_edge_length_unverified")

    # Factor a damped biharmonic energy on the small native neighbourhood.
    # The residual is zero beyond the permitted domain and uses only verified
    # per-vertex historical differences inside it.
    laplacian = np.zeros((len(sites), len(sites)))
    one, two = edge_rows.T
    laplacian[one, two] = laplacian[two, one] = -1. / lengths
    degree = -laplacian.sum(axis=1)
    np.fill_diagonal(laplacian, degree)
    stencil = laplacian[:, interior] / degree[:, None]
    hessian = np.eye(len(interior)) + stencil.T @ stencil
    scale = float(np.max(np.sum(np.abs(hessian), axis=1)))
    ceilings = np.minimum(ceiling[moving], dose["peak_mm"])
    amount = min(dose["total_mm"], float(ceilings.sum()))
    if not np.isfinite(scale) or amount <= 0.:
        return unknown("native_transition_no_verified_dose")
    goal = gap[moving]
    field = _project(goal, ceilings, amount)
    for iteration in range(1, MAX_STEPS + 1):
        guard()
        next_field = _project(field - hessian @ (field - goal) / scale, ceilings, amount)
        if np.max(np.abs(next_field - field)) <= STEP_TOLERANCE_MM:
            field = next_field
            break
        field = next_field
    else:
        return unknown("native_transition_bounded_solve_unresolved")
    if not np.isfinite(field).all() or abs(float(field.sum()) - amount) > STEP_TOLERANCE_MM:
        return unknown("native_transition_dose_unverified")

    displacement = np.zeros(len(points))
    displacement[moving] = field
    slope = float(np.max(np.abs(np.diff(displacement[edges], axis=1)[:, 0]) / lengths))
    fraction = min(1., slope_limit / max(slope, 1e-12))
    outcome.update(connected_vertices=len(moving), native_edges=len(edges), solve_steps=iteration,
                   bounded_total_before_guards_mm=float(field.sum()),
                   bounded_peak_before_guards_mm=float(field.max()), available_total_mm=amount)
    return fold_limited(points, faces, axis, displacement, 1., fraction, outcome, guard, started)
