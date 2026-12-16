"""Finite posed sleeve contact and a bounded separation dose for one vertex."""

from fractions import Fraction as Q
from itertools import product

import numpy as np

from . import _surface_geometry_032 as exact
from . import local_refine_contact as contact


_WEIGHT_TICKS = 1 << 24
_CONTACT_STATES = {"transverse_crossing", "numerically_marginal_intersection"}
_RELATION_COUNT_FIELDS = {"transverse_crossing": "crossing_pairs", "boundary_contact": "boundary_touch_pairs",
                          "coplanar_overlap": "coplanar_overlap_pairs",
                          "numerically_marginal_intersection": "marginal_intersection_pairs"}
_EDGES = ((0, 1), (1, 2), (2, 0))


def _qvector(point):
    return tuple(Q(float(value)) for value in point)


def _cell(point, error):
    encoded = np.asarray(point, dtype=np.float32)
    if not np.isfinite(encoded).all() or not np.array_equal(encoded.astype(np.float64), point):
        raise ValueError("cloth_position_is_not_native_binary32")
    lower = _qvector(np.nextafter(encoded, np.float32(-np.inf)))
    upper = _qvector(np.nextafter(encoded, np.float32(np.inf)))
    return tuple(((a + b) / 2 - e, (b + c) / 2 + e)
                 for a, b, c, e in zip(lower, _qvector(encoded), upper, error, strict=True))


def _add(a, b):
    return a[0] + b[0], a[1] + b[1]


def _sub(a, b):
    return a[0] - b[1], a[1] - b[0]


def _mul(a, b):
    corners = (a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1])
    return min(corners), max(corners)


def _dot(a, b):
    result = (Q(0), Q(0))
    for one, two in zip(a, b, strict=True):
        result = _add(result, _mul(one, two))
    return result


def _cross(a, b):
    return tuple(_sub(_mul(a[i], b[j]), _mul(a[j], b[i])) for i, j in ((1, 2), (2, 0), (0, 1)))


def _orient(a, b, c, d):
    sides = (tuple(_sub(end, start) for end, start in zip(row, a, strict=True)) for row in (b, c, d))
    p, q, r = sides
    return _dot(_cross(p, q), r)


def _sign(span):
    return 1 if span[0] > 0 else -1 if span[1] < 0 else 0


def _finite_proof(segment_face, target):
    for i, j in _EDGES:
        p, q = segment_face[i], segment_face[j]
        sides = [_orient(*target, end) for end in (p, q)]
        if _sign(sides[0]) * _sign(sides[1]) != -1:
            continue
        inside = [_orient(p, q, target[a], target[b]) for a, b in _EDGES]
        if _sign(inside[0]) and all(_sign(row) == _sign(inside[0]) for row in inside):
            return {"edge_corner_indices": [i, j],
                    "opposite_side_interval_signs": list(map(_sign, sides)),
                    "finite_interior_interval_signs": list(map(_sign, inside)),
                    "rounding_assumption": "independent closed binary32 rounding cells"}
    return None


def _face_cells(mesh, row, corner_ids, common_frame):
    mapping = mesh["triangles"][row]
    if not np.array_equal(mapping, corner_ids):
        raise ValueError("cloth_contact_native_face_changed")
    cells = [_cell(mesh["points"][index], (Q(0),) * 3) for index in mapping]
    if common_frame:
        return cells
    # An exact affine carries the same storage cell into a world enclosure.
    matrix = [_qvector(value) for value in mesh["matrix"][:3]]
    return [tuple(_add(_dot(cell, [(q, q) for q in row[:3]]), (row[3], row[3])) for row in matrix) for cell in cells]


def _complete_encoded(inspection):
    coverage = inspection["pair_coverage"]
    return (inspection["reason"] is None and coverage["unresolved_degenerate"] == 0
            and coverage["pruned_by_exact_boxes"] + coverage["evaluated"] == coverage["possible"])


def classify(sample, units_m, checkpoint=lambda _stage: None):
    """Keep exact encoded contact distinct from a strict finite-face certificate."""
    if not np.isfinite(units_m) or units_m <= 0.:
        return {"state": "unknown", "reason": "cloth_units_unverified", "certified_pairs": []}
    try:
        inspection = sample["inspection"]
        if not _complete_encoded(inspection):
            raise ValueError("cloth_encoded_contact_coverage_incomplete")
        meshes = sample["meshes"]
        common = np.array_equal(meshes["sleeve"]["matrix"], meshes["arm"]["matrix"])
        certificates, uncertain, boundary = [], [], []
        witnesses = inspection["witnesses"]
        for kind, field in _RELATION_COUNT_FIELDS.items():
            if sum(witness["relation"] == kind for witness in witnesses) != inspection[field]:
                raise ValueError("cloth_encoded_contact_witnesses_incomplete")
        for witness in witnesses:
            checkpoint("cloth_finite_boundary_classification")
            kind = witness["relation"]
            if kind == "positive_gap":
                continue
            pair = [witness[role]["triangle"] for role in ("sleeve", "arm")]
            if kind not in _CONTACT_STATES:
                boundary.append({"triangles": pair, "encoded_relation": kind})
                continue
            sleeve, arm = (_face_cells(meshes[role], witness[role]["triangle"], witness[role]["vertices"], common)
                           for role in ("sleeve", "arm"))
            for role, moving, target in (("sleeve", sleeve, arm), ("arm", arm, sleeve)):
                proof = _finite_proof(moving, target)
                if proof:
                    certificates.append({"triangles": pair, "encoded_relation": kind, "edge_owner": role, **proof})
                    break
            else:
                uncertain.append({"triangles": pair, "encoded_relation": kind,
                                  "reason": "rounding_cells_do_not_certify_finite_edge_crossing"})
        if certificates:
            state = "certified_crossing"
        elif uncertain:
            state = "encoded_contact_uncertain"
        elif boundary:
            state = "boundary_contact"
        else:
            state = "clear"
        return {"state": state, "certified_pairs": certificates, "uncertain_pairs": uncertain,
                "encoded_boundary_pairs": boundary, "encoded_clearance": inspection["clearance"]}
    except (OverflowError, ValueError) as exc:
        return {"state": "unknown", "reason": str(exc), "certified_pairs": []}


def _integer_pair(a, b):
    scale = max(q.denominator for corner in (*a, *b) for q in corner)
    return [tuple(tuple(int(q * scale) for q in point) for point in face) for face in (a, b)]


def _intersects(a, b, budget):
    one, two = _integer_pair(a, b)
    budget.consume(8, "cloth_exact_finite_pair")
    return bool(exact.intersection(one, two, budget))


def _axis_gap(axis, a_cells, b_cells):
    if not any(axis):
        return False
    vector = [(x, x) for x in axis]
    one, two = ([_dot(cell, vector) for cell in corners] for corners in (a_cells, b_cells))
    return max(span[1] for span in one) < min(span[0] for span in two) or max(span[1] for span in two) < min(span[0] for span in one)


def _separate(a, b, cells_a, cells_b, budget):
    n, m = exact.normal(a), exact.normal(b)
    if not any(n) or not any(m):
        raise ValueError("cloth_separation_degenerate_face")
    edges_a, edges_b = ([exact.sub(face[j], face[i]) for i, j in _EDGES] for face in (a, b))
    for axis in (n, m):
        budget.consume(1, "cloth_finite_separation_axis")
        if _axis_gap(axis, cells_a, cells_b):
            return True
    edges_axes = (exact.cross(x, y) for x, y in product(edges_a, edges_b))
    coplanar_axes = (exact.cross(normal, edge) for normal, edges in ((n, edges_a), (m, edges_b)) for edge in edges)
    for axes in (edges_axes, coplanar_axes):
        for axis in axes:
            budget.consume(1, "cloth_finite_separation_axis")
            if _axis_gap(axis, cells_a, cells_b):
                return True
    return False


def _swept_pairs(meshes, roles, vertex, peak, moved_error):
    arm, sleeve = (meshes[role] for role in ("arm", "sleeve"))
    arm_rows = np.asarray(roles["arm"], dtype=np.int64)
    arm_points = arm["points"][arm["triangles"][arm_rows]].astype(np.float32)
    arm_low = np.min(np.nextafter(arm_points, np.float32(-np.inf)), axis=1)
    arm_high = np.max(np.nextafter(arm_points, np.float32(np.inf)), axis=1)
    pairs = []
    for row in roles["sleeve"]:
        corners = sleeve["triangles"][row]
        if vertex not in corners:
            continue
        points = sleeve["points"][corners].astype(np.float32)
        endpoints = np.vstack([points, np.asarray(peak, dtype=np.float32)])
        low = np.min(np.nextafter(endpoints, np.float32(-np.inf)), axis=0).astype(np.float64)
        high = np.max(np.nextafter(endpoints, np.float32(np.inf)), axis=0).astype(np.float64)
        low = np.nextafter(low - moved_error, -np.inf)
        high = np.nextafter(high + moved_error, np.inf)
        matching = np.all((arm_high >= low) & (arm_low <= high), axis=1)
        pairs.extend((int(row), int(other)) for other in arm_rows[matching])
        if len(pairs) > exact.LIMITS["pair_tests"]:
            raise ValueError("cloth_separation_swept_pair_budget")
    return pairs


def _rounded_point(exact_point):
    nearest = np.asarray(list(map(float, exact_point)), dtype=np.float32)
    result = []
    for q, x in zip(exact_point, nearest, strict=True):
        encoded = Q(float(x))
        direction = np.float32(-np.inf if q < encoded else np.inf)
        neighbor = np.nextafter(x, direction)
        distance = abs(q - encoded)
        alternative = abs(q - Q(float(neighbor)))
        if alternative < distance or (alternative == distance and int(x.view(np.uint32)) & 1):
            x = neighbor
        result.append(x)
    return np.array(result, dtype=np.float32)


def _minimum(sample, roles, vertex, local_peak_delta, checkpoint, moved_error):
    meshes = sample["meshes"]
    sleeve, arm = meshes["sleeve"], meshes["arm"]
    if not np.array_equal(sleeve["matrix"], arm["matrix"]):
        raise ValueError("cloth_minimum_requires_shared_native_affine_frame")
    start = _qvector(sleeve["points"][vertex])
    delta = _qvector(local_peak_delta)
    if not any(delta):
        raise ValueError("cloth_peak_displacement_zero")
    extra = _qvector(moved_error)
    peak = _rounded_point(exact.add(start, delta))
    pairs = _swept_pairs(meshes, roles, vertex, peak, moved_error)
    budget = contact._Budget()
    variants = []
    for row, other in pairs:
        checkpoint("cloth_finite_swept_pairs")
        ids = sleeve["triangles"][row]
        others = arm["triangles"][other]
        corner = list(ids).index(vertex)
        one, two = [[_qvector(mesh["points"][index]) for index in indices]
                    for mesh, indices in ((sleeve, ids), (arm, others))]
        cells_one, cells_two = [_face_cells(mesh, r, indices, True)
                                for mesh, r, indices in ((sleeve, row, ids), (arm, other, others))]
        if not any(exact.normal(one)) or not any(exact.normal(two)):
            raise ValueError("cloth_separation_degenerate_face")
        variants.append((row, other, corner, one, two, cells_one, cells_two))
    existing = [item for item in variants if _intersects(item[3], item[4], budget)]
    if not existing:
        raise ValueError("cloth_no_incident_encoded_contact")
    verified = {(row["triangles"][0], row["triangles"][1]) for row in sample["finite_relation"]["certified_pairs"]}
    if not verified <= {(item[0], item[1]) for item in existing}:
        raise ValueError("cloth_certified_crossings_not_all_incident")

    def crosses_continuous(tick):
        candidate = exact.add(start, exact.mul(delta, Q(tick, _WEIGHT_TICKS)))
        for _, _, corner, one, two, _, _ in existing:
            triangle = one.copy()
            triangle[corner] = candidate
            if _intersects(triangle, two, budget):
                return True
        return False

    def separates_cells(tick):
        candidate = _rounded_point(exact.add(start, exact.mul(delta, Q(tick, _WEIGHT_TICKS))))
        exact_point, candidate_cell = _qvector(candidate), _cell(candidate, extra)
        for _, _, corner, one, two, cells_one, cells_two in variants:
            triangle = one.copy()
            triangle[corner] = exact_point
            cells = cells_one.copy()
            cells[corner] = candidate_cell
            if not _separate(triangle, two, cells, cells_two, budget):
                return False
        return True

    if crosses_continuous(_WEIGHT_TICKS) or not separates_cells(_WEIGHT_TICKS):
        raise ValueError("cloth_peak_does_not_certify_separation")
    # For each initially contacting pair the ideal contact interval is a
    # prefix. A convex combination of two arm witnesses lies in the arm and
    # has a continuous effective moving-corner parameter between theirs.
    low, high = 0, _WEIGHT_TICKS
    while high - low > 1:
        checkpoint("cloth_minimum_ideal_bracket")
        mid = (low + high) // 2
        if crosses_continuous(mid):
            low = mid
        else:
            high = mid
    ideal = (low, high)
    upper = _WEIGHT_TICKS
    # The rounded enclosure can be nonmonotone, including encounters with
    # initially disjoint faces. Keep the certified tested upper bound and do
    # not label a failed enclosure as unsafeness for every smaller weight.
    if separates_cells(high):
        upper = high
    else:
        while upper - high > 1:
            checkpoint("cloth_minimum_rounded_bracket")
            mid = (high + upper) // 2
            if separates_cells(mid):
                upper = mid
            else:
                high = mid
    return {"status": "certified", "weight": upper / _WEIGHT_TICKS,
            "ideal_weight_bracket": [value / _WEIGHT_TICKS for value in ideal],
            "last_tested_noncertifying_weight": high / _WEIGHT_TICKS if high < upper else None,
            "incident_swept_pairs": len(pairs), "existing_incident_contacts": len(existing),
            "predicted_separation_survives_rounding_cells": True, "weight_lattice_denominator": _WEIGHT_TICKS,
            "native_readback_required": True}


def minimum_pose(sample, roles, vertex, local_peak_delta, units_m, checkpoint=lambda _stage: None, *, moved_error=None):
    """Bracket separation along a single already licensed native displacement."""
    try:
        if not np.isfinite(units_m) or units_m <= 0.:
            raise ValueError("cloth_units_unverified")
        evidence = sample.get("finite_relation") or classify(sample, units_m, checkpoint)
        if evidence["state"] != "certified_crossing":
            return {"status": "unchanged" if evidence["state"] != "unknown" else "unknown",
                    "state": evidence["state"], "reason": evidence.get("reason", "cloth_no_certified_crossing"),
                    "weight": 0., "finite_relation": evidence}
        local = np.asarray(local_peak_delta, dtype=np.float64)
        extra = np.asarray(moved_error if moved_error is not None else (0., 0., 0.), dtype=np.float64)
        if local.shape != (3,) or extra.shape != (3,) or not np.isfinite(local).all() or not np.isfinite(extra).all() or np.any(extra < 0.):
            raise ValueError("cloth_native_displacement_or_uncertainty_invalid")
        result = _minimum({**sample, "finite_relation": evidence}, roles, vertex, local, checkpoint, extra)
        if moved_error is None:
            result["status"] = "estimated"
        return {**result, "state": evidence["state"], "extra_local_uncertainty": extra.tolist()}
    except (OverflowError, ValueError) as exc:
        return {"status": "unknown", "state": "unknown", "reason": str(exc)}


def verify_pose_separation(sample, roles, vertex, units_m, checkpoint=lambda _stage: None):
    """Recheck finite separation using the actual Blender preview coordinates."""
    try:
        if not np.isfinite(units_m) or units_m <= 0. or not _complete_encoded(sample["inspection"]):
            raise ValueError("cloth_encoded_contact_coverage_incomplete")
        meshes = sample["meshes"]
        sleeve, arm = meshes["sleeve"], meshes["arm"]
        if not np.array_equal(sleeve["matrix"], arm["matrix"]):
            raise ValueError("cloth_minimum_requires_shared_native_affine_frame")
        point = sleeve["points"][vertex]
        pairs = _swept_pairs(meshes, roles, vertex, point, np.zeros(3))
        budget = contact._Budget()
        contacts, sensitive = [], []
        for row, other in pairs:
            checkpoint("cloth_native_finite_separation")
            corners, opposed = sleeve["triangles"][row], arm["triangles"][other]
            one, two = [[_qvector(mesh["points"][index]) for index in indices]
                        for mesh, indices in ((sleeve, corners), (arm, opposed))]
            cells_one, cells_two = [_face_cells(mesh, r, ids, True)
                                    for mesh, r, ids in ((sleeve, row, corners), (arm, other, opposed))]
            if _intersects(one, two, budget):
                contacts.append([row, other])
            elif not _separate(one, two, cells_one, cells_two, budget):
                sensitive.append([row, other])
        if contacts:
            status = "encoded_contact"
        elif sensitive:
            status = "encoded_clear_rounding_unresolved"
        else:
            status = "certified_separation"
        return {"status": status, "encoded_contact_pairs": contacts, "rounding_sensitive_pairs": sensitive,
                "incident_native_pairs_examined": len(pairs)}
    except (OverflowError, ValueError) as exc:
        return {"status": "unknown", "reason": str(exc)}
