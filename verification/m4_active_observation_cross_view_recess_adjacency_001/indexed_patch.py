"""Bounded patch traversal over one index of the original ordered source edges."""
from collections import deque
import ctypes
from ctypes import wintypes
from time import perf_counter_ns, process_time_ns

import numpy as np

EXTENT_M = 0.045
EDGE_HOPS = 24
FACE_LIMIT = 4096
EDGE_LIMIT = 3 * FACE_LIMIT
_BOUNDARY = -1
_REPEATED_FACE = -2
_NONMANIFOLD = -3
_SELF = -4


class _MemoryCounters(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in (
            "peak", "current", "paged_peak", "paged", "nonpaged_peak", "nonpaged", "pagefile", "peak_pagefile"
        )
    ]


def _working_set():
    if not hasattr(ctypes, "windll"):
        return None
    current_process = ctypes.windll.kernel32.GetCurrentProcess
    current_process.restype = wintypes.HANDLE
    memory_info = ctypes.windll.psapi.GetProcessMemoryInfo
    memory_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MemoryCounters), wintypes.DWORD]
    memory_info.restype = wintypes.BOOL
    info = _MemoryCounters()
    info.size = ctypes.sizeof(info)
    if memory_info(current_process(), ctypes.byref(info), info.size):
        return {"current_bytes": int(info.current), "process_peak_bytes": int(info.peak)}
    return None


class IndexedPatch:
    """Traverse only globally manifold original edges with local endpoints and faces."""

    def __init__(self, world, faces, *, deadline_ns=None, face_limit=FACE_LIMIT,
                 edge_limit=EDGE_LIMIT, deadline_clock=perf_counter_ns):
        if not (1 <= face_limit <= FACE_LIMIT and 1 <= edge_limit <= EDGE_LIMIT):
            raise ValueError("patch budget exceeds the frozen bounded traversal")
        self.world = world
        self.faces = faces
        self.deadline_ns = deadline_ns
        self.deadline_clock = deadline_clock
        self.face_limit = face_limit
        self.edge_limit = edge_limit
        self.anchors = []
        self._neighbor, self.build = self._build_index()

    def _build_index(self):
        started, cpu = perf_counter_ns(), process_time_ns()
        before = _working_set()
        world, faces = self.world, self.faces
        if (world.ndim != 2 or world.shape[1] != 3 or world.dtype.kind != "f"
                or not np.isfinite(world).all() or faces.ndim != 2 or faces.shape[1] != 3
                or faces.dtype.kind not in "iu" or (faces.size and (faces.min() < 0 or faces.max() >= len(world)))):
            raise ValueError("invalid ordered source geometry for patch index")

        first = faces.ravel()
        second = faces[:, [1, 2, 0]].ravel()
        valid = np.flatnonzero(first != second)
        left = np.minimum(first[valid], second[valid])
        right = np.maximum(first[valid], second[valid])
        order = np.lexsort((right, left))
        slots = valid[order]
        left, right = left[order], right[order]
        neighbors = np.full((len(faces), 3), _BOUNDARY, dtype=np.int64)
        neighbors.flat[first == second] = _SELF
        run_sizes = np.empty(0, dtype=np.int64)
        distinct_pairs, repeated_pair_count = 0, 0
        if len(slots):
            breaks = np.flatnonzero((left[1:] != left[:-1]) | (right[1:] != right[:-1])) + 1
            starts = np.r_[0, breaks, len(slots)]
            run_sizes = np.diff(starts)
            pairs = starts[:-1][run_sizes == 2]
            left_slot, right_slot = slots[pairs], slots[pairs + 1]
            different = left_slot // 3 != right_slot // 3
            repeated_pair_count = int(np.count_nonzero(~different))
            neighbors.flat[left_slot[~different]] = _REPEATED_FACE
            neighbors.flat[right_slot[~different]] = _REPEATED_FACE
            neighbors.flat[slots[np.repeat(run_sizes >= 3, run_sizes)]] = _NONMANIFOLD
            left_slot, right_slot = left_slot[different], right_slot[different]
            distinct_pairs = len(left_slot)
            neighbors.flat[left_slot] = right_slot // 3
            neighbors.flat[right_slot] = left_slot // 3
        neighbors.setflags(write=False)
        return neighbors, {
            "source_faces_scanned_once": len(faces),
            "source_vertices_validated": len(world),
            "original_edge_slots_scanned_once": faces.size,
            "nonself_edge_occurrences": len(valid),
            "distinct_undirected_edges": len(run_sizes),
            "one_incident_occurrence_edges": int(np.count_nonzero(run_sizes == 1)),
            "two_distinct_incident_face_edges": distinct_pairs,
            "two_occurrences_in_same_face_excluded": repeated_pair_count,
            "three_or_more_incident_occurrences_excluded": int(np.count_nonzero(run_sizes >= 3)),
            "retained_index_bytes": neighbors.nbytes,
            "process_memory_before": before,
            "process_memory_after": _working_set(),
            "wall_ns": perf_counter_ns() - started,
            "cpu_ns": process_time_ns() - cpu,
        }

    def _expired(self):
        return self.deadline_ns is not None and self.deadline_clock() >= self.deadline_ns

    def patch(self, world, faces, boxes, center, start):
        """Return the deterministic original BFS paths and actual admitted face count."""
        if world is not self.world or faces is not self.faces:
            raise ValueError("indexed traversal did not receive the bound ordered source arrays")
        lo, hi = boxes
        point = np.asarray(center)
        if lo.shape != hi.shape or lo.shape != (len(faces), 3):
            raise ValueError("original face bounds do not bind the source array")
        if start < 0 or start >= len(faces) or point.shape != (3,) or not np.isfinite(point).all():
            raise ValueError("invalid local patch anchor")

        start = int(start)
        started, cpu = perf_counter_ns(), process_time_ns()
        paths = {start: [start]}
        pending = deque([start])
        checked_faces = {}
        checked_vertices = {}
        low, high = point - EXTENT_M, point + EXTENT_M
        counts = {
            "source_triangle": start, "admitted_faces": 1, "dequeued_faces": 0,
            "expanded_manifold_faces": 0, "hop_boundary_faces": 0, "maximum_admitted_hops": 0,
            "attempted_edge_slots": 0, "eligible_manifold_edge_slots": 0,
            "self_edge_slots": 0, "boundary_edge_slots": 0, "repeated_face_edge_slots": 0,
            "nonmanifold_edge_slots": 0, "strict_incidence_rejections": 0,
            "endpoint_pair_tests": 0, "closed_cube_endpoint_pairs": 0, "closed_cube_directed_links": 0,
            "admitted_transitions": 0, "next_face_at_limit": None, "face_limit": self.face_limit,
            "ambiguous_original_edge": None,
            "edge_attempt_limit": self.edge_limit, "edge_hops": EDGE_HOPS, "extent_m": EXTENT_M,
            "whole_box_scans": 0, "cutoff": None,
        }

        def candidate_face(row):
            if row not in checked_faces:
                checked_faces[row] = bool(np.all(lo[row] <= high) and np.all(hi[row] >= low))
            return checked_faces[row]

        def endpoint_status(index):
            if index not in checked_vertices:
                vertex = world[index]
                inside_difference = np.all(np.abs(vertex - point) <= EXTENT_M)
                inside_bounds = np.all(low <= vertex) and np.all(vertex <= high)
                # If either original absolute-difference test fails the edge is already
                # excluded. Its bounding coordinates matter only for a valid endpoint pair.
                checked_vertices[index] = (inside_difference, inside_bounds)
            return checked_vertices[index]

        def finish(cutoff=None):
            counts.update(admitted_faces=len(paths), cutoff=cutoff,
                          face_aabb_tests=len(checked_faces), endpoint_vertex_tests=len(checked_vertices),
                          wall_ns=perf_counter_ns() - started, cpu_ns=process_time_ns() - cpu)
            self.anchors.append(counts)
            return ({} if cutoff else paths), len(paths)

        while pending:
            if self._expired():
                return finish("deadline")
            face = pending.popleft()
            counts["dequeued_faces"] += 1
            distance = len(paths[face]) - 1
            if distance >= EDGE_HOPS:
                counts["hop_boundary_faces"] += 1
                continue
            if not candidate_face(face):
                continue
            counts["expanded_manifold_faces"] += 1
            neighbors = set()
            for slot, next_face in enumerate(self._neighbor[face]):
                if self._expired():
                    return finish("deadline")
                if counts["attempted_edge_slots"] == self.edge_limit:
                    return finish("edge_attempt_limit")
                counts["attempted_edge_slots"] += 1
                if next_face == _SELF:
                    counts["self_edge_slots"] += 1
                    continue
                if next_face == _BOUNDARY:
                    counts["boundary_edge_slots"] += 1
                    continue
                if next_face == _REPEATED_FACE:
                    counts["repeated_face_edge_slots"] += 1
                elif next_face == _NONMANIFOLD:
                    counts["nonmanifold_edge_slots"] += 1
                else:
                    counts["eligible_manifold_edge_slots"] += 1
                counts["endpoint_pair_tests"] += 1
                left, right = int(faces[face, slot]), int(faces[face, (slot + 1) % 3])
                left_diff, left_bounds = endpoint_status(left)
                right_diff, right_bounds = endpoint_status(right)
                if not (left_diff and right_diff):
                    continue
                counts["closed_cube_endpoint_pairs"] += 1
                if not (left_bounds and right_bounds):
                    # The original uses both binary64 forms. In this sliver,
                    # a triangle's third vertex can change which incident rows
                    # survive the full AABB filter. Make no local proof.
                    counts["ambiguous_original_edge"] = sorted((left, right))
                    return finish("endpoint_rounding_ambiguity")
                if next_face < 0:
                    counts["strict_incidence_rejections"] += 1
                    continue
                next_face = int(next_face)
                if candidate_face(next_face):
                    counts["closed_cube_directed_links"] += 1
                    neighbors.add(next_face)
            for neighbor in sorted(neighbors):
                if neighbor in paths:
                    continue
                if len(paths) == self.face_limit:
                    counts["next_face_at_limit"] = neighbor
                    return finish("admitted_face_limit")
                paths[neighbor] = [*paths[face], neighbor]
                pending.append(neighbor)
                counts["admitted_transitions"] += 1
                counts["maximum_admitted_hops"] = max(counts["maximum_admitted_hops"], distance + 1)
        return finish()

    def report(self):
        return {"build": self.build, "anchors": self.anchors}
