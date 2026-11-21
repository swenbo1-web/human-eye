"""Construct the frozen five-station contour from damaged mesh inputs only.

No files are opened here.  In particular, annotation ``world``, image coordinates,
damage labels, and target geometry are never used.  Source IDs are vertex rows.
"""

from collections.abc import Mapping
import heapq
import math
import numbers

import numpy as np
from scipy.sparse import csr_matrix


def _integer_ids(values, name, vertex_count):
    """Validate IDs without silently truncating floats or accepting booleans."""
    array = np.asarray(values, dtype=object)
    if array.ndim != 1:
        raise ValueError(f"{name} must be a one-dimensional integer sequence")
    if array.size == 0:
        return np.empty(0, dtype=np.int64)
    if any(
        not isinstance(value, numbers.Integral) or isinstance(value, (bool, np.bool_))
        for value in array
    ):
        raise ValueError(f"{name} must contain integer source IDs")
    if np.any(array < 0) or np.any(array >= vertex_count):
        raise ValueError(f"{name} contains a source ID outside the vertex rows")
    return array.astype(np.int64)


def _station_anchors(mapping, vertex_count):
    if not isinstance(mapping, Mapping):
        raise ValueError("mapping must be an object containing stations")
    stations = mapping.get("stations")
    if not isinstance(stations, (list, tuple)) or len(stations) != 5:
        raise ValueError("mapping must contain exactly five ordered stations")
    anchors = []
    for station_number, station in enumerate(stations):
        if not isinstance(station, Mapping):
            raise ValueError(f"station {station_number} must be an object")
        ids = _integer_ids(
            station.get("source_ids"), f"station {station_number} source_ids", vertex_count
        )
        weights = np.asarray(station.get("barycentric_weights"))
        if ids.shape != (3,) or weights.shape != (3,):
            raise ValueError(f"station {station_number} must have three IDs and weights")
        if weights.dtype.kind not in "iuf" or not np.all(np.isfinite(weights)):
            raise ValueError(f"station {station_number} weights must be finite numbers")
        if np.any(weights < 0):
            raise ValueError(f"station {station_number} weights must be nonnegative")
        # Keep station order; only exact equality to the largest weight is a tie.
        maximum = weights.max()
        anchors.append(int(ids[weights == maximum].min()))
    return anchors


def _mesh_graph(vertices_world, faces):
    vertices = np.asarray(vertices_world)
    if vertices.ndim != 2 or vertices.shape[1] != 3 or len(vertices) == 0:
        raise ValueError("vertices_world must have shape (N, 3), with N > 0")
    if vertices.dtype.kind not in "iuf" or not np.all(np.isfinite(vertices)):
        raise ValueError("vertices_world must contain finite real coordinates")
    vertices = vertices.astype(np.float64, copy=False)
    triangles = np.asarray(faces)
    if triangles.ndim != 2 or triangles.shape[1] != 3:
        raise ValueError("faces must have shape (M, 3)")
    if triangles.size and triangles.dtype.kind not in "iu":
        raise ValueError("faces must contain integer source IDs")
    if np.any(triangles < 0) or np.any(triangles >= len(vertices)):
        raise ValueError("faces contain a source ID outside the vertex rows")
    triangles = triangles.astype(np.int64, copy=False)
    edges = np.concatenate(
        (triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]), axis=0
    )
    # Deduplicate before constructing CSR: sparse duplicate summation would alter
    # lengths on shared edges.  Self loops cannot help a shortest mesh path.
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    edges = edges[edges[:, 0] != edges[:, 1]]
    lengths = np.linalg.norm(vertices[edges[:, 0]] - vertices[edges[:, 1]], axis=1)
    if not np.all(np.isfinite(lengths)):
        raise ValueError("world edge length is not finite")
    graph = csr_matrix(
        (
            np.concatenate((lengths, lengths)),
            (
                np.concatenate((edges[:, 0], edges[:, 1])),
                np.concatenate((edges[:, 1], edges[:, 0])),
            ),
        ),
        shape=(len(vertices), len(vertices)),
    )
    graph.sort_indices()
    # Explicit zero-length edges remain stored and traversable.
    return graph


def _shortest_path(graph, source, target):
    """Dijkstra over sorted CSR, with explicit stable source-ID tie handling.

    Queue order is (exact accumulated float64 distance, source ID).  Equal
    distances to an unsettled vertex choose the smaller predecessor source ID.
    A settled predecessor is never rewritten, including across zero-length
    edges, so path reconstruction cannot cycle.  No tolerance changes the loss.
    """
    distances = np.full(graph.shape[0], np.inf)
    predecessors = np.full(graph.shape[0], -1, dtype=np.int64)
    settled = np.zeros(graph.shape[0], dtype=bool)
    distances[source] = 0.0
    queue = [(0.0, source)]
    while queue:
        distance, vertex = heapq.heappop(queue)
        if settled[vertex] or distance != distances[vertex]:
            continue
        settled[vertex] = True
        if vertex == target:
            path = [target]
            while path[-1] != source:
                path.append(int(predecessors[path[-1]]))
            return list(reversed(path)), float(distance)
        start, end = graph.indptr[vertex : vertex + 2]
        for neighbor, weight in zip(graph.indices[start:end], graph.data[start:end]):
            neighbor = int(neighbor)
            if settled[neighbor]:
                continue
            candidate = distance + float(weight)
            if candidate < distances[neighbor]:
                distances[neighbor] = candidate
                predecessors[neighbor] = vertex
                heapq.heappush(queue, (candidate, neighbor))
            elif candidate == distances[neighbor] and (
                predecessors[neighbor] < 0 or vertex < predecessors[neighbor]
            ):
                predecessors[neighbor] = vertex
    raise ValueError(f"no triangle-edge path between station anchors {source} and {target}")


def build_contour(vertices_world, faces, editable_ids, mapping):
    """Return four station paths, their union, editable line, and editable ring.

    The caller supplies current damaged WORLD coordinates, real triangle rows,
    editable source IDs I, and the original five-station mapping.  Each anchor
    maximizes its station's weight; exact weight ties select the smallest ID.
    Paths use the complete mesh before intersection with I. ``station_paths``
    keeps station order and both endpoints. ``full_line``, ``line`` and ``ring``
    are sorted unique integer lists. ``line = full_line intersect I``; ``ring``
    is the one-edge neighborhood of that intersected line, restricted to I and
    excluding the line.  No second ring is included.

    ``station_path_lengths`` gives WORLD lengths for the four ordered segments;
    ``total_path_length`` sums those segment lengths (shared edges count once
    per traversed segment).  Inputs are never modified.  Disconnected stations
    and invalid inputs raise ValueError, without substitute stations or paths.
    """
    graph = _mesh_graph(vertices_world, faces)
    anchors = _station_anchors(mapping, graph.shape[0])
    editable = set(_integer_ids(editable_ids, "editable_ids", graph.shape[0]).tolist())
    station_paths, path_lengths = [], []
    for source, target in zip(anchors[:-1], anchors[1:]):
        path, length = _shortest_path(graph, source, target)
        station_paths.append(path)
        path_lengths.append(length)
    full_line = {vertex for path in station_paths for vertex in path}
    line = full_line & editable
    neighbors = set()
    for vertex in sorted(line):
        start, end = graph.indptr[vertex : vertex + 2]
        neighbors.update(graph.indices[start:end].tolist())
    ring = (neighbors & editable) - line
    return {
        "anchors": anchors,
        "station_paths": station_paths,
        "full_line": sorted(full_line),
        "line": sorted(line),
        "ring": sorted(ring),
        "station_path_lengths": path_lengths,
        "total_path_length": math.fsum(path_lengths),
    }
