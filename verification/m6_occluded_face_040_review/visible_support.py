"""Read-only geometry audit on the 040 saved surfaces, including folds within a mesh."""
from fractions import Fraction as F
from functools import lru_cache

import numpy as np


def turn(p, q, r):
    return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])


def coefficients(tri, p):
    area = turn(*tri)
    return tuple(turn(tri[(k + 1) % 3], tri[(k + 2) % 3], p) / area for k in range(3))


def points_of_intersection(a, b):
    """All extreme points of two CLOSED projected triangles, including segment/point contact."""
    result = set()
    for s, t in ((a, b), (b, a)):
        w = turn(*t)
        for p in s:
            if all(turn(t[i], t[(i + 1) % 3], p) * w >= 0 for i in range(3)):
                result.add(p[:2])
    for i in range(3):
        p, q = a[i], a[(i + 1) % 3]
        for j in range(3):
            u, v = b[j], b[(j + 1) % 3]
            d1, d2 = turn(p, q, u), turn(p, q, v)
            if d1 * d2 >= 0 or turn(u, v, p) * turn(u, v, q) >= 0:
                continue
            # Endpoints and collinear overlap endpoints were included above.
            result.add(tuple((d1 * v[k] - d2 * u[k]) / (d1 - d2) for k in (0, 1)))
    return sorted(result)


def registered_mesh(local, matrix, ray):
    """Exact local-to-screen affine map, and outward-rounded enclosures for pair search."""
    d = list(map(F, ray["direction_world"]))
    axis = max(range(3), key=lambda i: abs(d[i]))
    near = -1 if d[axis] > 0 else 1
    high = near * F(ray["origin_world"][axis])
    low = high - abs(d[axis]) * F(ray["max_distance_world"])
    m = [list(map(F, row)) for row in matrix[:3]]
    transform = [[x - d[j] / d[axis] * y for x, y in zip(m[j], m[axis])]
                 for j in range(3) if j != axis] + [[near * x for x in m[axis]]]
    xyz = np.asarray(local, dtype=np.float64)
    bounds = []
    for row in transform:
        lower = np.full(len(xyz), np.nextafter(float(row[3]), -np.inf))
        upper = np.full(len(xyz), np.nextafter(float(row[3]), np.inf))
        for j, c in enumerate(row[:3]):
            v = xyz[:, j]
            p = np.nextafter(float(c), -np.inf) * v
            q = np.nextafter(float(c), np.inf) * v
            lower = np.nextafter(lower + np.nextafter(np.minimum(p, q), -np.inf), -np.inf)
            upper = np.nextafter(upper + np.nextafter(np.maximum(p, q), np.inf), np.inf)
        bounds.append((lower, upper))

    @lru_cache(maxsize=None)
    def vertex(i):
        coords = [F(float(n)) for n in local[i]] + [1]
        return tuple(sum(c * x for c, x in zip(row, coords)) for row in transform)

    return vertex, np.array([a for a, _ in bounds]).T, np.array([b for _, b in bounds]).T, low, high, abs(d[axis])


def seam(tids, bids, weights):
    shared = set(tids) & set(bids)
    if len(shared) not in (1, 2):
        return False
    if len(shared) == 2:
        a, b = sorted(shared)
        def forward(ids):
            return ids[(ids.index(a) + 1) % 3] == b
        if forward(tids) == forward(bids):
            return False
    return all(all(w == 0 or i in shared for w, i in zip(row, tids)) for row in weights)


def survey(local, matrix, faces, moved, reg):
    """Exhaustively classify overlap on all changed native faces of the single saved skin."""
    ray = dict(reg["visibility_ray"])
    direction = np.array(ray["direction_world"], dtype=np.float64)
    ray["direction_world"] = (direction / np.linalg.norm(direction)).tolist()
    vertex, lower, upper, slab_lo, slab_hi, step = registered_mesh(local, matrix, ray)
    epsilon = F(2e-6 / reg["units_m"]) * step
    face_lo, face_hi = lower[faces].min(axis=1), upper[faces].max(axis=1)
    targets = np.flatnonzero(moved[faces].any(axis=1))
    covered, undecided = {}, {}
    for i in targets:
        ids = faces[i].tolist()
        a = tuple(vertex(j) for j in ids)
        if not turn(*a) or any(not slab_lo <= v[2] <= slab_hi for v in a):
            undecided[int(i)] = ["edge-on or outside finite ray"]
            continue
        keep = ((face_hi[:, :2] >= face_lo[i, :2]) & (face_lo[:, :2] <= face_hi[i, :2])).all(axis=1)
        keep &= face_hi[:, 2] >= np.nextafter(face_lo[i, 2] - np.nextafter(float(epsilon), np.inf), -np.inf)
        keep[i] = False
        for j in np.flatnonzero(keep):
            other = faces[j].tolist()
            b = tuple(vertex(k) for k in other)
            if max(v[2] for v in b) < slab_lo or min(v[2] for v in b) > slab_hi:
                continue
            if not turn(*b) or not all(slab_lo <= v[2] <= slab_hi for v in b):
                # Conservatively unsupported by this independent archive reader.
                undecided.setdefault(int(i), []).append(int(j))
                continue
            pts = points_of_intersection(a, b)
            if not pts:
                continue
            wa, wb = ([coefficients(t, p) for p in pts] for t in (a, b))
            def depth(t, w):
                return sum(pt[2] * k for pt, k in zip(t, w))
            gap = [depth(b, v) - depth(a, u) for u, v in zip(wa, wb)]
            area = len(pts) >= 3 and any(turn(pts[0], pts[1], pt) != 0 for pt in pts[2:])
            if max(gap) < -epsilon or (not area and not any(gap) and seam(ids, other, wa)):
                continue
            if area and max(gap) > epsilon:
                covered.setdefault(int(i), []).append(int(j))
            else:
                undecided.setdefault(int(i), []).append(int(j))
    return {"tested_faces": len(targets), "covered": covered, "unresolved_pairs": undecided}
