"""Compute a closed material footprint for a requested same-index restoration.

A face is affected whenever one of its corners moves. All such faces and
the fixed boundary are checked, including faces outside the point-picking box.
"""
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

import numpy as np

from ._strip_geometry import Projection, Work, Unproved, area2, intersect, require, xy_to_uv
from .reference_snapshot import RESOLUTION_MM, VIEWS

TRIANGLE = [[Fraction(i == j) for i in range(3)] for j in range(3)]
MAX_PATCH_FACES = 512


@dataclass(frozen=True)
class Scope:
    """Operator-supplied measurement limits, never obtained from tool arguments."""
    pair_sha256: str
    current_sha256: str
    historical_sha256: str
    region: tuple
    licensed: tuple
    held: tuple
    radius_mm: float
    peak_mm: float
    total_mm: float
    repeat_mm: float
    extent: str = "inside_box"

    def check(self, pair, current, old, region):
        require(self.pair_sha256 == pair
                and self.current_sha256 == current.source["source"]["sha256"]
                and self.historical_sha256 == old.source["source"]["sha256"]
                and self.region == tuple(region), "different_scope")
        require(self.extent in ("inside_box", "registered_material")
                and all(type(v) in (int, float) and isfinite(v) and v > 0
                        for v in (self.radius_mm, self.peak_mm, self.total_mm, self.repeat_mm))
                and RESOLUTION_MM <= self.repeat_mm < .105, "invalid_limits")
        for group in (self.licensed, self.held):
            require(type(group) is tuple and all(type(i) is int and 0 <= i < len(current.world) for i in group)
                    and len(set(group)) == len(group), "invalid_indices")
        require(self.licensed and len(self.held) >= 3 and not set(self.licensed).intersection(self.held),
                "missing_independent_anchors")
        pins = current.world[list(self.held)]
        require(np.linalg.matrix_rank(pins-pins[0], tol=1e-9) >= 2, "degenerate_anchors")
        require(1000 * np.max(np.linalg.norm(pins-old.world[list(self.held)], axis=1)) <= self.repeat_mm,
                "changed_anchors")


def pair_delta(current, history):
    require(current.world.shape == history.world.shape and
            all(np.array_equal(a, history.mesh[k]) for k, a in current.mesh.items() if k != "world"),
            "topology_or_material_changed")
    require(all(current.source[k] == history.source[k] for k in
                ("units_m", "frame", "object_name", "skin_material_slots", "rendered_meshes"))
            and current.cameras == history.cameras, "different_pose_or_views")
    # Same-index ownership alone does not imply that chart coordinates coincide.
    require(np.array_equal(current.front.xy, history.front.xy), "lateral_displacement")
    return 1000*(current.front.depth-history.front.depth)


def choose_seed(current, old, points, delta, scope, diagnostic):
    stations = diagnostic["stations"] = []
    licensed = set(scope.licensed)
    for index, pt in enumerate(points):
        face = pt["triangle"]
        ids = current.faces[face]
        weights = pt["barycentric"]
        measured = float(weights @ delta[ids])
        row = dict(index=index, primary=index == len(points)//2, triangle=face,
                   matched_corners=len(set(ids) & licensed))
        stations.append(row)
        try:
            j, w, *_ = old.dual_hit(pt["pixel"])
            require(j == face and np.linalg.norm(w-np.array(weights)) <= 1e-7,
                    "different_historical_layer")
            row["current_minus_old_mm"] = measured
            require(abs(measured) > .105, "within_reference_tolerance")
            require(row["matched_corners"] == 3, "outside_licensed_triangle")
            require(np.min(np.sign(measured)*delta[ids]) >= -scope.repeat_mm, "opposite_corner")
        except Unproved as exc:
            row["reason"] = str(exc)
        else:
            row["reason"] = "supported_anchor"
    anchors = [row for row in stations if row["reason"] == "supported_anchor"]
    require(anchors, "no_supported_anchor")
    require(len({q["current_minus_old_mm"] > 0 for q in anchors}) == 1, "opposite_anchors")
    return max(anchors, key=lambda x:abs(x["current_minus_old_mm"])), anchors


def _cycle(boundary):
    next_vertex = {}
    for a, b in boundary:
        require(a not in next_vertex, "branched_boundary")
        next_vertex[a] = b
    require(len(next_vertex) >= 3 and set(next_vertex) == set(next_vertex.values()), "open_boundary")
    start = min(next_vertex)
    order, visited = [], set()
    v = start
    while v not in visited:
        order.append(v)
        visited.add(v)
        v = next_vertex[v]
    require(v == start and len(order) == len(next_vertex), "multiple_boundaries")
    return order


def footprint(surface, points, delta, scope, diagnostic, seed, anchors):
    sign = np.sign(seed["current_minus_old_mm"])
    origin = np.array(points[seed["index"]]["world_m"])
    licensed = set(scope.licensed)
    faces = surface.faces.tolist()
    around, edges = defaultdict(list), defaultdict(list)
    for i, (a,b,c) in enumerate(faces):
        for u,v in ((a,b),(b,c),(c,a)):
            around[u].append(i)
            edges[min(u,v),max(u,v)].append((i,u,v))
    touched, moving = set(), set()
    todo = list(faces[seed["triangle"]])
    while todo:
        v = todo.pop()
        if v in moving or abs(delta[v]) <= scope.repeat_mm:
            continue
        require(sign*delta[v] > 0, "mixed_change")
        require(v in licensed, "unlicensed_continuation")
        require(np.linalg.norm(surface.world[v]-origin)*1000 <= scope.radius_mm, "radius_exceeded")
        moving.add(v)
        for f in around[v]:
            if f not in touched:
                touched.add(f)
                require(len(touched) <= MAX_PATCH_FACES, "patch_budget_exceeded")
                todo.extend(faces[f])
    require(moving and all(q["triangle"] in touched for q in anchors), "disconnected_anchors")
    slot = surface.slots[seed["triangle"]]
    boundary, outer, sides = [], set(), []
    for (a,b), incident in edges.items():
        scoped = [q for q in incident if q[0] in touched]
        if not scoped:
            continue
        require(len(incident) == 2 and incident[0][1:] == incident[1][1:][::-1], "open_or_split_edge")
        i, j = incident[0][0], incident[1][0]
        require(surface.slots[i] == slot == surface.slots[j], "material_break")
        sides.append((i,j))
        if len(scoped) == 1:
            require(a not in moving and b not in moving, "moving_boundary")
            boundary.append(scoped[0][1:])
            outer.update({i,j} - touched)
    loop = _cycle(boundary)
    vertices = set(surface.faces[sorted(touched)].ravel().tolist())
    require(len(vertices) - len(sides) + len(touched) == 1, "non_disk_footprint")
    require(all(abs(delta[v]) <= scope.repeat_mm for v in vertices-moving), "unfixed_transition")
    diagnostic.update(anchor=seed["index"], vertices=sorted(moving), fixed_boundary=loop,
                      affected_faces=sorted(touched), fixed_count=len(vertices-moving),
                      max_boundary_change_mm=float(max(abs(delta[v]) for v in loop)),
                      boundary_mm=float(sum(np.linalg.norm(surface.world[a]-surface.world[b])
                                            for a,b in boundary)*1000))
    return sorted(moving), sorted(touched), sorted(outer), sides


def projected_extent(surface, ids, moving, scope, diagnostic):
    """Integrate projected areas, retaining even the small corner extensions."""
    low = scope.region[:2]
    high = scope.region[2:]
    outside = [i for i in moving if not np.all((surface.front.xy[i] >= low) & (surface.front.xy[i] < high))]
    box = [(low[0], low[1]), (high[0], low[1]), (high[0], high[1]), (low[0], high[1])]
    v = Projection(surface.world, surface.faces, surface.source["views"]["front"],
                   surface.front.clip, Work())
    mask = [xy_to_uv(p, v.scale, v.n) for p in box]
    total = excess = Fraction(0)
    partly, outside_box = [], False
    for i in ids:
        tri, _ = v.tri(i)
        measure = abs(area2(tri))
        require(measure, "projected_degeneracy")
        inside = abs(area2(intersect(tri, mask)))
        total += measure
        excess += measure - inside
        if inside < measure:
            partly.append(i)
        # The selection is half-open. Test actual corners, including zero-area contact.
        if any(not (mask[0][0] <= p[0] < mask[2][0] and mask[2][1] < p[1] <= mask[0][1]) for p in tri):
            outside_box = True
    diagnostic.update(projected_mm2=float(total*500000), outside_mm2=float(excess*500000),
                      outside_vertices=outside, extended_faces=partly, extent=scope.extent)
    require(not outside_box or scope.extent == "registered_material", "footprint_leaves_box")


def visible_faces(surface, ids, deadline):
    """Whole-face comparison in both views. Every competing triangle participates."""
    work = Work(deadline)
    require(np.all(surface.facing[ids]), "back_facing_or_grazing")
    for key, view in surface.views.items():
        projection = Projection(surface.world, surface.faces, surface.source["views"][key], view.clip, work)
        for i in ids:
            reasons = projection.check_patch(i, TRIANGLE)
            if reasons:
                raise Unproved(key + "_" + sorted(reasons)[0])
    return work.counts
