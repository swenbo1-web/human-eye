"""Bounded sleeve-to-arm predicates and native witnesses for one evaluated pose."""
from collections import Counter
from fractions import Fraction as Q
from math import ceil, sqrt

from . import _surface_geometry_032 as exact
from . import _surface_proximity_032 as nearest
from . import local_refine_contact as contact


NEAR_M = Q(1, 1000)
PLANE_MARGIN_M = Q(1, 10_000_000)
BARYCENTRIC_MARGIN = Q(1, 100_000)
MAX_WITNESSES = 48


def _placed(meshes, role_rows, units, budget):
    world = contact._World(meshes)
    origin = world.triangle("sleeve", role_rows["sleeve"][0])[0]
    local = []
    exponent = 0
    for role in ("sleeve", "arm"):
        side = []
        for row in role_rows[role]:
            budget.consume(4, "garment_exact_affine")
            tri = [exact.mul(exact.sub(point, origin), units) for point in world.triangle(role, row)]
            side.append(tri)
            exponent = max(exponent, *(value.denominator.bit_length() - 1 for point in tri for value in point))
        local.append(side)
    factor = 1 << exponent
    if (units.denominator & (units.denominator - 1) or exponent > contact.MAX_COORDINATE_BITS
            or any(float(value) != float(value) for value in origin)):
        raise ValueError("garment_native_dyadic_frame_unverified")
    return exact.mul(origin, units), factor, [
        [tuple(tuple(int(value * factor) for value in point) for point in tri) for tri in side] for side in local]


def _shape(points):
    n = exact.normal(points)
    vectors = [(a, b, exact.sub(b, a)) for a, b in zip(points, (*points[1:], points[0]), strict=True)]
    edges = [(a, b, v, exact.dot(v, v)) for a, b, v in vectors]
    bounds = tuple((min(point[i] for point in points), max(point[i] for point in points)) for i in range(3))
    return points, n, exact.dot(n, n), edges, bounds


def _barycentric(point, triangle):
    a, b = (exact.sub(v, triangle[0]) for v in triangle[1:])
    p = exact.sub(point, triangle[0])
    aa, ab, bb = exact.dot(a, a), exact.dot(a, b), exact.dot(b, b)
    pa, pb = exact.dot(p, a), exact.dot(p, b)
    scale = aa * bb - ab * ab
    v, w = Q(bb * pa - ab * pb, scale), Q(aa * pb - ab * pa, scale)
    return 1 - v - w, v, w


def _edge_proof(first, second, factor):
    for role, (moving, target) in zip(("sleeve", "arm"), ((first, second), (second, first)), strict=True):
        n = exact.normal(target)
        nn = exact.dot(n, n)
        signed = [exact.dot(n, exact.sub(point, target[0])) for point in moving]
        for i, j in ((0, 1), (1, 2), (2, 0)):
            d, e = signed[i], signed[j]
            if d * e >= 0 or min(d * d, e * e) <= (PLANE_MARGIN_M * factor) ** 2 * nn:
                continue
            t = Q(d, d - e)
            hit = exact.add(moving[i], exact.mul(exact.sub(moving[j], moving[i]), t))
            bary = _barycentric(hit, target)
            if min(bary) > BARYCENTRIC_MARGIN:
                scale = sqrt(nn) * factor
                return {"edge_owner": role, "edge_corner_indices": [i, j], "edge_parameter": float(t),
                        "endpoint_plane_mm": [1000 * d / scale, 1000 * e / scale],
                        "target_barycentric": list(map(float, bary))}
    return None


def _source_face(role, mesh, native, tri):
    return {"object": mesh["object"], "role": role, "triangle": native,
            "polygon": int(mesh["polygons"][native]), "vertices": mesh["triangles"][native].tolist(),
            "loops": mesh["loops"][native].tolist(), "world_local_exact": [list(map(str, p)) for p in tri]}


def _witness(meshes, roles, i, j, one, two, point_a, point_b, origin, factor, kind, **detail):
    first = _source_face("sleeve", meshes["sleeve"], roles["sleeve"][i], one)
    second = _source_face("arm", meshes["arm"], roles["arm"][j], two)
    for source, tri, p in ((first, one, point_a), (second, two, point_b)):
        source["point_world_m"] = [float(x + Q(y, factor)) for x, y in zip(origin, p, strict=True)]
        source["point_local_exact"] = [str(value) for value in p]
        source["barycentric"] = list(map(float, _barycentric(p, tri)))
    return {"relation": kind, "sleeve": first, "arm": second, **detail}


def inspect_pose(meshes, roles, units, checkpoint):
    """Check every potentially intersecting pair and prove any near positive gap."""
    diagnostics = {}
    budget = nearest._Work(checkpoint, diagnostics)
    total = len(roles["sleeve"]) * len(roles["arm"])
    counts = Counter()
    stats = dict(node_pair_visits=0, leaf_pair_visits=0, aabb_pruned_pairs=0)
    examined, degenerate, retained = 0, 0, []
    reason = None
    closest = closest_pair = None
    origin = factor = None
    try:
        origin, factor, triangles = _placed(meshes, roles, Q(units), budget)
        left, right = [[_shape(tri) for tri in bank] for bank in triangles]
        bounds_a, bounds_b = ([(tuple(span[0] for span in tri[4]), tuple(span[1] for span in tri[4]))
                               for tri in bank] for bank in (left, right))
        for i, j in exact.candidate_pairs(bounds_a, ceil(NEAR_M * factor), budget, stats, other_bounds=bounds_b):
            if examined >= exact.LIMITS["pair_tests"]:
                raise ValueError("garment_pair_test_budget")
            examined += 1
            budget.consume(8, "garment_exact_contact")
            a, b = left[i], right[j]
            one, two = a[0], b[0]
            if not a[2] or not b[2]:
                degenerate += 1
                continue
            points = exact.intersection(one, two, budget)
            if points:
                kind = exact.relation(points, one, two)
                edge = _edge_proof(one, two, factor) if kind == "transverse_crossing" else None
                if kind == "transverse_crossing" and edge is None:
                    kind = "numerically_marginal_intersection"
                counts[kind] += 1
                if len(retained) >= MAX_WITNESSES:
                    reason = "garment_witness_output_cap"
                    continue
                middle = tuple(sum(v[k] for v in points) / Q(len(points)) for k in range(3))
                retained.append(_witness(meshes, roles, i, j, one, two, middle, middle, origin, factor, kind,
                                         intersection_dimension=exact.dimension(points), edge_proof=edge))
            elif not counts:
                # Every box outside the padded set is farther than the near threshold.
                # Once a contact is known, nearest nonzero distances are irrelevant.
                candidate = nearest._nearest_pair(a, b, closest, budget)
                if candidate is not closest:
                    closest, closest_pair = candidate, (i, j)
        if stats["aabb_pruned_pairs"] + examined != total:
            raise ValueError("garment_pair_accounting_incomplete")
    except ValueError as exc:
        reason = str(exc)
    contacts = sum(counts.values())
    complete = reason is None and not degenerate and not counts["numerically_marginal_intersection"]
    certified = sum(counts[kind] for kind in ("transverse_crossing", "boundary_contact", "coplanar_overlap"))
    clearance = ({"status": "zero_distance_at_certified_contact", "distance_mm": 0.}
                 if certified else {"status": "unknown"})
    if complete and contacts == 0:
        if closest and Q(closest[0], closest[1] * factor * factor) <= NEAR_M ** 2:
            i, j = closest_pair
            pa, pb = nearest._witness(closest[2])
            square = Q(closest[0], closest[1] * factor * factor)
            if square > PLANE_MARGIN_M ** 2:
                clearance = {"status": "measured_positive_near_gap", "distance_mm": 1000 * sqrt(square),
                             "squared_distance_m2_exact": str(square)}
                retained.append(_witness(meshes, roles, i, j, left[i][0], right[j][0], pa, pb, origin, factor,
                                         "positive_gap", distance_mm=clearance["distance_mm"]))
            else:
                clearance = {"status": "positive_separation_below_reporting_margin"}
        else:
            clearance = {"status": "above_near_threshold", "strictly_greater_than_mm": float(NEAR_M * 1000)}
    status = ("observed" if complete else "partial")
    return {"status": status,
            "crossing_pairs": counts["transverse_crossing"], "boundary_touch_pairs": counts["boundary_contact"],
            "coplanar_overlap_pairs": counts["coplanar_overlap"], "marginal_intersection_pairs": counts["numerically_marginal_intersection"],
            "clearance": clearance, "witnesses": retained,
            "pair_coverage": {"possible": total, "pruned_by_exact_boxes": stats["aabb_pruned_pairs"],
                              "evaluated": examined, "unresolved_degenerate": degenerate, "complete": complete},
            "coordinate_frame": {"world_origin_m_exact": [str(x) for x in origin] if origin is not None else None,
                                 "local_coordinate_grid_per_metre": str(factor) if factor is not None else None,
                                 "crossing_edge_plane_margin_mm": float(1000 * PLANE_MARGIN_M),
                                 "crossing_target_barycentric_margin": float(BARYCENTRIC_MARGIN),
                                 "near_threshold_mm": float(NEAR_M * 1000)},
            "work": {**diagnostics, **stats}, "reason": reason}
