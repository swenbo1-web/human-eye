"""One fixed 005 replay. Reads public inputs before loading held-out scoring geometry."""

from argparse import ArgumentParser
from heapq import heappop, heappush
import json
from pathlib import Path

import numpy as np


def mesh_graph(vertices, faces):
    edges = np.concatenate((faces[:, :2], faces[:, 1:], faces[:, [2, 0]]))
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    graph = [[] for _ in vertices]
    for (a, b), length in zip(edges, np.linalg.norm(vertices[edges[:, 0]] - vertices[edges[:, 1]], axis=1)):
        graph[a].append((int(b), length))
        graph[b].append((int(a), length))
    return graph


def path_between(graph, start, end):
    distances = {start: 0.0}
    parent = {}
    pending = [(0.0, start)]
    while pending:
        distance, vertex = heappop(pending)
        if distance != distances[vertex]:
            continue
        if vertex == end:
            path = [end]
            while path[-1] != start:
                path.append(parent[path[-1]])
            return path[::-1]
        for neighbor, length in graph[vertex]:
            candidate = distance + length
            if candidate < distances.get(neighbor, float("inf")):
                distances[neighbor] = candidate
                parent[neighbor] = vertex
                heappush(pending, (candidate, neighbor))
    raise ValueError("unconnected stations")


def stats(distances, ids):
    selected = distances[ids]
    return dict(rms_mm=float(np.sqrt(np.mean(selected ** 2)) * 1000),
                p95_mm=float(np.quantile(selected, .95) * 1000), max_mm=float(selected.max() * 1000),
                worst_id=int(ids[np.argmax(selected)]))


def screen(verification):
    case = verification / "m6_image_correspondence_005/private"
    stations = verification / "m6_reference_refine_001/private/annotation/STATION_SOURCE_MAPPING.json"
    marks = []
    for row in json.loads(stations.read_bytes())["stations"]:
        weights = list(zip(row["barycentric_weights"], row["source_ids"]))
        marks.append(min(i for weight, i in weights if weight == max(row["barycentric_weights"])))
    with np.load(case / "consumer_cases/repair/input.npz", allow_pickle=False) as data:
        world = data["vertices_world"]
        np.testing.assert_array_equal(data["source_ids"], np.arange(len(world)))
        graph = mesh_graph(world, data["faces"])
        initial, transform = data["vertices_local"], data["matrix_world"][:3, :3]
        editable, region = data["I_ids"], data["F_source_ids"]
    segments = [path_between(graph, a, b) for a, b in zip(marks, marks[1:])]
    line = np.intersect1d(np.concatenate(segments), editable)
    ring = np.setdiff1d(np.intersect1d([j for i in line for j, _ in graph[i]], editable), line)
    with np.load(case / "final_verify/v2_repair_facts/readback.npz", allow_pickle=False) as data:
        original = data["vertices_local"]
    locked = original.copy()
    locked[line] = initial[line]
    tapered = locked.copy()
    tapered[ring] = (original[ring].astype(float) + initial[ring].astype(float)) / 2

    with np.load(case / "construction/normal_readback.npz", allow_pickle=False) as data:
        target = data["vertices_local"]
    damage = np.flatnonzero(np.any(initial != target, axis=1))
    assert np.isin(damage, editable).all() and len(damage) == 47
    healthy = np.setdiff1d(editable, damage)
    unmarked = np.setdiff1d(healthy, line)

    def distances(x, y):
        return np.linalg.norm((x.astype(float) - y.astype(float)) @ transform.T, axis=1)

    baseline = distances(initial, target)
    results = {}
    for tag, coords in (("base", original), ("line_locked", locked), ("one_ring", tapered), ("no_edit", initial)):
        error = distances(coords, target)
        motion = distances(coords, initial)
        scores = {}
        for domain, ids in (("damage", damage), ("roi", region)):
            scores[domain + "_improvement"] = 1 - np.linalg.norm(error[ids]) / np.linalg.norm(baseline[ids])
        results[tag] = dict(**scores, normal=stats(motion, healthy), unmarked_normal=stats(motion, unmarked),
                            changed_vertices=int(np.any(coords != initial, axis=1).sum()))
    return dict(station_ids=marks, editable_line_ids=line.tolist(), editable_ring_ids=ring.tolist(),
                damage_on_line=len(np.intersect1d(damage, line)), damage_in_ring=len(np.intersect1d(damage, ring)),
                damage=len(damage), healthy=len(healthy), unmarked_healthy=len(unmarked), scores=results)


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("verification", type=Path)
    print(json.dumps(screen(parser.parse_args().verification), indent=2, allow_nan=False))
