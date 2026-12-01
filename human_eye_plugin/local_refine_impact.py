"""Find source-supported regions of a known draft that merit image reinspection."""

from __future__ import annotations

from pathlib import Path
from time import perf_counter_ns

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np


MAX_SCENE_TRIANGLES = 500_000
MAX_RAY_TRIANGLES = 2048
RAY_ERROR_MM = .002
MAX_CROP = 768


def snapshot(mesh, meshes, subject, folder):
    """Capture the geometry of the same independently reopened render state."""
    graph = bpy.context.evaluated_depsgraph_get()
    worlds, triangles = [mesh.world], [mesh.faces]
    offset = len(worlds[0])
    count = len(triangles[0])
    for obj in meshes:
        if obj == subject:
            continue
        evaluated = obj.evaluated_get(graph)
        data = evaluated.data
        data.calc_loop_triangles()
        count += len(data.loop_triangles)
        if count > MAX_SCENE_TRIANGLES:
            return {"status": "unavailable", "reason": "render_scene_geometry_limit"}
        verts = np.empty((len(data.vertices), 3), dtype=np.float32)
        faces = np.empty((len(data.loop_triangles), 3), dtype=np.int32)
        data.vertices.foreach_get("co", verts.ravel())
        data.loop_triangles.foreach_get("vertices", faces.ravel())
        transform = np.asarray(evaluated.matrix_world, dtype=np.float64)
        worlds.append(verts @ transform[:3, :3].T + transform[:3, 3])
        triangles.append(faces + offset)
        offset += len(verts)
    if count > MAX_SCENE_TRIANGLES or not all(np.isfinite(world).all() for world in worlds):
        return {"status": "unavailable", "reason": "render_scene_geometry_unqualified"}
    path = folder / "PORTRAIT_NATIVE.npz"
    with path.open("xb") as out:
        np.savez(out, world=np.concatenate(worlds), faces=np.concatenate(triangles),
                 subject_vertices=len(mesh.points), subject_triangles=len(mesh.faces),
                 polygons=mesh.polygons, geometry_sha256=mesh.geometry())
    return {"status": "available", "path": str(path)}


def load_snapshot(path, digest):
    with np.load(path, allow_pickle=False) as src:
        if src["geometry_sha256"].item() != digest:
            raise ValueError("local_refine_impact_geometry_identity_changed")
        return {key: src[key] for key in ("world", "faces", "subject_vertices", "subject_triangles", "polygons")}


def project(points, pose, size):
    back = np.asarray(pose["back"], dtype=np.float64)
    back /= np.linalg.norm(back)
    right = np.cross(pose.get("up", (0, 0, 1)), back)
    right /= np.linalg.norm(right)
    up = np.cross(back, right)
    relative = points - pose["target"]
    xy = np.column_stack([relative @ right, -(relative @ up)])
    return (xy / pose["scale"] + .5) * size


def matching_geometry(a, b):
    return (a["subject_vertices"] == b["subject_vertices"] and a["subject_triangles"] == b["subject_triangles"]
            and len(a["world"]) == len(b["world"])
            and np.array_equal(a["faces"], b["faces"]) and np.array_equal(a["polygons"], b["polygons"])
            and np.array_equal(a["world"][int(a["subject_vertices"]):], b["world"][int(b["subject_vertices"]):]))


def groups(faces, moved):
    adjacency = {}
    for row, verts in enumerate(faces):
        for vid in verts[moved[verts]]:
            adjacency.setdefault(int(vid), []).append(row)
    remaining = set(range(len(faces)))
    while remaining:
        start = min(remaining)
        remaining.remove(start)
        pending, component = [start], [start]
        while pending:
            row = pending.pop()
            for vid in faces[row][moved[faces[row]]]:
                for nxt in adjacency[int(vid)]:
                    if nxt in remaining:
                        remaining.remove(nxt)
                        pending.append(nxt)
                        component.append(nxt)
        yield np.asarray(sorted(component), dtype=np.int32)


def visibility(data, rows, pose, size, error_world, deadline_ns):
    tree = BVHTree.FromPolygons(data["world"].tolist(), data["faces"].tolist(), all_triangles=True)
    back = Vector(pose["back"]).normalized()
    near = Vector(pose["target"]) + 3 * back
    centres = data["world"][data["faces"][rows]].mean(axis=1)
    screen = project(centres, pose, size)
    verdicts = np.zeros(len(rows), np.bool_)
    blockers = 0
    for i, (row, centre) in enumerate(zip(rows, centres, strict=True)):
        if i % 64 == 0 and perf_counter_ns() >= deadline_ns:
            raise ValueError("local_refine_impact_deadline")
        if not all(0 <= value < size for value in screen[i]):
            continue
        point = Vector(centre)
        distance = (near - point).dot(back)
        if not .01 < distance < 8:
            continue
        hit, normal, index, _ = tree.ray_cast(point + back*distance, -back, distance + error_world)
        if index == int(row) and normal.dot(back) > .05 and (hit-point).length <= error_world:
            verdicts[i] = True
        elif hit is not None and (point-hit).dot(-back) > error_world:
            # Geometry may be translucent. A blocked ray does not prove invisible pixels.
            blockers += 1
    return verdicts, blockers


def outside_local(points, config):
    size = config["size"]
    for role in ("front", "target_angle"):
        view = config["views"][role]
        local = project(points, view, size)
        low, high = local.min(axis=0), local.max(axis=0)
        x0, y0, x1, y1 = view["crop"]
        if low[0] < x1 and high[0] >= x0 and low[1] < y1 and high[1] >= y0:
            return False
    return True


def crop_box(points, size):
    low = np.floor(points.min(axis=0)).astype(int)
    high = np.ceil(points.max(axis=0)).astype(int) + 1
    span = int((high-low).max())
    width = min(size, MAX_CROP, max(288, span + min(150, max(64, span//2))))
    if span > width:
        return None
    begin = np.clip((low+high-width)//2, 0, size-width)
    end = begin+width
    return [int(begin[0]), int(begin[1]), int(end[0]), int(end[1])]


def inspect(previous, current, config, registration, deadline_ns, *, prefer_outside=False):
    if not matching_geometry(previous, current):
        return {"status": "unresolved", "reason": "independent_endpoints_not_same_native_mesh"}
    count = int(previous["subject_vertices"])
    faces = previous["faces"][:int(previous["subject_triangles"])]
    old, new = (state["world"][:count] for state in (previous, current))
    scale = 1000 * registration["units_m"]
    delta = (new-old)*scale
    norms = np.linalg.norm(delta, axis=1)
    moved = norms > 0
    protection = {label: np.asarray(indices, dtype=int) for label, indices in registration["hard_regions"].items()}
    allowed = np.zeros(count, bool)
    allowed[registration["transition_vertices"]] = True
    anchor = np.asarray(registration["barycentric"]) @ old[registration["source_vertices"]]
    allowed &= np.linalg.norm(old-anchor, axis=1)*registration["units_m"] <= registration["max_radius_m"]
    observed = {"exact_moved_vertices": int(moved.sum()), "peak_displacement_mm": float(norms.max(initial=0)),
                "outside_registered_zone_vertices": int(np.count_nonzero(moved & ~allowed)),
                "protected_moved_vertices": {label: int(np.count_nonzero(moved[ids])) for label, ids in protection.items()},
                "unit": "mm", "source": "independently_reopened_render_states",
                "zone_definition": "nominal_registration_transition_and_radius",
                "inspection_meaning": "review_location_only_no_quality_or_defect_classification"}
    if not moved.any():
        return {**observed, "status": "zero_source_displacement"}
    hard = np.zeros(count, bool)
    for ids in protection.values():
        hard[ids] = True
    rows = np.flatnonzero(np.any(moved[faces], axis=1))
    observed["incident_triangles"] = len(rows)
    if len(rows) > MAX_RAY_TRIANGLES:
        return {**observed, "status": "unresolved", "reason": "visibility_witness_budget", "tested_triangles": 0}
    pose, size = config["views"]["portrait"], config["size"]
    a, blocked_a = visibility(previous, rows, pose, size, RAY_ERROR_MM/scale, deadline_ns)
    b, blocked_b = visibility(current, rows, pose, size, RAY_ERROR_MM/scale, deadline_ns)
    visible = a & b
    observed.update(tested_triangles=len(rows), ray_visible_both_triangles=int(visible.sum()),
                    before_ray_blocked=blocked_a, preview_ray_blocked=blocked_b,
                    visibility_basis="geometric_first_hit_at_corresponding_triangle_centres_in_each_render",
                    visibility_error_mm=RAY_ERROR_MM)
    ranked = []
    for component in groups(faces[rows], moved):
        visible_rows = rows[component[visible[component]]]
        if not len(visible_rows):
            continue
        verts = np.unique(faces[rows[component]])
        ids = verts[moved[verts]]
        shown = np.unique(faces[visible_rows])
        points = np.concatenate([old[shown], new[shown]])
        projected = project(points, pose, size)
        crop = crop_box(projected, size)
        if crop is None:
            continue
        out = outside_local(np.concatenate([old[verts], new[verts]]), config)
        x, y = project(np.vstack([old[ids], new[ids]]), pose, size).mean(axis=0)
        priority = (bool(hard[ids].any()), bool((~allowed[ids]).any()), out, len(visible_rows), -int(visible_rows[0]))
        footprint_complete = bool((projected[:, 0] >= crop[0]).all() and (projected[:, 0] < crop[2]).all()
                                  and (projected[:, 1] >= crop[1]).all() and (projected[:, 1] < crop[3]).all()
                                  and len(visible_rows) == len(component))
        if prefer_outside:
            priority = (out, footprint_complete, *priority)
        ranked.append((priority, {"source_triangle_count": len(component),
                                  **({"entire_component_projected_inside_crop_with_visible_centres": footprint_complete}
                                     if prefer_outside else {}),
                                  "witness_samples": [
                                      {"source_triangle": int(t), "source_polygon": int(previous["polygons"][t])}
                                      for t in visible_rows[:8]],
                                  "position_pixel_xy": [float(x), float(y)], "crop_xyxy": crop,
                                  "outside_both_local_frames": out,
                                  "visible_source_triangles": len(visible_rows)}))
    if not ranked:
        return {**observed, "status": "unresolved", "reason": "no_bounded_pair_with_two_visible_source_witnesses"}
    _, selected = max(ranked, key=lambda row: row[0])
    return {**observed, "status": "review_visible_region", "candidate_regions": len(ranked),
            "additional_regions_not_shown": len(ranked)-1, "window": selected}
