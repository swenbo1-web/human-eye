"""Redistribute the sparse brush on original mesh edges toward a fixed guide."""
from heapq import heapify, heappop, heappush

import numpy as np


def validate_guide(guide):
    if type(guide) is not dict or set(guide) != {"vertices", "faces"}:
        raise ValueError("local_refine_transition_guide_registration_invalid")
    vertices, faces = guide["vertices"], guide["faces"]
    if (type(vertices) is not list or type(faces) is not list
            or any(type(i) is not int or i < 0 for i in vertices + faces)
            or len(vertices) != len(set(vertices))
            or (vertices or faces) and (len(vertices) < 2 or len(faces) != len(vertices) - 1)):
        raise ValueError("local_refine_transition_guide_chain_invalid")


def _envelope(graph, values):
    distance = values.copy()
    queue = [(float(value), i) for i, value in enumerate(distance) if np.isfinite(value)]
    heapify(queue)
    while queue:
        value, i = heappop(queue)
        if value != distance[i]:
            continue
        for j, cost in graph[i]:
            lower = value + cost
            if lower < distance[j]:
                distance[j] = lower
                heappush(queue, (lower, j))
    return distance


def _graph(size, edges, costs):
    graph = [[] for _ in range(size)]
    for (i, j), cost in zip(edges, costs, strict=True):
        graph[i].append((j, cost))
        graph[j].append((i, cost))
    return graph


def distribute(prior, guide, marked, edges, lengths, gradient, reserve, guard):
    """Keep marked controls exact and use at most the original axial dose.

    Project a guide-tapered profile into the endpoint bounds given by all
    fixed controls and original edge lengths. A monotone scale restores the
    budget after tapering. The graph envelope never exceeds the profile and
    reserves the same endpoint rounding margin as the sparse brush.
    """
    moving = prior > 0
    keep = moving.copy()
    keep[guide] = True
    keep[marked] = True
    local_edge = np.any(keep[edges], axis=1)
    original_edges = edges[local_edge]
    positions = np.unique(np.concatenate((original_edges.ravel(), guide, marked)))
    e = np.searchsorted(positions, original_edges)
    steps = lengths[local_edge]
    size = len(positions)
    q = prior[positions]
    m = np.searchsorted(positions, marked)
    g = np.searchsorted(positions, guide)
    fixed = ~moving[positions]
    fixed[m] = fixed[g] = True
    anchors = np.where(fixed, q, np.inf)
    anchors[g] = 0.
    graph = _graph(size, e, np.maximum(0., steps * gradient - 2 * reserve))
    lo = np.maximum(0., -_envelope(graph, np.where(fixed, -anchors, np.inf)))
    hi = np.minimum(prior.max(), _envelope(graph, anchors))
    slack = 1e-12
    if (lo > hi + slack).any():
        return None, "transition_guide_and_markers_incompatible"

    full = keep[positions]
    inside = full[e].all(axis=1)
    surface = _graph(size, e[inside], steps[inside])
    seed = np.full(size, np.inf)
    seed[g] = 0.
    dg = _envelope(surface, seed)
    seed[g], seed[m] = np.inf, 0.
    dm = _envelope(surface, seed)
    free = ~fixed
    if not free.any() or not (np.isfinite(dg[free]).all() and np.isfinite(dm[free]).all()):
        return None, "transition_guide_not_connected_to_original_support"
    profile = np.zeros(size)
    profile[free] = q[free] * dg[free] / (dg[free] + dm[free])
    if not np.all(profile[free] > 0):
        return None, "transition_guide_degenerate_profile"

    budget = float(prior.sum()) - reserve
    if lo.sum() > budget:
        return None, "transition_guide_has_no_same_dose_solution"

    def at(scale):
        desired = np.minimum(hi, profile * scale)
        desired[fixed] = anchors[fixed]
        projected = np.maximum(lo, _envelope(graph, desired))
        projected[fixed] = anchors[fixed]
        return projected

    low, high = 0., float(np.max(hi[free] / profile[free]))
    for _ in range(36):
        guard()
        middle = (low + high) / 2
        if at(middle).sum() <= budget:
            low = middle
        else:
            high = middle
    result = np.zeros_like(prior)
    result[positions] = at(low)
    if (result.sum() > budget + slack or result.max() > prior.max() + slack
            or np.any(result[guide]) or not np.array_equal(result[marked], prior[marked])
            or np.any(np.abs(result[edges[:, 0]] - result[edges[:, 1]]) > lengths * gradient + slack)):
        return None, "transition_guide_solution_failed_original_limits"
    return result, None


def guided_sparse_preview(spec, scope, obj, evidence, delta):
    from . import local_refine_native as native

    mesh, guide = scope["original"], spec["transition_guide"]
    vertices = np.asarray(guide["vertices"], dtype=np.intp)
    faces = np.asarray(guide["faces"], dtype=np.intp)
    marks = np.unique([point["vertices"] for point in evidence["points"]])
    allowed = scope["weights"] > 0
    native.require(faces.size and vertices.max() < len(allowed) and faces.max() < len(mesh.faces)
            and allowed[vertices].all() and not np.isin(vertices, marks).any(),
            "local_refine_transition_guide_outside_authorized_support_or_marker_conflict")
    triangles = mesh.faces[faces]
    native.require(np.any(triangles == vertices[:-1, None], axis=1).all()
            and np.any(triangles == vertices[1:, None], axis=1).all(),
            "local_refine_transition_guide_original_edge_not_found")
    polygons = obj.data.polygons
    layer = polygons[spec["registration"]["source_polygon"]].material_index
    native.require(all(polygons[mesh.polygons[i]].material_index == layer for i in faces),
            "local_refine_transition_guide_wrong_registered_material")
    root = native.sparse_forecast_key(scope, obj)
    native.require(root is not None, "local_refine_transition_guide_original_key_mix_unverified")
    metres, direction = scope["metres"], scope["direction"]
    prior = (delta @ direction) * metres
    lift, reason = distribute(prior, vertices, marks, scope["edges"], scope["lengths"],
                              native.MAX_SLOPE, native.POSITION_TOLERANCE_M, lambda: native.guard_deadline(spec))
    native.require(lift is not None, reason)
    refined = lift[:, None] * direction / metres
    # Keep the exact A vector at every marker corner, including its rounding.
    refined[marks] = delta[marks]
    fixed = np.zeros(len(allowed), dtype=bool)
    fixed[vertices] = True
    line_visibility = np.zeros(len(allowed), dtype=bool)
    line_visibility[np.unique(triangles)] = True
    reference = native.shape_key_write_coordinates(root, delta, mesh.matrix)
    actual_reference = np.linalg.norm((reference - root) @ mesh.matrix[:3, :3].T, axis=1) * metres
    info = {"guide_vertices": guide["vertices"], "guide_faces": guide["faces"],
            "retained_marker_corner_count": int(marks.size),
            "estimated_total_displacement_mm": float(lift.sum() * 1000),
            "original_forecast_total_mm": float(actual_reference.sum() * 1000),
            "original_forecast_peak_mm": float(actual_reference.max() * 1000)}
    return refined, fixed, line_visibility, info
