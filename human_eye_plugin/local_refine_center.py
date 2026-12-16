"""Bounded axial center and transition refinement on one measured native draft."""
from __future__ import annotations

from heapq import heapify, heappop, heappush
from time import perf_counter_ns

import numpy as np

from .local_refine_measure import _digest, _measure_samples, _point_vector, _reachable_vertices


_GRADIENT = .55
_RESERVE_M = .000002
_TARGET_FRACTION = .5


def _graph(edges, costs):
    graph = {}
    for (i, j), cost in zip(edges, costs, strict=True):
        graph.setdefault(int(i), []).append((int(j), float(cost)))
        graph.setdefault(int(j), []).append((int(i), float(cost)))
    return graph


def _envelope(values, graph, seeds=None):
    """Largest scalar field under the point ceilings and symmetric native-edge bounds."""
    result = values.copy()
    parent = {}
    queue = [(result[i], i) for i in (graph if seeds is None else seeds)]
    heapify(queue)
    while queue:
        old, index = heappop(queue)
        if old != result[index]:
            continue
        for neighbor, cost in graph.get(index, ()):
            allowed = old + cost
            if allowed < result[neighbor]:
                result[neighbor] = allowed
                parent[neighbor] = (index, cost)
                heappush(queue, (allowed, neighbor))
    return result, parent


def _proof_path(vertex, parent, ceiling, projected, old, residual, allowed, fraction):
    path = [int(vertex)]
    edges_mm = []
    while path[-1] in parent:
        neighbor, allowance = parent[path[-1]]
        edges_mm.append({"edge": [path[-1], neighbor], "cumulative_axial_difference_upper_mm": allowance * 1000})
        path.append(neighbor)
    end = path[-1]
    return {"source_vertex": int(vertex), "native_path_vertices": path, "native_edges": edges_mm,
            "end_cumulative_axial_ceiling_mm": float(ceiling[end] * 1000),
            "end_is_fixed": not bool(allowed[end]),
            "remaining_before_mm": float(residual[vertex]),
            "requested_additional_axial_mm": float(fraction * residual[vertex]),
            "geometric_additional_axial_upper_mm": float((projected[vertex] - old[vertex]) * 1000)}


def extend_transition(config, proof, original, selected, object_name, mesh_name, pose,
                      selected_geometry_sha, brush_weights, edges, edge_lengths_m, *, permission,
                      completion, target_fraction, guard=None, visible=None):
    """Propose one half-residual stroke from the authorized selected medium."""
    started = perf_counter_ns()
    details = {"method": "measured_axial_center_and_transition", "completion": completion,
               "target_fraction": target_fraction, "selected_geometry_sha256": selected_geometry_sha,
               "native_edge_gradient_limit": _GRADIENT, "rounding_reserve_mm": _RESERVE_M * 1000,
               "writes": 0}

    def finish(status, reason=None, delta=None):
        if guard is not None:
            guard()
        return delta, {**details, "status": status, "solve_wall_ns": perf_counter_ns() - started,
                       **({"reason": reason} if reason is not None else {})}

    if (type(target_fraction) not in (int, float) or target_fraction != _TARGET_FRACTION
            or completion not in {"center_and_transition", "every_inner_half"}):
        return finish("insufficient_evidence", "local_refine_center_request_not_authorized")
    measured, samples = _measure_samples(config, proof, selected, object_name, mesh_name, pose,
                                        selected_geometry_sha)
    details["measurement"] = measured
    if measured["status"] != "measured" or samples is None:
        return finish("insufficient_evidence", measured.get("reason", "no_comparable_points"))
    if (original.points.shape != selected.points.shape
            or any(not np.array_equal(getattr(original, key), getattr(selected, key))
                   for key in ("matrix", "base", "faces", "loops", "polygons", "authored"))):
        return finish("insufficient_evidence", "local_refine_center_selected_native_identity_changed")

    original_world, selected_world = original.world, selected.world
    writable, known, gap_mm, outward = samples
    radius = proof["max_radius_m"]
    scale = proof["units_m"]
    cap = .12 * radius
    total_cap = 2 * cap
    old_delta = (selected_world - original_world) * scale
    old, tangent = _point_vector(old_delta, outward)
    peak_old = np.linalg.norm(old_delta, axis=1).max(initial=0)
    i, j = edges.T
    strict = _GRADIENT * np.maximum(edge_lengths_m, 1e-12)
    support = brush_weights > 0
    if (np.any(np.any(original.points != selected.points, axis=1) & ~support)
            or np.min(old, initial=0) < -_RESERVE_M or np.max(tangent, initial=0) > _RESERVE_M
            or peak_old > cap or np.any(np.linalg.norm(old_delta[i] - old_delta[j], axis=1) > strict)):
        return finish("insufficient_evidence", "local_refine_center_original_medium_unverified")

    ids = np.asarray(proof["source_vertices"], dtype=np.int32)
    bary = np.asarray(proof["barycentric"], dtype=np.float64)
    center = {"source_triangle": proof["source_triangle"], "source_vertices": ids.tolist(),
              "barycentric": bary.tolist(), "before_mm": None, "target_mm": None, "predicted_mm": None}
    details.update(center=center, extra_peak_cap_mm=cap * 1000, cumulative_peak_cap_mm=total_cap * 1000,
                   extra_total_limit_mm=permission["extra_total_mm"])
    if len(ids) != 3 or not np.array_equal(selected.faces[proof["source_triangle"]], ids):
        return finish("insufficient_evidence", "local_refine_center_registered_triangle_unverified")

    allowed = np.zeros(len(known), dtype=bool)
    allowed[permission["vertices"]] = True
    registered = np.zeros(len(known), dtype=bool)
    registered[proof["transition_vertices"]] = True
    hard = np.zeros(len(known), dtype=bool)
    for points in proof["hard_regions"].values():
        hard[points] = True
    boundary = registered & np.isin(np.arange(len(known)), edges[registered[i] != registered[j]])
    deficit = gap_mm > measured["classification_threshold_mm"]
    nominal = support & writable & known & ~hard & ~boundary
    inspectable = nominal & allowed
    counts = {"nominal_writable": int(writable.sum()), "original_support": int(support.sum()),
              "known_original_support": int(nominal.sum()), "authorized_original_support": int(inspectable.sum()),
              "authorized_hard_protected": int((allowed & hard).sum()),
              "authorized_fixed_boundary": int((allowed & boundary).sum()),
              "authorized_unknown_correspondence": int((allowed & support & ~known).sum())}
    details["region_counts"] = counts
    if known[ids].all() and measured["target_depth_mm"] is not None:
        before_mm = float(bary @ gap_mm[ids])
        center.update(before_mm=before_mm, target_mm=(1 - target_fraction) * before_mm)
    if not (support & allowed & ~hard & ~boundary)[ids].all():
        return finish("unchanged", "local_refine_center_registration_or_permission_locks_center")
    if not inspectable[ids].all() or center["before_mm"] is None:
        return finish("insufficient_evidence", "local_refine_center_correspondence_unverified")
    if not deficit[ids].all():
        return finish("unchanged", "local_refine_center_normal_or_overshot_corner_fixed")
    if guard is not None:
        guard()
    if visible is None:
        return finish("insufficient_evidence", "local_refine_center_native_visibility_missing")
    visible_ids = np.flatnonzero(inspectable)
    visible_rows = np.asarray(visible(visible_ids))
    if visible_rows.shape != visible_ids.shape or visible_rows.dtype != np.dtype(bool):
        return finish("insufficient_evidence", "local_refine_center_visibility_evidence_invalid")
    witnessed = np.zeros(len(known), dtype=bool)
    witnessed[visible_ids[visible_rows]] = True
    connected = _reachable_vertices(witnessed, ids, edges)
    actionable = nominal & deficit & connected
    details["writable_vertices"] = np.flatnonzero(actionable).tolist()
    counts.update(authorized_without_visibility=int((inspectable & ~witnessed).sum()),
                  authorized_witnessed_but_disconnected=int((witnessed & ~connected).sum()),
                  eligible_dent_vertices=int(actionable.sum()),
                  uneditable_known_deficit=int((writable & known & deficit & ~actionable).sum()))
    if not actionable[ids].all():
        return finish("insufficient_evidence", "local_refine_center_visible_draft_face_unverified")
    if guard is not None:
        guard()

    within = registered[edges].all(axis=1)
    initial = np.full(len(known), np.inf)
    initial[ids] = np.linalg.norm(original_world[ids] - bary @ original_world[ids], axis=1) * scale
    geodesic, _ = _envelope(initial, _graph(edges[within], edge_lengths_m[within]), ids)
    inner = nominal & deficit & (geodesic <= radius / 2)
    inner[ids] = True
    inner_unknown = support & ~hard & ~boundary & (geodesic <= radius / 2) & ~known
    inner_unknown |= inner & allowed & ~connected
    counts.update(inner_points=int(inner.sum()), inner_unresolved=int(inner_unknown.sum()))

    incident = actionable[edges].any(axis=1)
    pairs = edges[incident]
    pinned_delta = np.abs(old[pairs[:, 0]] - old[pairs[:, 1]])
    # The previous native field remains feasible even where its last rounding used part of the margin.
    bounds = np.maximum(pinned_delta, np.maximum(0., strict[incident] - 2 * _RESERVE_M))
    graph = _graph(pairs, bounds)
    ceiling = old.copy()
    evidence_margin = (measured["evidence_error_mm"] + measured["native_alignment_guard_mm"]) / 1000
    gap = gap_mm / 1000
    ceiling[actionable] = np.minimum(
        old[actionable] + np.minimum(gap[actionable] - evidence_margin, cap - _RESERVE_M),
        total_cap - _RESERVE_M)

    # This more generous upper bound ignores the extra-total budget and all rounding margins.
    # Each edge still obeys the complete original-source axial difference limit.
    optimistic = old.copy()
    optimistic[actionable] = np.minimum(
        old[actionable] + np.minimum(gap[actionable], cap), total_cap)
    optimistic_upper, parent = _envelope(optimistic, _graph(pairs, strict[incident]))
    center["geometric_remaining_lower_bound_mm"] = float(bary @ (gap_mm - (optimistic_upper - old) * 1000)[ids])
    inner_known = inner & ~inner_unknown
    inner_ids = np.flatnonzero(inner_known)
    if inner_ids.size:
        reach = (optimistic_upper[inner_ids] - old[inner_ids]) / gap[inner_ids]
        bottleneck = inner_ids[np.argmin(reach)]
        counts["inner_geometrically_insufficient"] = int(np.sum(reach < target_fraction - 1e-9))
        if (optimistic_upper[bottleneck] - old[bottleneck]) < target_fraction * gap[bottleneck] - 1e-12:
            details["inner_limiting_witness"] = _proof_path(
                bottleneck, parent, optimistic, optimistic_upper, old, gap_mm, actionable, target_fraction)
            if completion == "every_inner_half":
                return finish("infeasible", "local_refine_center_inner_half_blocked_by_native_edge_bound")
    if completion == "every_inner_half" and inner_unknown.any():
        return finish("insufficient_evidence", "local_refine_center_inner_half_has_unknown_points")

    desired = old.copy()
    desired[actionable] += target_fraction * gap[actionable]
    lower = old.copy()
    lower[ids] = desired[ids]
    minimum = -_envelope(-lower, graph)[0]
    upper = _envelope(ceiling, graph)[0]
    if np.any(minimum > upper + 1e-12):
        return finish("insufficient_evidence", "local_refine_center_half_not_feasible_with_native_margin")
    requested = np.minimum(ceiling, np.maximum(desired, minimum))
    requested[ids] = desired[ids]
    cumulative = _envelope(requested, graph)[0]
    delta = np.zeros_like(selected_world)
    delta[actionable] = np.maximum(0., cumulative[actionable] - old[actionable])[:, None] * outward / scale

    # Verify the actual native-precision coordinates the ordinary setter will write.
    matrix = selected.matrix
    store = (selected.points + delta @ np.linalg.inv(matrix[:3, :3]).T).astype(np.float32)
    rounded = store @ matrix[:3, :3].T + matrix[:3, 3]
    extra = (rounded - selected_world) * scale
    total = (rounded - original_world) * scale
    axial, lateral = _point_vector(extra, outward)
    extra_mm = np.linalg.norm(extra, axis=1) * 1000
    total_mm = np.linalg.norm(total, axis=1) * 1000
    changed = np.any(store.view(np.uint32) != selected.points.view(np.uint32), axis=1)
    gradient = np.linalg.norm(total[i] - total[j], axis=1) / np.maximum(edge_lengths_m, 1e-12)
    after_mm = gap_mm - 1000 * axial
    center["predicted_mm"] = float(bary @ after_mm[ids])
    counts.update(predicted_half_or_better=int((actionable & (after_mm <= (1-target_fraction) * gap_mm)).sum()),
                  predicted_within_tolerance=int((actionable & (after_mm <= measured["classification_threshold_mm"])).sum()),
                  predicted_still_over_tolerance=int((actionable & (after_mm > measured["classification_threshold_mm"])).sum()))
    details.update(extra_total_displacement_mm=float(extra_mm.sum()), extra_peak_displacement_mm=float(extra_mm.max()),
                   cumulative_peak_displacement_mm=float(total_mm.max()), edge_gradient=float(gradient.max(initial=0)),
                   changed_vertices=np.flatnonzero(changed).tolist(), projected_key_sha256=_digest(store))
    if (not np.isfinite(store).all() or not changed.any() or (changed & ~actionable).any()
            or np.min(axial, initial=0) < 0. or np.max(lateral, initial=0) > _RESERVE_M
            or np.max(np.linalg.norm(extra - delta * scale, axis=1), initial=0) > _RESERVE_M
            or (after_mm[changed] < 0).any() or extra_mm.max() > cap * 1000
            or total_mm.max() > total_cap * 1000 or np.max(gradient, initial=0) > _GRADIENT
            or abs(center["predicted_mm"] - center["target_mm"]) > _RESERVE_M * 1000):
        return finish("insufficient_evidence", "local_refine_center_projected_native_constraints_unverified")
    if extra_mm.sum() > permission["extra_total_mm"]:
        return finish("unchanged", "local_refine_center_additional_motion_exceeds_permission")
    if completion == "every_inner_half" and np.any(after_mm[inner] > (1 - target_fraction) * gap_mm[inner]):
        return finish("insufficient_evidence", "local_refine_center_inner_half_unverified_at_native_precision")
    return finish("proposed", delta=delta)
