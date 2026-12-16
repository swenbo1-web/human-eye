"""Read the requested continuous skin point in the original and observed cameras."""

import json
from math import dist

from mathutils import Vector
import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_native as native
from .local_refine_guided_reference import checked_bytes
from .local_refine_guided_reference_native import _source, binding


def _first_skin(ray, forward, obj, mesh, material, slots, units, epsilon):
    hit, point, normal, polygon, owner, _ = ray()
    if not hit:
        return {"status": "unknown", "reason": "no_first_surface"}
    if owner.original != obj or np.asarray(normal) @ forward >= -.15:
        return {"status": "unknown", "reason": "first_surface_is_occluding_or_not_front_facing_skin",
                "first_object": owner.original.name, "first_polygon": int(polygon)}
    rows = np.flatnonzero((mesh.polygons == polygon) & np.isin(material, slots))
    tri = coarse._triangle(np.asarray(point), rows, {"world": mesh.world, "triangles": mesh.faces}, epsilon)
    if tri is None:
        return {"status": "unknown", "reason": "first_surface_is_not_registered_skin", "first_polygon": int(polygon)}
    row, barycentric = tri
    return {"status": "observed", "triangle": row, "polygon": int(polygon),
            "ordered_vertices": mesh.faces[row].tolist(), "barycentric": list(barycentric),
            "world_m": (np.asarray(point) * units).tolist(),
            "material_slot": int(material[row])}


def _camera_ray(scene, graph, view, pixel, units):
    projection = np.asarray(view["projection_matrix"], dtype=float)
    matrix = np.asarray(view["view_matrix"], dtype=float)
    w, h = view["size_px"]
    x, y = pixel
    if not (0 <= x < w and 0 <= y < h):
        return None
    clip = np.array([2*x/w - 1, 1 - 2*y/h, -1, 1.], dtype=float)
    inverse = np.linalg.inv(projection @ matrix)
    near = inverse @ clip
    clip[2] = 1.
    far = inverse @ clip
    near = near[:3] / near[3] / units
    far = far[:3] / far[3] / units
    length = np.linalg.norm(far - near)
    direction = (far - near) / length
    return lambda: scene.ray_cast(graph, Vector(near), Vector(direction), distance=length), direction


def _matching_point(actual, expected):
    return (actual.get("status") == "observed" and actual["triangle"] == expected["triangle"]
            and actual["ordered_vertices"] == expected["ordered_vertices"]
            and actual["material_slot"] == expected["material_slot"]
            and dist(actual["world_m"], expected["world_m"]) * 1000 <= coarse.RAY_EPSILON_MM)


def dispatch(spec, host=None):
    native.guard_deadline(spec)
    cfg = spec["guided_reference"]
    sources = json.loads(checked_bytes(cfg["manifest"], 128*1024))["cases"][cfg["case"]]["sources"]
    view = sources["current"]["views"]["front"]
    selection = spec["target"]
    native.require(view["image_ref"] == selection["image_ref"] and view["crop"] is None,
                   "point_reinspection_original_image_changed")
    checked_bytes(view["file"], 5*1024**2)
    config, obj, mesh, material, scene, graph = _source(spec, sources)
    obs = config["observation"]
    units = obs["units_m"]
    epsilon = coarse.RAY_EPSILON_MM / (1000*units)
    front = coarse.Camera(view)
    first = _first_skin(lambda: front.ray(scene, graph, selection["pixel"]), -front.back,
                        obj, mesh, material, obs["skin_material_slots"], units, epsilon)
    first.update(source_sha256=spec["expected_input_sha256"], geometry_sha256=mesh.geometry(),
                 scene_binding=binding(scene), pose_frame=obs["frame"], image_ref=view["image_ref"],
                 image_sha256=view["file"]["sha256"], pixel=selection["pixel"], object_name=obj.name)
    if first["status"] != "observed":
        return {"original": first}
    if "licensed" in config:
        from .local_refine_expression_native import _hard, _within

        lid, contra = _hard(front, config, mesh)
        row = mesh.faces[first["triangle"]]
        permitted = (not (lid | contra)[row].any() and np.isin(row, config["licensed"]).all()
                     and _within(np.asarray(selection["pixel"]), config["box"]))
        first["license"] = "within_registered_domain" if permitted else "protected_or_outside_original_license"
    if "sample_views" not in spec:
        native.guard_deadline(spec)
        return {"original": first, "original_checked": True}
    native.require(_matching_point(first, spec["prior_original"])
                   and all(first[key] == spec["prior_original"][key] for key in
                           ("geometry_sha256", "scene_binding", "source_sha256", "image_sha256")),
                   "point_reinspection_original_changed_during_observation")
    samples = {}
    for name, evidence in spec["sample_views"].items():
        native.guard_deadline(spec)
        ray = _camera_ray(scene, graph, evidence["camera"], evidence["pixel"], units)
        samples[name] = (_first_skin(*ray, obj, mesh, material,
                                     obs["skin_material_slots"], units, epsilon) if ray is not None else
                         {"status": "unknown", "reason": "outside_actual_child_frame"})
    native.guard_deadline(spec)
    return {"original": first, "samples": samples,
            "exact_original_visible_in_child": _matching_point(samples["child_original"], first),
            "continuous_match_tolerance_mm": coarse.RAY_EPSILON_MM}
