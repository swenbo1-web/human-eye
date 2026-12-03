"""Infer bounded axial intent from registered, original-pixel guide points."""

from hashlib import sha256
import json
import math
import re
from time import perf_counter_ns

import numpy as np


DETAIL_VIEWS = ("front", "target_angle")
PIXEL_UNCERTAINTY = .5
PIXEL_QUANTIZATION = .125
MAX_INTERVAL_MM = .21
MIN_LEVERAGE_PX_PER_MM = 2.
ARRIVAL_TOLERANCE_MM = .105
VISIBILITY_TOLERANCE_MM = .002
MIN_VIEW_ANGLE_DEGREES = 5.
_NEAR, _FAR = .01, 8.
_BIND_KEYS = ("object_name", "frame", "units_m", "source_triangle",
              "source_vertices", "source_corner_loops", "source_polygon")
_BIND_DIGESTS = {"geometry_sha256", "camera_registration_sha256", "registration_sha256"}
_TOKEN = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{0,63}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")


def _number(value):
    return type(value) in (int, float) and -1e9 <= value <= 1e9


def _array(row, length, check):
    return type(row) is list and len(row) == length and all(check(a) for a in row)


def _index(value):
    return type(value) is int and 0 <= value < 2**31


def _name(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def _valid_point(row):
    return (type(row) is dict and set(row) == {"triangle", "barycentric", "target_pixels"}
            and _index(row["triangle"]) and _array(row["barycentric"], 3, _number)
            and min(row["barycentric"]) >= 1e-4 and abs(sum(row["barycentric"]) - 1) <= 1e-8
            and type(row["target_pixels"]) is dict and set(row["target_pixels"]) == set(DETAIL_VIEWS)
            and all(_array(px, 2, lambda x: _number(x) and 0 <= x <= 1440
                           and (x / PIXEL_QUANTIZATION).is_integer()) for px in row["target_pixels"].values()))


def _valid_guide(row):
    if (type(row) is not dict or set(row) != {"target_id", "provenance", "registration", "points"}
            or not _name(row["target_id"], _TOKEN)
            or row["provenance"] not in ("simulated_operator_intent", "approved_art_direction")):
        return False
    registration = row["registration"]
    points = row["points"]
    return (type(registration) is dict and set(registration) == set(_BIND_KEYS) | _BIND_DIGESTS
            and type(registration["object_name"]) is str and 0 < len(registration["object_name"]) <= 128
            and _number(registration["units_m"]) and registration["units_m"] > 0
            and _array(registration["frame"], 2, _number)
            and all(_index(registration[key]) for key in ("source_triangle", "source_polygon"))
            and all(_array(registration[key], 3, _index) for key in ("source_vertices", "source_corner_loops"))
            and all(_name(registration[k], _DIGEST) for k in _BIND_DIGESTS)
            and type(points) is list and 1 <= len(points) <= 3 and all(_valid_point(p) for p in points)
            and len({(p["triangle"], tuple(p["barycentric"])) for p in points}) == len(points))


def validate_sparse_targets(value):
    """Validate the trusted service input without touching Blender or files."""
    if (type(value) is not dict or set(value) != {"guides"} or type(value["guides"]) is not list
            or len(value["guides"]) > 8 or not all(_valid_guide(row) for row in value["guides"])
            or len({g["target_id"] for g in value["guides"]}) != len(value["guides"])):
        raise ValueError("local_refine_sparse_target_configuration_invalid")
    return value


def registration_binding(mesh, proof, visual_config):
    from .local_refine_visual import _camera_signature

    raw = json.dumps(proof, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("utf8")
    return {**{key: proof[key] for key in _BIND_KEYS}, "geometry_sha256": mesh.geometry(),
            "camera_registration_sha256": _camera_signature(visual_config),
            "registration_sha256": sha256(raw).hexdigest()}


def camera_receipts(visual_config):
    """Build the renderer's unparented orthographic cameras without creating Blender data."""
    from . import local_refine_visual as visual

    config = visual.validate(visual_config)
    records = {}
    for role, pose in config["views"].items():
        location, rotation = visual._camera_pose(pose)
        transform = rotation.to_matrix().to_4x4()
        transform.translation = location
        records[role] = {"world_camera": [list(row) for row in transform], "scale": pose["scale"],
                         "full_resolution": [config["size"], config["size"]], "crop": pose["crop"]}
    return records


def _camera_frame(camera):
    transform = np.asarray(camera["world_camera"], dtype=np.float64)
    inverse = np.linalg.inv(transform[:3, :3])
    scale = float(np.float32(camera["scale"]))  # Blender RNA orthographic scale is binary32.
    width, height = camera["full_resolution"]
    return inverse, transform[:3, 3], np.array([width / scale, -height / scale])


def project_pixel(camera, world):
    """Return continuous top-left crop and full pixel coordinates, with centres at .5."""
    inverse, origin, rates = _camera_frame(camera)
    local = inverse @ (np.asarray(world, dtype=np.float64) - origin)
    full = np.asarray(camera["full_resolution"]) / 2 + local[:2] * rates
    crop = camera["crop"]
    return (full - crop[:2] if crop is not None else full.copy()).tolist(), full.tolist()


def _projected_interval(base, rates, pixels):
    """Intersect each exact affine projection with its closed uncertainty window."""
    low, high = -math.inf, math.inf
    for coordinate, rate, goal in zip(base, rates, pixels, strict=True):
        offset = goal - coordinate
        if abs(rate) < 1e-9:
            if abs(offset) > PIXEL_UNCERTAINTY:
                return None
            continue
        a = (offset - PIXEL_UNCERTAINTY) / rate
        b = (offset + PIXEL_UNCERTAINTY) / rate
        low, high = max(low, min(a, b)), min(high, max(a, b))
    return (low, high) if low <= high else None


def _visibility(scene, depsgraph, obj, camera, point, outward, polygon, unit_mm):
    return _visibility_issue(scene, depsgraph, obj, camera, point, outward, polygon, unit_mm) is None


def _visibility_issue(scene, depsgraph, obj, camera, point, outward, polygon, unit_mm):
    from mathutils import Vector

    inverse, origin, _ = _camera_frame(camera)
    depth = -float((inverse @ (point - origin))[2])
    if not _NEAR < depth < _FAR:
        return "outside_registered_camera_depth"
    back = np.asarray(camera["world_camera"], dtype=np.float64)[:3, 2]
    direction = -back / np.linalg.norm(back)
    start = point + back * (depth - _NEAR)
    reach = min(_FAR - _NEAR, depth - _NEAR + VISIBILITY_TOLERANCE_MM / unit_mm)
    hit, location, normal, hit_polygon, hit_obj, _ = scene.ray_cast(
        depsgraph, Vector(start), Vector(direction), distance=reach)
    if not hit:
        return "native_source_ray_missed"
    offset = np.asarray(location) - point
    if float(offset @ direction) * unit_mm < -VISIBILITY_TOLERANCE_MM:
        return "foreground_first_hit"
    if hit_obj.original != obj or hit_polygon != polygon:
        return "first_layer_not_registered_source_polygon"
    if np.linalg.norm(offset) * unit_mm > VISIBILITY_TOLERANCE_MM:
        return "first_layer_material_point_mismatch"
    if float(np.dot(normal, outward)) < .25 or float(np.dot(normal, -direction)) <= .025:
        return "registered_first_layer_orientation_unverified"
    return None


def _inside_crop(camera, pixel, margin=0.):
    x0, y0, x1, y1 = camera["crop"]
    x, y = pixel
    return margin <= x < x1 - x0 - margin and margin <= y < y1 - y0 - margin


def _portrait_side(config, camera, start, axis, interval):
    _, full_xy = project_pixel(camera, start)
    side = "undetermined"
    if interval is not None:
        lo, hi = (project_pixel(camera, start + step * axis)[1][0] for step in interval)
        middle = camera["full_resolution"][0] / 2
        if max(full_xy[0], lo, hi) < middle - PIXEL_UNCERTAINTY:
            side = "screen_left"
        elif min(full_xy[0], lo, hi) > middle + PIXEL_UNCERTAINTY:
            side = "screen_right"
    result = {"original_full_xy": full_xy, "screen_side": side, "side_basis": "original_image_mid_column"}
    character_side = config.get("sides", {}).get(side)
    if character_side:
        result["registered_character_side"] = character_side
    return result


def _point_constraints(row, scope, obj, scene, depsgraph, cameras, config, original, current, *, inspect=False):
    triangle = row["triangle"]
    mesh = scope["original"]
    prefix = "local_refine_sparse_"
    if triangle >= len(mesh.faces):
        return None, prefix + "source_triangle_missing"
    vertices = mesh.faces[triangle]
    writable = scope["eligible"][vertices] & (scope["weights"][vertices] > 0)
    for mask in scope["hard"].values():
        writable &= ~mask[vertices]
    supported = bool(writable.all())
    if not supported and not inspect:
        return None, prefix + "source_triangle_not_inside_supported_skin"
    weights = np.asarray(row["barycentric"], dtype=np.float64)
    weights = weights / np.sum(weights)
    weights[2] = 1. - weights[0] - weights[1]
    source = weights @ original[vertices]
    now = weights @ current[vertices]
    unit_mm = scope["metres"] * 1000
    outward = scope["direction"]
    axis = outward / unit_mm
    polygon = int(mesh.polygons[triangle])
    point = {"triangle": triangle, "polygon": polygon, "vertices": vertices.tolist(),
             "corner_loops": mesh.loops[triangle].tolist(), "barycentric": weights.tolist(),
             "original_world": source.tolist(), "current_world": now.tolist(), "views": {}}
    if inspect:
        point["write_support"] = {"full_triangle_supported": supported,
                                  "writable_vertices": vertices[writable].tolist(),
                                  "fixed_vertices": vertices[~writable].tolist()}
    ray_issues = {}
    target_issue = None
    low, high, strongest = -math.inf, math.inf, 0.
    for role in DETAIL_VIEWS:
        camera = cameras[role]
        original_crop, original_full = project_pixel(camera, source)
        current_crop, current_full = project_pixel(camera, now)
        goal = row["target_pixels"][role]
        inverse, _, rates = _camera_frame(camera)
        px_per_mm = (inverse @ axis)[:2] * rates
        point["views"][role] = {"original_crop_xy": original_crop, "original_full_xy": original_full,
                                "current_crop_xy": current_crop, "current_full_xy": current_full,
                                "goal_crop_xy": goal, "rate_px_per_mm": px_per_mm.tolist()}
        current_inside = _inside_crop(camera, current_crop)
        outside = (not _inside_crop(camera, original_crop) or not current_inside
                   or not _inside_crop(camera, goal, PIXEL_UNCERTAINTY))
        if outside and not inspect:
            return point, prefix + "point_or_goal_outside_registered_crop"
        if current_inside:
            issue = _visibility_issue(scene, depsgraph, obj, camera, now, outward, polygon, unit_mm)
        else:
            issue = "current_point_outside_registered_crop"
        if issue is not None:
            ray_issues[role] = issue
            if inspect:
                view = point["views"][role]
                del view["current_crop_xy"], view["current_full_xy"]
                view["native_source_ray"] = "unknown"
        else:
            point["views"][role]["native_source_ray"] = "same_open_triangle"
        if issue is not None and not inspect:
            return point, prefix + "source_point_occluded_unresolved_or_wrong_layer"
        if outside:
            target_issue = prefix + "point_or_goal_outside_registered_crop"
            continue
        bounds = _projected_interval(original_crop, px_per_mm, goal)
        if bounds is None:
            if not inspect:
                return point, prefix + "target_conflicts_with_registered_axis"
            target_issue = prefix + "target_conflicts_with_registered_axis"
            continue
        low, high = max(low, bounds[0]), min(high, bounds[1])
        strongest = max(strongest, float(np.max(np.abs(px_per_mm))))
    if inspect:
        point["visibility"] = {"status": "unknown" if ray_issues else "verified", "view_issues": ray_issues}
        if ray_issues:
            del point["current_world"]
            return point, prefix + "source_point_occluded_unresolved_or_wrong_layer"
        if target_issue is not None:
            return point, target_issue
    if low > high:
        return point, prefix + "two_view_targets_conflict"
    if strongest < MIN_LEVERAGE_PX_PER_MM or high - low > MAX_INTERVAL_MM:
        return point, prefix + "axial_range_underconstrained"
    if max(abs(low), abs(high)) > scope["radius"] * 1000:
        return point, prefix + "goal_outside_registered_depth_search"
    point["interval_mm"] = [low, high]
    point["portrait"] = _portrait_side(config, cameras["portrait"], source, axis, (low, high))
    if -ARRIVAL_TOLERANCE_MM <= low and high <= ARRIVAL_TOLERANCE_MM:
        point.update(target_mm=0., classification="within_specified_target_tolerance")
    elif high < -ARRIVAL_TOLERANCE_MM:
        return point, prefix + "target_requires_non_authorized_inward_move"
    elif low <= ARRIVAL_TOLERANCE_MM:
        return point, prefix + "outward_move_not_resolved_by_pixel_precision"
    else:
        point.update(target_mm=(low + high) / 2, classification="outward_interval")
    return point, None


def infer_sparse_targets(scope, obj, guide, visual_config=None, *, live_mesh=None, guard=lambda: None, inspect=False):
    """Resolve an authorized guide against this unchanged bind and its current draft."""
    import bpy

    from . import local_refine_visual as visual

    begin = perf_counter_ns()
    estimate = {"status": "insufficient_evidence", "evidence_state": "unknown", "points": [],
                "geometry_sha256": scope["original"].geometry(), "current_preview_ref": scope["active"],
                "scope_ref": scope["ref"], "pixel_uncertainty_each_axis": PIXEL_UNCERTAINTY,
                "pixel_coordinate_convention": "original_top_left_edges_pixel_centres_at_half_integer",
                "pixel_quantization": PIXEL_QUANTIZATION, "max_interval_width_mm": MAX_INTERVAL_MM,
                "arrival_tolerance_mm": ARRIVAL_TOLERANCE_MM,
                "max_depth_search_mm": scope["radius"] * 1000,
                "comparison": "specified_styling_target"}
    prefix = "local_refine_sparse_"
    reason = _collect(estimate, scope, obj, guide, visual_config, live_mesh, guard, visual, bpy, inspect)
    if reason is not None:
        estimate["reason"] = prefix + reason
    elif all(point["target_mm"] == 0 for point in estimate["points"]):
        estimate.update(status="unchanged", evidence_state="known", reason=prefix + "within_specified_target_tolerance")
    else:
        estimate.update(status="qualified", evidence_state="known")
    estimate["projection_wall_ns"] = perf_counter_ns() - begin
    return estimate


def _collect(estimate, scope, obj, guide, visual_config, live_mesh, guard, visual, bpy, inspect):
    if guide is None:
        return "no_authorized_target"
    if not _valid_guide(guide):
        return "authorized_target_invalid"
    estimate.update(target_id=guide["target_id"], provenance=guide["provenance"])
    visual_config = visual_config if visual_config is not None else scope.get("sparse_visual")
    proof = scope.get("sparse_registration")
    if visual_config is None or proof is None:
        return "registered_dual_view_and_source_required"
    config = visual.validate(visual_config)
    base = scope["original"]
    bound = registration_binding(base, proof, config)
    if guide["registration"] != bound:
        return "target_registration_changed_rebind_required"
    if scope["active"] is not None and live_mesh is None:
        return "current_draft_geometry_required"
    guard()
    source_scene = bpy.context.scene
    current = (live_mesh if live_mesh is not None else base).world
    original = base.world
    try:
        meshes, appearance, _ = visual.context(source_scene, obj, estimate["geometry_sha256"])
    except ValueError:
        return "registered_view_render_layers_unqualified"
    estimate.update(camera_registration_sha256=bound["camera_registration_sha256"],
                    registration_sha256=bound["registration_sha256"], render_appearance_sha256=appearance)
    # A read must leave live scene IDs and dependency relations alone. Use native
    # rays from the original view layer only when it presents the studio meshes.
    view_layer = bpy.context.view_layer
    visible = {item for item in source_scene.objects if item.type not in visual.NO_GEOMETRY
               and item.visible_get(view_layer=view_layer)}
    if visible != set(meshes):
        return "registered_viewport_and_render_geometry_differ"
    depsgraph = bpy.context.evaluated_depsgraph_get()
    if any(item.is_instance and item.object.type not in visual.NO_GEOMETRY for item in depsgraph.object_instances):
        return "registered_viewport_geometry_instances_unqualified"
    estimate["native_visibility_basis"] = "viewport_meshes_equal_registered_render_meshes_no_instances"
    cameras = camera_receipts(config)
    estimate["cameras"] = cameras
    back = [np.asarray(cameras[role]["world_camera"])[:3, 2] for role in DETAIL_VIEWS]
    alignment = abs(float(np.dot(back[0], back[1]) / (np.linalg.norm(back[0]) * np.linalg.norm(back[1]))))
    if alignment > math.cos(math.radians(MIN_VIEW_ANGLE_DEGREES)):
        return "independent_camera_angles_required"
    first_issue = None
    for row in guide["points"]:
        guard()
        point, reason = _point_constraints(row, scope, obj, source_scene, depsgraph, cameras,
                                           config, original, current, inspect=inspect)
        if inspect:
            if point is None:
                point = {"triangle": row["triangle"], "visibility": {"status": "unknown"}}
            if reason is not None:
                point["target_evidence_issue"] = reason
            elif not point["write_support"]["full_triangle_supported"]:
                reason = "local_refine_sparse_source_triangle_not_inside_supported_skin"
        if point is not None:
            estimate["points"].append(point)
        if reason is not None and not inspect:
            return reason.removeprefix("local_refine_sparse_")
        first_issue = first_issue or reason
    guard()
    return None if first_issue is None else first_issue.removeprefix("local_refine_sparse_")
