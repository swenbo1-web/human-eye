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


class _Allowance:
    """One set of the existing work caps across the optional support checks."""

    def __init__(self):
        self.box_rows = self.exact_pairs = self.clip_units = 0


class _Work:
    def __init__(self, allowance):
        self.allowance = allowance
        self.box_rows = 0
        self.exact_pairs = 0
        self.clip_units = 0
        self.checked_faces = self.occluded_faces = self.unknown_faces = 0
        self.projected_bytes = 0
        self.scratch_bytes_bound = 0
        self.exact_vertices = 0
        self.prefilter = None

    def box(self, rows):
        self.box_rows += rows
        self.allowance.box_rows += rows

    def pair(self):
        if self.allowance.exact_pairs >= MAX_EXACT_PAIRS:
            raise _Unknown("occlusion_exact_candidate_work_limit")
        self.exact_pairs += 1
        self.allowance.exact_pairs += 1

    def consume(self, units, _stage):
        if self.allowance.clip_units + units > MAX_CLIP_WORK:
            raise _Unknown("occlusion_exact_clipping_work_limit")
        self.clip_units += units
        self.allowance.clip_units += units

    def receipt(self):
        packed_bytes = self.prefilter["projected_retained_bytes"] if self.prefilter is not None else 0
        return {"box_rows": self.box_rows, "exact_pairs": self.exact_pairs, "clip_units": self.clip_units,
                "cleared_faces": self.checked_faces, "occluded_faces": self.occluded_faces,
                "unknown_faces": self.unknown_faces, "retained_projection_array_bytes": self.projected_bytes,
                "temporary_array_bytes_upper_bound": self.projected_bytes + packed_bytes + self.scratch_bytes_bound,
                "cached_exact_native_vertices": self.exact_vertices,
                "box_rows_cap": MAX_BOX_ROWS, "exact_pairs_cap": MAX_EXACT_PAIRS,
                "clip_units_cap": MAX_CLIP_WORK, "rational_bits_cap": MAX_RATIONAL_BITS,
                **({"prefilter": self.prefilter} if self.prefilter is not None else {})}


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


def _pay_prefilter(work, field, count):
    if count > MAX_BOX_ROWS - work.allowance.box_rows:
        work.prefilter["status"] = "budget_limit"
        raise _Unknown("occlusion_broad_phase_work_limit")
    work.box(count)
    work.prefilter[field] += count


def _target_envelope_blockers(boxes, subject, target_rows, work, guard):
    """Keep original ordinals and every box touching the closed target envelope."""
    started = perf_counter_ns()
    stats = work.prefilter

    def scratch(bound):
        stats["extra_scratch_bytes_upper_bound"] = max(stats["extra_scratch_bytes_upper_bound"], bound)
        work.scratch_bytes_bound = max(work.scratch_bytes_bound, bound)

    try:
        guard()
        _pay_prefilter(work, "target_envelope_rows", 2 * len(target_rows))
        target_lo, target_hi, _, _ = boxes[subject]
        scratch(16 * len(target_rows) + 32)
        union_lo = target_lo[target_rows].min(axis=0)
        union_hi = target_hi[target_rows].max(axis=0)
        if not np.isfinite(union_lo).all() or not np.isfinite(union_hi).all():
            raise _Unknown("occlusion_arithmetic_or_projection_bounds_unavailable")
        packed, source_rows = {}, {}
        for identity, original in boxes.items():
            guard()
            lo, hi, _, _ = original
            _pay_prefilter(work, "scene_scan_rows", len(lo))
            scratch(8 * len(lo) + 32)
            outside = (lo[:, 0] > union_hi[0]) | (hi[:, 0] < union_lo[0])
            outside |= (lo[:, 1] > union_hi[1]) | (hi[:, 1] < union_lo[1])
            guard()
            # Prepay a conservative count and enumeration pass over the mask.
            _pay_prefilter(work, "ordinal_scan_rows", 2 * len(outside))
            rows = np.flatnonzero(~outside)
            stats["projected_retained_bytes"] += rows.nbytes
            guard()
            _pay_prefilter(work, "retained_pack_rows", len(rows))
            source_rows[identity] = rows
            packed[identity] = tuple(component[rows] for component in original)
            stats["projected_retained_bytes"] += sum(component.nbytes for component in packed[identity])
            stats["retained_triangles"] += len(rows)
            guard()
        bound = len(target_rows) * stats["retained_triangles"]
        stats["per_target_comparison_rows_upper_bound"] = bound
        if bound > MAX_BOX_ROWS - work.allowance.box_rows:
            stats["status"] = "budget_limit"
            raise _Unknown("occlusion_broad_phase_work_limit")
        stats["status"] = "applied"
        return packed, source_rows
    finally:
        stats["wall_ns"] = perf_counter_ns() - started


def check(snapshot, subject, changed, *, secondary_view=None, **kwargs):
    front = _check_one_view(snapshot,subject,changed,**kwargs)
    if secondary_view is None or front["status"] != "clear":
        return front
    second = _check_one_view(snapshot,subject,changed,**{**kwargs,**secondary_view})
    if second["status"] == "clear":
        return {**front,"secondary_view":second}
    return {**second,"front_view":front,"failed_registered_view":"oblique"}


def _check_one_view(snapshot, subject, changed, *, origin, direction, reach, tolerance, metres, guard,
                    allowance=None, prefilter=False, _collect=False, _registered_row=None, surface_rows=None):
    """Prove first-layer coverage on all triangles incident to moved vertices at one endpoint.

    The plane through the registered origin is translated parallel to itself for
    every screen location. The finite ray depth and the original absolute
    deadline apply throughout. This is an endpoint proof, with no sweep or
    renderer/material claim. The candidate blocker need only be a surface in
    front of the changed face, not the globally nearest blocker.
    """
    started = perf_counter_ns()
    allowance = _Allowance() if allowance is None else allowance
    work = _Work(allowance)
    world = None
    relations = []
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
                "work": work.receipt(), "wall_ns": perf_counter_ns() - started,
                **({"_relations": relations} if _collect else {})}

    def record_pair(target_row, blocker_id, blocker_row, reason):
        if not _collect:
            return
        if len(relations) >= contact.MAX_EXAMPLES:
            raise _Unknown("occlusion_competing_face_enumeration_limit")
        relations.append((int(target_row), blocker_id, int(blocker_row), reason))

    guard()
    surfaces = snapshot.get("meshes", {})
    if snapshot.get("issues") or snapshot.get("local_refine_capture_unknown") or subject not in surfaces:
        return result("unknown", "occlusion_evaluated_native_surface_coverage_incomplete")
    mesh = surfaces[subject]
    if getattr(changed, "dtype", None) != np.dtype(np.bool_) or changed.shape != (len(mesh["points"]),):
        return result("unknown", "occlusion_native_moved_support_identity_unverified")
    targets = changed[mesh["triangles"]].any(axis=1)
    if surface_rows is not None:
        if (np.any(changed) or not surface_rows or any(type(row) is not int or not 0 <= row < len(targets)
                                                       for row in surface_rows)):
            return result("unknown", "occlusion_registered_surface_rows_unverified")
        targets[surface_rows] = True
        coverage["scope"] = "whole_closed_projection_of_registered_surface_triangles"
    if _registered_row is not None:
        if type(_registered_row) is not int or not 0 <= _registered_row < len(targets):
            return result("unknown", "occlusion_registered_face_identity_unverified")
        targets[_registered_row] = True
    target_rows = np.flatnonzero(targets)
    target_count = len(target_rows)
    total = sum(len(surface["triangles"]) for surface in surfaces.values())
    if not target_count:
        return result("unknown", "occlusion_changed_face_support_empty")
    gross = target_count * total
    remaining = MAX_BOX_ROWS - allowance.box_rows
    if gross > remaining:
        if not prefilter:
            return result("unknown", "occlusion_broad_phase_work_limit")
        minimum = 2 * target_count + 3 * total
        work.prefilter = {"status": "started", "gross_box_rows": gross, "box_rows_available_at_start": remaining,
                          "setup_rows_lower_bound": minimum, "target_envelope_rows": 0, "scene_scan_rows": 0,
                          "ordinal_scan_rows": 0, "retained_pack_rows": 0, "retained_triangles": 0,
                          "per_target_comparison_rows": 0, "per_target_comparison_rows_upper_bound": None,
                          "projected_retained_bytes": 0, "extra_scratch_bytes_upper_bound": 0, "wall_ns": 0}
        if minimum > remaining:
            work.prefilter["status"] = "budget_limit"
            return result("unknown", "occlusion_broad_phase_work_limit")

    try:
        view = _View(origin, direction, reach, tolerance)
        slab_low, slab_high = nextafter(float(view.low), -inf), nextafter(float(view.high), inf)
        epsilon_up = nextafter(float(view.epsilon), inf)
        boxes = {}
        for identity, surface in surfaces.items():
            guard()
            boxes[identity] = view.boxes(surface, work)
        blocker_boxes, original_rows = boxes, None
        if work.prefilter is not None:
            blocker_boxes, original_rows = _target_envelope_blockers(boxes, subject, target_rows, work, guard)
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
                if _collect:
                    raise _Unknown("occlusion_target_face_cannot_be_enumerated")
                work.unknown_faces += 1
                continue
            target_ids = mesh["triangles"][target_row].tolist()
            face_unknown = face_blocked = False
            near_depth = nextafter(near_lo[target_row] - epsilon_up, -inf)
            for blocker_id, (a, b, depth_lo, depth_hi) in blocker_boxes.items():
                guard()
                if original_rows is None:
                    work.box(len(a))
                    source_rows = None
                else:
                    _pay_prefilter(work, "per_target_comparison_rows", len(a))
                    source_rows = original_rows[blocker_id]
                keep = (depth_hi >= max(slab_low, near_depth)) & (depth_lo <= slab_high)
                for axis in _XY:
                    keep &= (a[:, axis] <= hi[target_row, axis]) & (b[:, axis] >= lo[target_row, axis])
                if blocker_id == subject:
                    if source_rows is None:
                        keep[target_row] = False
                    else:
                        keep &= source_rows != target_row
                rows = np.flatnonzero(keep)
                for index, blocker_row in enumerate(rows):
                    if source_rows is not None:
                        blocker_row = source_rows[blocker_row]
                    if not index % 16:
                        guard()
                    work.pair()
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
                        record_pair(target_row, blocker_id, blocker_row, reason)
                        face_blocked = True
                        origin_kind = "same_object" if blocker_id == subject else "other_surface"
                        if origin_kind not in blockers:
                            blockers[origin_kind] = _witness(view, surfaces, subject, target_row, blocker_id,
                                blocker_row, overlap, gaps, target, determinant, blocker, metres, reason, interior=True)
                        continue
                    face_unknown = True
                    reason = ("occlusion_competing_depth_within_tolerance" if positive_area else
                              "occlusion_competing_screen_boundary_or_edge_on")
                    record_pair(target_row, blocker_id, blocker_row, reason)
                    if unknown is None:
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


def _forecast_snapshot(snapshot, subject, points):
    mesh = snapshot["meshes"][subject]
    proposed = contact._geometry(np.asarray(points, dtype=np.float64), mesh["matrix"],
                                 mesh["triangles"], mesh["loops"], mesh["polygons"])
    return {**snapshot, "meshes": {**snapshot["meshes"], subject: proposed}}


def visible_plan(snapshot, subject, forecast_points, *, writable, hard, registered_row,
                 origin, direction, reach, tolerance, metres, guard, allowance=None, prefilter=False):
    """Hold complete conflicting faces only at an already registered hard edge.

    This is a geometric proposal, not authorization. The caller binds and
    validates the proposal against its owning edit scope and later verifies the
    actual Blender endpoint. All optional checks share the existing work caps.
    """
    allowance = _Allowance() if allowance is None else allowance
    began = perf_counter_ns()
    mesh = snapshot.get("meshes", {}).get(subject) if snapshot is not None else None

    def make(status, reason=None, **fields):
        return ({"status": status, "reason": reason, "wall_ns": perf_counter_ns() - began,
                 "work": dict(vars(allowance)), **fields}, None, allowance)

    guard()
    if mesh is None:
        return make("unavailable", "visible_support_native_scene_unverified")
    points = mesh["points"]
    if (not isinstance(forecast_points, np.ndarray) or forecast_points.shape != points.shape
            or not np.isfinite(forecast_points).all()
            or not np.array_equal(forecast_points, forecast_points.astype(np.float32).astype(np.float64))
            or not isinstance(writable, np.ndarray) or writable.dtype != np.bool_
            or writable.shape != (len(points),) or not hard
            or any(m.dtype != np.bool_ or m.shape != writable.shape or np.any(m & writable)
                   for m in hard.values())):
        return make("unavailable", "visible_support_exact_native_forecast_or_permissions_unverified")
    faces = mesh["triangles"]
    if type(registered_row) is not int or not 0 <= registered_row < len(faces):
        return make("unavailable", "visible_support_registered_face_unverified")
    moved = np.any(forecast_points != points, axis=1)
    if not np.any(moved) or np.any(moved & ~writable):
        return make("unavailable", "visible_support_motion_outside_original_permission_or_empty")
    options = dict(origin=origin, direction=direction, reach=reach, tolerance=tolerance,
                   metres=metres, guard=guard, allowance=allowance, _registered_row=registered_row,
                   prefilter=prefilter)
    initial = check(snapshot, subject, moved, _collect=True, **options)
    pairs = initial.pop("_relations")
    if initial["status"] == "clear":
        return make("unneeded", "visible_support_current_endpoint_already_clear", before=initial)
    if initial.get("incomplete_reason") or not pairs:
        return make("unavailable", "visible_support_initial_enumeration_incomplete", before=initial)

    conflicts = {}
    protected_world = contact._World({subject: mesh})

    def admit(rows):
        for target, blocker_id, blocker, reason in rows:
            if target == registered_row:
                return "visible_support_registered_center_not_clear"
            if blocker_id != subject:
                return "visible_support_independent_foreground"
            verts = faces[blocker]
            if len(set(verts.tolist())) != 3:
                return "visible_support_degenerate_protected_competitor"
            try:
                if not any(exact.normal(protected_world.triangle(subject, blocker))):
                    return "visible_support_degenerate_protected_competitor"
            except ValueError:
                return "visible_support_protected_competitor_native_geometry_unverified"
            # Require a native edge in one trusted hard region. Mesh identity,
            # colour and nearby coordinates alone cannot establish permission.
            regions = [name for name, mask in hard.items() if np.count_nonzero(mask[verts]) >= 2]
            if len(regions) != 1 or np.any(writable[verts]) or np.any(moved[verts]):
                return "visible_support_competitor_not_registered_static_protection"
            conflicts.setdefault((target, blocker, reason), regions[0])
        return None

    reason = admit(pairs)
    if reason:
        return make("unavailable", reason, before=initial)
    try:
        ordinary = _forecast_snapshot(snapshot, subject, forecast_points)
    except (ArithmeticError, ValueError):
        return make("unavailable", "visible_support_exact_forecast_unverified", before=initial)
    endpoint = check(ordinary, subject, moved, _collect=True, **options)
    end_pairs = endpoint.pop("_relations")
    if endpoint.get("incomplete_reason") or (endpoint["status"] != "clear" and not end_pairs):
        return make("unavailable", "visible_support_forecast_enumeration_incomplete", before=initial,
                    ordinary_forecast=endpoint)
    guard()
    reason = admit(end_pairs)
    if reason:
        return make("unavailable", reason, before=initial, ordinary_forecast=endpoint)
    frozen_rows = sorted({row for a, b, _ in conflicts for row in (a, b)})
    fixed = np.unique(faces[frozen_rows])
    if np.any(np.isin(faces[registered_row], fixed)):
        return make("unavailable", "visible_support_would_freeze_registered_center", before=initial)
    reduced = forecast_points.copy()
    reduced[fixed] = points[fixed]
    kept = np.any(reduced != points, axis=1)
    if not np.any(kept) or np.array_equal(kept, moved):
        return make("unavailable", "visible_support_no_strict_nonzero_subset", before=initial)
    result_faces = kept[faces].any(axis=1)
    result_faces[registered_row] = True
    if np.any(result_faces[frozen_rows]):
        return make("unavailable", "visible_support_frozen_native_face_still_moves", before=initial)
    # Each retained row was already checked at exactly this before
    # endpoint and is outside every enumerated competing pair. There is
    # no geometry or origin change between this proof and that scan.
    before = {**initial, "status": "clear", "reason": None, "witness": None, "confirmed_blockers": {},
              "coverage": {**initial["coverage"], "changed_faces": int(result_faces.sum())},
              "proof": "subset_of_complete_original_endpoint_enumeration",
              "work": {**initial["work"], "cleared_faces": int(result_faces.sum()),
                       "unknown_faces": 0, "occluded_faces": 0,
                       "source_enumeration_faces": initial["coverage"]["changed_faces"]}}
    guard()
    try:
        masked = _forecast_snapshot(snapshot, subject, reduced)
    except (ArithmeticError, ValueError):
        return make("unavailable", "visible_support_exact_forecast_unverified", before=initial)
    forecast = check(masked, subject, kept, **options)
    if forecast["status"] != "clear":
        return make("unavailable", "visible_support_residual_face_visibility_unverified", before=before,
                    forecast=forecast)
    frozen_pairs = [{"target_row": a, "blocker_row": b, "reason": reason, "protected_region": label}
                    for (a, b, reason), label in sorted(conflicts.items())]
    receipt, _, _ = make("qualified", before=before, forecast=forecast,
                         original_forecast_status=endpoint["status"], frozen_pairs=frozen_pairs,
                         fixed_face_rows=frozen_rows, fixed_vertices=fixed.tolist(),
                         suppressed_vertices=np.flatnonzero(moved & ~kept).tolist(),
                         retained_vertex_count=int(kept.sum()))
    return receipt, reduced, allowance
