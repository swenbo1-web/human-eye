"""Conservative lower bounds for one replanned native stroke, without host work."""
from __future__ import annotations

from heapq import heapify, heappop, heappush
from math import isfinite
from time import perf_counter_ns

import numpy as np


_GRID_PER_MM = 1_000_000
_MAX_MAGNITUDE_MM = 1_000_000_000
_MAX_WITNESSES = 4


def _down_ticks(value):
    inward = np.nextafter(value, -np.inf)
    return np.floor(np.nextafter(inward * _GRID_PER_MM, -np.inf)).astype(np.int64)


def _up_ticks(value):
    outward = np.nextafter(value, np.inf)
    return np.ceil(np.nextafter(outward * _GRID_PER_MM, np.inf)).astype(np.int64)


def _upper_on_original_edges(ceiling, possible, edges, allowance):
    """Propagate a necessary inequality on original undirected sides, using exact grid sums."""
    graph = {}
    incident = possible[edges].any(axis=1)
    for (i, j), maximum in zip(edges[incident], allowance[incident], strict=True):
        a, b, top = int(i), int(j), int(maximum)
        graph.setdefault(a, []).append((b, top))
        graph.setdefault(b, []).append((a, top))
    upper = {i: int(ceiling[i]) for i in graph}
    queue = [(v, i) for i, v in upper.items()]
    heapify(queue)
    while queue:
        previous, index = heappop(queue)
        if previous != upper[index]:
            continue
        for other, cap in graph[index]:
            candidate = previous + cap
            if candidate < upper[other]:
                upper[other] = candidate
                heappush(queue, (candidate, other))
    return upper, int(incident.sum())


def _validation_error(gaps, scope, known, possible, old, edges, lengths, controls):
    size = gaps.shape
    if (gaps.ndim != 1 or not len(gaps) or any(v.shape != size for v in (scope, known, possible, old))
            or any(v.dtype != np.dtype(bool) for v in (scope, known, possible))):
        return "unverified_scope_or_native_array_identity"
    if (edges.ndim != 2 or edges.shape[1] != 2 or edges.dtype.kind not in "iu"
            or lengths.shape != (len(edges),) or np.any(edges < 0) or np.any(edges >= len(gaps))):
        return "unverified_original_edge_constraints"
    if (not all(type(v) in (int,float) and isfinite(v) and 0 <= v <= _MAX_MAGNITUDE_MM for v in controls)
            or not np.isfinite(old).all() or np.max(np.abs(old), initial=0) > _MAX_MAGNITUDE_MM
            or not np.isfinite(lengths).all() or np.max(lengths, initial=0) > _MAX_MAGNITUDE_MM
            or np.any(lengths < 0)):
        return "unverified_native_caps_or_units"
    return None


def prove_remaining_reach(gap_mm, scope_mask, known_mask, may_move_mask, old_axial_mm, edges, edge_lengths_mm, *,
                          maximum_extra_mm, maximum_cumulative_mm, maximum_gradient, extra_total_mm,
                          threshold_mm, gap_error_mm, geometry_error_mm):
    """Bound remaining deficits on a certified subset of one fixed selected medium.

    `may_move_mask` is an optimistic superset. A false row must be demonstrably fixed
    under these permissions. Unknown rows may be retained in this relaxed envelope
    but never count as measured or become writable. Output is a necessary bound
    over a relaxation and cannot certify a jointly feasible plan.
    """
    started = perf_counter_ns()
    values = {"basis":"same_selected_medium_replan_of_one_bounded_stroke", "writes":0,
              "joint_reachability":"not_certified", "grid_units_per_mm":_GRID_PER_MM}
    gaps, old, lengths = (np.asarray(value,dtype=np.float64) for value in (gap_mm,old_axial_mm,edge_lengths_mm))
    scope, known, possible, edges = map(np.asarray,(scope_mask,known_mask,may_move_mask,edges))
    parameters = (maximum_extra_mm, maximum_cumulative_mm, maximum_gradient, extra_total_mm,
                  threshold_mm, gap_error_mm, geometry_error_mm)
    problem = _validation_error(gaps,scope,known,possible,old,edges,lengths,parameters)
    if problem is not None:
        return {**values,"status":"insufficient_evidence","reason":problem,
                "wall_ns":perf_counter_ns()-started}
    if maximum_gradient > 1:
        return {**values,"status":"insufficient_evidence","reason":"unverified_native_edge_gradient",
                "wall_ns":perf_counter_ns()-started}
    qualified = scope & known & np.isfinite(gaps) & (np.abs(gaps) <= _MAX_MAGNITUDE_MM)
    indices = np.flatnonzero(qualified & (gaps > threshold_mm))
    values.update(requested_points=int(scope.sum()), comparable_points=int(qualified.sum()),
                  unknown_points=int((scope & ~qualified).sum()), measured_baseline_deficit_points=len(indices),
                  comparison_threshold_mm=threshold_mm, residual_measurement_margin_mm=gap_error_mm,
                  native_geometry_margin_mm=geometry_error_mm)
    if not qualified.any():
        return {**values,"status":"insufficient_evidence","reason":"no_exact_comparable_points",
                "wall_ns":perf_counter_ns()-started}
    if not len(indices):
        return {**values,"status":"no_measured_deficit","at_least_known_points_still_above_tolerance":0,
                "requests_further_edit":False,"wall_ns":perf_counter_ns()-started}

    # An observed point needs at least its lower residual minus tolerance.
    # Subtractions and the decimal grid rounding all widen this lower limit.
    difference = np.nextafter(gaps[indices] - threshold_mm, -np.inf)
    needs = np.maximum(0, _down_ticks(np.nextafter(difference - gap_error_mm, -np.inf)))
    old_lower = _down_ticks(np.nextafter(old - geometry_error_mm, -np.inf))
    old_upper = _up_ticks(np.nextafter(old + geometry_error_mm, np.inf))
    peak_extra = int(_up_ticks(np.nextafter(maximum_extra_mm + geometry_error_mm, np.inf)))
    peak_cumulative = int(_up_ticks(np.nextafter(maximum_cumulative_mm + geometry_error_mm, np.inf)))
    total_budget = int(_up_ticks(np.nextafter(extra_total_mm + geometry_error_mm, np.inf)))

    # Axial dot products cannot exceed the actual Euclidean displacement caps.
    # At a fixed endpoint the displacement is already known from the medium.
    ceiling = np.where(possible,np.minimum(old_upper+peak_extra,peak_cumulative),old_upper)
    edge_hi = np.nextafter(maximum_gradient * np.nextafter(lengths + geometry_error_mm,np.inf),np.inf)
    edge_bound = _up_ticks(np.nextafter(edge_hi + geometry_error_mm,np.inf))
    upper, tested_edges = _upper_on_original_edges(ceiling,possible,edges,edge_bound)

    blocked = []
    affordable_costs = []
    unique = {"fixed_by_existing_scope":0,"individual_peak_or_original_edge":0}
    for native, required in zip(indices,needs,strict=True):
        i, need = int(native), int(required)
        limit = (min(peak_extra,max(0,upper.get(i,int(ceiling[i])) - int(old_lower[i]))) if possible[i] else 0)
        if need > limit:
            reason = "individual_peak_or_original_edge" if possible[i] else "fixed_by_existing_scope"
            unique[reason] += 1
            blocked.append((need-limit,i,need,limit,reason))
        else:
            affordable_costs.append(need)
    # Independently impossible rows are removed before this second count. The
    # k cheapest remaining necessary moves are no more expensive than any k
    # completed rows; crossing the relaxed total budget rules out larger k.
    floor_cost = 0
    allowed_count = 0
    for cost in sorted(affordable_costs):
        if floor_cost + cost > total_budget:
            break
        floor_cost += cost
        allowed_count += 1
    more = len(affordable_costs)-allowed_count
    proven = len(blocked)+more
    hints = [
        {"source_vertex":i,"minimum_required_outward_mm":need/_GRID_PER_MM,
         "per_point_allowed_upper_mm":cap/_GRID_PER_MM,"reason":reason}
        for _,i,need,cap,reason in sorted(blocked,key=lambda row:(-row[0],row[1]))[:_MAX_WITNESSES]
    ]
    return {**values,"status":"positive_lower_bound" if proven else "no_positive_bound_proven",
            "at_least_known_points_still_above_tolerance":proven,
            "maximum_deficits_not_ruled_out_for_this_stroke":allowed_count,
            "basis_counts":{**unique,"additional_shared_budget_bound":more},
            "optimistic_total_added_motion_budget_mm":total_budget/_GRID_PER_MM,
            "scope_omits_unverified_residuals":int((scope & ~qualified).sum()),
            "representative_point_bounds":hints,"original_edges_in_relaxed_envelope":tested_edges,
            "requests_further_edit":False,"wall_ns":perf_counter_ns()-started}
