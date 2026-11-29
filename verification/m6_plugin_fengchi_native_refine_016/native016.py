"""Execute an observation through the private live Blender main-thread queue."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from render_common import EYES, FRAMES, SIZE, camera_in_scene, crop_window, project, render_view, studio

VIEWS = ("front", "target_angle", "reference_angle")


def capture(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    points = np.empty((len(mesh.vertices), 3), dtype=np.float32)
    mesh.vertices.foreach_get("co", points.ravel())
    faces = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", faces.ravel())
    loops = np.empty_like(faces)
    mesh.loop_triangles.foreach_get("loops", loops.ravel())
    normals = np.empty((len(mesh.corner_normals), 3), dtype=np.float32)
    mesh.corner_normals.foreach_get("vector", normals.ravel())
    matrix = np.asarray(obj.matrix_world, dtype=np.float64)
    attributes = [(mat.name, str(mat.session_uid)) if mat else None for mat in mesh.materials]
    digest = hashlib.sha256()
    for values in (points, faces, loops, normals, matrix):
        digest.update(values.tobytes())
    digest.update(json.dumps(attributes).encode("utf-8"))
    return points, faces, loops, normals, matrix, digest.hexdigest()


def live_mesh():
    matches = [obj for obj in bpy.context.view_layer.objects if obj.type == "MESH"
               and len(obj.data.vertices) == 28318 and obj.visible_get()]
    if len(matches) != 1:
        return None, "one_visible_registered_character_mesh_required"
    obj = matches[0]
    if obj.mode != "OBJECT":
        return None, "commit_the_edit_mode_preview_to_object_mode_to_read_its_current_state"
    return obj, None


def context_facts():
    win = bpy.context.window
    scene = bpy.context.scene
    return {"scene": scene.name, "view_layer": bpy.context.view_layer.name,
            "camera": scene.camera.name if scene.camera else None,
            "render_engine": scene.render.engine, "frame": scene.frame_current,
            "active_object": (bpy.context.view_layer.objects.active.name
                              if bpy.context.view_layer.objects.active else None),
            "window_scene": win.scene.name if win else None,
            "scene_objects": [(o.name, o.hide_render, o.hide_viewport, o.select_get()) for o in scene.objects],
            "saved_path": bpy.data.filepath, "object_count": len(bpy.data.objects),
            "data_counts": {name: len(getattr(bpy.data, name)) for name in
                            ("meshes", "materials", "lights", "cameras", "scenes", "worlds")},
            "source_images": sorted(i.name for i in bpy.data.images if i.type != "RENDER_RESULT")}


def components(native_faces, vertex_count):
    parents = np.arange(vertex_count)

    def root(i):
        while i != parents[i]:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    for i, j, k in native_faces:
        first, *other_roots = sorted({int(root(i)), int(root(j)), int(root(k))})
        for other in other_roots:
            parents[other] = first
    return np.asarray([root(i) for i in range(vertex_count)])[native_faces[:, 0]]


def local_layers(scene, camera, positions, faces):
    tags = components(faces, len(positions))
    camera_in_scene(scene, camera, "front")
    pixels = np.asarray([project(scene, camera, vert) for vert in positions])[faces]
    boxes = [crop_window(project(scene, camera, anchor)) for anchor in EYES.values()]
    covered = np.zeros(len(faces), dtype=bool)
    lower, upper = pixels.min(axis=1), pixels.max(axis=1)
    for x0, y0, x1, y1 in boxes:
        covered |= ((lower[:, 0] <= x1) & (upper[:, 0] >= x0) & (lower[:, 1] <= y1) & (upper[:, 1] >= y0))
    groups, weights = np.unique(tags[covered], return_counts=True)
    if not groups.size or (len(weights) > 1 and np.sort(weights)[-1] < 1.25 * np.sort(weights)[-2]):
        return None, None, {"status": "principal_local_connected_surface_not_unique"}
    primary = int(groups[weights.argmax()])
    main = tags == primary
    tree = BVHTree.FromPolygons(positions.tolist(), faces.tolist(), all_triangles=True)
    main_tree = BVHTree.FromPolygons(positions.tolist(), faces[main].tolist(), all_triangles=True)
    witnessed = {}
    view_summary = []
    for view in VIEWS:
        camera_in_scene(scene, camera, view)
        matrix = camera.matrix_world
        right, up, back = (matrix.to_3x3().col[i] for i in range(3))
        camera_pos = camera.location.copy()
        step = FRAMES[view]["scale"] / SIZE
        eyes = EYES if view == "front" else {view.removesuffix("_angle"): EYES[view.removesuffix("_angle")]}
        for side, anchor in eyes.items():
            x0, y0, x1, y1 = crop_window(project(scene, camera, anchor))
            measured = overlay_hits = 0
            for y in np.linspace(y0 + 4, y1 - 4, 15):
                for x in np.linspace(x0 + 4, x1 - 4, 17):
                    origin = camera_pos + (float(x) - SIZE / 2) * step * right + (SIZE / 2 - float(y)) * step * up
                    _, _, a, depth_a = tree.ray_cast(origin, -back, 8)
                    _, _, b, depth_b = main_tree.ray_cast(origin, -back, 8)
                    if a is None or b is None:
                        continue
                    measured += 1
                    if not main[a] and depth_a + 1e-5 < depth_b:
                        overlay_hits += 1
                        group = int(tags[a])
                        witnessed[group] = witnessed.get(group, 0) + 1
            view_summary.append({"eye": side, "view": view, "sampled_rows_and_columns": [15, 17],
                "rays_reaching_principal_surface": measured,
                "rays_with_nearer_disconnected_surface_geometry": overlay_hits})
    other = np.isin(tags, list(witnessed))
    summary = {"status": "geometry_layers_observed" if other.any() else "no_separate_foreground_confirmed_at_samples",
               "geometry_only": True, "primary_selection": "dominant_connected_mesh_surface_in_eye_frames",
               "foreground_components": len(witnessed), "views": view_summary,
               "occlusion_scope": "first geometric intersections; shader transparency and left/right anatomical correspondence not inferred"}
    return main, other, summary


def display_mesh(scene, obj, mask, arrays, label):
    points, faces, *_ = arrays
    selected, remap = np.unique(faces[mask].ravel(), return_inverse=True)
    mesh = bpy.data.meshes.new(f"Private {label} display")
    mesh.from_pydata(points[selected].tolist(), [], remap.reshape(-1, 3).tolist())
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
    image_object = bpy.data.objects.new(mesh.name, mesh)
    scene.collection.objects.link(image_object)
    image_object.matrix_world = obj.matrix_world
    return image_object


def observe(job_file):
    start, cpu = perf_counter_ns(), process_time_ns()
    path = Path(job_file).resolve(strict=True)
    job = json.loads(path.read_bytes())
    work = Path(job["work_root"]).resolve(strict=True)
    opened = Path(bpy.data.filepath).resolve(strict=True)
    if not opened.is_relative_to(work) or os.getpid() != job["blender_pid"]:
        raise ValueError("private_live_blender_source_or_process_mismatch")
    if bpy.context.preferences.filepaths.use_auto_save_temporary_files:
        raise ValueError("private_autosave_disabled_required")
    mode, out = job["mode"], path.parent
    if mode not in ("material", "compare_geometry", "layers"):
        raise ValueError("unknown_observation_mode")
    initial = context_facts()
    obj, problem = live_mesh()
    if obj is None:
        result = {"status": "unknown", "reason": problem, "views": []}
    else:
        started_capture = perf_counter_ns()
        arrays = capture(obj)
        before = arrays[-1]
        capture_ns = perf_counter_ns() - started_capture
        frames, layer_proof = [], None
        isolated = []
        with studio() as (scene, camera):
            try:
                if mode == "layers":
                    points, faces, _, _, matrix, _ = arrays
                    world = points @ matrix[:3, :3].T + matrix[:3, 3]
                    main, other, layer_proof = local_layers(scene, camera, world, faces)
                    masks = [] if main is None else [("principal", main)]
                    if other is not None and other.any():
                        masks.append(("foreground", other))
                    for label, mask in masks:
                        image_object = display_mesh(scene, obj, mask, arrays, label)
                        isolated.append(image_object)
                        for view in VIEWS:
                            frame = render_view(scene, camera, view, "solid", out / f"{label}_{view}.png")
                            frames.append({**frame, "panel": label})
                        image_object.hide_render = True
                else:
                    # The original shader graph, UVs, normals and packed textures are used.
                    scene.collection.objects.link(obj)
                    frames.extend({**render_view(scene, camera, view, "material", out / f"material_{view}.png"),
                                   "panel": "material"} for view in VIEWS)
                    if mode == "compare_geometry":
                        scene.collection.objects.unlink(obj)
                        mesh_copy = obj.data.copy()
                        neutral = bpy.data.objects.new("Private neutral display", mesh_copy)
                        scene.collection.objects.link(neutral)
                        neutral.matrix_world = obj.matrix_world
                        isolated.append(neutral)
                        mesh_copy.normals_split_custom_set([(0.0, 0.0, 0.0)] * len(mesh_copy.loops))
                        for view in VIEWS:
                            frame = render_view(scene, camera, view, "solid", out / f"solid_{view}.png")
                            frames.append({**frame, "panel": "solid"})
            finally:
                for temporary in isolated:
                    mesh = temporary.data
                    bpy.data.objects.remove(temporary, do_unlink=True)
                    bpy.data.meshes.remove(mesh)
        if capture(obj)[-1] != before or context_facts() != initial:
            raise RuntimeError("read_only_observation_did_not_restore_current_blender_state")
        result = {"status": "observed" if frames else "unknown",
                  "mode": mode, "file_basename": opened.name, "source_object": obj.name,
                  "source_session_uid": str(obj.session_uid), "live_version_sha256": before,
                  "frames": frames, "views": [row["view"] for row in frames], "layers": layer_proof,
                  "same_native_geometry_normals_material_bindings_and_view_state": True,
                  "native_capture_ns": capture_ns, "render_count": len(frames)}
    receipt = {**result, "pid": os.getpid(), "wall_ns": perf_counter_ns() - start,
               "cpu_ns": process_time_ns() - cpu}
    with (out / "NATIVE_OBSERVED.json").open("x", encoding="utf-8") as file:
        json.dump(receipt, file, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
    print("private read-only eye observation complete")


if "REQUEST" in globals():
    observe(REQUEST)
