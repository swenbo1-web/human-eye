"""Independent rational audit of M3/045 root proofs; imports no product code.

All input coordinates are the actual binary64 values, promoted exactly.  A
certificate proves exclusion from the current nearest set, never an unmeasured
pair distance.  Source rows and native triangle indices are not renumbered.
"""
from __future__ import annotations

from fractions import Fraction as Q
import hashlib
import math


def rational(value):
    if isinstance(value, Q):
        return value
    if isinstance(value, dict) and set(value) == {"rational"}:
        return Q(value["rational"])
    if type(value) is float:
        return Q.from_float(value)
    return Q(value)


def key_fraction(key):
    n, d, e = key
    if any(type(x) is not int for x in key) or n < 0 or d <= 0:
        raise ValueError("malformed exact distance key")
    return Q(n, d) * (Q(2) ** e)


def frac_json(value):
    value = rational(value)
    return [value.numerator, value.denominator]


def add(a, b):
    return tuple(x + y for x, y in zip(a, b, strict=True))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b, strict=True))


def dot(a, b):
    return sum((x * y for x, y in zip(a, b, strict=True)), Q(0))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def mesh_identity(vertices, faces):
    """Hashes exact native-order f64/i64 bytes without transforming geometry."""
    import numpy as np
    v = np.asarray(vertices, dtype="<f8")
    f = np.asarray(faces, dtype="<i8")
    if v.ndim != 2 or v.shape[1] != 3 or f.ndim != 2 or f.shape[1] != 3:
        raise ValueError("only original triangular meshes are supported")
    return dict(vertices_shape=list(v.shape), faces_shape=list(f.shape),
                vertices_f64_sha256=hashlib.sha256(v.tobytes()).hexdigest(),
                faces_i64_sha256=hashlib.sha256(f.tobytes()).hexdigest())


def referenced_vertices(vertices, faces):
    ids = sorted({int(i) for face in faces for i in face})
    if not ids or ids[0] < 0 or ids[-1] >= len(vertices):
        raise ValueError("invalid or empty native triangle domain")
    points = []
    for i in ids:
        row = vertices[i]
        if len(row) != 3 or any(not math.isfinite(float(x)) for x in row):
            raise ValueError("nonfinite referenced coordinate")
        points.append(tuple(rational(float(x)) for x in row))
    return ids, points


def triangle_membership(point, triangle):
    """Closed convex hull membership, including native degenerate triangles."""
    p = tuple(map(rational, point))
    a, b, c = [tuple(map(rational, row)) for row in triangle]
    u, v, w = sub(b, a), sub(c, a), sub(p, a)
    uu, vv, uv = dot(u, u), dot(v, v), dot(u, v)
    determinant = uu * vv - uv * uv
    if determinant:
        if dot(cross(u, v), w):
            raise ValueError("witness outside native triangle plane")
        beta = (dot(w, u) * vv - dot(w, v) * uv) / determinant
        gamma = (dot(w, v) * uu - dot(w, u) * uv) / determinant
        bary = (1 - beta - gamma, beta, gamma)
        if min(bary) < 0:
            raise ValueError("witness outside native triangle")
        return bary
    choices = [(dot(sub(y, x), sub(y, x)), i, j, x, y)
               for i, x in enumerate((a, b, c))
               for j, y in enumerate((a, b, c)) if i < j]
    length, i, j, start, end = max(choices)
    if not length:
        if p != a:
            raise ValueError("witness outside native point triangle")
        return (Q(1), Q(0), Q(0))
    delta, offset = sub(end, start), sub(p, start)
    if any(cross(delta, offset)):
        raise ValueError("witness outside native segment line")
    t = dot(delta, offset) / length
    if not 0 <= t <= 1:
        raise ValueError("witness outside native segment")
    bary = [Q(0)] * 3
    bary[i], bary[j] = 1 - t, t
    return tuple(bary)


def world_witness(task):
    witness = task["integer_witness"]
    origin = tuple(map(rational, witness["origin"]))
    factor = rational(witness["factor"])
    if factor <= 0:
        raise ValueError("invalid exact frame scale")
    points = [add(origin, tuple(rational(x) / factor for x in p))
              for p in witness["points"]]
    if len(points) != 2:
        raise ValueError("expected two exact witness points")
    return tuple(points)


def certify_upper(task, left_vertices, left_faces, right_vertices, right_faces):
    expected = task["expected_result"]
    if expected.get("measurement_valid") is not True:
        raise ValueError("an unknown result cannot supply a legal incumbent")
    p, q = world_witness(task)
    returns = task.get("native_tree_returns", [])
    native = returns[-1]["native_pair"] if returns else None
    if native is None or len(native) != 2:
        raise ValueError("native terminal pair is missing")
    i, j = map(int, native)
    if not 0 <= i < len(left_faces) or not 0 <= j < len(right_faces):
        raise ValueError("native terminal triangle row is outside source")
    triangles = ([tuple(rational(float(x)) for x in left_vertices[k]) for k in left_faces[i]],
                 [tuple(rational(float(x)) for x in right_vertices[k]) for k in right_faces[j]])
    bary = [triangle_membership(p, triangles[0]), triangle_membership(q, triangles[1])]
    distance_sq = dot(sub(q, p), sub(q, p))
    if distance_sq != key_fraction(expected["_exact_distance_sq"]):
        raise ValueError("exact witness norm differs from returned rank")
    return dict(valid=True, kind="actual_returned_native_witness_upper", task_id=task["task_id"],
                native_pair=[i, j], exact_upper_squared=frac_json(distance_sq),
                exact_world_points=[[frac_json(x) for x in row] for row in (p, q)],
                barycentric=[[frac_json(x) for x in row] for row in bary],
                points=(p, q), upper=distance_sq)


def primitive_axis(points):
    delta = sub(points[1], points[0])
    denominator = math.lcm(*(x.denominator for x in delta))
    axis = tuple(int(x * denominator) for x in delta)
    divisor = math.gcd(*axis)
    if not divisor:
        return None
    axis = tuple(x // divisor for x in axis)
    if next(x for x in axis if x) < 0:
        axis = tuple(-x for x in axis)
    return axis


def independent_bound(vertices_a, faces_a, vertices_b, faces_b, axis=None):
    _, a = referenced_vertices(vertices_a, faces_a)
    _, b = referenced_vertices(vertices_b, faces_b)
    if axis is None:
        alo, ahi = [min(p[c] for p in a) for c in range(3)], [max(p[c] for p in a) for c in range(3)]
        blo, bhi = [min(p[c] for p in b) for c in range(3)], [max(p[c] for p in b) for c in range(3)]
        gaps = [max(Q(0), blo[c] - ahi[c], alo[c] - bhi[c]) for c in range(3)]
        return sum((x*x for x in gaps), Q(0)), dict(box_a=[[frac_json(alo[c]), frac_json(ahi[c])] for c in range(3)],
            box_b=[[frac_json(blo[c]), frac_json(bhi[c])] for c in range(3)])
    axis = tuple(map(int, axis))
    norm = dot(axis, axis)
    if not norm:
        raise ValueError("zero proof direction")
    da, db = [dot(p, axis) for p in a], [dot(p, axis) for p in b]
    la, ha, lb, hb = min(da), max(da), min(db), max(db)
    gap = max(Q(0), lb-ha, la-hb)
    return gap*gap/norm, dict(axis=list(axis), norm_squared=int(norm),
        target_interval=[frac_json(la), frac_json(ha)], peer_interval=[frac_json(lb), frac_json(hb)],
        gap=frac_json(gap))


def audit_exclusion(task, left, right, proof, incumbent):
    if proof.get("excluded") is not True:
        raise ValueError("not an exclusion")
    receipt = proof["proof_receipt"]
    kind = proof["proof_kind"]
    axis = receipt.get("axis") if kind == "pretree_root_axis" else None
    lower, evidence = independent_bound(*left, *right, axis=axis)
    upper = key_fraction(receipt["upper_bound_sq_key"])
    if upper != incumbent["upper"] or not lower > upper:
        raise ValueError("strict independent lower > actual incumbent failed")
    scale = Q(2) ** receipt["common_exp"]
    if axis is not None:
        if receipt["axis_norm_sq"] != evidence["norm_squared"]:
            raise ValueError("forged axis norm")
        if Q(receipt["gap_int"]) * scale != rational(evidence["gap"][0]) / evidence["gap"][1]:
            raise ValueError("forged projection gap")
        for key, field in [("target_interval", "target_interval"), ("peer_interval", "peer_interval")]:
            if [Q(x)*scale for x in receipt[key]] != [Q(*x) for x in evidence[field]]:
                raise ValueError("forged projected interval")
    else:
        if Q(receipt["aabb_gap_sq_int"]) * scale*scale != lower:
            raise ValueError("forged AABB squared gap")
        for name in ("box_a", "box_b"):
            actual = [[rational(float(x)) for x in row] for row in receipt[name]]
            wanted = [[Q(*x) for x in row] for row in evidence[name]]
            if actual != wanted:
                raise ValueError("forged native root box")
    true = key_fraction(task["expected_result"]["_exact_distance_sq"])
    if true < lower or true <= upper:
        raise ValueError("captured full pair result contradicts the lower proof")
    return dict(valid=True, proof_kind=kind, task_id=task["task_id"],
                lower_squared=frac_json(lower), incumbent_upper_squared=frac_json(upper),
                captured_exact_pair_squared=frac_json(true), strict=True,
                validates="farther_than_current_incumbent; not a measured pair distance",
                source_left=mesh_identity(*left), source_right=mesh_identity(*right),
                independent_geometry=evidence, actual_upper_witness={k:v for k,v in incumbent.items() if k not in {"points","upper"}})
