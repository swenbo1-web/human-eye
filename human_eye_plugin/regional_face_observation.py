"""Read and corroborate a viewer's two nominated points on a registered face."""

import numpy as np


NATIVE_POINT_TOLERANCE_MM = .002


def camera(value):
    from mathutils import Matrix

    if type(value) is not dict or value.keys() != {"matrix", "scale"}:
        raise ValueError("regional_face_view_camera_registration_invalid")
    matrix = np.asarray(value["matrix"], dtype=float)
    scale = value["scale"]
    if (matrix.shape != (4, 4) or not np.isfinite(matrix).all()
            or not np.array_equal(matrix[3], [0, 0, 0, 1])
            or not np.allclose(matrix[:3, :3].T @ matrix[:3, :3], np.eye(3), atol=1e-6, rtol=0)
            or type(scale) not in (float, int) or not .015 <= scale <= 2):
        raise ValueError("regional_face_view_camera_unqualified")
    return Matrix(matrix.tolist()), float(scale)


def stable_native_binding(identity):
    return {key: identity[key] for key in ("object", "vertices", "polygons", "base_geometry_sha256",
                                          "evaluated_geometry_sha256", "key_state_sha256")} | {
        "frame": identity["frame"][1:]}


def cast(scene, dep, obj, view, point):
    matrix, scale = view
    right, up, back = matrix.to_3x3().col[:]
    x, y = point
    origin = matrix.translation + right * ((x - .5) * scale) + up * ((.5 - y) * scale)
    hit, position, normal, polygon, owner, _ = scene.ray_cast(dep, origin, -back, distance=20)
    if not hit:
        return None, {"status": "no_hit"}
    if owner.original != obj or polygon < 0:
        return None, {"status": "foreground_or_different_object"}
    return (position, normal, polygon), {"status": "subject_first_hit", "polygon": polygon}


def source_witness(mesh, subject, hit, units_mm=1000.):
    """Resolve the evaluated hit only within its ray-cast polygon."""
    position, normal, polygon = hit
    transform = np.asarray(subject.matrix_world, dtype=np.float64)
    linear = transform[:3, :3]
    point = np.asarray(position, dtype=np.float64)
    witnesses = []
    for triangle in mesh.loop_triangles:
        if triangle.polygon_index != polygon:
            continue
        corners = np.asarray([mesh.vertices[row].co for row in triangle.vertices], dtype=np.float64)
        world = corners @ linear.T + transform[:3, 3]
        edges = (world[1:] - world[0]).T
        offset = point - world[0]
        uv, _, rank, _ = np.linalg.lstsq(edges, offset, rcond=None)
        if rank != 2:
            continue
        closure_mm = float(np.linalg.norm(edges @ uv - offset) * units_mm)
        if closure_mm > NATIVE_POINT_TOLERANCE_MM:
            continue
        weights = np.r_[1. - uv.sum(), uv]
        # A finite ray-hit tolerance cannot establish a unique side of an edge.
        opposite_lengths = np.linalg.norm(world[[1, 2, 0]] - world[[2, 0, 1]], axis=1)
        twice_area = np.linalg.norm(np.cross(edges[:, 0], edges[:, 1]))
        clearance_mm = float(np.min(weights * twice_area / opposite_lengths) * units_mm)
        if clearance_mm >= -NATIVE_POINT_TOLERANCE_MM:
            witnesses.append((triangle, weights, closure_mm, clearance_mm))
    if len(witnesses) != 1 or witnesses[0][3] <= NATIVE_POINT_TOLERANCE_MM:
        return None
    triangle, weights, closure_mm, clearance_mm = witnesses[0]
    try:
        normal_matrix = np.linalg.inv(linear).T
    except np.linalg.LinAlgError:
        return None
    geometric = normal_matrix @ np.asarray(triangle.normal)
    shading = weights @ np.asarray([mesh.corner_normals[row].vector for row in triangle.loops])
    shade_world = normal_matrix @ shading
    angle = (float(np.degrees(np.arctan2(np.linalg.norm(np.cross(geometric, shade_world)),
                                       np.dot(geometric, shade_world))))
             if np.linalg.norm(shade_world) > 0. else None)
    return {"native_triangle": triangle.index, "barycentric": weights.tolist(), "world": list(position),
            "world_closure_mm": closure_mm, "nearest_triangle_edge_mm": clearance_mm,
            "geometric_vs_shading_normal_deg": angle, "polygon_geometric_normal": list(normal),
            "custom_split_normals": bool(mesh.has_custom_normals)}


def project(view, point):
    matrix, scale = view
    local = matrix.inverted() @ point
    return (.5 + local.x / scale, .5 - local.y / scale)


def sample_point(scene, dep, obj, subject, views, point, skin, units):
    front = views["front"]
    mesh = subject.data
    hit, source = cast(scene, dep, obj, front, point)
    result = {"front_xy": point, "first_front": source}
    if hit is None:
        return {**result, "status": "unknown_front_layer"}
    face = mesh.polygons[hit[2]]
    material = obj.material_slots[face.material_index].name
    result["first_front"].update(skin_material=material in skin)
    if material not in skin:
        return {**result, "status": "other_surface_first"}
    witness = source_witness(mesh, subject, hit, units)
    if witness is None:
        return {**result, "status": "unknown_native_triangle",
                "reason": "currently_hit_polygon_has_no_unique_verified_triangle_interior"}
    result["source"] = witness
    result["obliques"] = {}
    for name in ("oblique_a", "oblique_b"):
        uv = project(views[name], hit[0])
        angled, receipt = cast(scene, dep, obj, views[name], uv)
        distance_mm = float((angled[0] - hit[0]).length * units) if angled is not None else None
        receipt.update(xy=list(uv), separation_mm=distance_mm,
                       same_surface=bool(distance_mm is not None and distance_mm <= .075
                                         and angled[2] == hit[2]))
        result["obliques"][name] = receipt
    samples = []
    for dx, dy in ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)):
        shifted = [point[0] + dx * 2.5 / (front[1] * units), point[1] + dy * 2.5 / (front[1] * units)]
        near, _ = cast(scene, dep, obj, front, shifted)
        if near is None or mesh.polygons[near[2]].material_index != face.material_index:
            continue
        # Read-only center-minus-neighborhood chord. Do not infer severity or healthy shape from it.
        samples.append((dx, dy, float((near[0] - hit[0]).dot(front[0].to_3x3().col[2]) * units)))
    result["local_shape"] = {"basis": "front-direction depth of available same-material neighbors relative to this point",
                             "offset_mm_per_axis": 2.5, "same_material_neighbors": len(samples),
                             "samples": samples, "healthy_target": "unknown"}
    result["status"] = "measured_current_skin" if all(row["same_surface"] for row in result["obliques"].values()) else (
        "unknown_across_view_layers")
    return result


def diagnose(spec):
    import bpy
    from . import local_refine_native as native
    from .regional_modeling_native import _identity

    settings = spec["case"]["settings"]
    obj = bpy.context.scene.objects[spec["case"]["object_name"]]
    scene = bpy.context.scene
    current = stable_native_binding(_identity(scene, obj, native))
    native.require(current == settings["render_geometry_binding"], "regional_registered_photos_geometry_or_pose_changed")
    native.require(set(settings["views"]) == {"front", "oblique_a", "oblique_b"}, "regional_photo_views_incomplete")
    views = {name: camera(specification) for name, specification in settings["views"].items()}
    observation = spec["observation"]
    result = {"status": "source_bound_native_view", "view": observation["view"],
              "camera_size": settings["resolution"], "registered_geometry_verified": True}
    if observation["view"] == "evidence":
        dep = bpy.context.evaluated_depsgraph_get()
        subject = obj.evaluated_get(dep)
        subject.data.calc_loop_triangles()
        units = float(scene.unit_settings.scale_length) * 1000
        result["point_checks"] = []
        for point in observation["points"]:
            native.guard_deadline(spec)
            result["point_checks"].append(sample_point(scene, dep, obj, subject, views, point,
                                                       settings["skin_materials"], units))
        result["geometry_limit"] = "A local depth reading or normal difference alone establishes neither damage nor a healthy target."
    return result
