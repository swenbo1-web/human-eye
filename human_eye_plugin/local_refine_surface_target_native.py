"""Read a bounded eye chart on both registered real Blender views."""
from time import perf_counter_ns

import bpy
import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_native as native
from .local_refine_surface_target import assess, chart_grid, public_summary


def _subject(obj, graph):
    resolved = obj.evaluated_get(graph)
    mesh = resolved.data
    mesh.calc_loop_triangles()
    native.require(len(mesh.vertices) <= 160_000 and len(mesh.loop_triangles) <= 360_000,
                   "surface_target_native_geometry_budget_exceeded")
    matrix = np.asarray(resolved.matrix_world, dtype=np.float64)
    native.require(np.isfinite(matrix).all() and abs(np.linalg.det(matrix[:3, :3])) > 1e-10,
                   "surface_target_native_transform_unverified")
    points = native.coordinates(mesh.vertices, "co", 3, np.float32)
    faces = native.coordinates(mesh.loop_triangles, "vertices", 3, np.int32)
    polygons = native.coordinates(mesh.loop_triangles, "polygon_index", 1, np.int32)
    materials = native.coordinates(mesh.polygons, "material_index", 1, np.int32)
    geometry = native.arrays_digest(points, faces, polygons, matrix)
    return {"world": points @ matrix[:3, :3].T + matrix[:3, 3], "triangles": faces,
            "polygons": polygons, "slots": materials[polygons], "geometry": geometry}


def _trace(camera, second, scene, graph, obj, mesh, chart, grid, slots, eps, guard):
    xy = grid["uv"]
    pixels = (np.asarray(chart["origin_px"]) + xy @ np.array((chart["u_px"], chart["v_px"])))
    orders = np.argsort(mesh["polygons"], kind="stable")
    polygons = mesh["polygons"][orders]
    rows = np.full(len(xy), -1, dtype=np.int32)
    weights = np.full((len(xy), 3), np.nan)
    positions = np.full((len(xy), 3), np.nan)
    view_cosines = np.full(len(xy), np.nan)
    for index, pixel in enumerate(pixels):
        if index % 32 == 0:
            guard()
        if np.any(pixel < 0.) or np.any(pixel >= camera.size):
            continue
        hit, point, normal, polygon, owner, _ = camera.ray(scene, graph, pixel)
        if not hit or owner.original != obj:
            continue
        view_cosine = np.asarray(normal) @ camera.back
        if view_cosine <= .25:
            continue
        point = np.asarray(point, dtype=np.float64)
        choices = orders[np.searchsorted(polygons, polygon, "left"):np.searchsorted(polygons, polygon, "right")]
        if not len(choices) or not np.isin(mesh["slots"][choices], slots).all():
            continue
        eye = coarse._triangle(point, choices, mesh, eps)
        if eye is None:
            continue
        pixel2 = second.pixels(point)
        if np.any(pixel2 < 0.) or np.any(pixel2 >= second.size):
            continue
        hit2, point2, normal2, polygon2, owner2, _ = second.ray(scene, graph, pixel2)
        if (not hit2 or owner2.original != obj or polygon2 != polygon
                or np.linalg.norm(np.asarray(point2) - point) > eps or np.asarray(normal2) @ second.back <= .25):
            continue
        row, at = eye
        rows[index], weights[index], positions[index], view_cosines[index] = row, at, point, view_cosine
    return rows, positions, weights, view_cosines


def capture(spec, obj):
    config = spec["surface_target"]
    obs = config["observation"]
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    native.require([scene.frame_current, scene.frame_subframe] == obs["frame"] and
                   float(scene.unit_settings.scale_length) == obs["units_m"], "surface_target_registered_pose_changed")
    mesh = _subject(obj, graph)
    front, angle = (coarse.Camera(obs["cameras"][role]) for role in ("front", "oblique"))
    peer_angle = coarse.Camera(config["peer_oblique"])
    eps = max(1e-8, config["span_world"] * config["repeat_u"] * .15)
    slots = obs["skin_material_slots"]
    grid = chart_grid()
    trace = lambda chart, secondary: _trace(front, secondary, scene, graph, obj, mesh, chart, grid, slots, eps,
                                 lambda: native.guard_deadline(spec))
    rows, surface, weights, cosine = trace(config["target"], angle)
    peers = [trace(chart, peer_angle) for chart in config["peers"]]
    peer_rows = np.stack([item[0] for item in peers])
    overlap = np.isin(peer_rows, rows[rows >= 0])
    peer_depths = np.stack([item[1] @ front.back for item in peers]) / config["span_world"]
    peer_depths[overlap] = np.nan  # an alleged opposite eye visited the same face
    valid = rows >= 0
    area = np.zeros(len(rows))
    area[valid] = grid["areas"][valid] / cosine[valid]
    return {**grid, "areas": area, "current": (surface @ front.back) / config["span_world"], "source_ids": rows,
            "valid": valid, "peer_variants": peer_depths, "peer_valid": np.isfinite(peer_depths).all(axis=0),
            "barycentric": weights, "repeat_u": config["repeat_u"]}, mesh, surface


def dispatch(spec, host=None):
    started = perf_counter_ns()
    original, _ = native.isolated_file(spec)
    source_hash = native.file_hash(original)
    native.require(source_hash == spec["expected_input_sha256"], "surface_target_armed_source_changed")
    config = spec["surface_target"]
    obs = config["observation"]
    scene = bpy.context.scene
    obj = scene.objects.get(obs["object_name"])
    native.require(obj is not None and obj.type == "MESH" and obj.visible_get(),
                   "surface_target_skin_source_unavailable")
    packet, mesh, positions = capture(spec, obj)
    capture_ns = perf_counter_ns() - started
    fitted = assess(packet, config["calibration"])
    receipt = public_summary(packet, fitted, points=spec["detail"] == "sections")
    stamp = native.arrays_digest(*(packet[k] for k in
        ("uv", "current", "source_ids", "valid", "peer_variants", "peer_valid", "barycentric", "areas")))
    optical_state = coarse._appearance(scene, obj, mesh["geometry"])
    signature = native.fingerprint([source_hash, mesh["geometry"], stamp, config,
                                    native.frame_identity(scene), native.scene_manifest(scene), optical_state])
    identity = "skin-target:" + signature
    native.require(spec.get("assessment_ref", identity) == identity, "surface_target_assessment_expired_rescan")
    base = {"op": "assess_surface_target", "session_id": spec["session_id"], "assessment_ref": identity}
    result = {"status": "assessed", "assessment_ref": identity, "observation_ref": identity,
              "armed_source_file_sha256": source_hash,
              "source_object": obj.name, "source_geometry_sha256": mesh["geometry"], "source_pose": obs["frame"],
              "calibration_sha256": config["calibration_sha256"], "scene_packet_sha256": stamp,
              "target_excludes_eyelid_above_chart_v_u": .052,
              "screen_side": "screen_right" if config["target"]["u_px"][0] > 0. else "screen_left",
              "capture_ns": capture_ns, **receipt,
              "next_requests": {"sections": {**base, "detail": "sections"},
                                "original_views": {**base, "pictures": "overview", "detail": "sections"}}}
    if spec["pictures"] == "overview":
        take = packet["valid"] & packet["target"]
        point = positions[take].mean(axis=0) if take.any() else None
        view = (None if point is None else {"hit_world_mm": (point * obs["units_m"] * 1000.).tolist(),
               "eye_width_mm": config["span_world"] * obs["units_m"] * 1000. * .52})
        images, cost = coarse._frames(spec, obj, obs, view, signature)
        result.update(_coarse_eye_images=images, image_work=cost)
    native.guard_deadline(spec)
    native.require(native.file_hash(original) == source_hash, "surface_target_armed_source_changed")
    result["wall_ns"] = perf_counter_ns() - started
    return result
