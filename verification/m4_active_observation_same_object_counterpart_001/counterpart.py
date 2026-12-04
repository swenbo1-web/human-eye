"""Bounded intrinsic reflection and held-out local 3D correspondence.

The caller supplies one subject in world meters. Face rows stay in the
caller's original ordered triangle domain. No other object enters the
geometric comparison. Full-scene visibility is the caller's separate gate.
"""

from collections import Counter
from math import cos, radians
from time import perf_counter_ns

import numpy as np


LIMITS = dict(triangles=160_000, vertices=160_000, grid_entries=1_200_000,
              cells_per_face=4096, cells_per_ray=64, triangles_per_ray=768,
              pose_seeds=105, patch_seeds=540, scales=2, retained_pairs=20)
THRESHOLDS = dict(pose_axis_eigenvalue_gap=0.055, pose_min_coverage=0.61,
                  pose_margin=0.085, patch_rings=2, ring_samples=8, min_per_ring=6,
                  min_holdout_sites=3, residual_m=0.003, exact_crossing_merge_m=0.000025,
                  internal_normal_coherence_deg=53, counterpart_normal_deg=37,
                  context_max_slope=0.32, context_intercept_fraction=0.37,
                  roundtrip_absolute_cap_m=0.0025, roundtrip_radius_fraction=0.18)
RING_ANGLES = np.arange(8) * (np.pi / 4)
RING = np.column_stack((np.cos(RING_ANGLES), np.sin(RING_ANGLES)))
CONTEXT = np.vstack((0.65 * RING, 0.95 * RING))
HOLDOUT = np.vstack((np.zeros((1, 2)), 0.24 * RING[::2],
                     0.19 * RING[1::2]))


def _product(low, high):
    x, y, z = map(int, low)
    a, b, c = map(int, high + 1)
    for i in range(x, a):
        for j in range(y, b):
            for k in range(z, c):
                yield i, j, k


class _Surface:
    def __init__(self, triangles, normals, rows, width, work):
        self.triangles = triangles
        self.normals = normals
        self.rows = rows
        self.width = width
        self.work = work
        self.grid = {}
        self.a = triangles[:, 0]
        self.u = triangles[:, 1] - self.a
        self.v = triangles[:, 2] - self.a
        low, high = self._bounds(triangles.min(1), triangles.max(1))
        spans = np.prod(high - low + 1, axis=1)
        if spans.max() > LIMITS["cells_per_face"] or spans.sum() > LIMITS["grid_entries"]:
            raise OverflowError("grid_budget")
        for index, (lo, hi) in enumerate(zip(low, high)):
            for key in _product(lo, hi):
                self.grid.setdefault(key, []).append(index)
        self.work.update(grid_entries=int(spans.sum()), grid_cells=len(self.grid))

    def _bounds(self, lo, hi):
        epsilon = 1e-10
        return (np.floor((lo - epsilon) / self.width).astype(np.int64),
                np.floor((hi + epsilon) / self.width).astype(np.int64))

    def shoot(self, site, direction, half):
        self.work["rays"] += 1
        a, b = site - direction * half, site + direction * half
        low, high = self._bounds(np.minimum(a, b), np.maximum(a, b))
        if np.prod(high - low + 1) > LIMITS["cells_per_ray"]:
            self.work["ray_cell_limits"] += 1
            return "ray_cell_limit", None
        candidates = set()
        for key in _product(low, high):
            candidates.update(self.grid.get(key, ()))
            if len(candidates) > LIMITS["triangles_per_ray"]:
                self.work["ray_face_limits"] += 1
                return "ray_face_limit", None
        if not candidates:
            self.work["missing_rays"] += 1
            return "missing", None
        ix = np.array(sorted(candidates))
        self.work["ray_triangle_tests"] += len(ix)
        p = np.cross(direction, self.v[ix])
        denominator = np.einsum("ij,ij->i", self.u[ix], p)
        allowed = np.abs(denominator) > 1e-15
        if not allowed.any():
            self.work["missing_rays"] += 1
            return "missing", None
        ix = ix[allowed]
        p = p[allowed]
        inverse = 1.0 / denominator[allowed]
        tv = site - self.a[ix]
        u = np.einsum("ij,ij->i", tv, p) * inverse
        q = np.cross(tv, self.u[ix])
        v = q @ direction * inverse
        depth = np.einsum("ij,ij->i", self.v[ix], q) * inverse
        accepted = ((u >= -1e-10) & (v >= -1e-10) & (u + v <= 1 + 1e-10) &
                    (np.abs(depth) <= half + 1e-10))
        if not accepted.any():
            self.work["missing_rays"] += 1
            return "missing", None
        indices, heights = ix[accepted], depth[accepted]
        # Actual separated surfaces anywhere in the finite local search
        # interval leave the sheet ambiguous, even with a closer intersection.
        if np.ptp(heights) > THRESHOLDS["exact_crossing_merge_m"]:
            self.work["ambiguous_rays"] += 1
            return "multiple_sheets", None
        which = int(np.lexsort((self.rows[indices], np.abs(heights)))[0])
        triangle, height = indices[which], float(heights[which])
        if np.any(self.normals[indices] @ self.normals[triangle] < cos(radians(THRESHOLDS["counterpart_normal_deg"]))):
            self.work["ambiguous_rays"] += 1
            return "incompatible_edge_normals", None
        return "hit", (site + height * direction, int(self.rows[triangle]), height, self.normals[triangle])


def _seeds(triangles, area, count):
    k = np.arange(count) + 0.5
    triangles_rows = np.searchsorted(np.cumsum(area), k / count * area.sum())
    u = np.mod(k * 0.6180339887498949, 1.0)
    v = np.mod(k * 0.4142135623730950, 1.0)
    sqrt_u = np.sqrt(u)
    weights = np.stack((1 - sqrt_u, sqrt_u * (1 - v), sqrt_u * v), axis=1)
    return np.einsum("ijk,ij->ik", triangles[triangles_rows], weights), triangles_rows


def _reflect(value, axis):
    result = value.copy()
    result[axis] *= -1
    return result


def _axis_votes(surface, seeds, indices, eigen, radius):
    axes = []
    for axis in range(3):
        gap = min(abs(eigen[axis] - eigen[k]) for k in range(3) if k != axis)
        denominator = max(eigen[axis], 1e-15)
        eligible = gap / denominator >= THRESHOLDS["pose_axis_eigenvalue_gap"]
        results = []
        checked = 0
        for center, row in zip(seeds, indices):
            if not eligible or abs(center[axis]) < 0.85 * radius:
                continue
            checked += 1
            target = _reflect(center, axis)
            normal = _reflect(surface.normals[row], axis)
            cause, hit = surface.shoot(target, normal, 0.8 * radius)
            if cause != "hit" or float(hit[3] @ normal) < cos(radians(42)):
                continue
            # Reverse the actual observed point to confirm the original
            # sheet instead of letting a second limb inherit coverage.
            back_site = _reflect(hit[0], axis)
            back_normal = _reflect(hit[3], axis)
            reverse_cause, reverse = surface.shoot(back_site, back_normal, 0.8 * radius)
            if reverse_cause != "hit" or np.linalg.norm(reverse[0] - center) > 0.24 * radius:
                continue
            results.append(abs(hit[2]))
        sufficient_domain = checked >= len(seeds) // 3
        coverage = len(results) / checked if checked else 0.0
        displacement = float(np.median(results)) if results else None
        quality = coverage - (0.5 * displacement / radius if displacement is not None else 0)
        axes.append(dict(axis=axis, eigenvalue_gap_ratio=float(gap / denominator), checked=checked,
                         supported=len(results), coverage=coverage, median_offset_m=displacement,
                         score=quality, eligible=bool(eligible and sufficient_domain)))
    return axes


def _basis(normal):
    ref = np.eye(3)[np.argmin(abs(normal))]
    first = np.cross(normal, ref)
    first /= np.linalg.norm(first)
    return np.vstack((first, np.cross(normal, first)))


def _patch(surface, center, normal, symmetry_axis, radius, world_basis, origin):
    basis = _basis(normal)
    other_normal = _reflect(normal, symmetry_axis)
    half = max(0.006, 0.53 * radius)
    min_normal = cos(radians(THRESHOLDS["internal_normal_coherence_deg"]))
    match_normal = cos(radians(THRESHOLDS["counterpart_normal_deg"]))
    values = []
    roundtrip_errors = {}
    roundtrip_cap = min(THRESHOLDS["roundtrip_absolute_cap_m"],
                        THRESHOLDS["roundtrip_radius_fraction"] * radius)
    # Compare both measured sheets at the same physical tangent sites. All
    # holdout points are geometrically separate from the fitting annulus.
    # The two finite rays are each nearest-sheet checks with their own
    # ambiguity, geometry and local normal gates.
    for group in (CONTEXT, HOLDOUT):
        measurements = []
        for index, uv in enumerate(group):
            site = center + (uv @ basis) * radius
            a_reason, a = surface.shoot(site, normal, half)
            b_reason, b = surface.shoot(_reflect(site, symmetry_axis), other_normal, half)
            if a_reason != "hit" or b_reason != "hit":
                surface.work["patch_site_" + (a_reason if a_reason != "hit" else b_reason)] += 1
                measurements.append(None)
                continue
            if (a[3] @ normal < min_normal or b[3] @ other_normal < min_normal or
                    _reflect(a[3], symmetry_axis) @ b[3] < match_normal):
                surface.work["patch_site_normal_rejected"] += 1
                measurements.append(None)
                continue
            if group is CONTEXT:
                errors = []
                for source, target in ((a, b), (b, a)):
                    recast_site = _reflect(source[0], symmetry_axis)
                    recast_normal = _reflect(source[3], symmetry_axis)
                    reason, reread = surface.shoot(recast_site, recast_normal, half)
                    if reason != "hit" or reread[3] @ target[3] < match_normal:
                        break
                    errors.append(float(np.linalg.norm(reread[0] - target[0])))
                if len(errors) != 2 or max(errors) > roundtrip_cap:
                    surface.work["patch_site_roundtrip_rejected"] += 1
                    measurements.append(None)
                    continue
                surface.work["patch_site_roundtrip_confirmed"] += 1
                roundtrip_errors[index] = errors
            measurements.append((a, b))
        values.append(measurements)
    annulus, held = values
    ring_counts = [sum(h is not None for h in annulus[k:k + 8]) for k in (0, 8)]
    if min(ring_counts) < THRESHOLDS["min_per_ring"]:
        return "context_coverage", None
    keep = [i for i, hit in enumerate(annulus) if hit is not None]
    design = np.column_stack((np.ones(len(keep)), CONTEXT[keep]))
    delta = np.asarray([annulus[i][1][2] - annulus[i][0][2] for i in keep])
    coefficients, _, rank, _ = np.linalg.lstsq(design, delta, rcond=None)
    context_error = np.abs(delta - design @ coefficients)
    rms = float(np.sqrt((context_error ** 2).mean()))
    p95 = float(np.quantile(context_error, 0.95))
    slope = float(np.linalg.norm(coefficients[1:]) / radius)
    cap = min(0.0013, 0.115 * radius)
    if (rank != 3 or rms > cap or p95 > cap * 1.7 or
            abs(coefficients[0]) > THRESHOLDS["context_intercept_fraction"] * radius or
            slope > THRESHOLDS["context_max_slope"]):
        return "context_error_or_pose", None

    def point(hit):
        location, triangle, _, _ = hit
        return dict(point_m=(location @ world_basis.T + origin).tolist(), triangle_index=triangle)

    residuals = []
    for k, item in enumerate(held):
        if item is not None:
            a, b = item
            residual = float(b[2] - a[2] - np.r_[1.0, HOLDOUT[k]] @ coefficients)
            residuals.append((k, a, b, residual))
    floor = max(THRESHOLDS["residual_m"], 1.5 * p95 + 0.0018)
    significant = [x for x in residuals if abs(x[3]) >= floor]
    positive = [x for x in significant if x[3] > 0.0]
    negative = [x for x in significant if x[3] < 0.0]
    if positive and negative:
        return "heldout_sign_conflict", None
    if len(significant) < THRESHOLDS["min_holdout_sites"]:
        return "heldout_residual_or_coverage", None
    ranked = sorted(significant, key=lambda v: (-round(abs(v[3]), 10), v[0]))
    sides = [dict(center=point(ranked[0][side]),
                  samples=[{**point(value[side]), "holdout_site": int(value[0]),
                            "signed_residual_m": value[3]} for value in ranked])
             for side in (1, 2)]
    angles = [
        float(np.degrees(np.arccos(np.clip(_reflect(item[0][3], symmetry_axis) @ item[1][3], -1., 1.))))
        for item in annulus if item is not None
    ]
    correspondences = [dict(site=i, tangent_uv=CONTEXT[i].tolist(), source=point(annulus[i][0]),
                            counterpart=point(annulus[i][1]), signed_offset_m=float(delta[j]),
                            fitted_error_m=float(context_error[j]), roundtrip_both_errors_m=roundtrip_errors[i])
                       for j, i in enumerate(keep)]
    return "proposal", dict(pair_score_m=float(np.median(np.abs([h[3] for h in ranked]))), sides=sides,
                            attribution="unresolved", symmetry_axis=symmetry_axis, radius_m=radius,
                            ray_half_range_m=half, ring_counts=ring_counts, total_context_sites=16,
                            validated_in_both_directions=True, roundtrip_threshold_m=roundtrip_cap,
                            largest_annulus_roundtrip_error_m=max(max(v) for v in roundtrip_errors.values()),
                            median_matched_normal_angle_deg=float(np.median(angles)),
                            maximum_matched_normal_angle_deg=float(max(angles)), context_rmse_m=rms,
                            context_p95_m=p95, context_intercept_m=float(coefficients[0]), context_slope=slope,
                            heldout_site_count=len(residuals), residual_threshold_m=floor,
                            center_excluded_from_fit=True, context=correspondences)


def _same_pair(a, b):
    aa = np.asarray([side["center"]["point_m"] for side in a["sides"]])
    bb = np.asarray([side["center"]["point_m"] for side in b["sides"]])
    gate = 0.9 * min(a["radius_m"], b["radius_m"])
    return (np.max(np.linalg.norm(aa - bb, axis=1)) < gate or
            np.max(np.linalg.norm(aa - bb[::-1], axis=1)) < gate)


def analyze(vertices_m, triangle_indices):
    """Return proposals and actual bounded work for one current ordered mesh."""
    start = perf_counter_ns()
    work = Counter()
    result = dict(method="intrinsic_surface_reflection", limits=LIMITS.copy(), thresholds=THRESHOLDS.copy(),
                  pairs=[], work={}, pose=None, stop_reason=None)
    points = np.asarray(vertices_m, dtype=np.float64)
    faces = np.asarray(triangle_indices, dtype=np.int64)

    def finish(reason):
        result.update(work=dict(work), elapsed_ns=perf_counter_ns() - start, stop_reason=reason)
        return result

    if (points.ndim != 2 or points.shape[1] != 3 or faces.ndim != 2 or faces.shape[1] != 3 or
            points.shape[0] > LIMITS["vertices"] or not 4 <= len(faces) <= LIMITS["triangles"] or
            not np.isfinite(points).all() or faces.min() < 0 or faces.max() >= len(points)):
        return finish("unsupported_source")
    world = points[faces]
    cross = np.cross(world[:, 1] - world[:, 0], world[:, 2] - world[:, 0])
    size = np.linalg.norm(cross, axis=1)
    valid = size > 1e-14
    if valid.sum() < 4:
        return finish("degenerate_source")
    rows = np.flatnonzero(valid)
    world = world[valid]
    area = size[valid] * 0.5
    work.update(input_triangles=len(faces), nondegenerate_triangles=len(rows))
    origin = np.average(world.mean(axis=1), weights=area, axis=0)
    centered = world - origin
    total = centered.sum(axis=1)
    moments = (np.einsum("fvi,fvj,f->ij", centered, centered, area) +
               np.einsum("fi,fj,f->ij", total, total, area)) / (12 * area.sum())
    eigen, world_basis = np.linalg.eigh(moments)
    chart_tris = centered @ world_basis
    normal = (cross[valid] / size[valid, None]) @ world_basis
    size_m = float(np.sqrt(max(0., eigen[-1])))
    if not 0.008 <= size_m <= 2.5:
        return finish("physical_size_outside_method_scope")
    radii = [float(np.clip(0.18 * size_m, 0.009, 0.027))]
    radii.append(min(0.042, 1.55 * radii[0]))
    try:
        surface = _Surface(chart_tris, normal, rows, 0.92 * radii[-1], work)
    except OverflowError:
        return finish("grid_budget")
    pose_seeds, pose_face = _seeds(chart_tris, area, LIMITS["pose_seeds"])
    votes = _axis_votes(surface, pose_seeds, pose_face, eigen, radii[-1])
    options = sorted((x for x in votes if x["eligible"]), key=lambda x: (-x["score"], x["axis"]))
    pose = dict(origin_m=origin.tolist(), basis=world_basis.tolist(), eigenvalues_m2=eigen.tolist(),
                axis_votes=votes, reflection_axis=None, radii_m=radii, retained_visibility="unverified")
    result["pose"] = pose
    if not options or options[0]["coverage"] < THRESHOLDS["pose_min_coverage"]:
        return finish("insufficient_global_counterpart_coverage")
    if len(options) > 1 and options[0]["score"] - options[1]["score"] < THRESHOLDS["pose_margin"]:
        return finish("ambiguous_reflection_plane")
    axis = options[0]["axis"]
    pose["reflection_axis"] = axis
    seed_points, seed_faces = _seeds(chart_tris, area, LIMITS["patch_seeds"])
    proposals = []
    for seed, (center, row) in enumerate(zip(seed_points, seed_faces)):
        for radius in radii:
            if abs(center[axis]) < 1.2 * radius:
                work["patch_near_plane"] += 1
                continue
            work["patches_evaluated"] += 1
            reason, pair = _patch(surface, center, normal[row], axis, radius, world_basis, origin)
            work["patch_" + reason] += 1
            if pair is not None:
                proposals.append((seed, pair))
    proposals.sort(key=lambda item: (-round(item[1]["pair_score_m"], 9), item[0], item[1]["radius_m"]))
    kept = []
    for _, pair in proposals:
        if any(_same_pair(pair, accepted) for accepted in kept):
            work["deduplicated_pairs"] += 1
            continue
        if len(kept) == LIMITS["retained_pairs"]:
            work["pairs_beyond_limit"] += 1
            break
        kept.append(pair)
    result["pairs"] = kept
    return finish("pending_full_scene_visibility" if kept else "no_confirmable_heldout_residual")
