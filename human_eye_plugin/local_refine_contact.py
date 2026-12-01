"""Endpoint contact and orientation checks for the actual evaluated scene meshes.

Pruning uses outward bounds on the exact dyadic Blender affine transform.
Admitted pairs reuse the product's exact closed triangle intersection and
legal shared-simplex predicates. The check is evaluated-view and endpoint
specific. It does not estimate solid penetration depth or certify swept paths.
"""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
import time

import numpy as np

from . import _surface_geometry_032 as exact

MAX_OBJECTS = 256
MAX_VERTICES = 500_000
MAX_TRIANGLES = 750_000
MAX_BOX_ROWS = 30_000_000
MAX_CANDIDATES = 12_000
MAX_COORDINATE_BITS = 512
MAX_EXAMPLES = 24
NON_SURFACES = frozenset({"EMPTY", "CAMERA", "LIGHT", "LIGHT_PROBE", "ARMATURE", "LATTICE", "SPEAKER"})
MESH_CONVERTIBLE = frozenset({"MESH", "CURVE", "SURFACE", "FONT", "META"})
EXTRA = frozenset({"transverse_crossing", "coplanar_overlap", "boundary_contact"})
PENETRATION = frozenset({"transverse_crossing", "coplanar_overlap"})


class _Budget:
    """Keep fractional clipping bounded separately from broad phase work."""

    def __init__(self):
        self.work = 0

    def consume(self, units, _stage):
        self.work += units
        if self.work > 200_000:
            raise ValueError("contact_exact_work_limit")


def _rows(items, prop, width, dtype):
    array = np.empty((len(items), width), dtype=dtype)
    items.foreach_get(prop, array.ravel())
    return array


def _boxes(points, matrix, triangles):
    # Blender supplies binary32 coordinates and affine coefficients. Their
    # products are exact binary64, or enclose them too if arrays are supplied
    # by a test/replay or a later host exposes a wider representation.
    with np.errstate(over="raise", invalid="raise"):
        lo = np.broadcast_to(matrix[:3, 3], points.shape).copy()
        hi = lo.copy()
        for axis in range(3):
            term = points[:, axis:axis + 1] * matrix[:3, axis]
            lo = np.nextafter(lo + np.nextafter(term, -np.inf), -np.inf)
            hi = np.nextafter(hi + np.nextafter(term, np.inf), np.inf)
        return lo[triangles].min(axis=1), hi[triangles].max(axis=1)


def _geometry(points, matrix, triangles, loops, polygons):
    if (points.ndim != 2 or points.shape[1] != 3 or matrix.shape != (4, 4)
            or not np.isfinite(points).all() or not np.isfinite(matrix).all()
            or not np.array_equal(matrix[3], (0, 0, 0, 1))
            or triangles.ndim != 2 or triangles.shape[1] != 3 or loops.shape != triangles.shape
            or polygons.shape != (len(triangles),) or np.any(triangles < 0)
            or np.any(triangles >= len(points))):
        raise ValueError("contact_invalid_evaluated_mesh")
    lower, upper = _boxes(points, matrix, triangles)
    return {"points": points, "matrix": matrix, "triangles": triangles, "loops": loops, "polygons": polygons,
            "lower": lower, "upper": upper}


def snapshot(depsgraph):
    """Detach actual evaluated triangles, including separate mesh instances."""
    began = time.perf_counter_ns()
    meshes, issues, non_surfaces = {}, [], Counter()
    vertices = triangles = instances = 0
    for occurrence in depsgraph.object_instances:
        obj = occurrence.object
        identity = ("object", obj.original.name_full)
        if occurrence.is_instance:
            parent = occurrence.parent
            identity = ("instance", obj.original.name_full, parent.original.name_full if parent else "",
                        *(int(i) for i in occurrence.persistent_id))
        if obj.type in NON_SURFACES:
            non_surfaces[obj.type] += 1
            continue
        instances += 1
        if instances > MAX_OBJECTS:
            issues.append({"reason": "contact_object_limit", "object": identity})
            break
        if obj.type not in MESH_CONVERTIBLE:
            issues.append({"reason": "contact_unsupported_geometry", "type": obj.type, "object": identity})
            continue
        if identity in meshes:
            issues.append({"reason": "contact_ambiguous_evaluated_instance", "object": identity})
            continue
        temporary = obj.type != "MESH"
        mesh = None
        try:
            mesh = obj.to_mesh() if temporary else obj.data
            if mesh is None:
                raise ValueError("contact_evaluated_mesh_unavailable")
            vertices += len(mesh.vertices)
            if vertices > MAX_VERTICES:
                issues.append({"reason": "contact_vertex_limit", "object": identity})
                break
            mesh.calc_loop_triangles()
            triangles += len(mesh.loop_triangles)
            if triangles > MAX_TRIANGLES:
                issues.append({"reason": "contact_triangle_limit", "object": identity})
                break
            points = _rows(mesh.vertices, "co", 3, np.float32).astype(np.float64)
            faces = _rows(mesh.loop_triangles, "vertices", 3, np.int32)
            loops = _rows(mesh.loop_triangles, "loops", 3, np.int32)
            polygons = _rows(mesh.loop_triangles, "polygon_index", 1, np.int32)[:, 0]
            meshes[identity] = _geometry(points, np.array(occurrence.matrix_world, dtype=np.float64), faces, loops, polygons)
        except (AttributeError, RuntimeError, ValueError, FloatingPointError) as error:
            issues.append({"reason": "contact_evaluated_mesh_unavailable", "object": identity, "error": str(error)})
        finally:
            if temporary and mesh is not None:
                obj.to_mesh_clear()
    return {"meshes": meshes, "issues": issues, "mode": depsgraph.mode, "ignored_non_surfaces": dict(non_surfaces),
            "vertex_count": vertices, "triangle_count": triangles, "wall_ns": time.perf_counter_ns() - began}


class _World:
    """Convert only the admitted source vertices to exact world coordinates."""

    def __init__(self, meshes):
        self.meshes = meshes
        self.matrices = {}
        self.cache = {}

    def triangle(self, identity, row):
        mesh = self.meshes[identity]
        if identity not in self.matrices:
            self.matrices[identity] = [tuple(map(Fraction, xyz)) for xyz in mesh["matrix"][:3]]
        matrix = self.matrices[identity]
        points = []
        for native_id in mesh["triangles"][row].tolist():
            key = identity, native_id
            if key not in self.cache:
                point = tuple(map(Fraction, mesh["points"][native_id]))
                world = tuple(sum(m[i] * point[i] for i in range(3)) + m[3] for m in matrix)
                if any(max(abs(x.numerator).bit_length(), x.denominator.bit_length()) > MAX_COORDINATE_BITS for x in world):
                    raise ValueError("contact_exact_coordinate_limit")
                self.cache[key] = world
            points.append(self.cache[key])
        return tuple(points)


def _key(identity, mesh, row):
    return {"object": identity, "triangle": int(row), "polygon": int(mesh["polygons"][row]),
            "loops": mesh["loops"][row].tolist(), "vertices": mesh["triangles"][row].tolist()}


def _overlaps(low, high, other_low, other_high):
    return (np.all(low <= other_high, axis=1) & np.all(other_low <= high, axis=1))


def _orientation(before, after, mesh, subject, changed):
    fail, unknown = [], []
    for row in changed:
        native = _key(subject, mesh, row)
        try:
            initial = exact.normal(before.triangle(subject, row))
            final = exact.normal(after.triangle(subject, row))
            if not any(initial):
                unknown.append({"face": native, "reason": "baseline_degenerate"})
            elif not any(final):
                fail.append({"face": native, "reason": "collapsed"})
            elif exact.dot(initial, final) <= 0:
                fail.append({"face": native, "reason": "orthogonal_or_reversed_face_orientation"})
        except ValueError as error:
            unknown.append({"face": native, "reason": str(error)})
    return {"status": "fail" if fail else "unknown" if unknown else "pass", "checked": len(changed),
            "fail_count": len(fail), "unknown_count": len(unknown),
            "failed": fail[:MAX_EXAMPLES], "unknown": unknown[:MAX_EXAMPLES]}


def _relation(world, first, second, details, shared, budget):
    a, b = world.triangle(*first), world.triangle(*second)
    if not any(exact.normal(a)) or not any(exact.normal(b)):
        return "unknown", (), "degenerate_triangle_needs_contact_classification"
    witness = exact.intersection(a, b, budget)
    if not witness:
        return "empty", (), None
    if shared and exact.legal_simplex(witness, shared, dict(zip(details[0]["vertices"], a, strict=True))):
        return "legal_shared_simplex", (), None
    return exact.relation(witness, a, b), witness, None


def _witness_xyz(points):
    return [[str(component) for component in point] for point in points]


def _record_example(examples, category, details, old, current):
    if len(examples[category]) < MAX_EXAMPLES:
        examples[category].append({"triangles": details, "before": old[0], "after": current[0],
                                   "before_exact_world_source_units": _witness_xyz(old[1]),
                                   "after_exact_world_source_units": _witness_xyz(current[1]),
                                   "reason": old[2] or current[2]})


def _examine(before, after, subject, changed, work):
    base, current = before.meshes, after.meshes
    old_skin, skin = base[subject], current[subject]
    changed_set = set(changed)
    total = sum(len(mesh["triangles"]) for mesh in current.values())
    domain = len(changed) * (total - 1) - len(changed) * (len(changed) - 1) // 2
    summary = {"status": "unknown", "eligible_pairs": domain, "all_evaluated_triangles": total,
               "box_rows": 0, "narrow_pairs": 0, "new_penetration_count": 0, "new_boundary_touch_count": 0,
               "retained_contact_count": 0, "removed_contact_count": 0, "unknown_pair_count": 0,
               "pair_classes_before": {}, "pair_classes_after": {}, "examples": {}}
    if not changed:
        return {**summary, "status": "pass", "completed": True, "aabb_excluded_pairs": 0}
    a_lo, a_hi = old_skin["lower"][changed], old_skin["upper"][changed]
    b_lo, b_hi = skin["lower"][changed], skin["upper"][changed]
    # The endpoint union of all changed faces gives a first conservative
    # per-object admission mask. Inclusive per-triangle comparisons follow.
    relevant = {}
    for identity, mesh in current.items():
        previous = base[identity]
        test_old = _overlaps(a_lo.min(axis=0), a_hi.max(axis=0), previous["lower"], previous["upper"])
        test_new = _overlaps(b_lo.min(axis=0), b_hi.max(axis=0), mesh["lower"], mesh["upper"])
        indices = np.flatnonzero(test_old | test_new)
        if len(indices):
            relevant[identity] = (indices, previous["lower"][indices], previous["upper"][indices],
                                  mesh["lower"][indices], mesh["upper"][indices])
    box_rows = len(changed) * sum(len(item[0]) for item in relevant.values())
    summary.update(box_rows=box_rows, domain_triangles_after_roi=sum(len(a[0]) for a in relevant.values()))
    if box_rows > MAX_BOX_ROWS:
        return {**summary, "reason": "contact_box_work_limit", "completed": False}
    counts, old_classes, new_classes = Counter(), Counter(), Counter()
    examples = {key: [] for key in ("new_penetration", "new_boundary_touch", "retained_contact", "removed_contact", "unknown_pair")}
    completed, stop_reason = True, None
    try:
        for position, row in enumerate(changed):
            for identity, (indices, old_lo, old_hi, low, high) in relevant.items():
                old_hits = _overlaps(a_lo[position], a_hi[position], old_lo, old_hi)
                new_hits = _overlaps(b_lo[position], b_hi[position], low, high)
                for k in np.flatnonzero(old_hits | new_hits):
                    other = int(indices[k])
                    if identity == subject and (row == other or other in changed_set and other < row):
                        continue
                    if counts["narrow"] >= MAX_CANDIDATES:
                        raise ValueError("contact_narrow_work_limit")
                    counts["narrow"] += 1
                    first, second = (subject, row), (identity, other)
                    details = (_key(subject, skin, row), _key(identity, current[identity], other))
                    shared = sorted(set(details[0]["vertices"]) & set(details[1]["vertices"])) if identity == subject else []
                    empty = ("empty", (), None)
                    old = _relation(before, first, second, details, shared, work) if old_hits[k] else empty
                    new = _relation(after, first, second, details, shared, work) if new_hits[k] else empty
                    old_classes[old[0]] += 1
                    new_classes[new[0]] += 1
                    if "unknown" in (old[0], new[0]):
                        category = "unknown_pair"
                    elif new[0] in PENETRATION and old[0] != new[0]:
                        category = "new_penetration"
                    elif new[0] == "boundary_contact" and old[0] not in EXTRA:
                        category = "new_boundary_touch"
                    elif new[0] in EXTRA and old[0] in EXTRA:
                        category = "retained_contact"
                    elif new[0] not in EXTRA and old[0] in EXTRA:
                        category = "removed_contact"
                    else:
                        continue
                    counts[category] += 1
                    _record_example(examples, category, details, old, new)
    except ValueError as error:
        completed, stop_reason = False, str(error)
    return {**summary, "status": "fail" if counts["new_penetration"] else
            "unknown" if not completed or counts["unknown_pair"] else "pass",
            "completed": completed, "reason": stop_reason, "narrow_pairs": counts["narrow"],
            "aabb_excluded_pairs": domain - counts["narrow"] if completed else None,
            **{key + "_count": counts[key] for key in examples},
            "pair_classes_before": dict(old_classes), "pair_classes_after": dict(new_classes),
            "exact_clipping_work": work.work, "examples": examples}


def verify(before, after, target_name):
    """Compare endpoints on one stable triangulation and a proven changed subject."""
    began = time.perf_counter_ns()
    base, current = before["meshes"], after["meshes"]
    subject = ("object", target_name)
    reasons = {"baseline": before["issues"], "candidate": after["issues"]}
    scope = {"evaluation": "active_evaluated_dependency_graph", "mode": after["mode"],
             "coverage": "all_changed_faces_vs_all_evaluated_endpoints_including_same_object_and_instances",
             "endpoint_only": True, "unit": "scene_world_source_units", "numeric_rule": "exact_dyadic_affine_zero_contact_tolerance",
             "candidate_rule": "new_strict_crossing_or_coplanar_area_blocks_boundary_touch_reported_separately",
             "not_covered": ["swept_motion", "other_poses_or_view_layers", "penetration_depth_of_retained_overlaps",
                             "non_geometric_and_shader_displacement"], "ignored_non_surfaces": after["ignored_non_surfaces"],
             "objects": len(current), "vertices": after["vertex_count"], "triangles": after["triangle_count"]}
    unknown = {"status": "unknown", "reason": None, "scope": scope,
               "flips": {"status": "unknown"}, "contacts": {"status": "unknown"}}
    if any(reasons.values()):
        return {**unknown, "reason": "contact_evaluated_surface_coverage_incomplete", "issues": reasons}
    if before["mode"] != after["mode"] or base.keys() != current.keys() or subject not in current:
        return {**unknown, "reason": "contact_evaluated_object_identity_changed"}
    for identity, mesh in current.items():
        previous = base[identity]
        if (previous["points"].shape != mesh["points"].shape
                or any(not np.array_equal(previous[key], mesh[key]) for key in ("triangles", "loops", "polygons", "matrix"))):
            return {**unknown, "reason": "contact_evaluated_topology_or_frame_changed", "object": identity}
        if identity != subject and not np.array_equal(previous["points"], mesh["points"]):
            return {**unknown, "reason": "contact_other_evaluated_surface_moved", "object": identity}
    skin = current[subject]
    moved = np.any(base[subject]["points"] != skin["points"], axis=1)
    changed = np.flatnonzero(moved[skin["triangles"]].any(axis=1)).tolist()
    old_world, new_world = _World(base), _World(current)
    flips = _orientation(old_world, new_world, skin, subject, changed)
    contacts = _examine(old_world, new_world, subject, changed, _Budget())
    statuses = {flips["status"], contacts["status"]}
    status = "fail" if "fail" in statuses else "unknown" if "unknown" in statuses else "pass"
    return {"status": status, "reason": None, "scope": scope, "changed_vertex_count": int(moved.sum()),
            "changed_face_count": len(changed), "changed_face_rows": changed,
            "flips": flips, "contacts": contacts, "wall_ns": time.perf_counter_ns() - began}
