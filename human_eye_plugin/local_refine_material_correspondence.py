"""Native material identity for trusted reindexing and interior triangle fans."""

from collections import defaultdict
from itertools import pairwise
from time import perf_counter_ns

import numpy as np


CONTINUITY = "reindexed_intact_faces_or_interior_fans"
MATCH_EPSILON_MM = .008
FAN_PLANE_EPSILON_MM = .001
MAX_ROUNDS = 32
MAX_UNSEEDED = 8192


def _unique_coordinates(points):
    ordered = np.array(points, dtype="<f8", order="C", copy=True)
    ordered[ordered == 0] = 0.
    keys, indices, counts = np.unique(ordered.view("V24").ravel(), return_index=True, return_counts=True)
    return keys[counts == 1], indices[counts == 1]


def _adjacency(faces, count):
    a, b = faces.T, np.roll(faces, -1, axis=1).T
    edges = np.unique(np.concatenate((a.ravel().astype(np.int64)*count + b.ravel(),
                                      b.ravel().astype(np.int64)*count + a.ravel())))
    starts = np.r_[0, np.cumsum(np.bincount(edges//count, minlength=count))]
    return starts, edges % count


def _signatures(vertices, graph, known, remap=None):
    result = defaultdict(list)
    starts, neighbours = graph
    for vertex in vertices:
        near = neighbours[starts[vertex]:starts[vertex+1]]
        matched = near[known[near]]
        if len(matched) >= 3:
            signature = tuple(sorted(matched if remap is None else remap[matched]))
            result[signature].append(vertex)
    return result


def _corners(current, current_faces, previous, previous_faces, guard):
    ck, ci = _unique_coordinates(current)
    pk, pi = _unique_coordinates(previous)
    _, left, right = np.intersect1d(ck, pk, assume_unique=True, return_indices=True)
    match = np.full(len(current), -1, dtype=np.int32)
    reverse = np.full(len(previous), -1, dtype=np.int32)
    match[ci[left]] = pi[right]
    reverse[pi[right]] = ci[left]
    rounds = 0
    guard()
    if np.count_nonzero(match < 0) > MAX_UNSEEDED or np.count_nonzero(reverse < 0) > MAX_UNSEEDED:
        return match, reverse, len(left), rounds
    if np.any(match < 0):
        current_graph = _adjacency(current_faces, len(current))
        history_graph = _adjacency(previous_faces, len(previous))
        for _ in range(MAX_ROUNDS):
            guard()
            missing = np.flatnonzero(match < 0)
            if not len(missing):
                break
            candidates = _signatures(missing, current_graph, match >= 0, match)
            donors = _signatures(np.flatnonzero(reverse < 0), history_graph, reverse >= 0)
            count = 0
            for signature, a in candidates.items():
                b = donors.get(signature, ())
                if len(a) == len(b) == 1:
                    match[a[0]], reverse[b[0]] = b[0], a[0]
                    count += 1
            if not count:
                break
            rounds += 1
    return match, reverse, len(left), rounds


class FaceEdges:
    """Directed edge lookup on the actual native triangle rows."""

    def __init__(self, faces, vertex_count):
        offsets = faces.astype(np.int64) * vertex_count + np.roll(faces, -1, axis=1)
        self.count = vertex_count
        self.faces = faces
        order = np.argsort(offsets.ravel(), kind="stable")
        self.keys = offsets.ravel()[order]
        self.corners = order

    def along(self, start, end):
        key = int(start)*self.count + int(end)
        first = np.searchsorted(self.keys, key)
        last = np.searchsorted(self.keys, key, side="right")
        for index in self.corners[first:last]:
            triangle, col = divmod(int(index), 3)
            yield triangle, int(self.faces[triangle, (col+2) % 3])


def barycentric(point, triangle):
    first, u, v = triangle[0], triangle[1]-triangle[0], triangle[2]-triangle[0]
    uu, uv, vv = u@u, u@v, v@v
    determinant = uu*vv-uv*uv
    if not determinant > 0:
        return None
    p = point-first
    up, vp = u@p, v@p
    b, c = (up*vv-vp*uv)/determinant, (vp*uu-up*uv)/determinant
    return np.array([1-b-c, b, c])


class MaterialIndex:
    def __init__(self, current, faces, material, previous, previous_faces, previous_material, factor, guard):
        started = perf_counter_ns()
        self.current, self.previous = current, previous
        self.faces, self.previous_faces = faces, previous_faces
        self.material, self.previous_material = material, previous_material
        self.factor = factor
        self.corners, self.reverse, seeds, rounds = _corners(current, faces, previous, previous_faces, guard)
        self.old_edges = FaceEdges(previous_faces, len(previous))
        self.current_edges = FaceEdges(faces, len(current))
        guard()
        self.old_neighbours = None
        self.patches = {}
        self.cost = {"kind": CONTINUITY, "exact_unique_anchors": seeds, "corner_rounds": rounds,
                     "unmatched_current_corners": int(np.count_nonzero(self.corners < 0)),
                     "indexed_triangle_rows": len(faces)+len(previous_faces),
                     "index_wall_ns": perf_counter_ns()-started}

    def _patch(self, row):
        corners = self.corners[self.faces[row]]
        if (corners < 0).any():
            return None
        xyz = self.previous[corners]
        chosen, hubs = [], []
        for i, (start, end) in enumerate(pairwise([*corners, corners[0]])):
            opposite = int(corners[(i+2) % 3])
            valid = []
            for candidate, third in self.old_edges.along(start, end):
                if self.previous_material[candidate] != self.material[row]:
                    continue
                if third == opposite:
                    valid.append((candidate, None))
                elif self.reverse[third] < 0:
                    weights = barycentric(self.previous[third], xyz)
                    if (weights is not None and min(weights) > 1e-5
                            and np.linalg.norm(weights @ xyz - self.previous[third])*self.factor
                                <= FAN_PLANE_EPSILON_MM):
                        valid.append((candidate, third))
            if len(valid) != 1:
                return None
            candidate, hub = valid[0]
            chosen.append(candidate)
            hubs.append(hub)
        if len(set(hubs)) != 1 or len(set(chosen)) != (1 if hubs[0] is None else 3):
            return None
        return xyz, frozenset(chosen)

    def patch(self, row):
        if row not in self.patches:
            self.patches[row] = self._patch(row)
        return self.patches[row]

    def old_to_current(self, historical_row, old_point, guard):
        vertices = self.previous_faces[historical_row]
        mapped = self.reverse[vertices]
        unknown = np.flatnonzero(mapped < 0)
        if len(unknown) > 1:
            return None
        if not len(unknown):
            candidates = set(row for row, third in self.current_edges.along(*mapped[:2]) if third == mapped[2])
        else:
            if self.old_neighbours is None:
                self.old_neighbours = _adjacency(self.previous_faces, len(self.previous))
                guard()
            starts, near = self.old_neighbours
            hub = vertices[unknown[0]]
            boundary = self.reverse[near[starts[hub]:starts[hub+1]]]
            if len(boundary) != 3 or (boundary < 0).any():
                return None
            a,b,c = boundary
            candidates = {row for start,end in ((a,b),(b,a)) for row,third in self.current_edges.along(start,end)
                          if third == c}
        matches = []
        for row in sorted(candidates):
            patch = self.patch(row)
            if patch is not None and historical_row in patch[1]:
                weights = barycentric(old_point, patch[0])
                if (weights is not None and min(weights) >= -1e-5 and
                        np.linalg.norm(weights @ patch[0]-old_point)*self.factor <= MATCH_EPSILON_MM):
                    matches.append((row, weights @ self.current[self.faces[row]]))
        return matches[0] if len(matches) == 1 else None
