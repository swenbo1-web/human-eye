"""Whole-polygon first-layer proof for registered orthographic views.

Inputs are binary64. Projected vertices and polygon predicates use rationals.
A rounded bounding box can add work but cannot certify visibility. All
competitors, including back-facing triangles and other materials, participate.
"""
from fractions import Fraction as Q
from math import lcm
import time

import numpy as np


class Unproved(ValueError):
    """No positive claim can be made within the observation contract."""


def require(value, why):
    if not value:
        raise Unproved(why)


class Work:
    def __init__(self, deadline=None):
        self.deadline = deadline
        self.counts = {"box_queries": 0, "triangle_candidates": 0, "depth_tests": 0}

    def use(self, name, amount, limit):
        if self.deadline is not None and time.perf_counter() >= self.deadline:
            raise Unproved("budget_exceeded")
        self.counts[name] += amount
        require(self.counts[name] <= limit, "budget_exceeded")


def orient(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def pairs(points):
    return zip(points, points[1:] + points[:1])


def area2(poly):
    return sum(orient(poly[0], a, b) for a, b in pairs(poly)) if poly else 0


def cut(poly, side):
    """Clip a closed convex polygon, retaining zero-area edge/vertex contact."""
    if not poly:
        return []
    result = []
    a = poly[-1]
    ha = side(a)
    for b in poly:
        hb = side(b)
        if ha * hb < 0:
            t = ha / (ha - hb)
            result.append(tuple(x + t * (y - x) for x, y in zip(a, b)))
        if hb >= 0:
            result.append(b)
        a, ha = b, hb
    return list(dict.fromkeys(result))


def intersect(poly, mask):
    sign = 1 if area2(mask) > 0 else -1
    for a, b in pairs(mask):
        poly = cut(poly, lambda p: sign * orient(a, b, p))
        if not poly:
            break
    return poly


def bary(tri, p):
    a, b, c = tri
    d = orient(a, b, c)
    require(d, "degenerate_projection")
    x, y = orient(b, c, p)/d, orient(c, a, p)/d
    return x, y, 1-x-y


def mix(weights, vectors):
    return tuple(sum(w*x for w, x in zip(weights, col)) for col in zip(*vectors))


def blend(weights, values):
    return sum(w*x for w, x in zip(weights, values))


def xy_to_uv(xy, scale, n):
    return ((Q(xy[0])/n-Q(1,2))*scale, (Q(1,2)-Q(xy[1])/n)*scale)


def _camera_map(matrix):
    # Exact inverse of the saved affine transform, including binary32 RNA
    # rounding. The positive depth direction is the camera's local -Z.
    xyz = [[Q(x) for x in row] for row in matrix[:3]]
    a, b, c, t = zip(*xyz)

    def cross(u, v):
        return tuple(u[i-2]*v[i-1] - u[i-1]*v[i-2] for i in range(3))

    det = blend(a, cross(b, c))
    require(det > 0, "unsupported_view")
    rows = []
    for v, sign in ((cross(b, c), 1), (cross(c, a), 1), (cross(a, b), -1)):
        row = tuple(sign*x/det for x in v)
        rows.append((*row, -blend(row, t)))
    return rows


def _project(world, rows):
    # One common integer grid for the binary coordinates. Construct fractions
    # only for triangles left by the broad phase, one rounding for indexing.
    nums = [[float(x).as_integer_ratio() for x in p] for p in world]
    d = max(q for p in nums for _, q in p)
    grid = [tuple(a*(d//b) for a, b in p) for p in nums]
    axes = []
    for row in rows:
        k = lcm(*(v.denominator for v in row))
        a, b, c, e = (int(v*k) for v in row)
        axes.append(([a*x+b*y+c*z+e*d for x,y,z in grid], d*k))
    return axes


class Projection:
    def __init__(self, world, faces, view, clip, work):
        self.work, self.faces, self.world = work, faces, world
        self.n = view["full_resolution"][0]
        self.scale = Q(view["scale"])
        self.near, self.far = map(Q, clip)
        self.rows = _camera_map(view["world_camera"])
        self.axes = _project(world, self.rows)
        self.cache = {}
        self.vertex_cache = {}
        proj = np.asarray([[a/d for a in col] for col,d in self.axes[:2]]).T
        p = proj[faces]
        self.lo, self.hi = p.min(axis=1), p.max(axis=1)

    def world_triangle(self, i):
        return [tuple(Q(float(x)) for x in p) for p in self.world[self.faces[i]]]

    def vertex(self, i):
        if i not in self.vertex_cache:
            self.vertex_cache[i] = tuple(Q(col[i], d) for col,d in self.axes)
        return self.vertex_cache[i]

    def tri(self, index):
        if index not in self.cache:
            pos = [self.vertex(i) for i in self.faces[index]]
            self.cache[index] = ([p[:2] for p in pos], tuple(p[2] for p in pos))
        return self.cache[index]

    def candidates(self, poly):
        self.work.use("box_queries", 1, 4096)
        p = np.array(poly, dtype=float)
        lo = np.nextafter(p.min(0), -np.inf)
        hi = np.nextafter(p.max(0), np.inf)
        ids = np.flatnonzero((self.hi[:,0] >= lo[0]) & (self.hi[:,1] >= lo[1]) &
                             (self.lo[:,0] <= hi[0]) & (self.lo[:,1] <= hi[1]))
        self.work.use("triangle_candidates", len(ids), 32768)
        return ids.tolist()

    def in_frame(self, uv, depth):
        return (self.near < depth < self.far and
                all(2*abs(x) < self.scale for x in uv))

    def first(self, uv):
        hits = []
        for i in self.candidates([uv]):
            tri, z = self.tri(i)
            if not area2(tri):
                require(not _on_segment(uv, tri), "ambiguous_first_layer")
                continue
            w = bary(tri, uv)
            depth = blend(w, z)
            if min(w) >= 0 and self.near <= depth <= self.far:
                hits.append((depth, i, w))
        require(hits, "anchor_missing")
        hits.sort()
        depth, i, w = hits[0]
        require(len(hits) == 1 or depth != hits[1][0], "ambiguous_first_layer")
        require(self.in_frame(uv, depth), "outside_view")
        return i, w

    def check_patch(self, i, weights):
        """Return reasons. On each projected overlap depth order is affine."""
        own, depths = self.tri(i)
        mask = [mix(w, own) for w in weights]
        if not area2(mask):
            return {"degenerate_projection"}
        if not all(self.in_frame(p, blend(w, depths)) for p,w in zip(mask,weights)):
            return {"outside_view"}
        reasons = set()
        for j in self.candidates(mask):
            if i == j:
                continue
            other, z = self.tri(j)
            contact = intersect(other, mask)
            if not contact or min(z) > self.far or max(z) < self.near:
                continue
            if not area2(other):
                reasons.add("degenerate_projection")
                continue
            if min(z) < self.near:
                contact = cut(contact, lambda p: blend(bary(other, p), z)-self.near)
            if max(z) > self.far:
                contact = cut(contact, lambda p: self.far-blend(bary(other, p), z))
            # A shared indexed vertex is a legitimate tie. Two unrelated
            # interiors must not be accepted just because all contact vertices
            # individually happen to be legitimate ties.
            if area2(contact):
                contact.append(tuple(sum(axis)/len(contact) for axis in zip(*contact)))
            for p in contact:
                self.work.use("depth_tests", 1, 65536)
                a, b = bary(own, p), bary(other, p)
                gap = blend(b, z) - blend(a, depths)
                if gap < 0:
                    reasons.add("occluded")
                elif gap == 0 and not self._same_support(i, a, j, b):
                    reasons.add("ambiguous_first_layer")
        return reasons

    def _same_support(self, i, a, j, b):
        left = {v:w for v,w in zip(self.faces[i], a) if w}
        right = {v:w for v,w in zip(self.faces[j], b) if w}
        return len(left) < 3 and left == right


def _on_segment(p, tri):
    a, b = min(tri), max(tri)
    return a <= p <= b and orient(a,b,p) == 0
