"""Estimate a small dent from the surrounding, registered skin surface.

The outward axis and writable/protected partition have already been checked
against the visible native surface. The fit uses only current coordinates. It
assumes the supported patch is one height field with a smooth outer shoulder.
It does not infer whether a geometric hollow is an artistic defect.
"""
from __future__ import annotations

from heapq import heappop, heappush

import numpy as np


METHOD = "connected_quadratic_shoulder_v1"
_RING_INNER = 0.62
_RING_OUTER = 1.12
_SUPPORT_PATH_LIMIT = 1.60
_MAX_SUPPORT_VERTICES = 512
_MIN_RING_SAMPLES = 12
_SECTORS = 8
_MIN_SECTORS = 5
_MAX_UNSAMPLED_ANGLE = 0.75 * np.pi
_MIN_SINGULAR_RATIO = 0.02
_HEIGHT_NOISE_FRACTION = 0.006
_MAX_RING_SCATTER = 0.035
_POSE_STRENGTH_AT_FULL_GAIN = 0.12
_MIN_WRITE_M = 4e-7


def _local_coordinates(points, anchor, outward, metre_scale, radius_m):
    """Use one dimensionless frame so the decisions do not depend on scene units."""
    axis = np.eye(3)[int(np.argmin(np.abs(outward)))]
    tangent_u = np.cross(outward, axis)
    tangent_u /= np.linalg.norm(tangent_u)
    tangent_v = np.cross(outward, tangent_u)
    return (points - anchor) @ np.stack((tangent_u, tangent_v, outward)).T * (metre_scale / radius_m)


def _connected_patch(local, eligible, weights, edges, edge_lengths_m, radius_m):
    """Walk only the eligible component reached from the original marked patch."""
    r = np.linalg.norm(local[:, :2], axis=1)
    possible = eligible & ((r <= _RING_OUTER) | (weights > 0))
    mask = possible[edges].all(axis=1)
    graph = {}
    for (left, right), length in zip(edges[mask], edge_lengths_m[mask], strict=True):
        length = float(length) / radius_m
        graph.setdefault(int(left), []).append((int(right), length))
        graph.setdefault(int(right), []).append((int(left), length))
    active = np.flatnonzero((weights > 0) & eligible)
    if active.size == 0:
        return np.empty(0, dtype=np.int64)
    start = int(active[np.argmin(np.linalg.norm(local[active], axis=1))])
    distance = float(np.linalg.norm(local[start]))
    queue = [(distance, start)]
    distances = {start: distance}
    while queue:
        distance, vertex = heappop(queue)
        if distance != distances[vertex]:
            continue
        for neighbour, length in graph.get(vertex, ()):
            trial = distance + length
            if trial < distances.get(neighbour, _SUPPORT_PATH_LIMIT):
                distances[neighbour] = trial
                if len(distances) > _MAX_SUPPORT_VERTICES:
                    return None
                heappush(queue, (trial, neighbour))
    return np.asarray(sorted(distances), dtype=np.int64)


def _height_field(local, faces, connected):
    """Check projected face orientation before treating a patch as one sheet."""
    if faces is None:
        return False, 0
    present = np.zeros(len(local), dtype=bool)
    present[connected] = True
    triangles = local[faces[present[faces].all(axis=1)]]
    if len(triangles) == 0:
        return False, 0
    cross = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    area = np.linalg.norm(cross, axis=1)
    # With the positively oriented outward ray, reversed or near-tangent faces
    # cannot reliably support a single projected smooth skin layer.
    return bool(np.all((area > 1e-10) & (cross[:, 2] >= area * 0.10))), len(triangles)


def _basis(xy):
    x, y = xy.T
    return np.column_stack((np.ones(len(x)), x, y, x * x, x * y, y * y))


def _robust_shoulder(xy, height, sector_count, sectors):
    """Same fixed quadratic and three Huber refinements for every registered mesh."""
    design = _basis(xy)
    area_weights = 1.0 / sector_count[sectors]
    weights = area_weights
    for iteration in range(4):
        root = np.sqrt(weights)
        coefficients, _, rank, singular = np.linalg.lstsq(design * root[:, None], height * root, rcond=None)
        if rank != 6 or singular[-1] < singular[0] * _MIN_SINGULAR_RATIO:
            return None, 0.0, 0
        residual = height - design @ coefficients
        scatter = 1.4826 * float(np.median(np.abs(residual - np.median(residual))))
        if iteration < 3:
            knee = 1.5 * max(scatter, 0.0015)
            weights = area_weights * (knee / np.maximum(knee, np.abs(residual)))
    supported = int(np.count_nonzero(np.abs(residual) <= max(0.015, 3.5 * scatter)))
    return coefficients, scatter, supported


def solve_dent(points_world, anchor, outward, eligible, weights, edges, lengths, radius_m,
               metres_per_unit, strength_fraction, *, faces=None):
    """Return bounded world-space displacements and auditable fit diagnostics.

    The caller owns current-pose/mesh validation and retains the existing edge
    gradient, hard-protection and collision gates. No accepted visual state is
    implied by a proposal. With insufficient evidence the method is read-only.
    """
    delta = np.zeros_like(points_world, dtype=np.float64)
    diagnostic = {"method": METHOD, "radius_mm": float(radius_m * 1000)}

    def end(status, reason):
        return delta, {**diagnostic, "status": status, "reason": reason}

    direction = np.asarray(outward, dtype=np.float64)
    magnitude = np.linalg.norm(direction)
    if (not np.isfinite(magnitude) or magnitude <= 0 or not np.isfinite(radius_m)
            or radius_m <= 0 or not np.isfinite(metres_per_unit) or metres_per_unit <= 0
            or not np.isfinite(strength_fraction) or not 0 < strength_fraction <= _POSE_STRENGTH_AT_FULL_GAIN):
        return end("insufficient_evidence", "invalid_registered_units_or_strength")
    direction = direction / magnitude
    local = _local_coordinates(points_world, anchor, direction, metres_per_unit, radius_m)
    if not np.isfinite(local).all():
        return end("insufficient_evidence", "invalid_current_surface_coordinates")
    active = np.flatnonzero((weights > 0) & eligible)
    connected = _connected_patch(local, eligible, weights, edges, lengths, radius_m)
    if connected is None:
        return end("insufficient_evidence", "registered_shoulder_exceeds_support_budget")
    diagnostic["connected_vertices"] = len(connected)
    radial = np.linalg.norm(local[:, :2], axis=1)
    ring = connected[(radial[connected] >= _RING_INNER) & (radial[connected] <= _RING_OUTER)]
    diagnostic["shoulder_samples"] = len(ring)
    if len(ring) < _MIN_RING_SAMPLES or not np.isin(active, connected).all():
        return end("insufficient_evidence", "insufficient_connected_shoulder_samples")
    xy = local[ring, :2]
    angles = np.arctan2(xy[:, 1], xy[:, 0])
    ordered = np.sort(angles)
    max_gap = float(np.diff(np.r_[ordered, ordered[0] + 2 * np.pi]).max())
    sectors = np.floor((angles + np.pi) / (2 * np.pi) * _SECTORS).astype(int) % _SECTORS
    counts = np.bincount(sectors, minlength=_SECTORS)
    coverage = int(np.count_nonzero(counts))
    diagnostic.update(shoulder_sectors=coverage, largest_shoulder_gap_degrees=float(np.degrees(max_gap)))
    if coverage < _MIN_SECTORS or max_gap > _MAX_UNSAMPLED_ANGLE:
        return end("insufficient_evidence", "shoulder_does_not_surround_the_marked_dent")
    sheet, face_count = _height_field(local, faces, connected)
    diagnostic["projected_support_triangles"] = face_count
    if not sheet:
        return end("insufficient_evidence", "folded_or_unresolved_single_skin_layer")
    try:
        fit, scatter, supported = _robust_shoulder(xy, local[ring, 2], counts, sectors)
    except np.linalg.LinAlgError:
        return end("insufficient_evidence", "shoulder_fit_not_numerically_resolved")
    if fit is None:
        return end("insufficient_evidence", "shoulder_fit_not_numerically_resolved")
    floor = max(_HEIGHT_NOISE_FRACTION, 3 * scatter, _MIN_WRITE_M / radius_m)
    diagnostic.update(shoulder_scatter_mm=float(scatter * radius_m * 1000),
                      supported_shoulder_samples=supported,
                      minimum_resolvable_gap_mm=float(floor * radius_m * 1000),
                      anchor_gap_mm=float(fit[0] * radius_m * 1000))
    if scatter > _MAX_RING_SCATTER or supported < 0.75 * len(ring):
        return end("insufficient_evidence", "nearby_surface_does_not_support_a_smooth_shoulder")
    gap = _basis(local[active, :2]) @ fit - local[active, 2]
    core = (radial[active] < 0.55) & (weights[active] >= 0.1)
    diagnostic["core_samples"] = int(np.count_nonzero(core))
    if int(np.count_nonzero(core)) < 3:
        return end("insufficient_evidence", "insufficient_writable_samples_near_the_anchor")
    if fit[0] <= 2 * floor or int(np.count_nonzero(core & (gap > 2 * floor))) < 3:
        return end("unchanged", "no_resolvable_coherent_dent_at_the_marked_surface")
    excess = np.maximum(0., gap - floor)
    # A smooth turn-on avoids a sharp step at the confidence boundary. Fit
    # residual and the existing geodesic brush taper have separate roles.
    filled = (excess * excess / (excess + floor)) * weights[active] * radius_m
    peak = float(filled.max(initial=0.))
    if peak == 0.:
        return end("unchanged", "bounded_dent_displacement_below_precision")
    fraction = strength_fraction / _POSE_STRENGTH_AT_FULL_GAIN
    scale = min(fraction, strength_fraction * radius_m / peak)
    step = filled * scale
    step[step <= _MIN_WRITE_M] = 0.
    if not np.any(step):
        return end("unchanged", "bounded_dent_displacement_below_precision")
    delta[active] = (step / metres_per_unit)[:, None] * direction
    applied = step > 0
    centre = np.average(points_world[active[applied]], axis=0, weights=step[applied])
    diagnostic.update(proposed_vertices=int(np.count_nonzero(applied)),
                      peak_displacement_mm=float(step.max() * 1000),
                      peak_vertex=int(active[int(np.argmax(step))]),
                      displacement_centre_world=centre.tolist(),
                      estimated_peak_gap_mm=float(max(0., gap.max(initial=0.)) * radius_m * 1000),
                      displacement_scaled_at_strength_cap=scale < fraction)
    return end("proposed", "bounded_correction_from_connected_shoulder_shape")
