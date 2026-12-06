"""A typed local repair and its delivery in the armed Blender scene.

All mutable references live in the current Blender session. The connector
validates the public schema and supplies the trusted registration and file
scope. This worker rechecks the native source before any write.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from hashlib import file_digest, sha256
from heapq import heappop, heappush
from math import inf, nextafter
import json
from pathlib import Path
import os
import re
from time import perf_counter_ns
from uuid import uuid4

import bpy
from mathutils import Vector
import numpy as np

from . import local_refine_contact as contact
from . import local_refine_occlusion as occlusion, local_refine_visible_trial as visible_trial
from . import local_refine_visual as visual
from .local_refine_deformation_proof import (
    current_deformation_proof, deformation_endpoint, deformation_receipt, deformation_refusal,
    needs_deformation_proof,
)
from .local_refine_dent import solve_dent
from .local_refine_measure import compensate as compensate_target
from .local_refine_measure import measure as measure_target
from .local_refine_sparse import infer_sparse_targets
from .local_refine_sparse_profile import propose as propose_sparse
from .local_refine_sparse_profile import (
    dose_lower_bound, half_stroke_eligible, half_stroke_progress, target_residuals,
)


STORE = "_human_eye_local_refine_v1"
KEY_NAME = "Human Eye · Local Lift"
STROKE_KEY_NAME = "Human Eye \u00b7 Last Stroke"
STRENGTH_FRACTIONS = {"subtle": .036, "light": .08, "moderate": .12}
MAX_SLOPE = .55
MAX_NONZERO_VERTICES = 256
POSITION_TOLERANCE_M = 2e-6
REF_SCHEMA = "human-eye-source-region-ref-v1"
REF_KEYS = {"schema", "region_id", "document_epoch", "host_id", "instance_id",
            "capture_generation", "ordered_geometry_sha256", "source_triangle_indices"}


class RefineRefused(ValueError):
    """The operation was not qualified under the scoped native contract."""


def require(condition, reason):
    if not condition:
        raise RefineRefused(reason)


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf8")).hexdigest()


def file_hash(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def token(kind):
    return "local-refine-" + kind + ":" + uuid4().hex


def guard_deadline(spec):
    require(type(spec["deadline_ns"]) is int and perf_counter_ns() < spec["deadline_ns"],
            "local_refine_deadline")


def coordinates(data, member, width, dtype):
    flat = np.empty(len(data) * width, dtype=dtype)
    data.foreach_get(member, flat)
    return flat if width == 1 else flat.reshape(-1, width)


def arrays_digest(*arrays):
    state = sha256()
    for array in arrays:
        if array is None:
            state.update(b"<none>")
        else:
            state.update(repr((array.dtype.str, array.shape)).encode("ascii"))
            state.update(array.tobytes())
    return state.hexdigest()


@dataclass
class Mesh:
    points: np.ndarray
    base: np.ndarray
    faces: np.ndarray
    loops: np.ndarray
    polygons: np.ndarray
    normals: np.ndarray
    authored: np.ndarray | None
    matrix: np.ndarray

    @property
    def world(self):
        return self.points @ self.matrix[:3, :3].T + self.matrix[:3, 3]

    def geometry(self):
        return arrays_digest(self.points, self.base, self.faces, self.loops, self.polygons, self.normals,
                             self.authored, self.matrix)


def mesh_read(obj):
    require(obj.type == "MESH" and obj.mode == "OBJECT" and not obj.modifiers
            and obj.library is None and obj.data.library is None and obj.data.users == 1,
            "local_refine_native_control_mapping_unproven")
    require(not obj.show_only_shape_key and (obj.data.shape_keys is None or obj.data.shape_keys.use_relative),
            "local_refine_relative_shape_key_evaluation_required")
    base = obj.data
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.data
    require((len(base.vertices), len(base.loops), len(base.polygons)) ==
            (len(mesh.vertices), len(mesh.loops), len(mesh.polygons)), "local_refine_native_indices_changed")
    native_loop_vertices = coordinates(base.loops, "vertex_index", 1, np.int32)
    evaluated_loop_vertices = coordinates(mesh.loops, "vertex_index", 1, np.int32)
    require(np.array_equal(native_loop_vertices, evaluated_loop_vertices), "local_refine_loop_mapping_changed")
    base.calc_loop_triangles()
    mesh.calc_loop_triangles()
    faces = coordinates(mesh.loop_triangles, "vertices", 3, np.int32)
    loops = coordinates(mesh.loop_triangles, "loops", 3, np.int32)
    polys = coordinates(mesh.loop_triangles, "polygon_index", 1, np.int32)
    require(np.array_equal(evaluated_loop_vertices[loops], faces)
            and np.array_equal(coordinates(base.loop_triangles, "loops", 3, np.int32), loops)
            and np.array_equal(coordinates(base.loop_triangles, "polygon_index", 1, np.int32), polys),
            "local_refine_native_triangles_do_not_correspond")
    authored = base.attributes.get("custom_normal")
    if authored:
        authored = np.asarray([tuple(row.value) for row in authored.data], dtype=np.int16)
    matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
    require(np.isfinite(matrix).all() and abs(np.linalg.det(matrix[:3, :3])) > 1e-12,
            "local_refine_world_transform_invalid")
    return Mesh(coordinates(mesh.vertices, "co", 3, np.float32),
                coordinates(base.vertices, "co", 3, np.float32), faces, loops, polys,
                coordinates(mesh.corner_normals, "vector", 3, np.float32), authored, matrix)


def key_state(obj, skip=()):
    key = obj.data.shape_keys
    if key is None:
        return []
    return [(block.name, block.value, block.mute, block.vertex_group, block.relative_key.name,
             block.slider_min, block.slider_max, arrays_digest(coordinates(block.data, "co", 3, np.float32)))
            for block in key.key_blocks if block.name not in skip]


def frame_identity(scene):
    return (str(scene.session_uid), scene.frame_current, scene.frame_subframe,
            float(scene.unit_settings.scale_length), str(bpy.context.view_layer.name))


def scene_manifest(scene):
    def props(id_block):
        return {name: id_block[name] for name in id_block.keys()}
    objects = [(str(o.session_uid), o.name_full, o.type, [list(r) for r in o.matrix_world],
                o.hide_render, o.hide_get(), props(o)) for o in sorted(scene.objects, key=lambda o: o.name_full)]
    return fingerprint([props(scene), objects])


def isolated_file(spec):
    original = Path(spec["armed_input"]).resolve(strict=True)
    current = Path(bpy.data.filepath).resolve(strict=True)
    destination = Path(spec["output_root"]).resolve(strict=True)
    require(current == original and destination.is_dir() and not current.is_relative_to(destination)
            and not bpy.context.preferences.filepaths.use_auto_save_temporary_files,
            "local_refine_armed_scene_or_output_scope_mismatch")
    return current, destination


def ref_target(region, host, expected_revision, snapshot=None):
    require(host is not None and type(region) is dict and set(region) == REF_KEYS and region["schema"] == REF_SCHEMA,
            "local_refine_current_region_reference_required")
    unsigned = {k: v for k, v in region.items() if k != "region_id"}
    require(region["region_id"] == "source-region:" + fingerprint(unsigned), "local_refine_region_ref_identity")
    capture, ordered_hash = (host.capture_scene(), None) if snapshot is None else snapshot
    require(capture["revision"] == expected_revision, "local_refine_region_capture_revision_changed")
    identity = capture["host_identity"]
    instances = identity["object_instances"]
    state = capture.get("capture_state")
    generation = None if state is None else {k: state[k] for k in ("instance_id", "epoch", "revision")}
    require(identity["capture_scope"] == "complete_scene_meshes" and capture["unit"] == "m"
            and capture["coordinate_frame"] == "world"
            and region["document_epoch"] == identity["document_epoch"]
            and region["instance_id"] == instances.get(region["host_id"])
            and region["capture_generation"] == generation, "local_refine_region_ref_expired_reobserve")
    if ordered_hash is None:
        ordered_hash = fingerprint([{"host_id": m["object_id"], "instance_id": instances[m["object_id"]],
                    "vertices": m["vertices"], "faces": m["faces"]} for m in capture["meshes"]])
    require(ordered_hash == region["ordered_geometry_sha256"], "local_refine_region_geometry_changed")
    item, = [m for m in capture["meshes"] if m["object_id"] == region["host_id"]]
    return item


def vector(value):
    v = np.asarray(value, dtype=np.float64)
    require(v.shape == (3,) and np.isfinite(v).all(), "local_refine_vector_invalid")
    return v


def unit(value):
    v = vector(value)
    n = np.linalg.norm(v)
    require(n > 1e-10, "local_refine_outward_direction_unknown")
    return v / n


def mask(ids, count, reason):
    require(type(ids) is list and ids and all(type(i) is int and 0 <= i < count for i in ids)
            and len(set(ids)) == len(ids), reason)
    result = np.zeros(count, dtype=bool)
    result[ids] = True
    return result


def registered_surface(mesh, obj, proof):
    scene = bpy.context.scene
    metres = float(scene.unit_settings.scale_length)
    require(metres > 0 and metres == proof["units_m"] and
            [scene.frame_current, scene.frame_subframe] == proof["frame"],
            "local_refine_registered_frame_or_unit_changed")
    face = proof["source_triangle"]
    require(type(face) is int and 0 <= face < len(mesh.faces)
            and mesh.faces[face].tolist() == proof["source_vertices"]
            and mesh.loops[face].tolist() == proof["source_corner_loops"]
            and int(mesh.polygons[face]) == proof["source_polygon"], "local_refine_approved_source_face_mismatch")
    world = mesh.world
    weights = vector(proof["barycentric"])
    anchor = vector(proof["point_world"])
    require(weights.min() >= -1e-5 and abs(weights.sum()-1) <= 1e-5
            and np.linalg.norm(weights @ world[mesh.faces[face]] - anchor) * metres <= POSITION_TOLERANCE_M,
            "local_refine_approved_anchor_no_longer_on_source_face")
    ray = proof.get("visibility_ray")
    require(type(ray) is dict and {"origin_world", "direction_world", "max_distance_world"} <= ray.keys(),
            "local_refine_registered_visibility_ray_required")
    hit, location, normal, polygon, hit_obj, _ = scene.ray_cast(bpy.context.evaluated_depsgraph_get(),
                    Vector(vector(ray["origin_world"])), Vector(unit(ray["direction_world"])),
                    distance=float(ray["max_distance_world"]))
    outward = unit(proof["view_direction_outward"])
    require(hit and hit_obj.original == obj and polygon == proof["source_polygon"]
            and np.linalg.norm(np.asarray(location) - anchor)*metres <= POSITION_TOLERANCE_M
            and np.dot(np.asarray(normal), outward) >= .25,
            "local_refine_principal_surface_occluded_unresolved_or_wrong_orientation")
    hard = {label: mask(ids, len(mesh.points), "local_refine_hard_protection_indices_invalid")
            for label, ids in proof["hard_regions"].items()}
    require(set(hard) == {"lower_lid", "contralateral_eye"} and not np.any(hard["lower_lid"] & hard["contralateral_eye"]),
            "local_refine_independent_protected_regions_required")
    eligible = mask(proof["transition_vertices"], len(mesh.points), "local_refine_transition_indices_invalid")
    radius = float(proof["max_radius_m"])
    require(.0015 <= radius <= .0085 and eligible[mesh.faces[face]].all()
            and not np.any(eligible & (hard["lower_lid"] | hard["contralateral_eye"])),
            "local_refine_transition_touches_hard_protection")
    return anchor, outward, eligible, hard, metres, radius


def registration(mesh, obj, proof, region, capture):
    approved = registered_surface(mesh, obj, proof)
    face = proof["source_triangle"]
    require(region["source_triangle_indices"] == [face] and capture["faces"][face] == proof["source_vertices"],
            "local_refine_approved_source_face_mismatch")
    metres = approved[-2]
    world = mesh.world
    captured = np.asarray(capture["vertices"], dtype=np.float64)
    require(captured.shape == world.shape and np.max(np.abs(captured-world*metres)) <= POSITION_TOLERANCE_M
            and np.array_equal(np.asarray(capture["faces"]), mesh.faces), "local_refine_captured_control_mapping_unproven")
    return approved


def distances(graph, start, limit):
    queue, result = [], {}
    for i, distance in start:
        if distance < limit and distance < result.get(i, limit):
            result[i] = distance
            heappush(queue, (distance, i))
    while queue:
        d, i = heappop(queue)
        if d != result[i]:
            continue
        for j, length in graph[i]:
            candidate = d + length
            if candidate < result.get(j, limit):
                result[j] = candidate
                heappush(queue, (candidate, j))
    return result


def brush(mesh, anchor, eligible, indices, radius, scale):
    points = mesh.world
    edges = np.unique(np.sort(mesh.faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    lengths = np.linalg.norm(points[edges[:, 0]]-points[edges[:, 1]], axis=1) * scale
    graph, boundary = [[] for _ in points], set()
    for (i, j), length in zip(edges, lengths, strict=True):
        if eligible[i] and eligible[j]:
            graph[i].append((j, length))
            graph[j].append((i, length))
        elif eligible[i] != eligible[j]:
            boundary.add(i if eligible[i] else j)
    local = distances(graph, ((i, np.linalg.norm(points[i]-anchor)*scale) for i in indices), radius)
    cutoff = min(radius/2, .0018)
    margin = distances(graph, ((i, 0.) for i in boundary), cutoff)
    weights = np.zeros(len(points), dtype=np.float64)
    for i, distance in local.items():
        x = distance/radius
        fade = margin.get(i, cutoff)/cutoff
        weights[i] = (1-x)**4 * (4*x+1) * fade**2 * (3-2*fade)
    active = int(np.count_nonzero(weights))
    require(0 < active <= MAX_NONZERO_VERTICES, "local_refine_native_support_empty_or_too_large")
    return weights, edges, lengths


def mutation_update(scope, obj, action):
    scope["writing"] = True
    try:
        action()
        obj.data.update()
        bpy.context.view_layer.update()
    finally:
        scope["writing"] = False


def graph_notice(scene, graph):
    saved = bpy.app.driver_namespace.get(STORE)
    if saved and graph.updates:
        pending = saved.get("reference_preparation", {})
        for scope in (saved.get("scope"), pending.get("scope")):
            if scope and not scope["writing"] and str(scene.session_uid) == scope["frame"][0]:
                scope["dirty"] = True


def state_for():
    namespace = bpy.app.driver_namespace
    if STORE not in namespace:
        namespace[STORE] = {"scope": None, "commits": {}}
    if graph_notice not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(graph_notice)
    return namespace[STORE]


def capture_contact():
    try:
        return contact.snapshot(bpy.context.evaluated_depsgraph_get())
    except (ValueError, RuntimeError) as error:
        return {"local_refine_capture_unknown": str(error)[:220]}


def start_scope(spec, host, state, *, snapshot=None):
    prior = state["scope"]
    require(prior is None or (prior["active"] is None and prior["session"] == spec["session_id"]),
            "local_refine_scope_in_use")
    goals = (("reconstruct_eye",) if "eye_surface" in spec else
             ("lift_dent", "repair_dent", "repair_measured", "repair_sparse"))
    require(spec["layer"] == "shape_key" and spec["goal"] in goals,
            "local_refine_geometry_intent_on_registered_shape_key_required")
    if spec["goal"] == "repair_sparse":
        require(spec.get("measurement") is None, "local_refine_sparse_full_reference_not_permitted")
    current, _ = isolated_file(spec)
    require(file_hash(current) == spec["expected_input_sha256"], "local_refine_input_file_changed")
    proof, region = spec["registration"], spec["region_ref"]
    captured = ref_target(region, host, spec["capture_revision"], snapshot)
    scene = bpy.context.scene
    obj = scene.objects.get(proof["object_name"])
    require(obj is not None and obj.name == captured["name"] and obj.visible_get(),
            "local_refine_registered_main_surface_missing")
    require(obj.data.shape_keys is None or obj.data.shape_keys.key_blocks.get(KEY_NAME) is None,
            "local_refine_named_layer_already_exists")
    before = mesh_read(obj)
    anchor, outward, eligible, hard, metres, radius = registration(before, obj, proof, region, captured)
    weights, edges, lengths = brush(before, anchor, eligible, proof["source_vertices"], radius, metres)
    bound = {"session": spec["session_id"], "ref": token("scope"), "active": None, "original": before,
             "goal": spec["goal"],
             "bound_source_triangle": proof["source_triangle"],
             "before_contact": capture_contact(), "frame": frame_identity(scene), "manifest": scene_manifest(scene),
             "object_uid": str(obj.session_uid), "obj_name": obj.name, "keys": key_state(obj),
             "dirty": False, "writing": False, "anchor": anchor, "direction": outward, "eligible": eligible,
             "hard": hard, "metres": metres, "radius": radius, "weights": weights, "edges": edges,
             "lengths": lengths, "review": None, "basis_owned": False, "key": None,
             "active_index_before": obj.active_shape_key_index}
    if "guided_reference" in spec and prior is not None:
        bound["bounded_trial_attempts"] = prior.get("bounded_trial_attempts",0)
    if "local_profile" in spec:
        from .local_refine_profile_context import material_receipt
        bound["profile_basis_material"] = material_receipt(obj, before)
    if bound["goal"] == "repair_sparse":
        bound.update(sparse_registration=proof, sparse_visual=spec.get("visual"),
                     sparse_input=(spec["armed_input"], spec["expected_input_sha256"]),
                     sparse_target_bank=fingerprint(spec.get("sparse_targets")))
    guard_deadline(spec)
    state["scope"] = bound
    return {"status": "bound", "scope_ref": bound["ref"], "region_ref": region, "object": obj.name,
            "native_mesh_session_uid": str(obj.data.session_uid), "layer": KEY_NAME, "goal": spec["goal"],
            "base_geometry_sha256": before.geometry(), "evaluated_native_control_index_mapping": "identity",
            "vertex_count": len(before.points), "unit": "mm", "metres_per_blender_unit": metres,
            "anchor_world": anchor.tolist(), "outward_world": outward.tolist(), "source_triangle": proof["source_triangle"],
            "source_vertices": proof["source_vertices"], "source_corner_loops": proof["source_corner_loops"],
            "hard_guard_tolerance_mm": 0., "hard_protected_vertices": {k: np.flatnonzero(m).tolist() for k, m in hard.items()},
            "core_vertices": np.flatnonzero(weights >= .5).tolist(),
            "transition_vertices": np.flatnonzero(eligible & (weights < .5)).tolist(),
            "radius_mm": radius*1000, "strength_caps_mm": {k: v*radius*1000 for k,v in STRENGTH_FRACTIONS.items()},
            "visual_scope": "current_pose_only_visual_preference_unresolved"}


def bound_scope(state, spec):
    scope = state["scope"]
    require(scope is not None and scope["session"] == spec["session_id"], "local_refine_unknown_scope")
    scene = bpy.context.scene
    obj = scene.objects.get(scope["obj_name"])
    require(obj is not None and str(obj.session_uid) == scope["object_uid"], "local_refine_bound_object_changed")
    return scope, obj


def verify_unchanged_context(scope, obj, spec, *, check_deadline=True):
    if check_deadline:
        guard_deadline(spec)
    bpy.context.view_layer.update()
    live = mesh_read(obj)
    own_key = scope["key"]
    skip = () if own_key is None else (own_key.name,)
    if scope["basis_owned"]:
        skip += (scope["basis_name"],)
    asked = scope["original"].geometry() if scope["active"] is None else scope["evaluated"]
    native_keys = key_state(obj, skip)
    scene = bpy.context.scene
    require(not scope["dirty"] and frame_identity(scene) == scope["frame"]
            and scene_manifest(scene) == scope["manifest"] and live.geometry() == asked
            and obj.active_shape_key_index == scope["active_index_before"]
            and native_keys == scope["keys"], "local_refine_external_edit_reobserve_or_revert")
    if own_key is not None:
        owned_key_live(scope, obj)
    return live


def owned_key_live(scope, obj):
    blocks = obj.data.shape_keys.key_blocks if obj.data.shape_keys else None
    key = blocks.get(KEY_NAME) if blocks is not None else None
    require(key is not None and key == scope["key"] and key.value == 1 and not key.mute
            and key.relative_key == blocks[0] and not key.vertex_group
            and arrays_digest(coordinates(key.data, "co", 3, np.float32)) == scope["write_digest"],
            "local_refine_owned_shape_key_externally_changed")
    return key


def sparse_evidence(spec, scope, obj, live, *, inspect=False):
    require(spec.get("measurement") is None, "local_refine_sparse_full_reference_not_permitted")
    require(spec.get("preview_ref") == scope["active"], "local_refine_sparse_current_preview_reference_required")
    guides = (spec.get("sparse_targets") or {}).get("guides", [])
    target_id = spec.get("target_id")
    guide = next((row for row in guides if row["target_id"] == target_id), None)
    if guide is None:
        return {"status": "insufficient_evidence",
                "reason": "sparse_target_required" if target_id is None else "sparse_target_unknown",
                "registered_target_ids": [row["target_id"] for row in guides], "projection_wall_ns": 0}
    return infer_sparse_targets(scope, obj, guide, live_mesh=live, guard=lambda: guard_deadline(spec), inspect=inspect)


def shape_key_write_coordinates(original_key, delta, matrix):
    return (original_key + delta @ np.linalg.inv(matrix[:3, :3]).T).astype(np.float32)


def sparse_strengths(spec):
    limits = spec.get("trial_limits")
    configured = list(STRENGTH_FRACTIONS) if limits is None else limits["strengths"]
    requested = spec.get("allowed_strengths")
    if requested is not None:
        require(type(requested) is list and requested and len(requested) <= len(STRENGTH_FRACTIONS)
                and all(type(x) is str and x in STRENGTH_FRACTIONS for x in requested)
                and len(set(requested)) == len(requested), "local_refine_allowed_strengths_invalid")
    allowed = [name for name in configured if requested is None or name in requested]
    return configured, requested, allowed


def native_forecast(spec, scope, evidence, original_key, amount, *, half_step=False):
    """Run the existing proposal and native-coordinate checks without Blender writes."""
    original = scope["original"]
    metres, weights = scope["metres"], scope["weights"]
    edges, lengths = scope["edges"], scope["lengths"]
    direction = scope["direction"]
    world = original.world
    guard_deadline(spec)
    delta, estimate = propose_sparse(evidence, world, direction, weights, edges, lengths, metres,
                                     amount, MAX_SLOPE, POSITION_TOLERANCE_M, half_step=half_step)
    guard_deadline(spec)
    result = {"solver_calls": 1, "solver_wall_ns": estimate["solve_wall_ns"]}
    if delta is None:
        return {**result, "status": "insufficient_evidence", "reason": estimate["reason"]}

    # In the verified identity pose, the rounded key in the preview path is
    # the evaluated position at weight one. Other active authored keys are
    # intentionally left to an actual preview.
    calculated = shape_key_write_coordinates(original_key, delta, original.matrix)
    world_after = calculated @ original.matrix[:3, :3].T + original.matrix[:3, 3]
    actual = world_after - world
    distance = np.linalg.norm(actual, axis=1) * metres
    moved = np.any(calculated != original.points, axis=1)
    start, end = edges.T
    slope = float(np.max(np.linalg.norm(actual[start]-actual[end], axis=1)
                         * metres / np.maximum(lengths, 1e-12)))
    shadow = np.linalg.norm(actual-delta, axis=1)*metres
    marked = target_residuals(evidence["points"], world, world_after, direction, metres)
    tolerance_mm = POSITION_TOLERANCE_M*1000
    conservative = estimate["joint"]["conservative_target_mm"]
    half_progress = not half_step or half_stroke_progress(estimate["half_stroke"], marked, tolerance_mm)
    guard_deadline(spec)
    if (not half_progress or not np.isfinite(calculated).all() or not np.any(distance > 4e-7)
            or moved[weights == 0].any() or shadow.max() > POSITION_TOLERANCE_M
            or slope > MAX_SLOPE or distance.max() > amount
            or distance.sum() > amount*weights.sum()
            or np.min(actual @ direction)*metres < -POSITION_TOLERANCE_M
            or any(abs(row["axial_change_mm"]-target) > tolerance_mm
                   for row, target in zip(marked, conservative, strict=True))):
        return {**result, "status": "insufficient_evidence",
                "reason": "local_refine_projected_native_constraints_unverified"}

    digest = arrays_digest(calculated)
    result.update(status="calculable", maximum_displacement_mm=float(distance.max()*1000),
                  total_displacement_mm=float(distance.sum()*1000),
                  predicted_maximum_edge_gradient=slope, predicted_moved_vertices=int(moved.sum()),
                  projected_shape_key_coordinate_sha256=digest, projected_evaluated_coordinates_sha256=digest,
                  markers=[{k: row[k] for k in ("triangle", "axial_change_mm", "lateral_change_mm",
                           "remaining_target_interval_mm", "target_interval_within_arrival_tolerance")}
                           for row in marked], requires_preview_and_review=True)
    if half_step:
        result.update(half_stroke=estimate["half_stroke"],
                      estimated_total_displacement_mm=estimate["estimated_total_displacement_mm"])
    return result


def sparse_forecast_key(scope, obj):
    original = scope["original"]
    keys = obj.data.shape_keys
    original_key = original.base if keys is None else coordinates(keys.key_blocks[0].data, "co", 3, np.float32)
    mixing = keys is not None and any(k != scope["key"] and k.value != 0 and not k.mute
                                     for k in keys.key_blocks[1:])
    return original_key if not mixing and np.array_equal(original_key, original.points) else None


def sparse_full_strength(spec, scope, evidence, original_key, strength, proof):
    started = perf_counter_ns()
    guard_deadline(spec)
    amount = STRENGTH_FRACTIONS[strength]*scope["radius"]
    cap_mm = float(amount*scope["weights"].sum()*1000)
    if proof["required_native_total_at_least_mm"] > nextafter(cap_mm, inf):
        result = {"status": "budget_insufficient", "reason": "sparse_joint_native_dose_lower_bound_exceeds_cap",
                  "solver_calls": 0, "solver_wall_ns": 0}
    elif original_key is not None:
        result = native_forecast(spec, scope, evidence, original_key, amount)
    else:
        result = {"status": "insufficient_evidence", "reason": "local_refine_projected_native_key_mix_unverified",
                  "solver_calls": 0, "solver_wall_ns": 0}
    return {"strength": strength, "total_displacement_cap_mm": cap_mm, "peak_displacement_cap_mm": amount*1000,
            **result, "wall_ns": perf_counter_ns()-started}


def sparse_strength_feasibility(spec, scope, obj, evidence):
    began = perf_counter_ns()
    configured, requested, allowed = sparse_strengths(spec)
    limits = spec.get("trial_limits")
    remaining = None if limits is None else max(0, limits["attempts"] - scope.get("bounded_trial_attempts", 0))
    receipt = {"authorized_strengths": configured, "requested_strengths": requested, "considered_strengths": allowed,
               "trial_attempts_remaining": remaining, "solver_calls": 0, "options": [],
               "requires_preview_and_review": True,
               "proposal_basis": "original_bound_shape",
               "would_replace_current_preview": scope["active"] is not None}
    if remaining == 0 or not allowed or evidence["status"] != "qualified":
        if remaining == 0:
            reason = "local_refine_trial_attempt_limit_reached"
        elif not allowed:
            reason = "local_refine_no_requested_strength_authorized"
        else:
            reason = evidence.get("reason", "sparse_target_unqualified")
        receipt["reason"] = reason
    else:
        original_key = sparse_forecast_key(scope, obj)
        proof = dose_lower_bound(evidence["points"], POSITION_TOLERANCE_M)
        receipt["dose_lower_bound"] = proof
        for strength in allowed:
            result = sparse_full_strength(spec, scope, evidence, original_key, strength, proof)
            receipt["solver_calls"] += result["solver_calls"]
            receipt["options"].append(result)
        light = next((row for row in receipt["options"] if row["strength"] == "light"), None)
        half_available = bool(spec.get("partial_light") and light is not None
                              and light["status"] != "calculable"
                              and original_key is not None and half_stroke_eligible(evidence))
        if spec.get("partial_light") and spec.get("target_completion") != "full_only":
            receipt["can_assess_half_light"] = half_available
        if half_available and spec.get("target_completion") == "allow_half":
            t0 = perf_counter_ns()
            amount = STRENGTH_FRACTIONS["light"]*scope["radius"]
            result = native_forecast(spec, scope, evidence, original_key, amount, half_step=True)
            receipt["solver_calls"] += result["solver_calls"]
            receipt["half_light"] = {"strength": "light", "stroke_mode": "half",
                                     "total_displacement_cap_mm": light["total_displacement_cap_mm"],
                                     "peak_displacement_cap_mm": light["peak_displacement_cap_mm"],
                                     **result, "wall_ns": perf_counter_ns()-t0}
    if spec.get("partial_light") and "target_completion" in spec:
        receipt.update(target_completion=spec["target_completion"], extra_scene_captures=0, extra_renders=0)
    guard_deadline(spec)
    receipt["wall_ns"] = perf_counter_ns() - began
    receipt["response_bytes"] = len(json.dumps(receipt, separators=(",", ":"), allow_nan=False).encode("utf8"))
    return receipt


def measure_sparse(spec, scope, obj):
    from .local_refine_prestroke import read_sparse
    return read_sparse(spec, scope, obj)


def preview(spec, scope, obj):
    require("regional_selected" not in scope, "local_refine_review_or_revert_regional_trial_first")
    half_step = spec.get("stroke_mode") == "half"
    if half_step:
        require(spec.get("partial_light") is True and spec.get("target_completion") == "allow_half"
                and spec["edit"] == "repair_sparse" and spec["strength"] == "light",
                "local_refine_half_requires_explicit_light_and_partial_permission")
    if spec.get("guided_sparse_actions") is True and "allowed_strengths" in spec:
        require(spec["edit"] == "repair_sparse" and spec["strength"] in sparse_strengths(spec)[2],
                "local_refine_preview_outside_requested_strengths")
    if (limits := spec.get("trial_limits")) is not None:
        require(spec["strength"] in limits["strengths"], "local_refine_trial_strength_outside_authorized_limits")
        attempts = scope.get("bounded_trial_attempts", 0)
        require(attempts < limits["attempts"], "local_refine_trial_attempt_limit_reached")
    require(spec["scope_ref"] == scope["ref"] and spec["edit"] == scope["goal"]
            and spec.get("direction", "surface_outward") == "surface_outward"
            and spec["strength"] in STRENGTH_FRACTIONS,
            "local_refine_preview_scope_or_intent_invalid")
    live = verify_unchanged_context(scope, obj, spec)
    if "guided_relation" in spec:
        from .local_refine_guided_reference_native import require_bound_relation

        require_bound_relation(spec,scope,live)
    offered = visible_trial.claim(spec, scope, live)

    previous = visible_trial.prior_state(scope) if offered is not None else None
    guided_transition = "transition_guide" in spec
    if guided_transition:
        require(spec["edit"] == "repair_sparse" and not half_step and scope["active"] is None,
                "local_refine_transition_guide_requires_original_sparse_full_stroke")
        require(spec["transition_guide"]["vertices"], "local_refine_transition_guide_required")
    if limits is not None:
        scope["bounded_trial_attempts"] = attempts + 1
    original = scope["original"]
    weights, radius, metres = scope["weights"], scope["radius"], scope["metres"]
    fraction = STRENGTH_FRACTIONS[spec["strength"]]
    amount = fraction * radius
    estimate = None
    transition = None
    eye_surface = spec["edit"] == "reconstruct_eye"
    eye_work, eye_before = {}, None
    if eye_surface:
        from .local_refine_eye_dose import dose, propose

        delta, estimate, eye_work, eye_before = propose(spec, scope, obj, live, amount)
    elif spec["edit"] == "repair_dent":
        delta, estimate = solve_dent(original.world, scope["anchor"], scope["direction"], scope["eligible"],
                                    weights, scope["edges"], scope["lengths"], radius, metres,
                                    fraction, faces=original.faces)
    elif spec["edit"] == "repair_measured":
        delta, estimate = compensate_target(spec.get("measurement"), spec["registration"], original,
                                            obj.name, obj.data.name, scope["keys"], original.geometry(),
                                            weights, scope["edges"], scope["lengths"], amount, MAX_SLOPE,
                                            POSITION_TOLERANCE_M)
    elif spec["edit"] == "repair_sparse":
        evidence = sparse_evidence(spec, scope, obj, live)
        full_light = None
        if half_step and half_stroke_eligible(evidence):
            original_key = sparse_forecast_key(scope, obj)
            require(original_key is not None, "local_refine_projected_native_key_mix_unverified")
            proof = dose_lower_bound(evidence["points"], POSITION_TOLERANCE_M)
            full_light = sparse_full_strength(spec, scope, evidence, original_key, "light", proof)
            require(full_light["status"] != "calculable", "local_refine_full_light_preferred")
        delta, estimate = propose_sparse(evidence, original.world, scope["direction"], weights,
                                         scope["edges"], scope["lengths"], metres, amount, MAX_SLOPE,
                                         POSITION_TOLERANCE_M, half_step=half_step)
        if guided_transition and delta is not None:
            from .local_refine_transition_guide import guided_sparse_preview
            delta, guide_fixed, guide_visibility, transition = guided_sparse_preview(
                spec, scope, obj, evidence, delta)
            estimate["transition_guide"] = transition
            estimate["estimated_total_displacement_mm"] = transition["estimated_total_displacement_mm"]
            estimate["estimated_fixed_lift_match_mm"] = transition["estimated_total_displacement_mm"] / weights.sum()
        if full_light is not None:
            estimate["full_light_recheck"] = full_light
        if half_step and delta is not None:
            rounded = shape_key_write_coordinates(original_key, delta, original.matrix)
            rounded_world = rounded @ original.matrix[:3, :3].T + original.matrix[:3, 3]
            proposed_marks = target_residuals(evidence["points"], original.world, rounded_world,
                                             scope["direction"], metres)
            if not half_stroke_progress(estimate["half_stroke"], proposed_marks, POSITION_TOLERANCE_M*1000):
                delta = None
                estimate.update(status="unchanged", reason="sparse_half_at_or_below_coordinate_resolution")
    else:
        delta = (offered["delta"] if offered is not None else
                 weights[:, None] * scope["direction"] * (amount/metres))
    if estimate is not None:
        guard_deadline(spec)
        if estimate["status"] in {"unchanged", "insufficient_evidence"}:
            return {"status": "no_repair", "reason": estimate["reason"], "scope_ref": scope["ref"],
                    "existing_preview_ref": scope["active"], "base_geometry_sha256": original.geometry(),
                    "wrote_shape_key": False, "surface_estimate": estimate}
        require(estimate["status"] == "proposed" and delta.shape == original.world.shape
                and np.isfinite(delta).all() and not np.any(delta[weights == 0])
                and np.linalg.norm(delta, axis=1).max() * metres <= amount + 1e-10,
                "local_refine_estimated_displacement_outside_bound")
    i, j = scope["edges"].T
    maximum = float(np.max(np.linalg.norm(delta[i]-delta[j], axis=1)*metres / np.maximum(scope["lengths"], 1e-12)))
    require(maximum <= MAX_SLOPE, "local_refine_slope_limit_reduce_strength")
    guard_deadline(spec)
    strict_deformation = needs_deformation_proof(spec, scope)
    old_key = scope["key"]
    old_co = coordinates(old_key.data, "co", 3, np.float32) if old_key is not None else None
    if strict_deformation:
        root_coords = (original.base if obj.data.shape_keys is None else
                       coordinates(obj.data.shape_keys.key_blocks[0].data, "co", 3, np.float32))
        forecast = (shape_key_write_coordinates(root_coords, delta, original.matrix)
                    if offered is None else offered["forecast"])
        # Cover both the offered draft and changes relative to a selected
        # draft. In an existing key mix, exact evaluated movement is verified
        # again after Blender has applied the native setter.
        planned = np.any(forecast != root_coords, axis=1)
        if old_co is not None:
            planned |= np.any(forecast != old_co, axis=1)
        before_scene = (scope["before_contact"] if scope["active"] is None else
                        scope.get("deformation_contact_snapshot"))
        visibility_mask = planned | guide_visibility if transition is not None else planned
        before_visibility = eye_before or (deformation_endpoint(spec, scope, obj, live, before_scene,
                             visibility_mask, **eye_work) if offered is None else visible_trial.endpoint(offered))
        if before_visibility["status"] != "clear":
            return deformation_refusal(scope, deformation_receipt(spec, scope, "before_write",
                                                                  planned.sum(), before_visibility))
    baseline = None
    visual_settings = spec.get("visual")
    if visual_settings is not None and "visual" not in scope:
        require(scope["active"] is None, "local_refine_capture_original_before_edit")
        prepared = visual.prepare(visual_settings, bpy.context.scene, obj, scope["ref"],
                                  spec["output_root"], original.geometry(), spec["deadline_ns"])
        verify_unchanged_context(scope, obj, spec)
        scope["visual"] = prepared
        frames = prepared["baseline"].values()
        baseline = {"new_renders": len(frames), "wall_ns": prepared["baseline_wall_ns"],
                    "render_ns": sum(row["render_ns"] for row in frames),
                    "crop_ns": sum(row["crop_ns"] for row in frames),
                    "base_geometry_sha256": prepared["base_geometry"], "worker": prepared["baseline_worker"]}
    basis, key = None, old_key
    visibility_refusal = None
    continuous_refusal = None
    write_coordinates = None
    def write():
        nonlocal basis,key,write_coordinates
        if obj.data.shape_keys is None:
            basis = obj.shape_key_add(name="Basis", from_mix=False)
        if key is None:
            key = obj.shape_key_add(name=KEY_NAME, from_mix=False)
        root_key = obj.data.shape_keys.key_blocks[0]
        original_key = coordinates(root_key.data, "co", 3, np.float32)
        if strict_deformation:
            require(np.array_equal(original_key, root_coords), "local_refine_deformation_forecast_basis_changed")
            write_coordinates = forecast
        else:
            write_coordinates = shape_key_write_coordinates(original_key, delta, original.matrix)
        key.relative_key = root_key
        key.vertex_group = ""
        key.data.foreach_set("co", write_coordinates.ravel())
        key.value = 1.
        obj.active_shape_key_index = scope["active_index_before"]
    try:
        mutation_update(scope, obj, write)
        after = mesh_read(obj)
        actual_delta = after.world-original.world
        distance = np.linalg.norm(actual_delta, axis=1)*metres
        moved = np.any(after.points != original.points, axis=1)
        shadow = np.linalg.norm(actual_delta-delta, axis=1)*metres
        require(np.any(distance > 4e-7) and not moved[~(weights > 0)].any()
                and shadow.max() <= POSITION_TOLERANCE_M and np.array_equal(after.base, original.base)
                and np.array_equal(after.authored, original.authored),
                "local_refine_actual_evaluated_displacement_or_authored_source_failed")
        if spec["edit"] in {"repair_measured", "repair_sparse", "reconstruct_eye"}:
            actual_slope = float(np.max(np.linalg.norm(actual_delta[i]-actual_delta[j], axis=1) * metres
                                        / np.maximum(scope["lengths"], 1e-12)))
            require(actual_slope <= MAX_SLOPE and distance.max() <= amount,
                    "local_refine_measured_native_rounding_outside_actual_bound")
            estimate.update(actual_max_edge_gradient=actual_slope)
        if eye_surface:
            estimate.update(dose(scope, actual_delta, distance, amount, POSITION_TOLERANCE_M))
            if "continuous_stroke" in estimate:
                from .local_refine_continuous import fold_evidence

                guard_deadline(spec)
                folds = fold_evidence(original.world, after.world, after.faces, moved)
                estimate["continuous_stroke"]["actual_native_folds"] = folds
                if (folds["status"] != "pass" or np.any(moved & ~np.any(delta != 0., axis=1))
                        or float(distance.sum() * 1000) > estimate["total_limit_mm"]
                        or float(distance.max() * 1000) > estimate["peak_limit_mm"]):
                    continuous_refusal = {"status": "no_repair", "reason": "native_continuous_endpoint_unverified",
                                          "wrote_shape_key": False, "transiently_written": True,
                                          "selected_draft_restored_exactly": True, "scope_ref": scope["ref"],
                                          "existing_preview_ref": scope["active"], "surface_estimate": estimate}
                    raise RefineRefused(continuous_refusal["reason"])
        if spec["edit"] == "repair_sparse":
            marked = target_residuals(evidence["points"], original.world, after.world,
                                      scope["direction"], metres)
            conservative = estimate["joint"]["conservative_target_mm"]
            require(all(abs(row["axial_change_mm"] - target) <= POSITION_TOLERANCE_M * 1000
                        for row, target in zip(marked, conservative, strict=True))
                    and np.min(actual_delta @ scope["direction"]) * metres >= -POSITION_TOLERANCE_M
                    and distance.sum() <= amount * weights.sum(),
                    "local_refine_sparse_actual_displacement_outside_target_or_dose")
            if half_step:
                require(half_stroke_progress(estimate["half_stroke"], marked, POSITION_TOLERANCE_M*1000),
                        "local_refine_native_half_stroke_progress_unverified")
            estimate.update(actual_marked_target_measurement=marked,
                            actual_total_displacement_mm=float(distance.sum() * 1000),
                            actual_fixed_lift_match_mm=float(distance.sum() * 1000 / weights.sum()))
        if transition is not None:
            require(not moved[guide_fixed].any()
                    and float(distance.sum() * 1000) <= transition["original_forecast_total_mm"] + 1e-8
                    and float(distance.max() * 1000) <= transition["original_forecast_peak_mm"] + 1e-8,
                    "local_refine_transition_guide_native_dose_or_fixed_line_changed")
        if strict_deformation:
            actual = moved | np.any(after.points != live.points, axis=1)
            actual_visibility = actual | guide_visibility if transition is not None else actual
            if offered is None and not np.array_equal(visibility_mask, actual_visibility):
                before_visibility = deformation_endpoint(spec, scope, obj, live, before_scene, actual_visibility, **eye_work)
            # Pull the existing evaluated contact snapshot into the transaction.
            # Review reuses this exact endpoint only while its native identity
            # and the scene remain unchanged.
            guard_deadline(spec)
            after_scene = capture_contact()
            if offered is None:
                after_visibility = deformation_endpoint(spec, scope, obj, after, after_scene, actual_visibility, **eye_work)
            elif visible_trial.actual_matches(offered, after) and np.array_equal(planned, actual):
                after_visibility = deformation_endpoint(spec, scope, obj, after, after_scene, actual,
                                                        allowance=offered["allowance"],
                                                        prefilter="center_nose_balance" in offered["proof"])
            else:
                after_visibility = {"status":"unknown", "reason":"visible_lift_native_forecast_mismatch"}
            visibility = deformation_receipt(spec, scope, "actual_endpoints", actual.sum(),
                                             before_visibility, after_visibility)
            visibility["actual_capture_wall_ns"] = int(after_scene.get("wall_ns", 0))
            if visibility["status"] != "clear":
                visibility_refusal = visibility
                raise RefineRefused("local_refine_deformation_visibility_" + visibility["status"])
            guard_deadline(spec)
    except Exception:
        def rollback():
            if key is not None and old_key is None:
                obj.shape_key_remove(key)
            elif old_key is not None:
                old_key.data.foreach_set("co", old_co.ravel())
            if basis is not None:
                obj.shape_key_remove(basis)
            obj.active_shape_key_index = scope["active_index_before"]
        try:
            mutation_update(scope, obj, rollback)
            if strict_deformation:
                restored = verify_unchanged_context(scope, obj, spec, check_deadline=False)
                require(restored.geometry() == live.geometry(), "local_refine_deformation_rollback_identity_failed")
        except Exception:
            scope["dirty"] = True
            raise RuntimeError("local_refine_native_preview_rollback_unverified")
        if visibility_refusal is not None:
            return deformation_refusal(scope, visibility_refusal, rolled_back=True)
        if continuous_refusal is not None:
            return continuous_refusal
        raise
    if basis is not None:
        scope.update(basis_owned=True, basis_name=basis.name)
    reference = token("preview")
    scope.update(active=reference, key=key, write_digest=arrays_digest(write_coordinates),
                 evaluated=after.geometry(), review=None, strength=spec["strength"],
                 stroke_mode="half" if half_step else "full")
    scope.pop("reviewed_history_center", None)
    if evidence := spec.get("guided_relation", {}).get("reviewed_history_center"):
        scope["reviewed_history_center"] = evidence
    if strict_deformation:
        visibility.update(preview_ref=reference, evaluated_geometry_sha256=scope["evaluated"],
                          post_capture_reused_in_review=True)
        scope.update(deformation_visibility=visibility, deformation_contact_snapshot=after_scene,
                     deformation_mask=actual)
    support = visible_trial.record(scope, offered, previous, old_co)
    if offered is not None:
        support.update(visible_trial.preview_comparison(spec, scope, obj, live, after, after_scene, previous))
    return {"status": "previewed", **support, "scope_ref": scope["ref"], "preview_ref": reference, "layer": KEY_NAME,
            "strength": spec["strength"], "maximum_displacement_mm": float(distance.max()*1000),
            "affected_control_vertices": int(moved.sum()), "independent_shape_key": True,
            "shape_key_coordinate_sha256": scope["write_digest"], "evaluated_geometry_sha256": scope["evaluated"],
            "max_edge_gradient": maximum, "base_geometry_sha256": original.geometry(),
            "outward_world": scope["direction"].tolist(),
            **({"deformation_visibility": visibility} if strict_deformation else {}),
            **({"stroke_mode": "half", "original_target_complete": False,
                "requires_preview_and_review": True} if half_step else {}),
            **({"surface_estimate": estimate, "actual_peak_source_vertex": int(distance.argmax()),
                "actual_displacement_centroid_world": np.average(original.world, axis=0, weights=distance).tolist()}
               if estimate is not None else {}),
            **({"visual_before": baseline} if baseline is not None else {})}


def regional_visibility(spec, scope, obj, mesh, ids, *, with_witness=False):
    """Confirm current source triangles from the registered exterior ray direction."""
    visible = np.zeros(len(ids), dtype=bool)
    witnesses = {}
    if not len(ids):
        return (visible, witnesses) if with_witness else visible
    ray = spec["registration"]["visibility_ray"]
    direction = unit(ray["direction_world"])
    distance = float(ray["max_distance_world"])
    epsilon = POSITION_TOLERANCE_M / scope["metres"]
    # Check strictly inside incident triangles near the control point. An
    # exact ray through a shared vertex would not identify the source face.
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    world = mesh.world
    for row, index in enumerate(ids):
        guard_deadline(spec)
        incidents = np.flatnonzero(np.any(mesh.faces == index, axis=1))
        for face in incidents:
            triangle = world[mesh.faces[face]]
            normal = np.cross(triangle[1] - triangle[0], triangle[2] - triangle[0])
            if normal @ -direction <= .25 * np.linalg.norm(normal):
                continue
            sample = .94 * world[index] + .06 * triangle.mean(axis=0)
            origin = sample - distance * direction
            hit, location, _, polygon, owner, _ = scene.ray_cast(
                graph, Vector(origin), Vector(direction), distance=distance + epsilon)
            if (hit and owner.original == obj and polygon == mesh.polygons[face]
                    and np.linalg.norm(np.asarray(location) - sample) <= epsilon):
                visible[row] = True
                if with_witness:
                    barycentric = [.02] * 3
                    barycentric[mesh.faces[face].tolist().index(index)] = .96
                    witnesses[int(index)] = {"source_triangle": int(face), "source_polygon": int(polygon),
                        "source_vertices": mesh.faces[face].tolist(), "barycentric": barycentric}
                break
    return (visible, witnesses) if with_witness else visible


def closed_ray_triangle(triangle, point, direction, start, stop):
    """Exact intersection of the finite registered ray with a closed triangle."""
    exact = contact.exact
    normal = exact.normal(triangle)
    if not any(normal):
        raise ValueError("degenerate_native_triangle")
    a = triangle[0]
    slope = exact.dot(normal, direction)
    offset = exact.dot(normal, exact.sub(a, point))
    if slope:
        distance = offset / slope
        if not start <= distance <= stop:
            return None
        start = stop = distance
    elif offset:
        return None
    # The three closed halfspaces also handle rays in the triangle plane.
    for a, b in zip(triangle, (*triangle[1:], triangle[0]), strict=True):
        edge = exact.sub(b, a)
        intercept = exact.dot(normal, exact.cross(edge, exact.sub(point, a)))
        slope = exact.dot(normal, exact.cross(edge, direction))
        if slope > 0:
            start = max(start, -intercept / slope)
        elif slope < 0:
            stop = min(stop, -intercept / slope)
        elif intercept < 0:
            return None
        if start > stop:
            return None
    return (start, stop, normal)


class TransitionPointVisibility:
    """Qualify the exact native sample against the current evaluated foremost layer."""

    MAX_PER_RAY = 256
    MAX_EXACT_TESTS = 32768

    def __init__(self, spec, scope, obj, mesh, snapshot):
        begun = perf_counter_ns()
        self.spec = spec
        self.proof = spec["registration"]
        self.metres = scope["metres"]
        self.subject = ("object", obj.name_full)
        self.mesh = mesh
        self.points_cache = {}
        self.center_cache = None
        self.rays = self.exact_tests = self.query_wall_ns = 0
        self.issues = []
        self.meshes = snapshot.get("meshes", {})
        self.world = contact._World(self.meshes)
        self.subject_native = self.meshes.get(self.subject)
        self.surfaces = []
        proof_ray = self.proof.get("visibility_ray")
        if not proof_ray:
            self.issues.append("registered_visibility_ray_missing")
        elif snapshot.get("local_refine_capture_unknown"):
            self.issues.append("evaluated_scene_capture_unavailable")
        elif snapshot.get("issues"):
            self.issues.extend(str(row["reason"]) for row in snapshot["issues"])
        elif self.subject_native is None or not (
                np.array_equal(self.subject_native["points"], mesh.points)
                and np.array_equal(self.subject_native["matrix"], mesh.matrix)
                and np.array_equal(self.subject_native["triangles"], mesh.faces)
                and np.array_equal(self.subject_native["loops"], mesh.loops)
                and np.array_equal(self.subject_native["polygons"], mesh.polygons)):
            self.issues.append("native_subject_identity_unverified")
        if not self.issues:
            self.direction = unit(proof_ray["direction_world"])
            self.ray_vector = tuple(map(Fraction, self.direction))
            self.reach = Fraction(float(proof_ray["max_distance_world"]))
            self.epsilon = Fraction(POSITION_TOLERANCE_M / self.metres)
            self.axis = int(np.argmax(np.abs(self.direction)))
            self.cross_axes = [axis for axis in range(3) if axis != self.axis]
            self.ratios = [self.ray_vector[axis] / self.ray_vector[self.axis] for axis in self.cross_axes]
            if self.reach <= 0:
                self.issues.append("registered_visibility_range_invalid")
            else:
                for identity, surface in self.meshes.items():
                    guard_deadline(spec)
                    low, high = surface["lower"], surface["upper"]
                    # The source AABBs already round outwards from the exact
                    # affine map. Round the projected endpoints outwards too.
                    anchor_low, anchor_high = low[:, self.axis], high[:, self.axis]
                    columns = []
                    for axis, ratio in zip(self.cross_axes, self.ratios, strict=True):
                        centre = float(ratio)
                        if not ratio:
                            columns.append((low[:, axis], high[:, axis]))
                            continue
                        products = np.array([edge * coeff for edge in (anchor_low, anchor_high)
                                             for coeff in (nextafter(centre, -inf), nextafter(centre, inf))])
                        bottom = np.nextafter(products.min(axis=0), -np.inf)
                        top = np.nextafter(products.max(axis=0), np.inf)
                        columns.append((np.nextafter(low[:, axis] - top, -np.inf),
                                        np.nextafter(high[:, axis] - bottom, np.inf)))
                    self.surfaces.append((identity, columns, anchor_low, anchor_high))
        self.prepare_wall_ns = perf_counter_ns() - begun
        self.capture_wall_ns = int(snapshot.get("wall_ns", 0))

    def _incident(self, vertices):
        rows = np.flatnonzero(np.logical_and.reduce([np.any(self.mesh.faces == vertex, axis=1)
                                                     for vertex in vertices]))
        if len(vertices) == 2 and len(rows) > 2:
            raise ValueError("ambiguous_nonmanifold_source_edge")
        if len(vertices) != 1 or len(rows) < 2:
            return rows
        # Adjacent faces of a valid vertex share actual source edges. A
        # second disconnected fan at the same vertex cannot establish a layer.
        remaining = {int(row): frozenset(map(int, self.mesh.faces[row])) - {vertices[0]} for row in rows}
        if any(len(sides) != 2 for sides in remaining.values()) or len(set(remaining.values())) != len(remaining):
            raise ValueError("ambiguous_duplicate_vertex_face")
        radial_counts = {}
        for sides in remaining.values():
            for radial_tip in sides:
                radial_counts[radial_tip] = radial_counts.get(radial_tip, 0) + 1
        if any(count > 2 for count in radial_counts.values()):
            raise ValueError("ambiguous_nonmanifold_vertex_edge")
        fan = [remaining.pop(int(rows[0]))]
        for face in fan:
            for row in [row for row, sides in remaining.items() if face & sides]:
                fan.append(remaining.pop(row))
        if remaining:
            raise ValueError("ambiguous_disconnected_vertex_fans")
        return rows

    def _record(self, identity, row, distance):
        return {**contact._key(identity, self.meshes[identity], row),
                "signed_depth_from_target_mm": float(distance) * self.metres * 1000}

    def _query(self, face, barycentric, active_vertices, *, registered_center=False):
        if self.issues:
            return {"reason": "evaluated_foremost_scene_unqualified", "scene_issues": self.issues[:8]}
        begun = perf_counter_ns()
        self.rays += 1
        try:
            incident = set(map(int, self._incident(active_vertices)))
            triangle = self.world.triangle(self.subject, face)
            direction, epsilon = self.ray_vector, self.epsilon
            bary = tuple(map(Fraction, barycentric))
            exact_weight = sum(bary)
            point = tuple(sum(bary[i] * triangle[i][axis] for i in range(3)) / exact_weight for axis in range(3))
            interval = tuple(sorted((point[self.axis] - self.reach * direction[self.axis],
                                     point[self.axis] + epsilon * direction[self.axis])))
            depth_low = nextafter(float(interval[0]), -inf)
            depth_high = nextafter(float(interval[1]), inf)
            projected = [float(point[axis] - ratio * point[self.axis])
                         for axis, ratio in zip(self.cross_axes, self.ratios, strict=True)]
            foremost, same_layer, competing = None, [], []
            count = 0
            for identity, columns, lower_depth, upper_depth in self.surfaces:
                guard_deadline(self.spec)
                eligible = (lower_depth <= depth_high) & (upper_depth >= depth_low)
                for location, (low, high) in zip(projected, columns, strict=True):
                    eligible &= (low <= nextafter(location, inf)) & (high >= nextafter(location, -inf))
                candidates = np.flatnonzero(eligible)
                count += len(candidates)
                if count > self.MAX_PER_RAY or self.exact_tests + len(candidates) > self.MAX_EXACT_TESTS:
                    return {"reason": "foremost_native_ray_work_limit", "tested_candidates": int(count)}
                for row in candidates:
                    self.exact_tests += 1
                    tri = self.world.triangle(identity, row)
                    hit = closed_ray_triangle(tri, point, direction, -self.reach, epsilon)
                    if hit is None:
                        continue
                    distance, end, normal = hit
                    if foremost is None or distance < foremost[2]:
                        foremost = identity, row, distance
                    if (identity == self.subject and int(row) in incident and distance == end == 0
                            and (len(active_vertices) < 3 or face == row)):
                        norm = np.asarray(normal, dtype=np.float64)
                        outward = unit(self.proof["view_direction_outward"])
                        if norm @ outward >= .25 * np.linalg.norm(norm) and norm @ -self.direction > 0:
                            same_layer.append(int(row))
                    else:
                        competing.append((identity, row, distance))
            target = [float(value) for value in point]
            if foremost is not None and foremost[2] < -epsilon:
                return {"reason": "foreground_native_surface", "target_world": target,
                        "foremost": self._record(*foremost)}
            if competing:
                earliest = min(competing, key=lambda hit: hit[2])
                return {"reason": "foremost_native_depth_ambiguous", "target_world": target,
                        "competing": self._record(*earliest)}
            if not same_layer:
                return {"reason": "foremost_target_native_face_unwitnessed", "target_world": target}
            chosen = face if face in same_layer else min(same_layer)
            # Keep the registered center address even when another incident
            # face is the supporting witness at a shared boundary.
            address = face if registered_center else chosen
            vertices = self.mesh.faces[address].tolist()
            selected_weights = list(barycentric) if registered_center else [
                float(vertex == active_vertices[0]) for vertex in vertices]
            return {"reason": "visible_exact_native_position", "target_world": target,
                    "source_triangle": int(address), "source_polygon": int(self.mesh.polygons[address]),
                    "source_vertices": vertices, "barycentric": selected_weights, "foremost_native_faces": same_layer,
                    "supporting_triangle": int(chosen), "signed_depth_from_target_mm": 0.}
        except (ArithmeticError, ValueError) as error:
            return {"reason": str(error)}
        finally:
            self.query_wall_ns += perf_counter_ns() - begun

    def center(self):
        if self.center_cache is None:
            face = self.proof["source_triangle"]
            barycentric = self.proof["barycentric"]
            if (self.mesh.faces[face].tolist() != self.proof["source_vertices"]
                    or self.mesh.loops[face].tolist() != self.proof["source_corner_loops"]
                    or int(self.mesh.polygons[face]) != self.proof["source_polygon"]):
                self.center_cache = {"reason": "registered_center_native_face_mismatch"}
            else:
                corners = [vertex for vertex, weight in zip(self.proof["source_vertices"], barycentric, strict=True)
                           if weight > 0]
                self.center_cache = self._query(face, barycentric, corners, registered_center=True)
        return self.center_cache

    def points(self, ids):
        for index in map(int, ids):
            if index not in self.points_cache:
                rows = np.flatnonzero(np.any(self.mesh.faces == index, axis=1))
                if not len(rows):
                    self.points_cache[index] = {"reason": "native_vertex_has_no_incident_face"}
                else:
                    face = int(rows[0])
                    barycentric = [float(vertex == index) for vertex in self.mesh.faces[face]]
                    self.points_cache[index] = self._query(face, barycentric, [index])
        witnesses = {int(index): self.points_cache[int(index)] for index in ids}
        return np.asarray([row["reason"] == "visible_exact_native_position" for row in witnesses.values()],
                          dtype=bool), witnesses

    def work(self):
        return {"rays": self.rays, "exact_triangle_tests": self.exact_tests,
                "prepare_wall_ns": self.prepare_wall_ns, "capture_wall_ns": self.capture_wall_ns,
                "ray_wall_ns": self.query_wall_ns, "tested_vertices": len(self.points_cache),
                "unknown_vertices": [{"source_vertex": vid, **row} for vid, row in self.points_cache.items()
                                     if row["reason"] != "visible_exact_native_position"],
                "center": self.center_cache}


def assess_periphery(spec, scope, obj, live):
    require(scope["ref"] == spec["scope_ref"], "local_refine_unknown_scope")
    require(scope["active"] is not None and scope["active"] == spec["preview_ref"],
            "local_refine_preview_reference_expired")
    permit = spec["regional_permission"]
    if not spec.get("measurement") or spec["measurement"].get("reference") is None:
        return None, {"status": "insufficient_evidence", "reason": "no_authorized_corresponding_full_reference"}
    if "regional_selected" in scope:
        measured = measure_target(spec["measurement"], spec["registration"], live, obj.name, obj.data.name,
                                  scope["keys"], live.geometry())
        return None, {"status": measured["status"], "reason": "regional_trial_active_no_stacking",
                      "current_measurement": measured}
    if (scope["goal"] != "repair_measured" or scope["strength"] != "moderate"
            or live.geometry() != permit["selected_geometry_sha256"]
            or scope["write_digest"] != permit["selected_shape_key_coordinate_sha256"]):
        return None, {"status": "insufficient_evidence", "reason": "selected_moderate_draft_identity_unverified"}
    permit_mask = mask(permit["vertices"], len(live.points), "local_refine_regional_permission_indices_invalid")
    require(not np.any(permit_mask & ~scope["eligible"]), "local_refine_regional_permission_outside_registered_skin")
    if spec.get("permission_id") != permit["permission_id"] or permit["extra_total_mm"] == 0:
        measured = measure_target(spec["measurement"], spec["registration"], live, obj.name, obj.data.name,
                                  scope["keys"], live.geometry())
        return None, {"status": "unchanged", "reason": "no_extra_regional_displacement_permission",
                      "current_measurement": measured}
    if spec.get("completion") == "full_only":
        measured = measure_target(spec["measurement"], spec["registration"], live, obj.name, obj.data.name,
                                  scope["keys"], live.geometry())
        return None, {"status": "unchanged", "reason": "full_regional_completion_not_proven",
                      "current_measurement": measured}
    limits = spec.get("trial_limits")
    if limits is not None and scope.get("bounded_trial_attempts", 0) >= limits["attempts"]:
        return None, {"status": "unchanged", "reason": "local_refine_trial_attempt_limit_reached"}
    from .local_refine_measure import extend_keep_center
    return extend_keep_center(spec["measurement"], spec["registration"], scope["original"], live,
        obj.name, obj.data.name, scope["keys"], live.geometry(), scope["weights"], scope["edges"],
        scope["lengths"], STRENGTH_FRACTIONS["moderate"] * scope["radius"], MAX_SLOPE, POSITION_TOLERANCE_M,
        permission=permit, guard=lambda: guard_deadline(spec),
        visible=lambda ids: regional_visibility(spec, scope, obj, live, ids))


def assess_transition(spec, scope, obj, live, observed):
    require(scope["ref"] == spec["scope_ref"], "local_refine_unknown_scope")
    require(scope["active"] is not None and scope["active"] == spec["preview_ref"],
            "local_refine_preview_reference_expired")
    permit = spec.get("center_permission")
    if not permit:
        return None, {"status": "unchanged", "reason": "center_motion_not_authorized"}
    if not spec.get("measurement") or spec["measurement"].get("reference") is None:
        return None, {"status": "insufficient_evidence", "reason": "no_authorized_corresponding_full_reference"}
    if "regional_selected" in scope:
        return None, {"status": "unchanged", "reason": "regional_trial_active_no_stacking"}
    if (scope["goal"] != "repair_measured" or scope["strength"] != "moderate"
            or live.geometry() != permit["selected_geometry_sha256"]
            or scope["write_digest"] != permit["selected_shape_key_coordinate_sha256"]):
        return None, {"status": "insufficient_evidence", "reason": "selected_moderate_draft_identity_unverified"}
    permit_mask = mask(permit["vertices"], len(live.points), "local_refine_center_permission_indices_invalid")
    require(not np.any(permit_mask & ~scope["eligible"]), "local_refine_center_permission_outside_registered_skin")
    mask(permit["inspection_vertices"], len(live.points), "local_refine_detection_indices_invalid")
    completion = spec.get("completion", "center_and_transition")
    fraction = spec.get("target_fraction", .5)
    require(type(fraction) in (int, float) and fraction == .5
            and completion in ("center_and_transition", "every_inner_half"), "local_refine_transition_goal_invalid")
    snapshot = capture_contact()
    endpoint = TransitionPointVisibility(spec, scope, obj, live, snapshot)
    observed.update(before=endpoint, before_contact=snapshot)
    center = endpoint.center()
    if center["reason"] != "visible_exact_native_position":
        return None, {"status": "insufficient_evidence", "reason": "local_refine_transition_center_visibility_unverified",
                      "center_visibility": center, "visibility_before": endpoint.work()}
    if spec.get("permission_id") != permit["permission_id"] or permit["extra_total_mm"] == 0:
        measured = measure_target(spec["measurement"], spec["registration"], live, obj.name, obj.data.name,
                                  scope["keys"], live.geometry())
        return None, {"status": "unchanged", "reason": "center_motion_not_authorized",
                      "current_measurement": {key: measured.get(key) for key in ("status", "target_depth_mm", "unit")},
                      "center_visibility": center, "visibility_before": endpoint.work()}
    limits = spec.get("trial_limits")
    if limits is not None and scope.get("bounded_trial_attempts", 0) >= limits["attempts"]:
        return None, {"status": "unchanged", "reason": "local_refine_trial_attempt_limit_reached"}
    from .local_refine_center import extend_transition
    delta, detail = extend_transition(spec["measurement"], spec["registration"], scope["original"], live, obj.name,
        obj.data.name, scope["keys"], live.geometry(), scope["weights"], scope["edges"], scope["lengths"],
        permission=permit, completion=completion, target_fraction=fraction, guard=lambda: guard_deadline(spec),
        visible=lambda ids: endpoint.points(ids)[0])
    return delta, {**detail, "visibility_before": endpoint.work()}


def contact_report(before, after, subject):
    if (isinstance(before, dict) and "local_refine_capture_unknown" in before
            or isinstance(after, dict) and "local_refine_capture_unknown" in after):
        return {"status": "unknown", "reason": "one_or_more_contact_scene_captures_unavailable"}
    try:
        return contact.verify(before, after, subject)
    except (ValueError, RuntimeError) as exc:
        return {"status": "unknown", "reason": str(exc)[:220]}


def periphery(spec, scope, obj):
    live = verify_unchanged_context(scope, obj, spec)
    transition = spec["op"] in {"measure_transition", "preview_transition"}
    permit = spec.get("center_permission") if transition else spec["regional_permission"]
    detail_key = "transition" if transition else "periphery"
    observed = {}
    delta, detail = (assess_transition(spec, scope, obj, live, observed) if transition
                     else assess_periphery(spec, scope, obj, live))
    identity = {"scope_ref": scope["ref"], "preview_ref": scope["active"],
                "evaluated_geometry_sha256": live.geometry(), detail_key: detail,
                "permission_id": permit["permission_id"] if permit else None, "wrote_shape_key": False,
                "regional_draft": "regional_selected" in scope}
    if transition:
        identity["transition_draft"] = bool(scope.get("regional_selected", {}).get("transition"))
    if spec["op"] in {"measure_periphery", "measure_transition"}:
        return {"status": "measured", "read_only": True, **identity}
    if delta is None:
        return {"status": "no_repair", "reason": detail["reason"], **identity}
    key = owned_key_live(scope, obj)
    coordinates_before = coordinates(key.data, "co", 3, np.float32)
    require(np.array_equal(coordinates_before, live.points), "local_refine_regional_selected_native_key_mix_unverified")
    moving = np.any(delta != 0., axis=1)
    allowed = mask(detail["writable_vertices"], len(live.points), "local_refine_regional_write_set_unverified")
    protected = np.logical_or.reduce(list(scope["hard"].values()))
    protected |= scope["weights"] <= 0 if transition else scope["weights"] > 0
    require(np.isfinite(delta).all() and moving.any() and not np.any(moving & (protected | ~allowed)),
            "local_refine_regional_delta_outside_supported_skin")
    cap_mm = 1000 * STRENGTH_FRACTIONS["moderate"] * scope["radius"]
    proposed = shape_key_write_coordinates(coordinates_before, delta, live.matrix)
    coordinates_after = coordinates_before.copy()
    coordinates_after[moving] = proposed[moving]
    require(np.any(coordinates_before[moving] != coordinates_after[moving]),
            "local_refine_regional_trial_below_native_coordinate_resolution")
    require(arrays_digest(coordinates_after) == detail["projected_key_sha256"],
            "local_refine_regional_preview_native_rounding_unverified")
    config = spec.get("regional_visual", spec.get("visual"))
    require(config is not None, "local_refine_visual_registration_required")
    prepared = visual.prepare(config, bpy.context.scene, obj, scope["ref"], spec["output_root"],
                              live.geometry(), spec["deadline_ns"])
    verify_unchanged_context(scope, obj, spec)
    selected_contact = observed.pop("before_contact") if transition else capture_contact()
    if transition:
        # Capture concurrently readable baseline evidence before mutating the
        # actual draft. Do not expose it as a reading of the later preview.
        inspect = mask(permit["inspection_vertices"], len(live.points), "local_refine_detection_indices_invalid")
        observed["before"].points(np.flatnonzero(inspect & scope["eligible"] & ~np.logical_or.reduce(
            list(scope["hard"].values()))))
    guard_deadline(spec)
    if spec.get("trial_limits") is not None:
        scope["bounded_trial_attempts"] = scope.get("bounded_trial_attempts", 0) + 1
    original = scope["original"]
    i, j = scope["edges"].T
    draft = token("preview")
    detected = effects = None
    try:
        mutation_update(scope, obj, lambda: key.data.foreach_set("co", coordinates_after.ravel()))
        after = mesh_read(obj)
        cumulative_delta = after.world - original.world
        extra_delta = after.world - live.world
        metres = scope["metres"]
        extra_mm = np.linalg.norm(extra_delta, axis=1) * (1000 * metres)
        peak_mm = float(np.linalg.norm(cumulative_delta, axis=1).max() * (1000 * metres))
        gradient = float(np.max(np.linalg.norm(cumulative_delta[i]-cumulative_delta[j], axis=1) * metres
                                / np.maximum(scope["lengths"], 1e-12)))
        actual = np.any(after.points.view(np.uint32) != live.points.view(np.uint32), axis=1)
        actual_key = coordinates(key.data, "co", 3, np.float32)
        if transition:
            from .local_refine_detection import coordinate_effects
            effects = coordinate_effects(live.points, after.points, live.base, after.base, allowed & ~protected,
                                         scope["hard"], before_key=coordinates_before, after_key=actual_key)
            require(effects["status"] == "pass", "local_refine_transition_coordinate_guard_" + effects["status"])
        require(actual.any() and not (actual & ~moving).any()
                and np.array_equal(actual_key, coordinates_after)
                and np.array_equal(after.base, live.base) and np.array_equal(after.authored, live.authored)
                and np.array_equal(after.faces, live.faces) and np.array_equal(after.loops, live.loops)
                and np.array_equal(after.polygons, live.polygons) and np.array_equal(after.matrix, live.matrix)
                and np.linalg.norm(extra_delta-delta, axis=1).max() * metres <= POSITION_TOLERANCE_M
                and float(np.min(extra_delta @ scope["direction"])) * metres >= -POSITION_TOLERANCE_M
                and peak_mm <= cap_mm * (2 if transition else 1)
                and (not transition or float(extra_mm.max(initial=0)) <= cap_mm)
                and gradient <= MAX_SLOPE and extra_mm.sum() <= permit["extra_total_mm"],
                "local_refine_regional_actual_displacement_or_protection_failed")
        if transition:
            anchors = spec["registration"]["source_vertices"]
            barycentric = vector(spec["registration"]["barycentric"])
            actual_center = detail["center"]["before_mm"] - float(
                barycentric @ (extra_delta[anchors] @ scope["direction"])) * metres * 1000
            require(abs(actual_center - detail["center"]["target_mm"]) <= .02,
                    "local_refine_transition_actual_center_target_unmet")
            detail["center"]["actual_mm"] = actual_center
        updated = capture_contact()
        if transition:
            endpoint = TransitionPointVisibility(spec, scope, obj, after, updated)
            observed["after"] = endpoint
            after_center = endpoint.center()
            changed_known, _ = endpoint.points(np.flatnonzero(actual))
            require(after_center["reason"] == "visible_exact_native_position" and changed_known.all(),
                    "local_refine_transition_actual_write_visibility_unverified")
        incremental = contact_report(selected_contact, updated, scope["obj_name"])
        cumulative = contact_report(scope["before_contact"], updated, scope["obj_name"])
        reason = "local_refine_regional_required_checks_" + (
            "fail" if "fail" in {incremental["status"], cumulative["status"]} else "unknown")
        require(incremental["status"] == cumulative["status"] == "pass", reason)
        if transition:
            current = {**scope, "active": draft, "evaluated": after.geometry(),
                       "write_digest": arrays_digest(coordinates_after)}
            detected = transition_detection({**spec, "preview_ref": draft}, current, obj, after, live,
                spec["preview_ref"], live.geometry(), allowed, [], "current_trial", effects=effects,
                visibility_endpoints=(observed["before"], observed["after"]),
                reach_options={"maximum_extra_mm": cap_mm, "maximum_cumulative_mm": 2 * cap_mm,
                               "maximum_gradient": MAX_SLOPE, "extra_total_mm": permit["extra_total_mm"],
                               "geometry_error_mm": POSITION_TOLERANCE_M * 1000})
            require(not scope["dirty"] and detected["status"] == "measured"
                    and detected["center"]["target_depth_mm"] is not None,
                    "local_refine_transition_actual_target_readback_unknown")
            require(abs(detected["center"]["target_depth_mm"] - detail["center"]["target_mm"]) <= .02,
                    "local_refine_transition_actual_center_target_unmet")
        guard_deadline(spec)
    except Exception as exc:
        mutation_update(scope, obj, lambda: key.data.foreach_set("co", coordinates_before.ravel()))
        restored = mesh_read(obj).geometry() == live.geometry() and arrays_digest(
            coordinates(key.data, "co", 3, np.float32)) == scope["write_digest"]
        if not restored:
            scope["dirty"] = True
        require(restored, "local_refine_regional_rollback_identity_failed")
        if not isinstance(exc, RefineRefused):
            raise
        if str(exc) == "local_refine_transition_actual_write_visibility_unverified":
            reason = str(exc)
            center = dict(detail["center"])
            actual_center = center.pop("actual_mm")
            proposal = {key: value for key, value in detail.items() if key != "visibility_before"}
            proposal["center"] = center
            return {**identity, "status": "no_repair", "reason": reason,
                    "selected_draft_restored_exactly": True,
                    "shape_key_coordinate_sha256": scope["write_digest"],
                    "transition": {"status": "unchanged", "reason": reason, "preview_ref": scope["active"],
                                   "evaluated_geometry_sha256": live.geometry(), "writable_vertices": []},
                    "rejected_trial_ref": draft,
                    "rejected_trial": {"preview_ref": draft, "disposition": "rejected_and_rolled_back",
                                       "is_current": False, "transiently_written": True, "reason": reason,
                                       "evaluated_geometry_sha256": after.geometry(),
                                       "proposal_before_write": proposal,
                                       "transient_readback": {"center_actual_mm": actual_center,
                                                              "basis": "native_displacement_projection"},
                                       "transition_coordinate_checks": effects,
                                       "visibility_before": observed["before"].work(),
                                       "visibility_after": observed["after"].work()}}
        return {"status": "no_repair", "reason": str(exc), **identity,
                "selected_draft_restored_exactly": True,
                **({"transition_coordinate_checks": effects, "rejected_trial_ref": draft}
                   if effects is not None else {}),
                **({"visibility_before": observed["before"].work(), "visibility_after": observed["after"].work()}
                   if "after" in observed else {}),
                **({"transition_detection": {**detected, "rejected_trial_restored": True}}
                   if detected is not None else {}),
                **({"contact_incremental": incremental, "contact_cumulative": cumulative}
                   if str(exc).startswith("local_refine_regional_required_checks_") else {})}
    detail.update(actual_extra_mm=float(extra_mm.sum()), actual_peak_cumulative_mm=peak_mm,
                  actual_max_edge_gradient=gradient, changed_vertices=np.flatnonzero(actual).tolist(),
                  original_support_point_count=int(np.count_nonzero(scope["weights"])))
    scope["regional_selected"] = {"mesh": live, "preview_ref": scope["active"],
        "coordinates": coordinates_before, "write_digest": scope["write_digest"],
        "contact": selected_contact, "visual": prepared, "allowed": allowed, "proof": detail,
        **({"transition": True, "automatic_detection": detected,
            "visibility_endpoints": (observed["before"], observed["after"]),
            "detection_attestation_sha256": detected["detection_attestation_sha256"]} if transition else {})}
    scope.update(active=draft, write_digest=arrays_digest(coordinates_after), evaluated=after.geometry(), review=None)
    return {**identity, "status": "previewed", "regional_draft": True, "preview_ref": draft,
            **({"transition_draft": True, "transition_detection": detected} if transition else {}),
            "selected_preview_ref": spec["preview_ref"], "selected_geometry_sha256": live.geometry(),
            "base_geometry_sha256": original.geometry(), "comparison_before_geometry_sha256": live.geometry(),
            "evaluated_geometry_sha256": scope["evaluated"], "shape_key_coordinate_sha256": scope["write_digest"],
            "wrote_shape_key": True, "layer": KEY_NAME, "original_target_complete": False,
            "contact_incremental": incremental, "contact_cumulative": cumulative,
            "visual_before": {"wall_ns": prepared["baseline_wall_ns"], "new_renders": len(prepared["baseline"])}}


def reviewed_center_gap(scope, live):
    evidence = scope.get("reviewed_history_center")
    if evidence is None:
        return {"status": "unknown", "reason": "verified_same_material_history_center_unavailable"}
    corners = live.faces[evidence["triangle"]]
    barycentric = np.asarray(evidence["barycentric"])
    current = barycentric @ live.world[corners]
    reference, outward = (np.asarray(evidence[key]) for key in ("reference_point", "axis_outward"))
    factor = scope["metres"] * 1000.
    return {"status": "measured", "native_triangle": evidence["triangle"],
            "historical_source_sha256": evidence["source_sha256"], "historical_image_ref": evidence["image_ref"],
            "before_mm": float((reference - evidence["original_point"]) @ outward * factor),
            "remaining_mm": float((reference - current) @ outward * factor),
            "definition": "historical minus this draft along the registered frontal axis at the same material point",
            "scope": "one material point; this does not establish a healthy target or whole-region completion"}


def view_preview(spec, scope, obj):
    require(scope["active"] is not None and spec["preview_ref"] == scope["active"],
            "local_refine_preview_reference_expired")
    require("visual" in scope and spec.get("visual") is not None,
            "local_refine_visual_registration_required")
    live = verify_unchanged_context(scope, obj, spec)
    regional = scope.get("regional_selected")
    prepared = scope["visual"] if regional is None else regional["visual"]
    config = spec["visual"] if regional is None else spec.get("regional_visual", spec["visual"])
    result = visual.preview_view(prepared, config, bpy.context.scene, obj,
                                 spec["preview_ref"], live.geometry(), spec.get("view_set"),
                                 spec["deadline_ns"], registration=spec["registration"])
    verify_unchanged_context(scope, obj, spec)
    if regional is None:
        if spec.get("view_set") == "decision":
            from .local_refine_continuous import draft_evidence

            result["decision_evidence"] = draft_evidence(scope, live, spec["registration"], lambda: guard_deadline(spec))
            if spec.get("guided_reference", {}).get("reviewed_draft_decision"):
                result["decision_evidence"]["historic_point_remaining"] = reviewed_center_gap(scope, live)
        return result
    kind = {"transition_draft": True, "transition": regional["proof"]} if regional.get("transition") else {
        "periphery": regional["proof"]}
    return {**result, "regional_draft": True, "selected_preview_ref": regional["preview_ref"], **kind}


def detection_images(prepared, signal=None):
    if prepared is None:
        return []
    assert isinstance(prepared["root"], Path)
    frames = prepared["preview"] if signal is None else prepared["preview_cache"].get(signal, {})
    result = []
    for role in ("target_angle", "front", "portrait", "closeup"):
        frame = frames.get(role)
        if frame is None:
            continue
        path = Path(frame["path"]).resolve(strict=True)
        require(path.is_relative_to(prepared["root"]), "local_refine_detection_image_source_outside_capture")
        require(visual._file_pin(path) == {name: frame[name] for name in ("sha256", "bytes")},
                "local_refine_detection_image_source_changed")
        result.append({**frame, "role": role + "_preview"})
    return result


def transition_detection(spec, scope, obj, live, baseline, selected_ref, base_digest, support, images,
                         phase, *, history=None, effects=None, visibility_endpoints=None, reach_options=None):
    from . import local_refine_detection as detection
    from . import local_refine_sparse as sparse

    original, _ = isolated_file(spec)
    require(file_hash(original) == spec["expected_input_sha256"], "local_refine_input_file_changed")
    detail = spec.get("detection_detail", "summary")
    require(detail in ("summary", "points"), "local_refine_detection_detail_invalid")
    permit = spec["center_permission"]
    inspection = permit["inspection_vertices"]
    mask(inspection, len(live.points), "local_refine_detection_indices_invalid")
    mask(permit["vertices"], len(live.points), "local_refine_center_permission_indices_invalid")
    world = live.world
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()

    def image_points(witness, frames):
        guard_deadline(spec)
        sample = np.asarray(witness["barycentric"]) @ world[witness["source_vertices"]]
        projected = []
        for frame in frames:
            camera = frame["camera"]
            try:
                pixel, _ = sparse.project_pixel(camera, sample)
                if (0 <= pixel[0] < frame["width"] and 0 <= pixel[1] < frame["height"]
                        and sparse._visibility(scene, graph, obj, camera, sample, scope["direction"],
                                               witness["source_polygon"], scope["metres"] * 1000)):
                    projected.append({"role": frame["role"], "sha256": frame["sha256"], "pixel_xy": pixel})
            except (KeyError, TypeError, ValueError, np.linalg.LinAlgError):
                # A camera that cannot be projected is not an image witness.
                continue
        return projected

    if visibility_endpoints is None:
        current_endpoint = TransitionPointVisibility(spec, scope, obj, live, capture_contact())
        baseline_endpoint = current_endpoint if phase == "accepted_draft" else None
    else:
        baseline_endpoint, current_endpoint = visibility_endpoints
        # The same owned draft may be observed in a later public request.
        # Immutable evidence remains bound to geometry; newly requested work
        # uses the current deadline, never the previous request's budget.
        current_endpoint.spec = spec
        if baseline_endpoint is not None:
            baseline_endpoint.spec = spec
    output = detection.report(spec.get("measurement"), spec["registration"],
                              {**scope, "detection_baseline_sha": base_digest}, obj, live, baseline,
                              inspection, permit["vertices"], support,
                              visibility=current_endpoint.points,
                              baseline_visibility=baseline_endpoint.points if baseline_endpoint else None,
                              center_visibility=current_endpoint.center(),
                              baseline_center_visibility=baseline_endpoint.center() if baseline_endpoint else None,
                              image_rows=images, image_points=image_points, detail=detail, archive=history is not None,
                              paired_trial_summary=phase == "current_trial", reach_options=reach_options)
    output["point_visibility_work"] = {"before": baseline_endpoint.work() if baseline_endpoint else None,
                                       "after": current_endpoint.work()}
    if history is None:
        output["coordinate_checks"] = (effects if effects is not None else
            detection.coordinate_effects(baseline.points, live.points, baseline.base, live.base, support, scope["hard"]))
        output["fixed_position_normals"] = detection.fixed_position_normal_effects(baseline, live)
    else:
        output["coordinate_checks"] = {"status": "unknown", "reason": "historical_baseline_source_rows_unavailable",
                                       "authored_key_checked": False}
    guard_deadline(spec)
    final_geometry = mesh_read(obj).geometry() if history else verify_unchanged_context(scope, obj, spec).geometry()
    require(final_geometry == live.geometry() and file_hash(original) == spec["expected_input_sha256"],
            "local_refine_detection_source_changed")
    binding = {"phase": phase, "scope_ref": scope["ref"], "preview_ref": spec["preview_ref"],
               "selected_preview_ref": selected_ref, "selected_geometry_sha256": base_digest,
               "evaluated_geometry_sha256": live.geometry(), "file_sha256": spec["expected_input_sha256"],
               "permission_id": permit["permission_id"], "inspection_vertices_sha256": fingerprint(sorted(inspection)),
               "approved_reference_sha256": output.get("reference", {}).get("reference_sha256"),
               "historical_trial": history,
               "image_binding": [{"role": row["role"], "sha256": row["sha256"]} for row in images]}
    if "remaining_reach" in output:
        output["remaining_reach"].update(
            basis_preview_ref=selected_ref, basis_geometry_sha256=base_digest,
            basis_shape_key_coordinate_sha256=permit["selected_shape_key_coordinate_sha256"],
            basis_reference_sha256=binding["approved_reference_sha256"])
    witness = [binding, output["motion"], output["inspection_counts"], output["residual_counts"],
               output["center"], output["coordinate_checks"]]
    return {**output, "binding": binding, "detection_attestation_sha256": fingerprint(witness)}


def live_profile_summary(spec, scope, obj, live, current_snap, regional):
    from . import local_refine_profile_context as profile

    base = scope["original"] if regional is None else regional["mesh"]
    before_snap = scope["before_contact"] if regional is None else regional["contact"]
    binding = {"phase": "active_trial", "scope_ref": scope["ref"], "preview_ref": scope["active"],
               "before_preview_ref": regional["preview_ref"] if regional else None,
               "before_geometry_sha256": base.geometry(), "current_geometry_sha256": live.geometry()}
    try:
        if "profile_basis_material" not in scope:
            return {**profile.unknown("profile_baseline_material_not_captured"), "binding": binding}
        material = profile.material_receipt(obj, live)
        before = profile.native_endpoint(before_snap, obj, base, scope["profile_basis_material"])
        current = profile.native_endpoint(current_snap, obj, live, material)
        hard = np.logical_or.reduce(list(scope["hard"].values()))
        return profile.compare(spec, before, current, scope["eligible"], hard, binding)
    except (OSError, RuntimeError, ValueError, TypeError, IndexError, KeyError) as error:
        return {**profile.unknown(str(error)[:160]), "binding": binding}


def review(spec, scope, obj):
    require(spec["preview_ref"] == scope["active"], "local_refine_preview_reference_expired")
    live = verify_unchanged_context(scope, obj, spec)
    regional = scope.get("regional_selected")
    base = scope["original"] if regional is None else regional["mesh"]
    allowed = scope["weights"] > 0 if regional is None else regional["allowed"]
    changed = (np.any(live.points != base.points, axis=1) if regional is None else
               np.any(live.points.view(np.uint32) != base.points.view(np.uint32), axis=1))
    hard = {label: int(np.count_nonzero(changed[mask])) for label, mask in scope["hard"].items()}
    unowned = int(np.count_nonzero(changed & ~allowed))
    steps = np.linalg.norm(live.world-base.world, axis=1)*scope["metres"]*1000
    # Normals are separately evaluated even where positions stay fixed.
    a, b = base.normals, live.normals
    exact = np.any(a != b, axis=1)
    corner_to_vertex = np.zeros(len(a), dtype=np.int32)
    corner_to_vertex[live.loops] = live.faces
    affected_fixed = exact & ~changed[corner_to_vertex]
    cross = np.linalg.norm(np.cross(a.astype(np.float64), b.astype(np.float64)), axis=1)
    dot = np.einsum("ij,ij->i", a.astype(np.float64), b.astype(np.float64))
    angle = np.rad2deg(np.arctan2(cross, dot))
    scope["review"] = None
    visibility = None
    if regional is None and needs_deformation_proof(spec, scope):
        visibility = current_deformation_proof(spec, scope, live)
    after = (scope["deformation_contact_snapshot"] if visibility is not None and visibility["status"] == "clear"
             else capture_contact())
    cumulative = contact_report(scope["before_contact"], after, scope["obj_name"])
    incremental = (cumulative if regional is None else contact_report(regional["contact"], after, scope["obj_name"]))
    contacts = {cumulative["status"], incremental["status"]}
    facts = {"status": "pass" if (not any(hard.values()) and not unowned and contacts == {"pass"})
             else "fail" if (any(hard.values()) or unowned or "fail" in contacts) else "unknown",
             "hard_position_changes": hard, "outside_support_changes": unowned,
             "transition_max_mm": float(steps[scope["eligible"] & (scope["weights"] < .5)].max(initial=0)),
             "actual_max_mm": float(steps.max()), "actual_changed_vertices": int(changed.sum()),
             "unchanged_position_changed_corner_normals": int(affected_fixed.sum()),
             "max_evaluated_normal_delta_deg_on_fixed_positions": float(angle[affected_fixed].max(initial=0)),
             "authored_corner_normals_unchanged": np.array_equal(base.authored, live.authored),
             "contact_and_face_orientation": cumulative,
             **({"contact_and_face_orientation_relative_to_selected": incremental,
                 "selected_geometry_sha256": base.geometry()} if regional is not None else {}),
             "visual_preference": "unresolved_needs_same_pose_pictures_and_human_choice"}
    guard_deadline(spec)
    review_ref = token("review")
    payload = {}
    if visibility is not None:
        payload["deformation_visibility"] = visibility
        if support := scope.get("visible_lift_support"):
            payload["visible_support"] = visible_trial.public(support, spec.get("support_detail")=="faces")
            payload.update(visible_trial.review_comparison(scope, live.geometry()))
        if facts["status"] == "pass" and visibility["status"] != "clear":
            facts["status"] = "unknown"
    if regional is not None:
        payload["regional_draft"] = True
        payload["scope_ref"] = scope["ref"]
        if regional.get("transition"):
            payload.update(transition_draft=True, transition=regional["proof"])
            prepared = regional["visual"]
            _, appearance, signal = visual.context(bpy.context.scene, obj, live.geometry())
            require(appearance == prepared["appearance"], "local_refine_detection_appearance_changed")
            from .local_refine_detection import coordinate_effects
            current_key = coordinates(owned_key_live(scope, obj).data, "co", 3, np.float32)
            effects = coordinate_effects(base.points, live.points, base.base, live.base, regional["allowed"],
                                         scope["hard"], before_key=regional["coordinates"], after_key=current_key)
            detected = transition_detection(spec, scope, obj, live, base, regional["preview_ref"],
                                            base.geometry(), regional["allowed"],
                                            detection_images(prepared, signal), "current_trial", effects=effects,
                                            visibility_endpoints=regional["visibility_endpoints"])
            if effects["status"] != "pass":
                facts["status"] = effects["status"]
            captured = regional["automatic_detection"].get("remaining_reach")
            if (captured and captured["basis_geometry_sha256"] == detected["binding"]["selected_geometry_sha256"]
                    and captured["basis_reference_sha256"] is not None
                    and captured["basis_reference_sha256"] == detected["binding"]["approved_reference_sha256"]):
                detected["remaining_reach"] = captured
            payload["transition_detection"] = detected
            if "detection_detail" in spec:
                regional["detection_attestation_sha256"] = detected["detection_attestation_sha256"]
        else:
            payload["periphery"] = regional["proof"]
    elif "detection_detail" in spec and spec.get("center_permission"):
        permit = spec["center_permission"]
        if scope["active"] is not None and live.geometry() == permit["selected_geometry_sha256"]                 and scope["write_digest"] == permit["selected_shape_key_coordinate_sha256"]:
            payload["transition_detection"] = transition_detection(
                spec, scope, obj, live, live, scope["active"], live.geometry(),
                scope["weights"] > 0, [], "accepted_draft")
        else:
            payload["transition_detection"] = {"status": "target_depth_unknown", "read_only": True, "writes": 0,
                                               "reason": "selected_draft_identity_unverified"}
    if spec.get("profile_detail") == "summary" and "local_profile" in spec:
        payload["local_profile"] = live_profile_summary(spec, scope, obj, live, after, regional)
        verify_unchanged_context(scope, obj, spec)
    scope["review"] = (review_ref, scope["active"], facts)
    return {"status": "reviewed", "preview_ref": scope["active"], "review_ref": review_ref, "checks": facts,
            **payload,
            "evaluated_geometry_sha256": live.geometry(),
            **({"visual": {"op": "view_preview", "session_id": spec["session_id"],
                          "preview_ref": scope["active"], "view_set": "detail"}}
               if "visual" in scope else {})}


def revert(spec, scope, obj):
    require(spec["preview_ref"] == scope["active"], "local_refine_preview_reference_expired")
    if "visible_lift_previous" in scope:
        return visible_trial.revert_previous(spec, scope, obj)
    key = owned_key_live(scope, obj)
    guard_deadline(spec)
    if (regional := scope.get("regional_selected")) is not None:
        previous = verify_unchanged_context(scope, obj, spec)
        mutation_update(scope, obj, lambda: key.data.foreach_set("co", regional["coordinates"].ravel()))
        actual = mesh_read(obj)
        exact = (actual.geometry() == regional["mesh"].geometry()
                 and arrays_digest(coordinates(key.data, "co", 3, np.float32)) == regional["write_digest"])
        if not exact:
            scope["dirty"] = True
        require(exact, "local_refine_regional_rollback_identity_failed")
        scope.update(active=regional["preview_ref"], write_digest=regional["write_digest"],
                     evaluated=actual.geometry(), review=None)
        del scope["regional_selected"]
        return {"status": "reverted", "preview_ref": spec["preview_ref"], "owned_key_removed": False,
                "restored_selected_preview_ref": scope["active"], "selected_draft_restored_exactly": True,
                "evaluated_geometry_sha256": scope["evaluated"], "shape_key_coordinate_sha256": scope["write_digest"],
                **({"historical_trial": {"preview_ref": spec["preview_ref"],
                                        "evaluated_geometry_sha256": previous.geometry(),
                                        "detection_attestation_sha256": regional.get("detection_attestation_sha256"),
                                        "is_current": False}}
                   if regional.get("transition") else {})}
    saved_active = obj.active_shape_key_index
    scope["review"] = None
    def remove():
        obj.shape_key_remove(key)
        if scope["basis_owned"] and len(obj.data.shape_keys.key_blocks) == 1:
            basis = obj.data.shape_keys.key_blocks[0]
            if basis.name == scope["basis_name"] and np.array_equal(
                    coordinates(basis.data, "co", 3, np.float32), scope["original"].base):
                obj.shape_key_remove(basis)
        obj.active_shape_key_index = min(saved_active, len(obj.data.shape_keys.key_blocks)-1) if obj.data.shape_keys else 0
    mutation_update(scope, obj, remove)
    actual = mesh_read(obj)
    exact = actual.geometry() == scope["original"].geometry()
    scope.update(active=None, key=None, basis_owned=False)
    scope.pop("deformation_visibility", None)
    scope.pop("deformation_contact_snapshot", None)
    scope.pop("deformation_mask", None)
    scope.pop("visible_lift_support", None)
    scope.pop("visible_lift_plan", None)
    scope.pop("retired_center_draft", None)
    if not exact:
        scope["dirty"] = True
    return {"status": "reverted", "preview_ref": spec["preview_ref"], "owned_key_removed": True,
            "base_evaluated_geometry_exact": exact, "evaluated_geometry_sha256": actual.geometry(),
            "external_rebind_required": scope["dirty"]}


def result_identity(spec):
    return fingerprint([spec[k] for k in ("session_id", "operation_id", "preview_ref", "review_ref", "delivery")])


def prior_commit(state, spec, root):
    op = spec["operation_id"]
    require(isinstance(op, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", op) is not None
            and spec["delivery"] == "save_copy_and_reopen", "local_refine_commit_operation_identity_invalid")
    file = root / ("lift-" + op + ".blend")
    receipt = file.with_suffix(".json")
    if op in state["commits"]:
        identity, result = state["commits"][op]
    elif receipt.is_file():
        row = json.loads(receipt.read_bytes())
        identity, result = row["identity"], row["result"]
    else:
        require(not file.exists(), "local_refine_existing_delivery_needs_explicit_reconciliation")
        return file, receipt, None
    require(identity == result_identity(spec), "local_refine_operation_id_reused_with_other_candidate")
    require(file.is_file() and file_hash(file) == result["saved_sha256"], "local_refine_existing_delivery_changed")
    return file, receipt, result


def save_staged_blend(staged, original, *, remap_resources=False):
    result = bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True, check_existing=False,
                                         relative_remap=remap_resources)
    require(result == {"FINISHED"} and staged.is_file() and Path(bpy.data.filepath).resolve() == original,
            "local_refine_native_copy_save_failed")


def resource_path_identity():
    paths = bpy.utils.blend_paths(absolute=True, packed=False, local=False)
    return fingerprint(sorted(os.path.normcase(os.path.normpath(path)) for path in paths))


def stage_last_stroke(staged, spec, scope, obj, original, live):
    """Package the already evaluated endpoints, then restore the active preview."""
    started = perf_counter_ns()
    selected = scope["regional_selected"]
    accepted = owned_key_live(scope, obj)
    keys = obj.data.shape_keys
    blocks = keys.key_blocks
    require(keys.animation_data is None and blocks.get(STROKE_KEY_NAME) is None
            and accepted.relative_key == keys.reference_key
            and accepted.slider_min <= 0.0 <= 1.0 <= accepted.slider_max
            and not accepted.is_property_readonly("value")
            and all(block.relative_key != accepted for block in blocks if block != accepted),
            "local_refine_last_stroke_relative_keys_unsupported")
    selected_coords = selected["coordinates"]
    current_coords = coordinates(accepted.data, "co", 3, np.float32)
    require(arrays_digest(selected_coords) == selected["write_digest"]
            and arrays_digest(current_coords) == scope["write_digest"],
            "local_refine_last_stroke_saved_coordinates_unverified")
    prior_keys = key_state(obj)
    untouched_keys = key_state(obj, (KEY_NAME,))
    resources = resource_path_identity()
    stroke = None

    def add_stroke():
        nonlocal stroke
        stroke = obj.shape_key_add(name=STROKE_KEY_NAME, from_mix=False)
        require(stroke.name == STROKE_KEY_NAME, "local_refine_last_stroke_key_name_already_owned")
        stroke.relative_key = accepted
        stroke.vertex_group = ""
        stroke.data.foreach_set("co", current_coords.ravel())
        accepted.data.foreach_set("co", selected_coords.ravel())
        obj.active_shape_key_index = blocks.find(STROKE_KEY_NAME)

    def set_weights(accepted_weight, stroke_weight):
        accepted.value = accepted_weight
        stroke.value = stroke_weight

    state_digests = {
        "1/0": selected["mesh"].geometry(), "1/1": live.geometry(), "0/0": scope["original"].geometry(),
    }
    try:
        mutation_update(scope, obj, add_stroke)
        require(key_state(obj, (KEY_NAME, STROKE_KEY_NAME)) == untouched_keys
                and arrays_digest(coordinates(accepted.data, "co", 3, np.float32)) == selected["write_digest"]
                and arrays_digest(coordinates(stroke.data, "co", 3, np.float32)) == scope["write_digest"]
                and stroke.relative_key == accepted and stroke.slider_min == 0 and stroke.slider_max == 1,
                "local_refine_last_stroke_staged_layer_identity_unverified")
        for first, second in ((1, 0), (1, 1), (0, 0), (1, 1)):
            guard_deadline(spec)
            mutation_update(scope, obj, lambda: set_weights(first, second))
            require(mesh_read(obj).geometry() == state_digests[f"{first}/{second}"],
                    f"local_refine_last_stroke_staged_weights_{first}_{second}_mismatch")
        guard_deadline(spec)
        # Blender can flush a dependency graph update while saving a copy of
        # our temporary layers. Keep that synchronous operation inside the
        # same ownership barrier as their creation and restoration.
        mutation_update(scope, obj, lambda: save_staged_blend(staged, original, remap_resources=True))
    finally:
        def restore():
            if stroke is not None:
                obj.shape_key_remove(stroke)
                accepted.data.foreach_set("co", current_coords.ravel())
                accepted.value = 1.0
            obj.active_shape_key_index = scope["active_index_before"]

        try:
            mutation_update(scope, obj, restore)
            restored = verify_unchanged_context(scope, obj, spec, check_deadline=False)
            _, appearance, _ = visual.context(bpy.context.scene, obj, restored.geometry())
            exact = (key_state(obj) == prior_keys and resource_path_identity() == resources
                     and restored.geometry() == live.geometry() and appearance == selected["visual"]["appearance"])
        except Exception:
            scope["dirty"] = True
            raise
        if not exact:
            scope["dirty"] = True
        require(exact, "local_refine_last_stroke_live_preview_restoration_failed")
    return {"accepted_layer": KEY_NAME, "stroke_layer": STROKE_KEY_NAME,
            "accepted_shape_key_coordinate_sha256": selected["write_digest"],
            "unchanged_shape_keys_sha256": fingerprint(untouched_keys),
            "connected_resource_paths_sha256": resources,
            "weights_to_state": {"1/0": "accepted_draft", "1/1": "selected_last_stroke", "0/0": "original_source"},
            "default_weights": [1, 1],
            "relative_relationship": "last_stroke_relative_to_accepted",
            "packaging_and_restore_wall_ns": perf_counter_ns() - started}


def commit(state, spec, path, receipt, original):
    scope, obj = bound_scope(state, spec)
    require(spec["preview_ref"] == scope["active"], "local_refine_preview_reference_expired")
    record = scope["review"]
    require(record is not None and record[:2] == (spec["review_ref"], spec["preview_ref"]),
            "local_refine_review_is_not_for_this_preview")
    require(record[2]["status"] == "pass",
            "local_refine_required_checks_" + record[2]["status"])
    live = verify_unchanged_context(scope, obj, spec)
    regional = scope.get("regional_selected")
    if scope.get("visible_lift_support") is not None or scope["goal"] == "reconstruct_eye":
        require(spec.get("visible_lift_visual_confirmed") == [scope["active"], live.geometry()],
                "local_refine_visible_lift_same_draft_images_not_delivered")
    if regional is None and needs_deformation_proof(spec, scope):
        require(current_deformation_proof(spec, scope, live)["status"] == "clear",
                "local_refine_commit_deformation_visibility_unverified")
    if regional is not None and regional.get("transition"):
        checked = regional["automatic_detection"]
        require(checked["binding"]["preview_ref"] == spec["preview_ref"]
                and checked["binding"]["evaluated_geometry_sha256"] == live.geometry()
                and checked["coordinate_checks"]["status"] == "pass"
                and checked["coordinate_checks"]["authored_key_checked"] is True,
                "local_refine_transition_actual_coordinate_guard_unverified")
    last_stroke_enabled = regional is not None and spec.get("require_regional_visual_review") is True
    if last_stroke_enabled:
        binding = {"preview_ref": spec["preview_ref"], "review_ref": spec["review_ref"],
                   "selected_geometry_sha256": regional["mesh"].geometry(),
                   "evaluated_geometry_sha256": live.geometry()}
        if spec.get("regional_visual_confirmed") != binding:
            return {"status": "awaiting_visual_review", "saved": False, "scope_ref": scope["ref"],
                    "operation_id": spec["operation_id"], **binding}
        _, appearance, _ = visual.context(bpy.context.scene, obj, live.geometry())
        require(appearance == regional["visual"]["appearance"], "local_refine_commit_reviewed_appearance_changed")
    require(file_hash(original) == spec["expected_input_sha256"], "local_refine_input_file_changed")
    staged = path.with_name("." + uuid4().hex + ".blend")
    provisional_receipt = staged.with_suffix(".json")
    identity = result_identity(spec)
    guard_deadline(spec)
    try:
        if last_stroke_enabled:
            details = stage_last_stroke(staged, spec, scope, obj, original, live)
        else:
            save_staged_blend(staged, original)
            details = None
        result = {"status": "saved", "preview_ref": spec["preview_ref"], "review_ref": spec["review_ref"],
                  "operation_id": spec["operation_id"], "layer": KEY_NAME if details is None else STROKE_KEY_NAME,
                  "object": obj.name, "saved_host_pid": os.getpid(), "path": str(path),
                  "saved_sha256": file_hash(staged), "bytes": staged.stat().st_size,
                  "base_geometry_sha256": scope["original"].geometry(), "evaluated_geometry_sha256": scope["evaluated"],
                  "shape_key_coordinate_sha256": scope["write_digest"], "native_setter_reapplied_on_commit": False,
                  "reopen": "verification_pending"}
        if regional is not None:
            result.update(regional_draft=True, selected_preview_ref=regional["preview_ref"],
                          selected_geometry_sha256=regional["mesh"].geometry())
            if regional.get("transition"):
                result.update(transition_draft=True,
                              detection_attestation_sha256=regional.get("detection_attestation_sha256"))
        if details is not None:
            result["last_stroke"] = details
        with provisional_receipt.open("x", encoding="utf8") as output:
            json.dump({"identity": identity, "result": result}, output, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":"))
            output.flush()
            os.fsync(output.fileno())
        guard_deadline(spec)
        # Each publication is exclusive. Undo only our new link if publishing
        # its completed receipt fails, leaving any prior delivery untouched.
        os.link(staged, path)
        try:
            os.link(provisional_receipt, receipt)
        except OSError:
            if path.samefile(staged):
                path.unlink()
            raise
        state["commits"][spec["operation_id"]] = (identity, result)
        state["scope"] = None
        return result
    finally:
        staged.unlink(missing_ok=True)
        provisional_receipt.unlink(missing_ok=True)


def decide_preview(state, spec, root, original):
    """Apply one explicit decision using the existing native review/save or revert."""
    from . import local_refine_visual as visual

    started = perf_counter_ns()
    require(spec.get("guided_reference", {}).get("reviewed_draft_decision") is True,
            "local_refine_reviewed_decision_not_configured")
    scope, obj = bound_scope(state, spec)
    require(spec["preview_ref"] == scope["active"], "local_refine_preview_reference_expired")
    live = verify_unchanged_context(scope, obj, spec)
    _, _, signal = visual.context(bpy.context.scene, obj, live.geometry())
    require(spec["decision_visual"] == [live.geometry(), signal],
            "local_refine_reviewed_decision_visual_state_changed")
    stages = {"revalidate": {"wall_ns": perf_counter_ns() - started}}
    result = {"preview_ref": spec["preview_ref"], "operation_id": spec["operation_id"], "native_stages": stages}
    if spec["decision"] == "revert":
        began = perf_counter_ns()
        reverted = revert({**spec, "op": "revert"}, scope, obj)
        restored = verify_unchanged_context(scope, obj, spec, check_deadline=False)
        exact = (restored.geometry() == reverted["evaluated_geometry_sha256"] and
                 (reverted.get("base_evaluated_geometry_exact") or reverted.get("selected_draft_restored_exactly")))
        stages["revert_and_verify"] = {"wall_ns": perf_counter_ns() - began}
        return {**result, **reverted, "status": "reverted" if exact else "verification_failed",
                "current_state": {"preview_ref": scope["active"], "evaluated_geometry_sha256": restored.geometry(),
                                  "shape_keys_sha256": fingerprint(key_state(obj)), "exact": bool(exact),
                                  "trial_attempts_used": scope.get("bounded_trial_attempts", 0)}}
    require(spec["decision"] == "retain", "local_refine_reviewed_decision_invalid")
    began = perf_counter_ns()
    reviewed = review({**spec, "op": "review"}, scope, obj)
    stages["review"] = {"wall_ns": perf_counter_ns() - began}
    if reviewed["checks"]["status"] != "pass":
        return {**result, "status": "rejected", "saved": False, "review": reviewed,
                "reason": "local_refine_required_checks_" + reviewed["checks"]["status"]}
    save = {**spec, "op": "commit", "review_ref": reviewed["review_ref"], "delivery": "save_copy_and_reopen",
            "visible_lift_visual_confirmed": [scope["active"], live.geometry()]}
    began = perf_counter_ns()
    path, receipt, existing = prior_commit(state, save, root)
    saved = existing if existing is not None else commit(state, save, path, receipt, original)
    stages["save_copy"] = {"wall_ns": perf_counter_ns() - began, "reused": existing is not None}
    return {**result, "status": saved["status"], "review": reviewed, "save": saved}


def archive_subject(spec):
    scene = bpy.context.scene
    registration = spec["registration"]
    obj = scene.objects.get(registration["object_name"])
    require(obj is not None and obj.mode == "OBJECT" and not obj.hide_render
            and [scene.frame_current, scene.frame_subframe] == registration["frame"]
            and float(scene.unit_settings.scale_length) == registration["units_m"],
            "local_refine_saved_review_native_pose_not_verified")
    return scene, obj, mesh_read(obj)


def archived_transition_detection(spec, prepared, scene, obj, live, original):
    from . import local_refine_impact as impact

    proof, permit = spec["registration"], spec["center_permission"]
    history = spec["historical_transition"]
    before = prepared["baseline"].get("portrait", {}).get("impact_geometry")
    current = prepared["preview"].get("portrait", {}).get("impact_geometry")
    if before is None or current is None:
        return {"status": "awaiting_view", "preview_ref": "current", "read_only": True,
                "visual": {"op": "view_preview", "session_id": spec["session_id"],
                           "preview_ref": "current", "view_set": "complete"}}
    selected_geometry = permit["selected_geometry_sha256"]
    require(live.geometry() == history["evaluated_geometry_sha256"] and prepared["base_geometry"] == selected_geometry,
            "local_refine_detection_historical_preview_identity_mismatch")

    def reopen_impact(item, expected):
        require(item.get("status") == "available", "local_refine_detection_historical_native_capture_unavailable")
        path = Path(item["path"]).resolve(strict=True)
        require(path.is_relative_to(prepared["root"]) and visual._file_pin(path) == item["pin"],
                "local_refine_detection_historical_native_capture_changed")
        return impact.load_snapshot(path, expected)

    baseline = reopen_impact(before, selected_geometry)
    trial = reopen_impact(current, live.geometry())
    require(impact.matching_geometry(baseline, trial)
            and int(trial["subject_vertices"]) == len(live.points)
            and int(trial["subject_triangles"]) == len(live.faces)
            and np.array_equal(trial["world"][:len(live.points)], live.world)
            and np.array_equal(trial["faces"][:len(live.faces)], live.faces)
            and np.array_equal(trial["polygons"], live.polygons),
            "local_refine_detection_historical_companion_or_topology_changed")
    scope = {"ref": prepared["scope"], "keys": key_state(obj), "metres": proof["units_m"],
             "direction": unit(proof["view_direction_outward"]),
             "eligible": mask(proof["transition_vertices"], len(live.points), "local_refine_transition_indices_invalid"),
             "hard": {role: mask(ids, len(live.points), "local_refine_hard_protection_indices_invalid")
                      for role, ids in proof["hard_regions"].items()}}
    # Published archive permissions constrain interpretation only. No editor
    # state has been opened, and the outside-motion guard still spans the mesh.
    from types import SimpleNamespace
    baseline_geometry = SimpleNamespace(world=baseline["world"][:len(live.points)], points=live.points,
                                        faces=live.faces, loops=live.loops, polygons=live.polygons,
                                        matrix=live.matrix)
    result = transition_detection(spec, scope, obj, live, baseline_geometry,
                                  history["selected_preview_ref"], selected_geometry,
                                  np.ones(len(live.points), dtype=bool), detection_images(prepared),
                                  "historical_trial_not_live_activation",
                                  history={**history, "is_current_live_draft": False})
    return {"status": "reviewed", "preview_ref": "current", "read_only": True,
            "checks": visual.archive_receipt(spec, prepared, scene, obj, live, original),
            "transition_detection": result}


def archive_profile_summary(spec, scene, obj, mesh, original):
    from . import local_refine_profile_context as profile

    binding = {"phase": "historical_selected_draft", "read_only": True, "preview_ref": "current",
               "current_geometry_sha256": mesh.geometry()}
    try:
        first = Path(spec["review_file"]["path"]).resolve(strict=True)
        before, current, identity = profile.archived_endpoints(
            spec, scene, obj, mesh, capture_contact(), profile.material_receipt(obj, mesh), original, first)
        proof = spec["registration"]
        size = len(mesh.points)
        allowed = mask(proof["transition_vertices"], size, "local_refine_transition_indices_invalid")
        hard = np.logical_or.reduce([mask(ids, size, "local_refine_protected_indices_invalid")
                                     for ids in proof["hard_regions"].values()])
        result = profile.compare(spec, before, current, allowed, hard, {**binding, **identity})
        require(mesh_read(obj).geometry() == binding["current_geometry_sha256"],
                "historical_local_profile_source_changed")
        return result
    except (OSError, RuntimeError, ValueError, TypeError, IndexError, KeyError) as error:
        return {**profile.unknown(str(error)[:160]), "binding": binding}


def saved_review(spec, state, original):
    require(spec["preview_ref"] == "current" and spec.get("visual") is not None,
            "local_refine_saved_review_is_read_only")
    scene, obj, live = archive_subject(spec)
    if spec["op"] == "view_preview":
        return visual.archive_view(spec, state, scene, obj, live, original)
    if spec.get("profile_detail") == "summary" and "local_profile" in spec:
        return {"status": "reviewed", "preview_ref": "current", "read_only": True,
                "local_profile": archive_profile_summary(spec, scene, obj, live, original)}
    prepared = state.get("archive_visual")
    if prepared is None or not prepared["viewed"]:
        return {"status": "awaiting_view", "preview_ref": spec["preview_ref"],
                "visual": {"op": "view_preview", "session_id": spec["session_id"], "preview_ref": spec["preview_ref"]}}
    read = visual.archive_receipt(spec, prepared, scene, obj, live, original)
    if spec.get("historical_transition") is not None and spec.get("center_permission") is not None:
        return archived_transition_detection(spec, prepared, scene, obj, live, original)
    return {"status": "reviewed", "preview_ref": spec["preview_ref"], "checks": read}


def measure_pose(spec, obj, live):
    proof = spec["registration"]
    anchor = vector(proof["barycentric"]) @ live.world[live.faces[proof["source_triangle"]]]
    direction = unit(proof["view_direction_outward"])
    radius, metres = proof["max_radius_m"], proof["units_m"]
    eligible = mask(proof["transition_vertices"], len(live.points), "local_refine_transition_indices_invalid")
    try:
        weights, edges, lengths = brush(live, anchor, eligible, proof["source_vertices"], radius, metres)
    except RefineRefused as error:
        current_estimate = {"status": "insufficient_evidence", "reason": str(error)}
    else:
        _, current_estimate = solve_dent(live.world, anchor, direction, eligible, weights, edges,
                                         lengths, radius, metres, STRENGTH_FRACTIONS["light"], faces=live.faces)
    guard_deadline(spec)
    result = measure_target(spec.get("measurement"), proof, live, obj.name, obj.data.name,
                            key_state(obj), live.geometry(), detail=spec.get("measurement_detail") == "points",
                            current_estimate=current_estimate)
    guard_deadline(spec)
    return result


def measure_archive(spec, original):
    prepared = bpy.app.driver_namespace.get(STORE, {}).get("archive_visual")
    require(prepared is not None and prepared["viewed"] and spec["scope_ref"] == prepared["scope"],
            "local_refine_saved_review_scope_expired_open_current_view")
    scene, obj, live = archive_subject(spec)
    checked = visual.archive_receipt(spec, prepared, scene, obj, live, original)
    proof = spec["registration"]
    binding = {"scope_ref": spec["scope_ref"], "preview_ref": spec["preview_ref"], "read_only": True,
               "evaluated_geometry_sha256": checked["evaluated_geometry_sha256"],
               "file_sha256": checked["preview_sha256"], "writes": 0,
               "source": {"object": obj.name, "frame": proof["frame"], "source_polygon": proof["source_polygon"],
                          "source_triangle": proof["source_triangle"], "units_m": proof["units_m"]}}
    try:
        registered_surface(live, obj, proof)
    except RefineRefused as reason:
        return {**binding, "status": "target_depth_unknown", "reason": str(reason),
                "target_depth_mm": None, "coverage_known": 0}
    return {**measure_pose(spec, obj, live), **binding}


def measure_live(spec, host, original):
    if spec.get("review_file") is not None and "scope_ref" in spec:
        return measure_archive(spec, original)
    if "region_ref" not in spec:
        scope, obj = bound_scope(bpy.app.driver_namespace.get(STORE, {"scope": None}), spec)
        require(scope["ref"] == spec["scope_ref"], "local_refine_unknown_scope")
        require(spec.get("preview_ref") == scope["active"], "local_refine_preview_reference_expired")
        live = verify_unchanged_context(scope, obj, spec)
        return {**measure_pose(spec, obj, live), "scope_ref": scope["ref"], "preview_ref": scope["active"]}
    require(file_hash(original) == spec["expected_input_sha256"], "local_refine_input_file_changed")
    proof, region = spec["registration"], spec["region_ref"]
    captured = ref_target(region, host, spec["capture_revision"])
    obj = bpy.context.scene.objects.get(proof["object_name"])
    require(obj is not None and obj.name == captured["name"] and obj.visible_get(),
            "local_refine_registered_main_surface_missing")
    live = mesh_read(obj)
    registration(live, obj, proof, region, captured)
    return {**measure_pose(spec, obj, live), "region_id": region["region_id"]}


def _lift_draft_identity(op, result, scope):
    """Expose the current lift only when the native operation checked that endpoint."""
    if scope["dirty"] or scope["goal"] != "lift_dent":
        return result
    if (op, result["status"]) not in {
        ("plan_visible_lift", "visible_lift_plan"), ("plan_visible_lift", "no_repair"),
        ("preview", "previewed"), ("review", "reviewed"), ("view_preview", "preview_view"),
        ("view_preview", "impact_view"), ("revert", "reverted"),
    }:
        return result
    active = scope["active"]
    if active is None:
        draft = {"status": "none"}
    else:
        draft = {"status": "active", "preview_ref": active, "strength": scope["strength"],
                 "evaluated_geometry_sha256": scope["evaluated"]}
    return {**result, "_native_lift_draft": draft}


def dispatch(spec, host=None):
    """Handle a finite request from the fixed, armed normal BlenderMCP host."""
    if isinstance(spec, dict) and "eye_shading" in spec:
        from .local_refine_shading import dispatch as shade
        return shade(spec, host)
    if isinstance(spec, dict) and spec.get("op") == "regional_modeling_diagnose":
        from .regional_modeling_native import dispatch as diagnose_region
        return diagnose_region(spec)
    if isinstance(spec, dict) and spec.get("op") in {"assess_eye_damage", "assess_eye_transition"}:
        from .local_refine_eye_dose import assess
        return assess(spec)
    require(isinstance(spec, dict) and spec.get("op") in {"bind", "preview", "review", "view_preview",
            "commit", "revert", "decide_preview", "measure", "measure_sparse", "measure_periphery", "preview_periphery",
            "measure_transition", "preview_transition", "plan_visible_lift"},
            "local_refine_operation_invalid")
    guard_deadline(spec)
    op = spec["op"]
    if op == "review" and spec.get("profile_detail") == "opposite_eye_change":
        from .local_refine_bilateral_saved import saved_change_review
        return saved_change_review(spec)
    if op == "review" and spec.get("profile_detail") == "opposite_eye":
        if spec.get("review_file") is None:
            from .local_refine_live_opposite_eye import live_review
            return live_review(spec, bpy.app.driver_namespace.get(STORE, {"scope": None}))
        from .local_refine_profile_context import opposite_eye_review
        return opposite_eye_review(spec)
    original, root = isolated_file(spec)
    if op == "measure":
        return measure_live(spec, host, original)
    if op == "measure_sparse" and spec.get("preview_ref") == "current":
        from .local_refine_prestroke import current_review
        return current_review(spec, original, bpy.app.driver_namespace.get(STORE, {"scope": None}))
    state = state_for()
    if spec.get("review_file") is not None:
        require(op in {"view_preview", "review"}, "local_refine_saved_review_is_read_only")
        return saved_review(spec, state, original)
    if op == "bind":
        result = start_scope(spec, host, state)
        state.pop("reference_preparation", None)
        return result
    if op == "commit":
        path, receipt, returned = prior_commit(state, spec, root)
        if returned is not None:
            return returned
        return commit(state, spec, path, receipt, original)
    if op == "decide_preview":
        return decide_preview(state, spec, root, original)
    if op == "preview" and "prepared_strength" in spec.get("guided_relation", {}):
        from .local_refine_reference_trial_native import activate

        activate(spec, state)
    scope, obj = bound_scope(state, spec)
    handlers = {"preview": preview, "review": review, "view_preview": view_preview, "revert": revert,
                "plan_visible_lift": visible_trial.plan,
                "measure_sparse": measure_sparse, "measure_periphery": periphery, "preview_periphery": periphery,
                "measure_transition": periphery, "preview_transition": periphery}
    result = handlers[op](spec, scope, obj)
    return _lift_draft_identity(op, result, scope) if spec.get("_ordinary_lift_strength") is True else result
