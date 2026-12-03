"""Freeze the operator's public style targets and map them to the current source only."""
import argparse
from collections import defaultdict
from hashlib import sha256
from heapq import heappop, heappush
import json
from pathlib import Path
from time import perf_counter_ns, time_ns

import numpy as np

from public_geometry060 import Current, View, file_pin, write


def check(condition, why):
    if not condition:
        raise ValueError(why)


def stable_hash(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def inset(points, rectangle):
    lo, hi = np.asarray(rectangle, dtype=float).reshape(2, 2)
    return ((points >= lo) & (points <= hi)).all(axis=1)


def touch_faces(canvas, rectangle):
    low, high = np.asarray(rectangle, dtype=float).reshape(2, 2)
    return ((canvas.lo <= high) & (canvas.hi >= low)).all(axis=1)


def paths(graph, start, limit):
    distances, previous, queue = {}, {}, []
    for vertex, cost in start:
        distances[vertex] = cost
        heappush(queue, (cost, vertex))
    while queue:
        cost, vertex = heappop(queue)
        if distances[vertex] != cost:
            continue
        for other, weight in graph[vertex]:
            next_cost = cost + weight
            if next_cost < min(limit, distances.get(other, limit)):
                distances[other] = next_cost
                previous[other] = vertex
                heappush(queue, (next_cost, other))
    return distances, previous


def brush_support(current, allowed, anchor, ids, radius, units):
    graph = defaultdict(list)
    boundary = set()
    edges = np.unique(np.sort(current.faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1), axis=0)
    for left, right in edges:
        if allowed[left] and allowed[right]:
            distance = float(np.linalg.norm(current.world[left] - current.world[right]) * units)
            graph[left].append((right, distance))
            graph[right].append((left, distance))
        elif allowed[left] != allowed[right]:
            boundary.add(left if allowed[left] else right)
    seed = [(vertex, float(np.linalg.norm(current.world[vertex] - anchor) * units)) for vertex in ids]
    live, _ = paths(graph, [pair for pair in seed if pair[1] < radius], radius)
    return sorted(vertex for vertex in live if vertex not in boundary)


def face_visibility(current, rows):
    visible = {}
    weights = ((1/3, 1/3, 1/3), (.8, .1, .1), (.1, .8, .1), (.1, .1, .8))
    for row in sorted(rows):
        vertices = current.world[current.faces[row]]
        visible[row] = all(current.visible_on_both(row, np.asarray(w) @ vertices) for w in weights)
    return visible


def line_distances(points, line):
    distances = np.full(len(points), np.inf)
    for first, last in zip(line[:-1], line[1:], strict=True):
        tangent = last - first
        t = np.clip((points - first) @ tangent / (tangent @ tangent), 0., 1.)
        distances = np.minimum(distances, np.linalg.norm(points - (first + t[:, None] * tangent), axis=1))
    return distances


def guide_path(current, front, support, marks, line, corridor, verified, outward):
    protected = set(vertex for row in marks for vertex in row["vertices"])
    distance = line_distances(front.pixel, line)
    eligible = {vertex for vertex in support if vertex not in protected and distance[vertex] <= corridor}
    edges = defaultdict(list)
    rows = defaultdict(list)
    for row, face in enumerate(current.faces):
        for left, right in zip(face, np.roll(face, -1), strict=True):
            key = tuple(sorted((left, right)))
            if left in eligible and right in eligible:
                rows[key].append(row)
    for left, right in current.edges:
        key = tuple(sorted((left, right)))
        incident = rows[key]
        if (len(incident) == 2 and all(verified.get(row) for row in incident)
                and all(current.normals[row] @ outward >= .25 for row in incident)):
            distance_px = float(np.linalg.norm(front.pixel[left] - front.pixel[right]))
            weight = distance_px * (1. + .6 * (distance[left] + distance[right]) / corridor)
            edges[left].append((right, weight))
            edges[right].append((left, weight))
    check(edges, "The public transition line has no visible original native edges within brush support")
    endpoints = [min(edges, key=lambda v: (np.linalg.norm(front.pixel[v] - knot), v)) for knot in line]
    check(all(np.linalg.norm(front.pixel[v] - knot) <= corridor for v, knot in zip(endpoints, line, strict=True)),
          "A public transition knot has no visible in-range native edge endpoint")
    result = [endpoints[0]]
    for first, last in zip(endpoints[:-1], endpoints[1:], strict=True):
        _, previous = paths(edges, [(first, 0.)], np.inf)
        part = [last]
        while part[-1] != first:
            check(part[-1] in previous, "Public guide knots are not connected by qualifying original edges")
            part.append(previous[part[-1]])
        result.extend(reversed(part[:-1]))
    check(2 <= len(result) == len(set(result)), "Public guide has no non-repeating set of original edges")
    pairs = [rows[tuple(sorted(edge))] for edge in zip(result[:-1], result[1:], strict=True)]
    return [int(vertex) for vertex in result], pairs


def qualify(root, choices):
    current = Current(root / "intake/public_open_001/current")
    front = current.at["front"]
    eye = choices["permission"]
    hard_faces = {name: touch_faces(front, rect) for name, rect in eye["hard_rectangles"].items()}
    hard = {name: np.unique(current.faces[rows]) for name, rows in hard_faces.items()}
    # A large background triangle can project into both boxes. Keep the full
    # protection union and assign shared vertices to the lower-lid group.
    hard["contralateral_eye"] = np.setdiff1d(hard["contralateral_eye"], hard["lower_lid"])
    hard_union = np.unique(np.concatenate(tuple(hard.values())))
    check(len(hard_union) == sum(len(row) for row in hard.values()), "Hard protections overlap")
    raster_scope = inset(front.pixel, eye["write_rectangle"]) & current.main_vertices
    raster_scope[hard_union] = False
    incident = np.flatnonzero(raster_scope[current.faces].any(axis=1))
    domain = np.flatnonzero(inset(front.pixel, eye["inspection_rectangle"])[current.faces].all(axis=1)
                            & current.main_faces)
    visible = face_visibility(current, set(incident) | set(domain))
    failed = [row for row in incident if not visible[row]]
    raster_scope[np.unique(current.faces[failed])] = False
    marks = [current.marker(mark["screen_xy"]) for mark in choices["targets"]]
    check(all(row["status"] == "measured" for row in marks), "A public target is not on the same first visible skin")
    check(all(min(row["barycentric"]) >= 1.e-4 and raster_scope[row["vertices"]].all() for row in marks),
          "A public target face touches the hard mask, scope boundary or unknown view")
    anchor = marks[0]
    units = float(current.receipt["unit_scale_metres"])
    support = brush_support(current, raster_scope, np.asarray(anchor["world"]), anchor["vertices"],
                            eye["radius_m"], units)
    hard_set = set(hard_union)
    missing = {vertex for row in marks for vertex in row["vertices"] if vertex not in support}
    blocked_edges = [[int(a), int(b)] for a, b in current.edges
                     if (a in hard_set and b in missing) or (b in hard_set and a in missing)]
    qualified = 0 < len(support) <= 256 and not missing
    outward = front.back / np.linalg.norm(front.back)
    # In a read-only diagnostic, locate the authored line on the visible legal
    # surface even if it cannot be reached by the actual brush.
    guide_domain = support if qualified else np.flatnonzero(raster_scope)
    guide_failure = None
    try:
        vertices, edges = guide_path(current, front, guide_domain, marks, np.asarray(choices["guide"]["screen_xy"]),
                                     choices["guide"]["corridor_px"], visible, outward)
    except ValueError as error:
        vertices, edges, guide_failure = [], [], str(error)
    origin, vector = front.ray(anchor["front"])
    proof = {"object_name": current.receipt["object"], "source_triangle": anchor["triangle"],
             "source_polygon": anchor["polygon"], "source_vertices": anchor["vertices"],
             "source_corner_loops": anchor["corner_loops"], "barycentric": anchor["barycentric"],
             "point_world": anchor["world"], "view_direction_outward": outward.tolist(),
             "visibility_ray": {"origin_world": origin.tolist(), "direction_world": vector.tolist(),
                                "max_distance_world": float(np.linalg.norm(np.asarray(anchor["world"]) - origin) + .01)},
             "hard_regions": {name: row.tolist() for name, row in hard.items()},
             "transition_vertices": np.flatnonzero(raster_scope).tolist(), "max_radius_m": eye["radius_m"],
             "units_m": units, "frame": current.receipt["frame"]}
    return current, proof, marks, {"vertices": vertices, "faces": [min(pair) for pair in edges]}, edges, {
        "public_inspection_rows": domain.tolist(), "unresolved_current_rows": [int(row) for row in domain if not visible[row]],
        "support": [int(vertex) for vertex in support],
        "write_qualification": "eligible_for_read_preflight" if qualified and not guide_failure else "read_only_diagnostic_no_trial",
        "unsupported_marker_vertices": sorted(missing), "native_edges_to_hard_protection": blocked_edges,
        "public_guide_unqualified_reason": guide_failure,
        "guide_vertex_pixels": front.pixel[vertices].tolist(),
        "visible_permission_face_samples": len(incident), "unverified_incident_faces": [int(row) for row in failed]}


def publish(root, notation, project_path, geometry_sha, output):
    start = perf_counter_ns()
    choices = json.loads(notation.read_bytes())
    current, proof, marks, guide, edge_faces, geometry = qualify(root, choices)
    frames = json.loads(project_path.read_bytes())
    visual_path = root / "annotation_001/VISUAL.json"
    visual = json.loads(visual_path.read_bytes())
    points = []
    for mark, settings in zip(marks, choices["targets"], strict=True):
        target = np.asarray(mark["world"]) + np.asarray(proof["view_direction_outward"]) * settings["authored_outward_mm"] / 1000 / proof["units_m"]
        views = {}
        for role, pose in visual["views"].items():
            if role == "portrait":
                continue
            explicit = frames[role]["camera_readback"]
            view = View({"matrix_world": explicit["world_camera"], "ortho_scale": float(np.float32(explicit["scale"])),
                         "resolution": explicit["full_resolution"]}, current)
            full, _ = view.project(target)
            views[role] = (np.round((full - pose["crop"][:2]) * 8) / 8).tolist()
        points.append({"triangle": mark["triangle"], "barycentric": mark["barycentric"], "target_pixels": views})
    registration = {k: proof[k] for k in ("object_name", "frame", "units_m", "source_triangle", "source_vertices",
                                         "source_corner_loops", "source_polygon")}
    registration.update(geometry_sha256=geometry_sha, camera_registration_sha256=stable_hash(visual),
                        registration_sha256=stable_hash(proof))
    write(output / "REGISTRATION.json", proof)
    write(output / "SPARSE_TARGETS.json", {"guides": [{"target_id": "under_eye", "provenance": "simulated_operator_intent",
          "registration": registration, "points": points}]})
    write(output / "TRANSITION_GUIDE.json", guide)
    write(output / "NO_REFERENCE.json", {"read_radius_mm": 18., "tolerance_mm": .10, "lateral_limit_mm": .15,
                                          "evidence_error_mm": .003, "reference": None})
    source = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite/public/p043ea1f0bbf2/current.blend")
    source_pin = file_pin(source)
    check(source_pin["sha256"] == current.receipt["source_sha256"], "Actual source changed")
    write(output / "INPUTS.json", {"id": "p043ea1f0bbf2", "target_id": "under_eye", "source": "Yanyite_018_geometry",
          "asset": source_pin, "registration": file_pin(output / "REGISTRATION.json"), "visual": file_pin(visual_path),
          "sparse_targets": file_pin(output / "SPARSE_TARGETS.json"), "current_only": file_pin(output / "NO_REFERENCE.json"),
          "transition_guide": file_pin(output / "TRANSITION_GUIDE.json"), "base_geometry_sha256": geometry_sha})
    write(output / "PUBLIC_FREEZE.json", {"inputs": file_pin(output / "INPUTS.json"), "author_intent": file_pin(notation),
          "approved_photo_frames": file_pin(project_path), "marks": marks, "guide_edges_both_faces": edge_faces,
          "current_coordinate_source": current.array_pin, **geometry, "saw_private_health_coordinates": False,
          "style_provenance": "explicit operator modest outward targets, no inferred healthy depth",
          "annotation_window_since_sheet_available_ns": time_ns() - (root / "annotation_001/PUBLIC_VIEW_SHEET.png").stat().st_mtime_ns,
          "mapping_wall_ns": perf_counter_ns() - start})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("choices", type=Path)
    cli.add_argument("--camera-receipt", type=Path)
    cli.add_argument("--geometry-sha")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.output:
        publish(args.root, args.choices, args.camera_receipt, args.geometry_sha, args.output)
    else:
        _, reg, markers, line, faces, status = qualify(args.root, json.loads(args.choices.read_bytes()))
        print(json.dumps({"permission_vertices": len(reg["transition_vertices"]), "markers": markers, "guide": line,
                          "edge_faces": faces, "visibility": status}, ensure_ascii=False))
