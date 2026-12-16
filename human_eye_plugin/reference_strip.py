"""Read-only material strips for two operator-registered orthographic sources.

The owner's same-index reference intent is a prerequisite. The computation
does not search other drafts, create frame tokens or advise a surface edit.
"""
from fractions import Fraction as Q
from math import isfinite, nextafter, sqrt

import numpy as np

from ._strip_geometry import (
    Projection, Unproved, Work, area2, bary, blend, intersect, mix, require, xy_to_uv,
)

SIDES = ("current", "historical")
VIEWS = ("front", "oblique")
LIMITS = (16384, 32768)


def _number(x):
    require(type(x) in (float, int) and isfinite(x), "unsupported_view")
    return Q(x)


def _request(req):
    require(set(req) == {"origin_xy_px", "direction_xy", "starts_mm",
                         "half_width_mm", "length_mm"}, "unsupported_view")
    require(all(type(req[k]) in (list, tuple) for k in ("origin_xy_px", "direction_xy", "starts_mm")),
            "unsupported_view")
    require(len(req["origin_xy_px"]) == len(req["direction_xy"]) == 2, "unsupported_view")
    x, y = map(_number, req["direction_xy"])
    # Exact signed cardinal unit directions in full-frame image space.
    require(x*x+y*y == 1, "unsupported_view")
    require(all(0 <= _number(z) <= 4096 for z in req["origin_xy_px"]), "outside_view")
    require(1 <= len(req["starts_mm"]) <= 32, "budget_exceeded")
    starts = list(map(_number, req["starts_mm"]))
    half, length = map(_number, (req["half_width_mm"], req["length_mm"]))
    require(0 < half <= 25 and 0 < length <= 50 and starts == sorted(set(starts))
            and 0 <= starts[0] <= starts[-1] <= 100, "unsupported_view")
    return starts, half, length


def _expand(x, upper):
    value = float(x)
    if (Q(value) < x if upper else Q(value) > x):
        return nextafter(value, float("inf") if upper else float("-inf"))
    return value


def _norm_bound(squared):
    n = sqrt(float(squared))
    return n if Q(n)**2 >= squared else nextafter(n, float("inf"))


class _Band:
    def __init__(self, req, front):
        self.front = front
        self.center = xy_to_uv(list(map(_number, req["origin_xy_px"])), front.scale, front.n)
        self.dx, self.dy = map(_number, req["direction_xy"])
        self.half = _number(req["half_width_mm"])

    def uv(self, u, v):
        return (self.center[0] + (u*self.dy + v*self.dx)/1000,
                self.center[1] + (u*self.dx - v*self.dy)/1000)

    def rectangle(self, start, end):
        return [self.uv(u,s) for u,s in ((-self.half,start),(self.half,start),
                                         (self.half,end),(-self.half,end))]

    def pixel(self, p):
        return [float(self.front.n * (Q(1,2)+p[0]/self.front.scale)),
                float(self.front.n * (Q(1,2)-p[1]/self.front.scale))]


def _component(polys, front, seed):
    """Adjacency only through oppositely directed original edges of positive length."""
    edges = {}
    graph = {i: set() for i in polys}
    for i, (_, weights) in polys.items():
        a, b, c = front.faces[i].tolist()
        for k, edge in enumerate(((b,c), (c,a), (a,b))):
            if sum(w[k] == 0 for w in weights) < 2:
                continue
            require(edge not in edges, "topology_mismatch")
            edges[edge] = i
            if edge[::-1] in edges:
                j = edges[edge[::-1]]
                graph[i].add(j)
                graph[j].add(i)
    if seed not in graph:
        return set()
    seen, todo = {seed}, [seed]
    while todo:
        for j in graph[todo.pop()]:
            if j not in seen:
                seen.add(j)
                todo.append(j)
    return seen


def _clipped(front, mask, indices):
    out = {}
    for i in indices:
        tri, _ = front.tri(i)
        if area2(tri):
            poly = intersect(tri, mask)
            if area2(poly):
                require(len(out) < 512, "budget_exceeded")
                out[i] = poly, [bary(tri, p) for p in poly]
    return out


def _identity(mesh, i):
    return dict(triangle_index=i, polygon_index=int(mesh["polygons"][i]),
                vertex_indices=mesh["triangles"][i].tolist(),
                loop_indices=mesh["triangle_loops"][i].tolist(),
                material_slot=int(mesh["material_slots"][i]))


def _corner(views, i, w, band):
    a, b = (views[k]["front"] for k in SIDES)
    tri, za = a.tri(i)
    _, zb = b.tri(i)
    current, historical = (mix(w, v.world_triangle(i)) for v in (a, b))
    delta = tuple((x-y)*1000 for x,y in zip(current,historical))
    signed = 1000 * (blend(w, za)-blend(w, zb))
    return (dict(barycentric=list(map(float,w)), current_world_m=list(map(float, current)),
                 historical_world_m=list(map(float, historical)),
                 current_front_xy_px=band.pixel(mix(w,tri))), signed, blend(delta,delta))


def _status(reasons):
    return dict(status="unknown" if reasons else "observed", reasons=sorted(reasons))


def _empty(start, end, reason):
    unavailable = {s: {k:_status(["not_evaluated"]) for k in VIEWS} for s in SIDES}
    return dict(start_mm=float(start), end_mm=float(end), **_status([reason]),
                correspondence=dict(same_ordered_surface=False, front_xy_equal=False, continuous=False),
                visibility=unavailable, pieces=[], bounds=None, continuous_from_origin=False)


def _segment(mesh, slots, views, band, domain, start, end):
    front = views["current"]["front"]
    old = views["historical"]["front"]
    mask = band.rectangle(start,end)
    clipped = _clipped(front, mask, sorted(domain))
    if not clipped:
        return _empty(start, end, "incomplete_coverage")
    reasons = set()
    area = sum(abs(area2(poly)) for poly, _ in clipped.values())
    if area != abs(area2(mask)):
        reasons.add("incomplete_coverage")
    if _component(clipped, front, next(iter(clipped))) != set(clipped):
        reasons.add("disconnected")
    if any(mesh["material_slots"][i] not in slots for i in clipped):
        reasons.add("material_mismatch")
    if any(front.tri(i)[0] != old.tri(i)[0] for i in clipped):
        reasons.add("projection_mismatch")
    visibility, pieces, depths, norms = {}, [], [], []
    for side in SIDES:
        visibility[side] = {}
        for name in VIEWS:
            failures = set()
            for i, (_, weights) in clipped.items():
                failures.update(views[side][name].check_patch(i, weights))
            visibility[side][name] = _status(failures)
            reasons.update(failures)
    for i, (_, weights) in clipped.items():
        corners = []
        for w in weights:
            corner, depth, norm2 = _corner(views,i,w,band)
            corners.append(corner)
            depths.append(depth)
            norms.append(norm2)
        pieces.append(dict(**_identity(mesh,i), corners=corners))
    bounds = None
    if not reasons:
        # Affine signed depth and convex norm attain maxima at polygon vertices.
        bounds = dict(front_depth_min_mm=_expand(min(depths),False),
                      front_depth_max_mm=_expand(max(depths),True),
                      max_abs_front_depth_mm=_expand(max(map(abs,depths)),True),
                      max_norm_mm=_norm_bound(max(norms)))
    topology = dict(same_ordered_surface="material_mismatch" not in reasons,
                    continuous=not reasons.intersection({"incomplete_coverage","disconnected"}),
                    front_xy_equal="projection_mismatch" not in reasons)
    return dict(start_mm=float(start), end_mm=float(end), **_status(reasons),
                correspondence=topology, visibility=visibility, bounds=bounds,
                pieces=pieces, projected_area_mm2=float(area*500000))


def _projected(meshes, sources, cameras, work):
    result = {}
    for side in SIDES:
        result[side] = {}
        for name in VIEWS:
            mesh = meshes[side]
            result[side][name] = Projection(mesh["world"], mesh["triangles"],
                                            sources[side]["views"][name],
                                            cameras[side][name]["clip"], work)
    return result


def _measure(meshes, sources, cameras, request, *, deadline=None):
    """Internal entry after the owner registration, source and clip checks."""
    starts, _, length = _request(request)
    work = Work(deadline)
    anchor = dict(origin_xy_px=request["origin_xy_px"])
    try:
        mesh, old = (meshes[side] for side in SIDES)
        require(len(mesh["world"]) == len(old["world"]) and
                all(np.array_equal(mesh[k], old[k]) for k in
                    ("triangles","polygons","triangle_loops","material_slots")), "topology_mismatch")
        views = _projected(meshes,sources,cameras,work)
        front = views["current"]["front"]
        band = _Band(request,front)
        i, w = front.first(band.center)
        slots = set(sources["current"]["skin_material_slots"])
        require(mesh["material_slots"][i] in slots, "material_mismatch")
        require(front.tri(i)[0] == views["historical"]["front"].tri(i)[0], "projection_mismatch")
        anchor.update(_identity(mesh,i), **_corner(views,i,w,band)[0], **_status([]))
        mask = band.rectangle(Q(0), starts[-1]+length)
        domain = _component(_clipped(front,mask,front.candidates(mask)),front,i)
        require(domain, "disconnected")
    except Unproved as exc:
        anchor.update(_status([str(exc)]))
        return anchor, [_empty(t,t+length,str(exc)) for t in starts], work.counts

    results = []
    complete = True
    covered = Q(0)
    for t in starts:
        try:
            segment = _segment(mesh, slots, views, band, domain, t, t+length)
        except Unproved as exc:
            segment = _empty(t,t+length,str(exc))
        complete = complete and covered >= t and segment["status"] == "observed"
        segment["continuous_from_origin"] = complete
        results.append(segment)
        covered = t+length
    return anchor, results, work.counts
