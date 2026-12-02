"""Protect the interiors of changed native faces on a finite registered parallel view."""
from __future__ import annotations

from fractions import Fraction
from math import inf, nextafter
from time import perf_counter_ns

import numpy as np

from . import local_refine_contact as contact


# Match the existing contact broad-phase and exact-work caps. The caller also
# checks the original absolute deadline throughout; none of these caps renews it.
MAX_BOX_ROWS = contact.MAX_BOX_ROWS
MAX_EXACT_PAIRS = contact.MAX_CANDIDATES
MAX_CLIP_WORK = 200_000
MAX_RATIONAL_BITS = 4096
_XY = (0, 1)
_SCREEN_NORMAL = (0, 0, 1)
exact = contact.exact


class _Unknown(ValueError):
    pass


class _Work:
    def __init__(self):
        self.box_rows = 0
        self.exact_pairs = 0
        self.clip_units = 0
        self.checked_faces = self.occluded_faces = self.unknown_faces = 0
        self.projected_bytes = 0
        self.scratch_bytes_bound = 0
        self.exact_vertices = 0

    def consume(self, units, _stage):
        self.clip_units += units
        if self.clip_units > MAX_CLIP_WORK:
            raise _Unknown("occlusion_exact_clipping_work_limit")

    def receipt(self):
        return {"box_rows": self.box_rows, "exact_pairs": self.exact_pairs, "clip_units": self.clip_units,
                "cleared_faces": self.checked_faces, "occluded_faces": self.occluded_faces,
                "unknown_faces": self.unknown_faces, "retained_projection_array_bytes": self.projected_bytes,
                "temporary_array_bytes_upper_bound": self.projected_bytes + self.scratch_bytes_bound,
                "cached_exact_native_vertices": self.exact_vertices,
                "box_rows_cap": MAX_BOX_ROWS, "exact_pairs_cap": MAX_EXACT_PAIRS,
                "clip_units_cap": MAX_CLIP_WORK, "rational_bits_cap": MAX_RATIONAL_BITS}


def _rational(values):
    return tuple(Fraction(float(x)) for x in values)


def _check_bits(values):
    if any(max(abs(x.numerator).bit_length(), x.denominator.bit_length()) > MAX_RATIONAL_BITS for x in values):
        raise _Unknown("occlusion_rational_representation_limit")


class _View:
    def __init__(self, origin, direction, reach, tolerance):
        d = _rational(direction)
        origin = _rational(origin)
        self.axis = max(range(3), key=lambda axis: abs(d[axis]))
        self.step = abs(d[self.axis])
        self.reach, self.tolerance = _rational((reach, tolerance))
        if not self.step or self.reach <= 0 or self.tolerance <= 0:
            raise _Unknown("occlusion_registered_ray_is_unusable")
        self.sign = -1 if d[self.axis] > 0 else 1
        self.transverse = [axis for axis in range(3) if axis != self.axis]
        self.ratios = tuple(d[axis] / d[self.axis] for axis in self.transverse)
        self.high = self.sign * origin[self.axis]
        self.low = self.high - self.step * self.reach
        self.epsilon = self.step * self.tolerance
        _check_bits((*self.ratios, self.low, self.high, self.epsilon))

    def project(self, point):
        return (*(point[axis] - ratio * point[self.axis]
                  for axis, ratio in zip(self.transverse, self.ratios, strict=True)),
                self.sign * point[self.axis])

    def world(self, point):
        coordinate = self.sign * point[2]
        result = [0, 0, 0]
        result[self.axis] = coordinate
        for index, (axis, ratio) in enumerate(zip(self.transverse, self.ratios, strict=True)):
            result[axis] = point[index] + ratio * coordinate
        return result

    def boxes(self, mesh, work):
        lo, hi = mesh["lower"], mesh["upper"]
        depth_lo, depth_hi = (lo[:, self.axis], hi[:, self.axis]) if self.sign > 0 else (
            -hi[:, self.axis], -lo[:, self.axis])
        lower = np.empty((len(lo), 2), dtype=np.float64)
        upper = np.empty_like(lower)
        work.projected_bytes += lower.nbytes + upper.nbytes
        if self.sign < 0:
            work.projected_bytes += depth_lo.nbytes + depth_hi.nbytes
        # Bound scratch for a round-out product stack, extremes and mask or
        # retained-index arrays. Fraction storage is counted separately by rows.
        work.scratch_bytes_bound = max(work.scratch_bytes_bound, len(lo) * 128)
        with np.errstate(over="raise", invalid="raise"):
            for i, (axis, exact_ratio) in enumerate(zip(self.transverse, self.ratios, strict=True)):
                if not exact_ratio:
                    lower[:, i], upper[:, i] = lo[:, axis], hi[:, axis]
                    continue
                ratio = float(exact_ratio)
                coefficients = nextafter(ratio, -inf), nextafter(ratio, inf)
                products = np.array([edge * value for edge in (lo[:, self.axis], hi[:, self.axis])
                                     for value in coefficients])
                product_low = np.nextafter(products.min(axis=0), -np.inf)
                product_high = np.nextafter(products.max(axis=0), np.inf)
                lower[:, i] = np.nextafter(lo[:, axis] - product_high, -np.inf)
                upper[:, i] = np.nextafter(hi[:, axis] - product_low, np.inf)
        return lower, upper, depth_lo, depth_hi


def _clip_depth(points, bound, sign, work):
    """Clip in affine ray depth, retaining the exact blocking world locus."""
    if not points:
        return []
    work.consume(1 + len(points), "occlusion_finite_depth")
    clipped = []
    previous = points[-1]
    previous_value = sign * (previous[2] - bound)
    for point in points:
        value = sign * (point[2] - bound)
        if (value >= 0) != (previous_value >= 0):
            clipped.append(exact.add(previous, exact.mul(exact.sub(point, previous),
                                                        previous_value / (previous_value - value))))
        if value >= 0:
            clipped.append(point)
        previous, previous_value = point, value
    return list(dict.fromkeys(clipped))


def _weights(triangle, point, determinant):
    a, b, c = triangle
    return (exact.orient(b, c, point, _XY) / determinant,
            exact.orient(c, a, point, _XY) / determinant,
            exact.orient(a, b, point, _XY) / determinant)


def _depth(triangle, weights):
    return sum(vertex[2] * weight for vertex, weight in zip(triangle, weights, strict=True))


def _known_seam(subject, target_ids, blocker_id, blocker_ids, blocker, weights, gaps):
    # Equal depth at an actual shared source locus is a triangulation seam.
    # The 3D blocker triangle must be well-defined; projection may be edge-on.
    if subject != blocker_id or any(gaps) or not any(exact.normal(blocker)):
        return False
    shared = set(target_ids).intersection(blocker_ids)
    if len(shared) == 2:
        u, v = shared
        # A paired oriented halfedge is the actual adjacent sheet, not a
        # duplicate or inconsistently wound face that merely reuses IDs.
        if (target_ids[(target_ids.index(u) + 1) % 3] == v) == (
                blocker_ids[(blocker_ids.index(u) + 1) % 3] == v):
            return False
    if not 0 < len(shared) < 3:
        return False
    return all(all(not weight or vertex in shared for vertex, weight in zip(target_ids, row, strict=True))
               for row in weights)


def _witness(view, surfaces, subject, target_row, blocker_id, blocker_row, points,
             gaps, target, determinant, blocker, metres, reason, *, interior=False):
    index = max(range(len(gaps)), key=gaps.__getitem__)
    point, gap = points[index], gaps[index]
    if interior:
        center = tuple(sum(row[k] for row in points) / len(points) for k in range(3))
        center_gap = center[2] - _depth(target, _weights(target, center, determinant))
        if center_gap > view.epsilon:
            point, gap = center, center_gap
        else:
            # Strictly inside the screen intersection and strictly in front.
            fraction = (gap - view.epsilon) / (2 * (gap - center_gap))
            point = exact.add(point, exact.mul(exact.sub(center, point), fraction))
            gap = point[2] - _depth(target, _weights(target, point, determinant))
    barycentric = _weights(target, point, determinant)
    blocker_det = exact.orient(*blocker, _XY)
    blocker_barycentric = _weights(blocker, point, blocker_det) if blocker_det else ()
    skin = point[0], point[1], point[2] - gap
    _check_bits((*point, *skin, *barycentric, *blocker_barycentric, gap))
    return {"reason": reason, "target": contact._key(subject, surfaces[subject], target_row),
            "blocker": contact._key(blocker_id, surfaces[blocker_id], blocker_row),
            "target_barycentric_exact": [str(x) for x in barycentric],
            "blocker_barycentric_exact": [str(x) for x in blocker_barycentric],
            "target_world": [float(x) for x in view.world(skin)],
            "blocker_world": [float(x) for x in view.world(point)],
            "blocker_in_front_mm_along_registered_ray": float(gap / view.step) * metres * 1000,
            "positive_area_overlap": interior}


def check(snapshot, subject, changed, *, origin, direction, reach, tolerance, metres, guard):
    """Prove first-layer coverage on all triangles incident to moved vertices at one endpoint.

    The plane through the registered origin is translated parallel to itself for
    every screen location. The finite ray depth and the original absolute
    deadline apply throughout. This is an endpoint proof, with no sweep or
    renderer/material claim. The candidate blocker need only be a surface in
    front of the changed face, not the globally nearest blocker.
    """
    started = perf_counter_ns()
    work = _Work()
    world = None
    target_count = 0
    total = 0
    blockers = {}
    coverage = {"view": "finite_parallel_registered_direction",
                "geometry": "current_evaluated_native_triangles_including_same_mesh_and_instances",
                "depth_tolerance_mm": tolerance * metres * 1000,
                "scope": "whole_closed_projection_of_every_face_incident_to_a_moved_native_vertex",
                "not_covered": ["continuous_motion", "other_poses", "other_view_directions", "shader_displacement"]}

    def result(status, reason=None, witness=None, incomplete_reason=None):
        if world is not None:
            work.exact_vertices = len(world.cache)
        return {"status": status, "reason": reason, "coverage": {
                    **coverage, "changed_faces": target_count, "evaluated_triangles": total},
                "witness": witness, "confirmed_blockers": blockers, "incomplete_reason": incomplete_reason,
                "work": work.receipt(), "wall_ns": perf_counter_ns() - started}

    guard()
    surfaces = snapshot.get("meshes", {})
    if snapshot.get("issues") or snapshot.get("local_refine_capture_unknown") or subject not in surfaces:
        return result("unknown", "occlusion_evaluated_native_surface_coverage_incomplete")
    mesh = surfaces[subject]
    if getattr(changed, "dtype", None) != np.dtype(np.bool_) or changed.shape != (len(mesh["points"]),):
        return result("unknown", "occlusion_native_moved_support_identity_unverified")
    target_rows = np.flatnonzero(changed[mesh["triangles"]].any(axis=1))
    target_count = len(target_rows)
    total = sum(len(surface["triangles"]) for surface in surfaces.values())
    if not target_count:
        return result("unknown", "occlusion_changed_face_support_empty")
    if target_count * total > MAX_BOX_ROWS:
        return result("unknown", "occlusion_broad_phase_work_limit")

    try:
        view = _View(origin, direction, reach, tolerance)
        slab_low, slab_high = nextafter(float(view.low), -inf), nextafter(float(view.high), inf)
        epsilon_up = nextafter(float(view.epsilon), inf)
        boxes = {}
        for identity, surface in surfaces.items():
            guard()
            boxes[identity] = view.boxes(surface, work)
        world = contact._World(surfaces)
        unknown = None

        def projected(identity, row):
            try:
                return tuple(view.project(p) for p in world.triangle(identity, row))
            except ValueError as error:
                raise _Unknown("occlusion_native_exact_coordinates_unavailable") from error

        for target_row in target_rows:
            guard()
            lo, hi, near_lo, _ = boxes[subject]
            target = projected(subject, target_row)
            determinant = exact.orient(*target, _XY)
            if not determinant or any(not view.low <= p[2] <= view.high for p in target):
                if unknown is None:
                    reason = "occlusion_changed_face_edge_on" if not determinant else "occlusion_changed_face_outside_ray_range"
                    unknown = {"reason": reason, "target": contact._key(subject, mesh, target_row)}
                work.unknown_faces += 1
                continue
            target_ids = mesh["triangles"][target_row].tolist()
            face_unknown = face_blocked = False
            near_depth = nextafter(near_lo[target_row] - epsilon_up, -inf)
            for blocker_id, (a, b, depth_lo, depth_hi) in boxes.items():
                guard()
                work.box_rows += len(a)
                keep = (depth_hi >= max(slab_low, near_depth)) & (depth_lo <= slab_high)
                for axis in _XY:
                    keep &= (a[:, axis] <= hi[target_row, axis]) & (b[:, axis] >= lo[target_row, axis])
                if blocker_id == subject:
                    keep[target_row] = False
                rows = np.flatnonzero(keep)
                for index, blocker_row in enumerate(rows):
                    if not index % 16:
                        guard()
                    work.exact_pairs += 1
                    if work.exact_pairs > MAX_EXACT_PAIRS:
                        raise _Unknown("occlusion_exact_candidate_work_limit")
                    blocker = projected(blocker_id, blocker_row)
                    finite = _clip_depth(blocker, view.low, 1, work)
                    finite = _clip_depth(finite, view.high, -1, work)
                    overlap = exact.clip_coplanar(finite, target, _SCREEN_NORMAL, work)
                    if not overlap:
                        continue
                    for point in overlap:
                        _check_bits(point)
                    weights = [_weights(target, point, determinant) for point in overlap]
                    gaps = [point[2] - _depth(target, w) for point, w in zip(overlap, weights, strict=True)]
                    _check_bits(gaps)
                    if max(gaps) < -view.epsilon:
                        continue
                    screen = list(dict.fromkeys((x, y, 0) for x, y, _ in overlap))
                    positive_area = exact.dimension(screen) == "area"
                    other_ids = surfaces[blocker_id]["triangles"][blocker_row].tolist()
                    if not positive_area and _known_seam(subject, target_ids, blocker_id, other_ids,
                                                         blocker, weights, gaps):
                        continue
                    if positive_area and max(gaps) > view.epsilon:
                        reason = "occlusion_confirmed_changed_face_interior"
                        face_blocked = True
                        origin_kind = "same_object" if blocker_id == subject else "other_surface"
                        if origin_kind not in blockers:
                            blockers[origin_kind] = _witness(view, surfaces, subject, target_row, blocker_id,
                                blocker_row, overlap, gaps, target, determinant, blocker, metres, reason, interior=True)
                        continue
                    face_unknown = True
                    if unknown is None:
                        reason = ("occlusion_competing_depth_within_tolerance" if positive_area else
                                  "occlusion_competing_screen_boundary_or_edge_on")
                        unknown = _witness(view, surfaces, subject, target_row, blocker_id, blocker_row,
                                           overlap, gaps, target, determinant, blocker, metres, reason)
            if face_blocked:
                work.occluded_faces += 1
            elif face_unknown:
                work.unknown_faces += 1
            else:
                work.checked_faces += 1
        guard()
    except (_Unknown, ArithmeticError) as error:
        reason = str(error) if isinstance(error, _Unknown) else "occlusion_arithmetic_or_projection_bounds_unavailable"
        if blockers:
            witness = blockers.get("other_surface", next(iter(blockers.values())))
            return result("occluded", witness["reason"], witness, incomplete_reason=reason)
        return result("unknown", reason, unknown if world is not None else None, incomplete_reason=reason)
    if blockers:
        witness = blockers.get("other_surface", next(iter(blockers.values())))
        return result("occluded", witness["reason"], witness)
    return result("clear") if unknown is None else result("unknown", unknown["reason"], unknown)
