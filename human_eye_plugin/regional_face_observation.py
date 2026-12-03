"""Read and corroborate a viewer's two nominated points on a registered face."""

import numpy as np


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


def source_witness(mesh, subject, hit):
    from mathutils.geometry import barycentric_transform
    from mathutils import Vector

    position, normal, polygon = hit
    transform = subject.matrix_world
    obj_co = transform.inverted() @ position
    for triangle in mesh.loop_triangles:
        if triangle.polygon_index != polygon:
            continue
        a, b, c = (mesh.vertices[vertex].co for vertex in triangle.vertices)
        basis = (Vector((1., 0., 0.)), Vector((0., 1., 0.)), Vector((0., 0., 1.)))
        weights = barycentric_transform(obj_co, a, b, c, *basis)
        rehit = a * weights[0] + b * weights[1] + c * weights[2]
        if min(weights) < -.0001 or (rehit - obj_co).length > 2e-6:
            continue
        normal_matrix = transform.to_3x3().inverted().transposed()
        geometric = (normal_matrix @ triangle.normal).normalized()
        shading = sum((mesh.corner_normals[loop].vector * weight for loop, weight in
                       zip(triangle.loops, weights)), Vector())
        shade_world = (normal_matrix @ shading).normalized()
        return {"native_triangle": triangle.index, "barycentric": list(weights), "world": list(position),
                "geometric_vs_shading_normal_deg": float(np.degrees(geometric.angle(shade_world, 0.0))),
                "polygon_geometric_normal": list(normal), "custom_split_normals": bool(mesh.has_custom_normals)}
    return None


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
    witness = source_witness(mesh, subject, hit)
    if witness is None:
        return {**result, "status": "unknown_native_triangle"}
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
