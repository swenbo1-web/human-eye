"""Largest centred square with a strict, signed effect gap on one triangle chart.

This conditional calculation assumes a valid injective projection, known field,
and matching material coordinate on every supplied face. It proves neither of
these prerequisites. patch_check.py validates them separately for the example.
"""
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from neighbourhood import weights, scalar
from integer_surface import need


def lin(a, b, t):
    return tuple(u+t*(v-u) for u, v in zip(a, b, strict=True))


def closest(a, b):
    """Minimum infinity norm on a segment, including a single-point segment."""
    x, y = a
    u, v = b
    points = [a, b]
    # max(x, -x, y, -y) is affine between the changes of active term.
    for p, q in ((x, u), (y, v), (x-y, u-v), (x+y, u+v)):
        if p*q < 0:
            points.append(lin(a, b, p/(p-q)))
    return min((max(map(abs, p)), p) for p in points)


def contour(p, z):
    """Line segment, vertex, whole flat triangle, or empty. z is relative to the bound."""
    points = set()
    for i, v in enumerate(z):
        u = z[i-1]
        if v == 0:
            points.add(p[i])
        elif u*v < 0:
            points.add(lin(p[i-1], p[i], u/(u-v)))
    return sorted(points)


def edges(poly):
    for i, a in enumerate(poly):
        yield poly[i-1], a


def limit(vertices, triangles, anchor, minimum):
    """Return an exact supremum and a nearest boundary point in image coordinates.

    The square is open, so a point of equality on the boundary is excluded.
    None indicates that no strictly separated interior anchor was supplied.
    Geometric preconditions are checked by the caller. Reject incomplete data.
    """
    x, y = map(scalar, anchor)
    minimum = scalar(minimum)
    need(minimum >= 0)
    values = {i: tuple(map(scalar, row)) for i, row in vertices.items()}
    xy = {i: (a-x, b-y) for i, (a, b, _) in values.items()}
    seam = defaultdict(list)
    at_origin = set()
    seen = set()
    for face, tri in triangles.items():
        need(len(tri) == 3 and len(set(tri)) == 3 and set(tri) <= values.keys())
        need(frozenset(tri) not in seen)
        seen.add(frozenset(tri))
        w = weights([xy[i] for i in tri], (F(0), F(0)))
        if min(w) >= 0:
            at_origin.add(sum(values[i][2]*a for i, a in zip(tri, w, strict=True)))
        for i, j in edges(tri):
            seam[tuple(sorted((i, j)))].append((i, j, face))
    need(len(at_origin) <= 1)
    if not at_origin or abs(next(iter(at_origin))) <= minimum:
        return None
    z0 = at_origin.pop()
    sign = 1 if z0 > 0 else -1
    candidates = []
    for row in seam.values():
        i, j, face = row[0]
        if len(row) == 1:
            candidates.append((*closest(xy[i], xy[j]), "scope", face))
        else:
            need(len(row) == 2 and row[1][:2] == (j, i))
    need(candidates)
    for face, tri in triangles.items():
        z = [sign*values[i][2]-minimum for i in tri]
        if min(z) <= 0 <= max(z):
            points = contour([xy[i] for i in tri], z)
            need(points)
            for a, b in edges(points):
                candidates.append((*closest(a, b), "gap", face))
    radius, (u, v), cut, face = min(candidates)
    if radius == 0:
        return None
    return dict(radius=radius, sign=sign, centre_field=z0, boundary=(x+u, y+v),
                reason=cut, boundary_face=face)


def split(vertices, triangles):
    """Exact four-way midpoint subdivision for an invariance test."""
    points = {i: tuple(map(scalar, row)) for i, row in vertices.items()}
    seq = max(points)+1
    mid = {}
    refined = {}
    for f, tri in triangles.items():
        a, b, c = tri
        for i, j in edges(tri):
            e = tuple(sorted((i, j)))
            if e not in mid:
                mid[e] = seq
                points[seq] = lin(points[i], points[j], F(1, 2))
                seq += 1
        ca, ab, bc = [mid[tuple(sorted(e))] for e in edges(tri)]
        for t in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)):
            refined[len(refined)] = t
    return points, refined
