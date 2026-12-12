"""Render a colour draft with its original scene, cameras and image settings."""

from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

import bpy
import numpy as np

from . import local_refine_visual as visual


VIEWS = {"front": "front", "target_angle": "oblique"}


def photo_guard(scene):
    if scene.render.engine != "CYCLES" or scene.cycles.pixel_filter_type != "BLACKMAN_HARRIS":
        raise ValueError("local_refine_colour_render_sampling_support_unverified")
    width = float(scene.cycles.filter_width)
    if not 0. < width <= 8.:
        raise ValueError("local_refine_colour_render_filter_width_unverified")
    # Reserve the configured filter width plus the extent from a pixel centre
    # to its edge. This encloses reconstruction at both sides of the box.
    return width + .5


def settings(config, photos):
    size = photos["front"]["camera"]["full_resolution"][0]
    if any(row["camera"]["full_resolution"] != [size, size] for row in photos.values()):
        raise ValueError("local_refine_colour_registered_image_sizes_differ")
    return visual.validate({**config, "size": size, "coarse_current_scene": True,
                            "registered_colour_views": {role: photos[view]["camera"] for role, view in VIEWS.items()}})


def cameras(source, registered):
    if any(marker.camera is not None for marker in source.timeline_markers):
        raise ValueError("local_refine_colour_timeline_camera_override")
    assigned = {}
    for role, pin in registered.items():
        hits = [camera for camera in source.objects if camera.type == "CAMERA" and camera.data.type == "ORTHO"
                and camera.data.ortho_scale == pin["scale"] and camera.data.shift_x == camera.data.shift_y == 0.
                and [list(row) for row in camera.matrix_world] == pin["world_camera"]]
        if len(hits) != 1:
            raise ValueError("local_refine_colour_source_camera_not_unique")
        assigned[role] = hits[0]
    return assigned


def draw(source, folder, config, roles, guard):
    render = source.render
    size = config["size"]
    registered = config["registered_colour_views"]
    fmt = render.image_settings
    sequenced = source.sequence_editor and len(source.sequence_editor.strips_all) > 0
    if (render.engine not in {"CYCLES", "BLENDER_EEVEE"} or fmt.file_format != "PNG" or fmt.color_depth != "8"
            or fmt.color_mode != "RGB" or [render.resolution_x, render.resolution_y] != [size, size]
            or render.resolution_percentage != 100 or render.pixel_aspect_x != render.pixel_aspect_y
            or getattr(source, "compositing_node_group", None) or getattr(source, "node_tree", None)
            or sequenced or render.use_multiview or render.use_border
            or set(roles) != set(VIEWS)):
        raise ValueError("local_refine_colour_original_render_settings_unverified")
    assigned = cameras(source, registered)
    camera_before, old_path = source.camera, render.filepath
    images = {}
    try:
        for role in roles:
            guard()
            source.camera = assigned[role]
            full = folder / (role + "_full.png")
            render.filepath = str(full)
            began = perf_counter_ns()
            if bpy.ops.render.render(write_still=True, scene=source.name) != {"FINISHED"}:
                raise ValueError("local_refine_colour_original_render_incomplete")
            guard()
            if source.camera != cameras(source, registered)[role]:
                raise ValueError("local_refine_colour_rendered_camera_changed")
            clean = folder / (role + ".png")
            visual._without_render_annotations(full, clean)
            images[role] = {**visual.image_pin(clean), "camera": {**registered[role], "crop": None},
                            "source_image": visual.image_pin(full), "render_ns": perf_counter_ns() - began,
                            "render_basis": "original_scene_and_registered_native_camera", "engine": render.engine}
    finally:
        source.camera, render.filepath = camera_before, old_path
    return images


def render_identity(scene):
    render = scene.render
    settings = [getattr(scene, engine, None) for engine in ("cycles", "eevee")]
    return [visual._properties(render), visual._properties(render.image_settings),
            [None if item is None else visual._properties(item) for item in settings],
            [[obj.name, visual._properties(obj.data)] for obj in sorted(scene.objects, key=lambda row: row.name)
             if obj.type == "CAMERA"]]


def _pixels(pin, size, deadline):
    path = Path(pin["path"])
    exact = visual.image_pin(path)
    if (exact["sha256"], exact["width"], exact["height"]) != (pin["sha256"], size, size):
        raise ValueError("local_refine_colour_comparison_original_changed")
    rows, colour = visual._rgb8_png_pixels(path, size, size, (0, 0, size, size), deadline)
    return np.frombuffer(b"".join(rows), dtype=np.uint8).reshape(size, size, 3), tuple(colour)


def _changes(before, after):
    delta = np.max(np.abs(before.astype(np.int16) - after), axis=2)
    return {"different_pixels": int(np.count_nonzero(delta)), "max_channel_delta_8bit": int(delta.max(initial=0))}, delta


def compare(spec, measured, before, after):
    photos = spec["skin_appearance"]["photos"]
    size = photos["front"]["camera"]["full_resolution"][0]
    x1, y1, x2, y2 = [measured["box"][k] for k in ("x1", "y1", "x2", "y2")]
    receipts = {}
    for role, view in VIEWS.items():
        a, b, original = before[role], after[role], photos[view]
        if a["camera"] != b["camera"] or a["camera"] != {**original["camera"], "crop": None}:
            raise ValueError("local_refine_colour_comparison_camera_unverified")
        raw_paths = (a, b, original["file"])
        (start, a_colour), (trial, b_colour), (pinned, orig_colour) = (
            _pixels(row, size, spec["deadline_ns"]) for row in raw_paths)
        if a_colour != b_colour or a_colour != orig_colour:
            raise ValueError("local_refine_colour_comparison_colour_profiles_differ")
        drift, _ = _changes(pinned, start)
        differences, delta = _changes(start, trial)
        receipt = {"whole_image": differences, "registered_same_state_difference": drift,
                   "before_sha256": a["sha256"], "preview_sha256": b["sha256"], "engine": b["engine"],
                   "candidate_rgb_sha256": sha256(trial.tobytes()).hexdigest()}
        if view == measured["main_view"]:
            pixels = delta[y1:y2, x1:x2]
            receipt["inside_box"] = {"different_pixels": int(np.count_nonzero(pixels)),
                                      "max_channel_delta_8bit": int(pixels.max(initial=0))}
            delta[y1:y2, x1:x2] = 0
            receipt["outside_box"] = {"different_pixels": int(np.count_nonzero(delta)),
                                       "max_channel_delta_8bit": int(delta.max(initial=0))}
        receipts[view] = receipt
    return {"basis": "original registered lighting and cameras, full-size RGB8 pixels",
            "selected_photo_role": measured["main_view"], "selected_photo_box": measured["box"],
            "views": receipts}
