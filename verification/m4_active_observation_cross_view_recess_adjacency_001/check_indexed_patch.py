"""Synthetic equality and rejection controls for the original-edge index."""
from collections import defaultdict
from hashlib import file_digest
from pathlib import Path
from runpy import run_path
import argparse
import json
import sys

import numpy as np

ADJACENCY = Path(__file__).resolve().parents[1]
OLD = ADJACENCY.parent / "study/execution/recess.py"
VISIBLE = ADJACENCY.parents[1] / "M4-ACTIVE-OBSERVATION-VISIBLE-PIXEL-CONTINUATION-001/execution"
sys.path.insert(0, str(VISIBLE))
sys.path.insert(0, str(ADJACENCY / "execution"))

from indexed_patch import IndexedPatch, EXTENT_M, EDGE_HOPS, FACE_LIMIT, EDGE_LIMIT


def bounds(world, faces):
    triangles = world[faces]
    return triangles.min(axis=1), triangles.max(axis=1)


def reference_without_box_cap(world, faces, face_boxes, center, start):
    """Enumerate the closed box and derive paths from original edge incidence."""
    incidences = defaultdict(list)
    for face, (lower, upper) in enumerate(zip(*face_boxes, strict=True)):
        if np.any(lower > center + EXTENT_M) or np.any(upper < center - EXTENT_M):
            continue
        a, b, c = (int(vertex) for vertex in faces[face])
        for pair in ((a, b), (b, c), (c, a)):
            u, v = sorted(pair)
            if u == v or any(np.abs(world[index] - center).max() > EXTENT_M for index in (u, v)):
                continue
            incidences[u, v].append(face)
    adjacent = defaultdict(set)
    for rows in incidences.values():
        if len(rows) == 2 and rows[0] != rows[1]:
            p, q = rows
            adjacent[p].add(q)
            adjacent[q].add(p)
    paths = {start: [start]}
    wave = [start]
    for _ in range(EDGE_HOPS):
        next_wave = []
        for face in wave:
            for neighbor in sorted(adjacent[face]):
                if neighbor not in paths:
                    paths[neighbor] = paths[face] + [neighbor]
                    next_wave.append(neighbor)
        wave = next_wave
        if not wave:
            break
    return paths


def strip(n):
    axes = np.arange(n + 2)
    vertices = np.column_stack((axes * .0005, (axes % 2) * .0007, np.zeros_like(axes)))
    faces = np.column_stack(tuple(np.arange(n, dtype=np.int64) + i for i in range(3)))
    return vertices, faces


def independent_sheets(n):
    x = np.linspace(-.001, .001, n)
    body = np.column_stack((x, x * 0, x * 0))
    xy = np.array([[0., 0., 0.], [.001, 0., 0.], [0., .001, 0.]])
    world = (body[:, None, :] + xy).reshape((-1, 3))
    faces = np.arange(len(world), dtype=np.int64).reshape((-1, 3))
    return world, faces


def stage(engine):
    row = engine.anchors[-1]
    assert row["whole_box_scans"] == 0
    assert row["admitted_faces"] <= row["face_limit"] <= FACE_LIMIT
    assert row["attempted_edge_slots"] <= row["edge_attempt_limit"] <= EDGE_LIMIT
    assert row["maximum_admitted_hops"] <= EDGE_HOPS
    return row


def compared(old, world, faces, center, start, *, engine=None):
    mesh_bounds = bounds(world, faces)
    engine = engine or IndexedPatch(world, faces)
    same = reference_without_box_cap(world, faces, mesh_bounds, center, start)
    expected, old_count = old(world, faces, mesh_bounds, center, start)
    actual, count = engine.patch(world, faces, mesh_bounds, center, start)
    assert list(actual.items()) == list(same.items())
    assert old_count > FACE_LIMIT or list(expected.items()) == list(actual.items())
    assert count == len(actual) == stage(engine)["admitted_faces"]
    return actual, old_count, engine


def validate():
    old_module = run_path(str(OLD))
    assert old_module["POLICY"]["local_edge_hops"] == EDGE_HOPS
    assert old_module["POLICY"]["local_face_limit"] == FACE_LIMIT
    assert old_module["POLICY"]["local_extent_m"] == EXTENT_M
    old = old_module["local_patch"]
    zero = np.zeros(3)
    outputs = {}

    world, faces = strip(38)
    paths, count, engine = compared(old, world, faces, zero, 0)
    assert count == 38 and list(paths) == list(range(25)) and paths[24] == list(range(25))
    outputs["exact_twenty_four_edge_hops"] = stage(engine)

    world = np.array([[.045, .001, 0.], [.045, -.001, 0.],
                      [.046, 0., .001], [.047, 0., -.001]])
    faces = np.array([[0, 1, 2], [1, 0, 3]])
    paths, _, engine = compared(old, world, faces, zero, 0)
    assert len(paths) == 2
    outputs["closed_boundary_includes_both_edge_endpoints"] = stage(engine)
    world = world.copy()
    world[0, 0] = np.nextafter(EXTENT_M, np.inf)
    paths, _, engine = compared(old, world, faces, zero, 0)
    assert paths == {0: [0]}
    outputs["nextafter_endpoint_blocks_edge"] = stage(engine)

    center = np.array([np.spacing(EXTENT_M) / 2, 0., 0.])
    rounded_high = float(center[0] + EXTENT_M)
    ambiguous = np.nextafter(rounded_high, np.inf)
    assert ambiguous > rounded_high and abs(ambiguous - center[0]) == EXTENT_M
    world = np.array([[ambiguous, .001, 0.], [ambiguous, -.001, 0.],
                      [-.006, 0., 0.], [.042, 0., .001], [.046, 0., -.001]])
    faces = np.array([[0, 1, 2], [1, 0, 3], [0, 1, 4]])
    mesh_bounds = bounds(world, faces)
    legacy, count = old(world, faces, mesh_bounds, center, 0)
    assert legacy == {0: [0], 1: [0, 1]} and count == 2
    engine = IndexedPatch(world, faces)
    paths, count = engine.patch(world, faces, mesh_bounds, center, 0)
    outcome = stage(engine)
    assert not paths and count == 1 and outcome["cutoff"] == "endpoint_rounding_ambiguity"
    assert outcome["ambiguous_original_edge"] == [0, 1] and outcome["nonmanifold_edge_slots"] == 1
    outputs["binary64_endpoint_ambiguity_rejects_local_incidence_disagreement"] = {
        "center_x_hex": float(center[0]).hex(), "rounded_high_hex": rounded_high.hex(),
        "nextafter_hex": float(ambiguous).hex(), "absolute_difference_hex": float(ambiguous - center[0]).hex(),
        "legacy_in_box_faces": len(legacy), "anchor": outcome,
    }

    world = np.array([[0., 0., 0.], [0., .003, 0.], [0., 0., .005],
                      [0., 0., -.006], [0., 0., .500]])
    faces = np.array([[0, 1, 2], [1, 0, 3], [0, 1, 4]])
    paths, _, engine = compared(old, world, faces, zero, 0)
    assert paths == {0: [0]} and engine.build["three_or_more_incident_occurrences_excluded"] == 1
    outputs["nonmanifold_with_remote_third_vertex"] = {"build": engine.build, "anchor": stage(engine)}
    faces = np.array([[0, 1, 0], [1, 0, 3]])
    paths, _, engine = compared(old, world, faces, zero, 0)
    assert paths == {0: [0]}
    outputs["two_repeated_occurrences_plus_other_face_remains_excluded"] = stage(engine)
    faces = np.array([[0, 1, 0]])
    paths, _, engine = compared(old, world, faces, zero, 0)
    assert paths == {0: [0]} and engine.build["two_occurrences_in_same_face_excluded"] == 1
    outputs["edge_occurrences_must_be_from_distinct_faces"] = {"build": engine.build, "anchor": stage(engine)}

    world, faces = independent_sheets(FACE_LIMIT + 8)
    paths, old_count, engine = compared(old, world, faces, zero, 0)
    assert paths == {0: [0]} and old_count > FACE_LIMIT and stage(engine)["face_aabb_tests"] == 1
    outputs["crowded_disconnected_box_and_overlapping_layers"] = {
        "old_box_faces": old_count, "uncapped_paths": len(paths), "build": engine.build, "anchor": stage(engine)
    }

    world, faces = strip(32)
    mesh_bounds = bounds(world, faces)
    engine = IndexedPatch(world, faces, face_limit=4)
    paths, count = engine.patch(world, faces, mesh_bounds, zero, 0)
    assert not paths and count == 4 and stage(engine)["cutoff"] == "admitted_face_limit"
    assert stage(engine)["next_face_at_limit"] == 4
    outputs["strict_admitted_face_limit"] = stage(engine)
    engine = IndexedPatch(world, faces, edge_limit=2)
    paths, count = engine.patch(world, faces, mesh_bounds, zero, 0)
    assert not paths and count == 1 and stage(engine)["cutoff"] == "edge_attempt_limit"
    assert stage(engine)["attempted_edge_slots"] == 2
    outputs["independent_attempted_edge_limit"] = stage(engine)
    ticks = iter(range(100))
    engine = IndexedPatch(world, faces, deadline_ns=2, deadline_clock=lambda: next(ticks))
    paths, count = engine.patch(world, faces, mesh_bounds, zero, 0)
    assert not paths and count == 1 and stage(engine)["cutoff"] == "deadline"
    assert stage(engine)["attempted_edge_slots"] == 1
    outputs["deadline_discards_partial_paths"] = stage(engine)
    try:
        engine.patch(world.copy(), faces, mesh_bounds, zero, 0)
    except ValueError as exc:
        assert "bound ordered source arrays" in str(exc)
    else:
        raise AssertionError("index accepted another source object")
    outputs["foreign_index_binding_rejected"] = True

    # Force branching and equal-length alternatives on regular connected grids,
    # then reorder triangles, permute per-face winding, and relocate all vertices.
    yy, zz = np.meshgrid(np.linspace(-.032, .032, 8), np.linspace(-.032, .032, 8))
    grid_points = np.column_stack((yy.ravel() * 0, yy.ravel(), zz.ravel()))
    grid_faces = np.asarray([(a, b, c) for s in range(7) for k in range(7)
                             for top in [s * 8 + k]
                             for a, b, c in [(top, top+1, top+8), (top+1, top+9, top+8)]])
    rng = np.random.default_rng(427698)
    trials = 0
    for _ in range(24):
        w = grid_points + rng.uniform(-.015, .015, size=3)
        selected = grid_faces[rng.permutation(len(grid_faces))].copy()
        selected[::3] = selected[::3, ::-1]
        p = IndexedPatch(w, selected)
        for start in rng.choice(len(selected), size=4, replace=False):
            center = w[selected[start]].mean(axis=0)
            compared(old, w, selected, center, int(start), engine=p)
            trials += 1
    outputs["reordered_connected_grid_differential"] = {
        "exact_paths_compared": trials, "matched_frozen_and_independent_uncapped": True
    }
    return outputs


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    opts = cli.parse_args()
    cases = validate()
    result = {"passed": True, "controls": cases,
              "method_sha256": sha(ADJACENCY / "execution/indexed_patch.py"),
              "frozen_original_sha256": sha(OLD), "analytic_script_sha256": sha(Path(__file__)),
              "formal_cases": 0, "new_blender": 0, "new_model": 0, "new_render": 0}
    if opts.out:
        with opts.out.open("x", encoding="utf8", newline="\n") as output:
            json.dump(result, output, indent=2, allow_nan=False)
            output.write("\n")
    print(json.dumps({"passed": True, "controls": list(cases)}, allow_nan=False))
