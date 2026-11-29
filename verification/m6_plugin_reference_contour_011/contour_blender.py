"""Blender capture, editable source witnesses, and one local contour proposal."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import time

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

from contour_math import (box_iou, deformation, deviations, native_rows, reference_rows,
                          shoulder_rows, silhouette_box)


def clock():
    return time.perf_counter_ns()


class FrontView:
    def __init__(self, scene, depsgraph):
        cam = scene.camera
        if cam is None or cam.data.type != "ORTHO":
            raise ValueError("a_registered_orthographic_camera_is_required")
        if scene.render.resolution_percentage != 100:
            raise ValueError("camera_render_resolution_must_match_reference")
        self.camera = cam.evaluated_get(depsgraph)
        self.width, self.height = scene.render.resolution_x, scene.render.resolution_y
        if not (64 <= self.width <= 1600 and 64 <= self.height <= 1600):
            raise ValueError("orthographic_image_budget")
        frame = np.asarray(self.camera.data.view_frame(scene=scene), dtype=np.float64)
        self.world = self.camera.matrix_world.normalized()
        self.inverse = np.asarray(self.world.inverted(), dtype=np.float64)
        self.left, self.right = frame[:, 0].min(), frame[:, 0].max()
        self.bottom, self.top = frame[:, 1].min(), frame[:, 1].max()
        self.units_x = (self.right - self.left) / self.width
        self.units_y = (self.top - self.bottom) / self.height
        self.direction = self.world.to_3x3() @ Vector((0, 0, -1))
        self.unit_scale = scene.unit_settings.scale_length

    def project(self, world):
        camera = world @ self.inverse[:3, :3].T + self.inverse[:3, 3]
        return np.column_stack(((camera[:, 0] - self.left) / self.units_x,
                                (self.top - camera[:, 1]) / self.units_y,
                                -camera[:, 2] / self.units_x))

    def ray(self, column, row):
        local = Vector((self.left + column * self.units_x, self.top - row * self.units_y, 0))
        return self.world @ local, self.direction

    def describe(self):
        return {"width": self.width, "height": self.height, "unit_scale": self.unit_scale,
                "camera_world": [list(row) for row in self.world], "pixel_world_x": self.units_x,
                "pixel_world_y": self.units_y,
                "row_convention": "from top, pixel centres have .5 coordinates"}


def image_alpha(path, view):
    image = bpy.data.images.load(str(Path(path).resolve(strict=True)), check_existing=False)
    try:
        if tuple(image.size) != (view.width, view.height) or image.channels != 4:
            raise ValueError("registered_reference_must_be_matching_full_frame_rgba")
        values = np.empty(view.width * view.height * 4, dtype=np.float32)
        image.pixels.foreach_get(values)
        return values.reshape(view.height, view.width, 4)[::-1, :, 3] >= .5
    finally:
        bpy.data.images.remove(image)


def choose_primary(view, visible, depsgraph, ref_box):
    ranked = []
    for obj in visible:
        evaluated = obj.evaluated_get(depsgraph)
        local_box = np.array(evaluated.bound_box, dtype=np.float64)
        matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
        world = local_box @ matrix[:3, :3].T + matrix[:3, 3]
        pixels = view.project(world)[:, :2]
        bounds = np.r_[pixels.min(axis=0), pixels.max(axis=0)]
        if np.any(bounds[2:] <= bounds[:2]):
            continue
        ranked.append((box_iou(bounds, ref_box), obj))
    ranked.sort(key=lambda row: -row[0])
    if not ranked or ranked[0][0] < .72 or (len(ranked) > 1 and ranked[0][0] - ranked[1][0] < .14):
        return None, [value for value, _ in ranked[:3]]
    return ranked[0][1], [value for value, _ in ranked[:3]]


def source_arrays(obj, depsgraph):
    if obj.type != "MESH" or obj.modifiers or obj.data.shape_keys or obj.library or obj.data.library:
        raise ValueError("current_mesh_has_no_direct_editable_source_mapping")
    if obj.data.users != 1:
        raise ValueError("current_source_mesh_has_multiple_users")
    evaluated = obj.evaluated_get(depsgraph)
    if len(obj.data.vertices) != len(evaluated.data.vertices) or len(obj.data.polygons) != len(evaluated.data.polygons):
        raise ValueError("current_evaluated_topology_differs_from_native")
    mesh = evaluated.data
    mesh.calc_loop_triangles()
    obj.data.calc_loop_triangles()
    if len(mesh.loop_triangles) != len(obj.data.loop_triangles):
        raise ValueError("current_evaluated_triangle_count_differs_from_native")
    if len(mesh.vertices) > 150_000 or len(mesh.loop_triangles) > 250_000:
        raise ValueError("primary_geometry_expansion_budget")
    positions = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", positions)
    native_positions = np.empty_like(positions)
    obj.data.vertices.foreach_get("co", native_positions)
    if not np.array_equal(native_positions.view(np.uint32), positions.view(np.uint32)):
        raise ValueError("evaluated_vertex_positions_are_not_native")
    positions = positions.reshape(-1, 3)
    triangles = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", triangles)
    native_triangles = np.empty_like(triangles)
    obj.data.loop_triangles.foreach_get("vertices", native_triangles)
    if not np.array_equal(triangles, native_triangles):
        raise ValueError("current_evaluated_triangles_are_not_native")
    faces = triangles.reshape(-1, 3)
    polygons = np.empty(len(faces), dtype=np.int32)
    mesh.loop_triangles.foreach_get("polygon_index", polygons)
    native_polygons = np.empty_like(polygons)
    obj.data.loop_triangles.foreach_get("polygon_index", native_polygons)
    if not np.array_equal(native_polygons, polygons):
        raise ValueError("current_evaluated_polygon_rows_are_not_native")
    matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
    world = positions.astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
    h = sha256()
    for data in (positions, faces, polygons, matrix):
        h.update(data.tobytes())
    return positions, world, faces, polygons, matrix, h.hexdigest()


def real_visibility(scene, depsgraph, obj, view, edges, indexes, edge):
    visible, actual_calls = [], 0
    for row in indexes:
        for inset in (1.25, 2.5, 4):
            col = float(edges[row, edge]) + inset * (1 if edge == 0 else -1)
            if not np.isfinite(col):
                break
            origin, direction = view.ray(col, row + .5)
            current = scene.ray_cast(depsgraph, origin, direction)
            actual_calls += 1
            if current[0]:
                if current[4].original == obj:
                    visible.append((row, col, tuple(current[1]), int(current[3])))
                # A different nearer owner is geometry evidence of blockage.
                break
    return visible, actual_calls


def triangle_witnesses(view, hits, world, faces, polygons):
    tree = BVHTree.FromPolygons([Vector(p) for p in world], faces.tolist(), all_triangles=True)
    witnesses = []
    for row, col, location, polygon in hits:
        origin, direction = view.ray(col, row + .5)
        pt, _, face_id, _ = tree.ray_cast(origin, direction)
        if face_id is None or int(polygons[face_id]) != polygon or (pt - Vector(location)).length > 2e-5:
            continue
        tri = world[faces[face_id]]
        edge1, edge2 = tri[1:] - tri[0]
        coords, *_ = np.linalg.lstsq(np.column_stack((edge1, edge2)), np.array(location) - tri[0], rcond=None)
        bary = np.r_[1 - coords.sum(), coords]
        if np.min(bary) < -1e-3 or np.linalg.norm(bary @ tri - np.asarray(location)) > 2e-5:
            continue
        witnesses.append({"pixel": [float(col), row + .5], "xyz_world": list(location),
                          "source_triangle": face_id, "source_polygon": polygon,
                          "vertex_ids": faces[face_id].tolist(), "barycentric": bary.tolist()})
    return witnesses


def analyze(reference, rows_method=native_rows):
    timings = {}
    begin = clock()
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    view = FrontView(scene, depsgraph)
    mask = image_alpha(reference, view)
    rb = silhouette_box(mask)
    visible = [obj for obj in bpy.context.view_layer.objects if obj.type == "MESH"
               and obj.visible_get() and not obj.hide_render]
    if len(visible) > 256:
        raise ValueError("current_scene_object_envelope_exceeds_budget")
    obj, scores = choose_primary(view, visible, depsgraph, rb)
    metrics = {"view": view.describe(), "selection_box_iou": scores, "reference_bbox": rb.tolist(),
               "scene_objects": len(scene.objects), "visible_meshes_boxed": len(visible),
               "scene_bbox_corners": 8 * len(visible), "expanded_objects": 0,
               "expanded_vertices": 0, "expanded_triangles": 0, "scene_rays": 0,
               "capture_mode": "current_Blend_evaluated_geometry", "full_scene_renders": 0}
    timings["reference_decode_and_census_ns"] = clock() - begin
    if obj is None:
        return {"status": "unknown", "reason": "primary_reference_subject_ambiguous",
                "metrics": metrics, "timings_ns": timings}, None
    opened = clock()
    source, world, faces, polygons, matrix, digest = source_arrays(obj, depsgraph)
    timings["source_expansion_ns"] = clock() - opened
    metrics.update(expanded_objects=1, expanded_vertices=len(world), expanded_triangles=len(faces))
    opened = clock()
    pixels = view.project(world)
    if not np.isfinite(pixels).all() or pixels[:, 2].min() * view.units_x < view.camera.data.clip_start:
        raise ValueError("current_mesh_crosses_camera_near_plane")
    current = rows_method(pixels, faces, view.height)
    reference_edges = reference_rows(mask)
    ranked, residual = deviations(reference_edges, current, rb)
    timings["project_and_compare_ns"] = clock() - opened
    result = {"status": "unknown", "reason": None, "metrics": metrics, "timings_ns": timings,
              "reference_alpha_sha256": sha256(mask.tobytes()).hexdigest(), "top_candidates": ranked,
              "mesh": obj.name, "source_uid": str(obj.session_uid), "source_sha256": digest}
    opened = clock()
    a, b = shoulder_rows(rb)
    canvas_rows = np.rint(np.linspace(a, b - 1, 24)).astype(int)
    region = ranked[0] if ranked else None
    if region:
        inside = np.rint(np.linspace(region["begin"], region["end"] - 1, 16)).astype(int)
    all_hits = {}
    for edge, side in enumerate(("image_left", "image_right")):
        indexes = np.unique(np.r_[canvas_rows, inside] if region and edge == region["edge"] else canvas_rows)
        hits, calls = real_visibility(scene, depsgraph, obj, view, current, indexes, edge)
        live_rows = {hit[0] for hit in hits}
        metrics["scene_rays"] += calls
        all_hits[edge] = hits
        metrics[side] = {"requested": len(indexes), "subject_hits": len(hits),
                         "other_or_missing_rows": [int(row) for row in indexes if row not in live_rows]}
    timings["visibility_rays_ns"] = clock() - opened
    if any(metrics[side]["subject_hits"] < .80 * metrics[side]["requested"]
           for side in ("image_left", "image_right")):
        result["reason"] = "current_shoulder_outline_occluded_or_unbound"
        return result, None
    if region is None:
        result.update(status="no_change", reason="no_supported_local_shoulder_deviation")
        return result, None

    opened = clock()
    hits = [hit for hit in all_hits[region["edge"]] if region["begin"] <= hit[0] < region["end"]]
    witnesses = triangle_witnesses(view, hits, world, faces, polygons)
    if len(witnesses) < max(4, .75 * len(np.unique(inside))):
        result["reason"] = "deviation_lacks_enough_current_source_triangles"
        timings["source_witness_index_ns"] = clock() - opened
        return result, None
    timings["source_witness_index_ns"] = clock() - opened
    opened = clock()
    source_pixels = view.project(np.array([w["xyz_world"] for w in witnesses], dtype=np.float64))
    shift = deformation(pixels, current, residual, region, source_pixels, .035 / (view.units_x * view.unit_scale))
    ids = np.flatnonzero(np.abs(shift) >= .20)
    if not len(ids) or len(ids) > min(2400, len(world) // 8):
        result["reason"] = "bounded_edit_domain_empty_or_too_large"
        timings["proposal_ns"] = clock() - opened
        return result, None
    world_right = np.asarray(view.world.to_3x3(), dtype=np.float64)[:, 0]
    delta = (shift[ids, None] * view.units_x) * world_right[None, :]
    local_delta = delta @ np.linalg.inv(matrix[:3, :3]).T
    values = np.asarray(source[ids] + local_delta, dtype=np.float32)
    effective = np.any(values != source[ids], axis=1)
    ids, values = ids[effective], values[effective]
    timings["proposal_ns"] = clock() - opened
    metrics.update(witness_triangles=len({w["source_triangle"] for w in witnesses}), editable_vertices=len(ids))
    result.update(status="local_deviation", reason="confirmed_front_contour_with_source_points",
                  focus={"side": "image_left" if region["edge"] == 0 else "image_right",
                         "direction": "toward_image_right" if region["correction_sign"] > 0 else "toward_image_left",
                         "window": region["window"], "peak_px": region["peak_px"],
                         "witnesses": witnesses, "editable_vertex_count": len(ids),
                         "source_region_world_min": world[ids].min(axis=0).tolist(),
                         "source_region_world_max": world[ids].max(axis=0).tolist()})
    return result, {"mesh": obj.name, "source_uid": str(obj.session_uid), "source_sha256": digest,
                    "ids": ids.tolist(), "positions_local": values.tolist()}


def native_topology(obj):
    mesh = obj.data
    specs = ((mesh.edges, "vertices", 2), (mesh.loops, "vertex_index", 1),
             (mesh.polygons, "loop_start", 1), (mesh.polygons, "loop_total", 1))
    arrays = []
    for elements, field, width in specs:
        array = np.empty(len(elements) * width, dtype=np.int32)
        elements.foreach_get(field, array)
        arrays.append(array)
    return arrays


def apply_positions(edit, destination):
    """Apply one sparse source-bound position proposal to a fresh owned .blend."""
    path = Path(destination).resolve()
    if path.suffix != ".blend" or path.exists() or path == Path(bpy.data.filepath).resolve():
        raise ValueError("edit_destination_must_be_fresh_owned_blend")
    obj = bpy.context.scene.objects.get(edit["mesh"])
    if obj is None or str(obj.session_uid) != edit["source_uid"]:
        raise ValueError("current_editable_source_changed")
    source, _, faces, _, matrix, digest = source_arrays(obj, bpy.context.evaluated_depsgraph_get())
    if digest != edit["source_sha256"]:
        raise ValueError("current_source_digest_mismatch")
    ids = np.asarray(edit["ids"])
    values = np.asarray(edit["positions_local"], dtype=np.float32)
    limit = min(2400, len(source) // 8)
    if (ids.ndim != 1 or ids.dtype.kind not in "iu" or not 1 <= len(ids) <= limit
            or len(np.unique(ids)) != len(ids) or ids.min() < 0 or ids.max() >= len(source)
            or values.shape != (len(ids), 3) or not np.isfinite(values).all()):
        raise ValueError("bounded_sparse_native_edit_invalid")
    world_delta = (values.astype(np.float64) - source[ids]) @ matrix[:3, :3].T
    maximum_m = float(np.max(np.linalg.norm(world_delta, axis=1)) * bpy.context.scene.unit_settings.scale_length)
    if maximum_m > .03501:
        raise ValueError("bounded_native_displacement_exceeds_35mm")
    topology = native_topology(obj)
    started = clock()
    desired = source.copy()
    desired[ids] = values
    if not np.any(desired != source):
        raise ValueError("edit_must_change_current_native_vertices")
    obj.data.vertices.foreach_set("co", desired.ravel())
    obj.data.update()
    bpy.context.view_layer.update()
    saved_positions, _, saved_faces, _, saved_matrix, new_digest = source_arrays(
        obj, bpy.context.evaluated_depsgraph_get())
    if (not np.array_equal(saved_positions.view(np.uint32), desired.view(np.uint32))
            or not all(np.array_equal(a, b) for a, b in zip(topology, native_topology(obj), strict=True))
            or not np.array_equal(saved_matrix, matrix)):
        raise RuntimeError("in_memory_source_write_readback_failed")
    write_done = clock()
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=False, copy=True)
    return {"written": True, "native_vertices_changed": int(np.count_nonzero(np.any(desired != source, axis=1))),
            "max_m": maximum_m, "before_sha256": digest, "after_sha256": new_digest,
            "retessellated_triangles": int(np.count_nonzero(np.any(saved_faces != faces, axis=1))),
            "write_and_current_readback_ns": write_done - started, "save_ns": clock() - write_done}
