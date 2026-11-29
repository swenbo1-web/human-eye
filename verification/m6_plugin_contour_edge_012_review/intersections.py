"""Independent triangle-interior tests on the exact binary coordinates of saved mesh snapshots."""

from fractions import Fraction
from itertools import combinations

import numpy as np


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def det(a, b):
    return a[0]*b[1] - a[1]*b[0]


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def common_scale(arrays):
    return max(float(x).as_integer_ratio()[1] for arr in arrays for x in arr.flat)


def lattice(array, scale):
    return [tuple(int(float(x)*scale) for x in p) for p in array]


def plane_cut(face, distances, axis):
    cuts = [Fraction(p[axis]) for p, d in zip(face, distances) if d == 0]
    for i, j in combinations(range(3), 2):
        a, b = distances[i], distances[j]
        if a*b < 0:
            cuts.append(Fraction(a*face[j][axis] - b*face[i][axis], a-b))
    return min(cuts), max(cuts)


def transverse(a, b):
    # The open interiors meet along a non-zero segment of the intersection of their planes.
    na = cross(sub(a[1], a[0]), sub(a[2], a[0]))
    nb = cross(sub(b[1], b[0]), sub(b[2], b[0]))
    da = [dot(nb, sub(p, b[0])) for p in a]
    db = [dot(na, sub(p, a[0])) for p in b]
    if not (min(da) < 0 < max(da) and min(db) < 0 < max(db)):
        return False
    direction = cross(na, nb)
    axis = max(range(3), key=lambda i: abs(direction[i]))
    low_a, high_a = plane_cut(a, da, axis)
    low_b, high_b = plane_cut(b, db, axis)
    return max(low_a, low_b) < min(high_a, high_b)


def scan(world, faces, changed_ids, scale):
    affected = np.flatnonzero(np.isin(faces, changed_ids).any(axis=1))
    low = world[faces].min(axis=1)
    high = world[faces].max(axis=1)
    pairs = set()
    for face in affected:
        overlap = (low <= high[face]).all(axis=1) & (high >= low[face]).all(axis=1)
        for other in np.flatnonzero(overlap):
            if face != other:
                pairs.add(tuple(sorted((int(face), int(other)))))
    grid = lattice(world, scale)
    hits = []
    for i, j in sorted(pairs):
        if transverse([grid[k] for k in faces[i]], [grid[k] for k in faces[j]]):
            hits.append((i, j))
    domain = len(affected)*(len(faces)-1) - len(affected)*(len(affected)-1)//2
    return hits, {"affected_triangles": len(affected), "unordered_domain": domain,
                  "exact_tests_after_closed_box_filter": len(pairs), "proper_crossings": len(hits)}


def projected_overlap(a, b):
    def inside(point, triangle):
        signs = [det(sub(triangle[(i+1)%3], start), sub(point, start)) for i, start in enumerate(triangle)]
        return min(signs) >= 0 or max(signs) <= 0
    if any(det(sub(t[1], t[0]), sub(t[2], t[0])) == 0 for t in (a, b)):
        return []
    sites = {p for p in a if inside(p, b)} | {p for p in b if inside(p, a)}
    for i, p in enumerate(a):
        u = sub(a[(i+1)%3], p)
        for j, q in enumerate(b):
            v = sub(b[(j+1)%3], q)
            denom = det(u, v)
            if denom:
                t = Fraction(det(sub(q, p), v), denom)
                s = Fraction(det(sub(q, p), u), denom)
                if 0 <= t <= 1 and 0 <= s <= 1:
                    sites.add((p[0]+t*u[0], p[1]+t*u[1]))
    if any(det(sub(v, u), sub(w, u)) for u, v, w in combinations(sites, 3)):
        return sites
    return []


def stable_crossing_tail(before, after, ia, ib):
    # All stored displacements are parallel to world Y, so the projected XZ footprint is constant.
    a = [(before[i][0], before[i][2]) for i in ia]
    b = [(before[i][0], before[i][2]) for i in ib]
    sites = projected_overlap(a, b)
    if not sites:
        return None

    def height(t, ids, vertices, p):
        u, v, r = sub(t[1], t[0]), sub(t[2], t[0]), sub(p, t[0])
        du, dv = Fraction(det(r, v), det(u, v)), Fraction(det(u, r), det(u, v))
        x, y, z = [vertices[i][1] for i in ids]
        return x + du*(y-x) + dv*(z-x)

    differences = []
    cuts = {Fraction(0), Fraction(1)}
    for p in sites:
        start, end = (height(a, ia, vertices, p) - height(b, ib, vertices, p) for vertices in (before, after))
        differences.append((start, end-start))
        if start != end:
            root = Fraction(start, start-end)
            if 0 < root < 1:
                cuts.add(root)

    def crosses(t):
        gaps = [start + t*delta for start, delta in differences]
        return min(gaps) < 0 < max(gaps)

    if not crosses(1):
        return None
    knots = sorted(cuts)
    tail = Fraction(1)
    for left, right in reversed(list(zip(knots, knots[1:]))):
        if not crosses(right) or not crosses((left+right)/2):
            break
        tail = left
    return tail if tail < 1 else None


def analytic_control():
    a = [(0,0,0), (4,0,0), (0,0,4)]
    start = a + [(0,1,0), (4,1,0), (0,1,4)]
    end = a + [(0,-1,0), (4,1,0), (0,1,4)]
    assert not transverse(a, start[3:]) and transverse(a, end[3:])
    assert not transverse(a, [a[0], *end[4:]]) and not transverse(a, a)
    left, right = (0,1,2), (3,4,5)
    for i, j in ((left,right), (right,left), (left,right[::-1])):
        assert stable_crossing_tail(start, end, i, j) == Fraction(1,2)
