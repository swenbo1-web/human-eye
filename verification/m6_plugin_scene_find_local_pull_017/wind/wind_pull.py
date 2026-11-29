"""Bounded, reversible native local pull on the witnessed evaluated skin."""
from __future__ import annotations

from heapq import heappop, heappush

import bpy
import numpy as np

from wind_mesh import SourceRays, current, transition_positions


STORE = "human_eye_private_wind_local_preview"
PREVIEW_NAME = "Local pull preview"
RADIUS_RANGE_M = (0.0015, 0.0085)
MAX_STRENGTH_M = 0.0025
MAX_STRENGTH_RADIUS_RATIO = 0.38
MAX_GRADIENT = 0.55


def distances(graph, start, limit):
    best = dict(start)
    queue = []
    for vertex, distance in best.items():
        heappush(queue, (distance, vertex))
    while queue:
        current_distance, index = heappop(queue)
        if current_distance != best[index]:
            continue
        for vertex, distance in graph[index]:
            trial = current_distance + distance
            if trial < limit and trial < best.get(vertex, limit):
                best[vertex] = trial
                heappush(queue, (trial, vertex))
    return best


def envelope(mesh, rays, witness, args, meters_per_unit):
    radius_m, strength_m = (float(args[key]) for key in ("radius_m", "strength_m"))
    direction = np.asarray(args["direction_world"], dtype=np.float64)
    magnitude = np.linalg.norm(direction)
    if (not np.isfinite([radius_m, strength_m, magnitude]).all() or magnitude < 1.0e-9
            or not RADIUS_RANGE_M[0] <= radius_m <= RADIUS_RANGE_M[1]
            or not 0 < strength_m <= min(MAX_STRENGTH_M, MAX_STRENGTH_RADIUS_RATIO * radius_m)):
        raise ValueError("radius_strength_and_nonzero_world_direction_must_be_in_the_declared_local_range")
    radius = radius_m / meters_per_unit
    strength = strength_m / meters_per_unit
    points = rays.points
    eligibility = transition_positions(points)
    if not eligibility[witness["source_vertices"]].all():
        raise ValueError("witness_source_face_touches_the_protected_transition_boundary")
    faces = mesh.faces[rays.primary_rows]
    edges = np.unique(np.sort(faces[:, [[0,1],[1,2],[2,0]]].reshape(-1,2), axis=1), axis=0)
    lengths = np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1)
    graph = [[] for _ in points]
    boundary = {}
    for (i, j), length in zip(edges, lengths, strict=True):
        if eligibility[i] and eligibility[j]:
            graph[i].append((j, length))
            graph[j].append((i, length))
        elif eligibility[i] != eligibility[j]:
            boundary[int(i if eligibility[i] else j)] = 0.0
    anchor = np.asarray(witness["point_world"])
    cut = min(radius / 2, 0.0018 / meters_per_unit)
    start = [(index, float(np.linalg.norm(points[index] - anchor))) for index in witness["source_vertices"]]
    local = distances(graph, [(index, distance) for index, distance in start if distance < radius], radius)
    margin = distances(graph, boundary.items(), cut)
    weights = np.zeros(len(points))
    for i, dist in local.items():
        x = dist / radius
        fade = min(margin.get(i, cut) / cut, 1.0)
        weights[i] = (1-x)**4 * (4*x+1) * fade**2 * (3-2*fade)
    moved = weights > 0
    if not moved.any():
        raise ValueError("no_editable_connected_native_vertices_in_this_radius")
    amplitude = direction * (strength / magnitude)
    delta = weights[:, np.newaxis] * amplitude
    if not transition_positions(points[moved] + delta[moved]).all():
        raise ValueError("requested_direction_would_move_points_out_of_the_protected_transition")
    ratios = np.linalg.norm(delta[edges[:, 0]] - delta[edges[:, 1]], axis=1) / np.maximum(lengths, 1.0e-12)
    maximum_ratio = float(ratios.max())
    if maximum_ratio > MAX_GRADIENT:
        raise ValueError("local_slope_limit_reduce_strength_or_choose_a_clearer_witness")
    affected = moved[mesh.faces].any(axis=1)
    before, after = (source[mesh.faces[affected]] for source in (points, points+delta))
    base = np.cross(before[:, 1]-before[:, 0], before[:, 2]-before[:, 0])
    new = np.cross(after[:, 1]-after[:, 0], after[:, 2]-after[:, 0])
    support = np.linalg.norm(base, axis=1) > 1.0e-12
    if np.any(np.einsum("ij,ij->i", base[support], new[support]) <= 0):
        raise ValueError("a_source_triangle_would_reverse_on_this_pull")
    return delta, moved, {"requested_radius_m": radius_m, "requested_strength_m": strength_m,
                          "direction_world": (direction/magnitude).tolist(), "maximum_edge_displacement_ratio": maximum_ratio}


def activate(obj, before, args):
    store = bpy.app.driver_namespace
    if STORE in store:
        raise ValueError("one_native_preview_only_adjust_or_restore_the_existing_preview")
    rays = SourceRays(before)
    actual = rays.at(args["at"]["view"], args["at"]["pixel"])
    if actual.get("witness") != args["witness"] or actual["status"] != "principal_transition_observed":
        raise ValueError("reacquire_a_current_eligible_source_witness_first")
    if obj.data.shape_keys and not obj.data.shape_keys.use_relative:
        raise ValueError("absolute_shape_keys_are_outside_the_proven_writable_source")
    keys = obj.data.shape_keys
    if keys and keys.key_blocks.get(PREVIEW_NAME):
        raise ValueError("a_previous_native_preview_is_already_in_this_scene")
    unit = bpy.context.scene.unit_settings.scale_length
    delta, moved, facts = envelope(before, rays, actual["visible_source"], args, unit)
    first_basis = None
    key = None
    try:
        if keys is None:
            first_basis = obj.shape_key_add(name="Basis", from_mix=False)
        key = obj.shape_key_add(name=PREVIEW_NAME, from_mix=False)
        basis = obj.data.shape_keys.key_blocks[0]
        key.relative_key = basis
        key.vertex_group = ""
        coordinates = before.basis.astype(np.float64) + delta @ np.linalg.inv(before.matrix[:3, :3]).T
        key.data.foreach_set("co", coordinates.astype(np.float32).ravel())
        key.value = 1.0
        obj.data.update()
        bpy.context.view_layer.update()
        after = current(obj)
        if not np.array_equal(before.basis, after.basis) or not np.array_equal(
                before.packed_corner_normals, after.packed_corner_normals):
            raise ValueError("authored_base_or_packed_corner_normals_changed")
        measured = np.linalg.norm(after.world-before.world, axis=1) * unit
        if not np.any(measured > 4.0e-7) or np.any(after.points[~moved] != before.points[~moved]):
            raise ValueError("actual_evaluated_support_did_not_match_the_proven_write_extent")
        store[STORE] = {"identity": str(obj.session_uid), "original": before, "current": after.version,
                        "last_active": 1.0, "moved": moved, "settings": facts, "witness": actual, "basis_was_added": first_basis is not None}
        return after
    except Exception:
        if key is not None:
            obj.shape_key_remove(key)
        if first_basis is not None and obj.data.shape_keys is not None:
            obj.shape_key_remove(first_basis)
        bpy.context.view_layer.update()
        raise


def preview_state(obj, before):
    saved = bpy.app.driver_namespace.get(STORE)
    key = obj.data.shape_keys.key_blocks.get(PREVIEW_NAME) if obj.data.shape_keys else None
    if not saved or not key or saved["identity"] != str(obj.session_uid) or saved["current"] != before.version:
        raise ValueError("preview_or_live_version_changed_reobserve_before_new_writes")
    return saved, key


def revise(obj, before, args):
    saved, key = preview_state(obj, before)
    old_value = key.value
    action = args["action"]
    last = saved["last_active"]
    if action == "weaken":
        value = float(args["fraction"])
        if not 0 < value < old_value:
            raise ValueError("weakening_requires_a_fraction_between_zero_and_the_current_preview")
    elif action == "undo":
        if not old_value:
            raise ValueError("preview_already_undone")
        last, value = old_value, 0.0
    else:
        if old_value or not last:
            raise ValueError("restore_requires_an_undone_native_preview")
        value = last
    try:
        key.value = value
        obj.data.update()
        bpy.context.view_layer.update()
        after = current(obj)
        if action == "undo" and after.version != saved["original"].version:
            raise ValueError("actual_evaluated_surface_did_not_return_to_its_original_version")
    except Exception:
        key.value = old_value
        obj.data.update()
        bpy.context.view_layer.update()
        raise
    saved.update(current=after.version, last_active=last)
    return after


def summarize(obj, before, after):
    saved, key = preview_state(obj, after)
    base = saved["original"]
    metres = bpy.context.scene.unit_settings.scale_length
    current_radius = np.linalg.norm(after.world-base.world, axis=1) * metres
    difference = np.linalg.norm(after.world-before.world, axis=1) * metres
    authored = np.array_equal(base.packed_corner_normals, after.packed_corner_normals)
    base_equal = np.array_equal(base.basis, after.basis)
    movement = np.any(after.points != base.points, axis=1)
    outside = int(np.count_nonzero(movement[~saved["moved"]]))
    if not authored or not base_equal or outside:
        raise ValueError("predicted_native_source_support_or_authored_data_changed")
    affected = np.asarray(saved["moved"], dtype=bool)
    native_positions = after.world[affected]
    bound = [native_positions.min(axis=0).tolist(), native_positions.max(axis=0).tolist()]
    return {**saved["settings"], "strength_fraction": key.value, "affected_source_vertices": int(movement.sum()),
            "affected_extent_world": bound, "maximum_current_world_displacement_m": float(current_radius.max()),
            "maximum_change_this_action_m": float(difference.max()), "out_of_envelope_changed_vertices": outside,
            "base_positions_unchanged": base_equal, "authored_corner_normals_unchanged": authored,
            "source_witness": saved["witness"]}
