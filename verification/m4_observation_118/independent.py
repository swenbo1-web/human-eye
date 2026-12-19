"""Verify pinned station gaps from world rays, without any runtime predicates.

Reuse the 113 offline determinant audit for the complete front section. Each
piece is then a ruled family of parallel oblique rays through the world trace.
Clip the ray parameter domain separately against each intersecting face and
the two camera planes. Test linear depth on that closed domain.
"""
from fractions import Fraction as Q

import numpy as np

from verification.m4_m6_current_point_113 import profile_intervals as g


def _limit(a, b, f, h):
    """Intersect [a,b] with f*(1-t)+h*t >= 0."""
    if f < 0 and h < 0:
        return None
    if f < 0:
        a = max(a, f/(f-h))
    if h < 0:
        b = min(b, f/(f-h))
    return (a,b) if a <= b else None


def _clipped(corners, origins, direction, near, far):
    # Count endpoints exactly on a clip plane as possible obstacles.
    p = g._piece(corners, origins, direction, (-float("inf"), float("inf")))
    if p is None:
        return
    z0, z1 = p[2][3], p[3][3]
    cut = _limit(p[0], p[1], z0-near, z1-near)
    if cut:
        cut = _limit(*cut, far-z0, far-z1)
    if cut:
        return *cut, *p[2:]


def audit(arrays, views, cameras, raw):
    front = views["front"]
    oblique = views["oblique"]
    clip = cameras["front"]["clip"]
    near, far = map(Q, cameras["oblique"]["clip"])
    profile = raw["profile"]
    axis = int(profile["image_axis"] == "y")
    points = [p["pixel"] for p in profile["stations"]]
    ends = [points[0], points[-1]]
    along = [Q(p[axis]) for p in points]
    stops = [(x-along[0])/(along[-1]-along[0]) for x in along]
    spans = []
    g.trace_profile(arrays, front, clip, ends, raw["point"]["material_slot"],
                    profile["front_path"], spans_out=spans)
    if len(stops) != 5 or not spans:
        raise ValueError("missing_trace")
    origins, direction = g._rays(front, ends)
    cols = list(zip(*oblique["world_camera"][:3]))
    x, y, z, center = map(g._point, cols)
    normal, right, up = g._cross(x, y), g._cross(y, z), g._cross(z, x)
    denom = g._dot(z, normal)
    rays = tuple(-component for component in z)
    side = Q(oblique["scale"])/2
    faces, world = arrays["triangles"], arrays["world"]
    cache = {}

    def tri(i):
        if i not in cache:
            cache[i] = list(map(g._point, world[faces[i]]))
        return cache[i]

    # Conservative search only. Test all returned world triangles exactly.
    m = np.asarray(oblique["world_camera"], dtype=float)
    local = (world - m[:3, 3]) @ np.linalg.inv(m[:3,:3]).T
    aabb = local[faces, :2]
    pad = 1e-10*max(1.,np.abs(world).max(),np.abs(m).max())
    lows, highs = aabb.min(axis=1)-pad, aabb.max(axis=1)+pad

    segments = checked = overlaps = 0
    intervals, blocked = [], []
    for start, stop in zip(stops, stops[1:]):
        state = "visible"
        cursor = start
        for face, u, v in spans:
            left, rightmost = max(u,start), min(v, stop)
            if rightmost <= left:
                continue
            if cursor != left:
                raise ValueError("missing_part")
            cursor = rightmost
            segments += 1
            segment = g._piece(tri(face), origins, direction, clip)
            starts, uv, depths = [], [], []
            for t in (left, rightmost):
                p = tuple(a+(b-a)*t+r*g._depth(segment,t)
                          for a,b,r in zip(*origins,direction))
                delta = g._sub(p, center)
                d = -g._dot(delta, normal)/denom
                uv.append([g._dot(delta, n)/denom for n in (right, up)])
                depths.append(d)
                starts.append(tuple(c+d*r for c,r in zip(p,z)))
            if not all(near < d < far for d in depths) or any(abs(a) >= side for q in uv for a in q):
                if state == "visible":
                    state = "unknown"
                continue
            footprint = np.asarray(uv, dtype=float)
            current = g._piece(tri(face), starts, rays, (near,far))
            if current[:2] != (0,1) or [current[2][3], current[3][3]] != depths:
                raise ValueError("different_material")
            ids = np.flatnonzero(((lows <= footprint.max(0)) & (highs >= footprint.min(0))).all(axis=1))
            for i in ids:
                if i == face:
                    continue
                checked += 1
                other = _clipped(tri(i), starts, rays, near, far)
                if other is None:
                    continue
                overlaps += 1
                lo, hi = other[:2]
                sign = lambda t: g._depth(current,t)-g._depth(other,t)
                if max(sign(lo),sign(hi)) > 0:
                    t0,t1 = _limit(lo,hi,sign(0),sign(1))
                    base = lambda t: left+t*(rightmost-left)
                    width_px = abs(along[-1]-along[0]) * (base(t1)-base(t0))
                    blocked.append(dict(gap=len(intervals), material_face=int(face),
                                        nearer_face=int(i), width_px=float(width_px),
                                        t=float(base((t0+t1)/2)),
                                        separation_mm=float(sign((t0+t1)/2)*1000)))
                for t in (lo, (lo+hi)/2, hi):
                    diff = g._depth(other,t) - g._depth(current,t)
                    if diff < 0:
                        state = "occluded"
                    elif diff == 0 and state == "visible":
                        if g._support(faces[face], current, t) != g._support(faces[i], other, t):
                            state = "unknown"
        if cursor != stop:
            raise ValueError("missing_end")
        intervals.append(state)
    return dict(intervals=intervals, pieces=segments, comparisons=checked, overlaps=overlaps,
                blocked=blocked)
