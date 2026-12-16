"""Fixed native camera comparisons for one already-bound local repair.

This borrows the rendering recipe from the independent 021 studio. Camera
and crop values are supplied by the trusted configuration, and only active
Blender scene geometry and materials enter a render.
"""
from __future__ import annotations

from contextlib import contextmanager
from hashlib import file_digest, sha256
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import tempfile
from time import perf_counter_ns
from uuid import uuid4
import zlib

import bpy
from mathutils import Matrix, Vector
import numpy as np


DETAIL = ("front", "target_angle")
PORTRAIT = ("portrait",)
CLOSEUP = ("closeup",)
VIEW_SETS = {"detail": DETAIL, "portrait": PORTRAIT, "complete": DETAIL + PORTRAIT, "closeup": CLOSEUP}
MAX_IMAGE_BYTES = 8 * 1024 * 1024
NO_GEOMETRY = {"CAMERA", "LIGHT", "EMPTY", "ARMATURE", "LATTICE", "LIGHT_PROBE", "SPEAKER"}
PNG = b"\x89PNG\r\n\x1a\n"
RENDER_WORKER_THREADS = 2


def validate(config):
    if (type(config) is not dict or not {"size", "views"} <= config.keys()
            or config.keys() - {"size", "views", "first_view_set", "sides", "closeup", "regional_sampling", "coarse_current_scene",
                                "seam_controls", "neutral_studio", "registered_colour_views", "registered_colour_surround"}
            or ("neutral_studio" in config and type(config["neutral_studio"]) is not bool)
            or config.get("first_view_set", "detail") not in ("detail", "complete", "visible_change")
            or type(config["size"]) is not int or not 256 <= config["size"] <= 1440
            or type(config["views"]) is not dict or set(config["views"]) != set(DETAIL + PORTRAIT)):
        raise ValueError("local_refine_visual_registration_required")
    sides = config.get("sides")
    if "sides" in config and sides not in (
            {"screen_left": "character_right", "screen_right": "character_left"},
            {"screen_left": "character_left", "screen_right": "character_right"}):
        raise ValueError("local_refine_visual_subject_sides_invalid")
    size = config["size"]
    for role, pose in config["views"].items():
        fields = {"target", "back", "scale", "crop"}
        options = {"up", "position"} if config.get("coarse_current_scene") is True else {"up"}
        if type(pose) is not dict or not fields <= pose.keys() or pose.keys() - fields - options:
            raise ValueError("local_refine_visual_camera_invalid")
        up = pose.get("up", [0, 0, 1])
        for vector in (pose["target"], pose["back"], up, pose.get("position", pose["target"])):
            if (type(vector) is not list or len(vector) != 3 or not all(type(x) in (int, float)
                    and math.isfinite(x) and abs(x) <= 1000 for x in vector)):
                raise ValueError("local_refine_visual_camera_invalid")
        if (Vector(up).cross(Vector(pose["back"])).length < 1e-4 or type(pose["scale"]) not in (int, float)
                or not .001 <= pose["scale"] <= 20):
            raise ValueError("local_refine_visual_camera_invalid")
        crop = pose["crop"]
        if role == "portrait":
            if crop is not None:
                raise ValueError("local_refine_visual_portrait_must_show_full_frame")
        elif config.get("coarse_current_scene") is True and crop is None:
            continue
        elif (type(crop) is not list or len(crop) != 4 or any(type(v) is not int for v in crop)
              or not 0 <= crop[0] < crop[2] <= size or not 0 <= crop[1] < crop[3] <= size
              or not 64 <= crop[2]-crop[0] <= size or not 64 <= crop[3]-crop[1] <= size):
            raise ValueError("local_refine_visual_crop_invalid")
    if "closeup" in config:
        _validate_closeup(config["closeup"], config["views"]["target_angle"]["scale"])
    if "regional_sampling" in config:
        sampling = config["regional_sampling"]
        if type(sampling) is not dict or sampling.keys() != {"markers", "outward"}:
            raise ValueError("local_refine_regional_sampling_registration_invalid")
        _validate_sampling(sampling["markers"], sampling["outward"])
    return config


def _sample_point(value):
    return (type(value) is list and len(value) == 3
            and all(type(v) in (int, float) and math.isfinite(v) and abs(v) <= 1000 for v in value))


def _sample_index(value):
    return type(value) is int and value >= 0


def _validate_closeup(closeup, original_scale):
    keys = {"center_triangle", "target", "scale", "markers", "outward"}
    if (type(closeup) is not dict or not keys <= closeup.keys() or closeup.keys()-keys-{"position"}
            or ("position" in closeup and not _sample_point(closeup["position"]))):
        raise ValueError("local_refine_closeup_registration_invalid")

    scale = closeup["scale"]
    if (not _sample_index(closeup["center_triangle"]) or not _sample_point(closeup["target"])
            or type(scale) not in (int, float) or not .001 <= scale < original_scale):
        raise ValueError("local_refine_closeup_registration_invalid")
    markers = closeup["markers"]
    _validate_sampling(markers, closeup["outward"])
    if closeup["center_triangle"] not in {row["triangle"] for row in markers}:
        raise ValueError("local_refine_closeup_marker_invalid")


def _validate_sampling(markers, outward):
    if (not _sample_point(outward) or np.linalg.norm(outward) <= 1e-8
            or type(markers) is not list or not 1 <= len(markers) <= 2):
        raise ValueError("local_refine_closeup_registration_invalid")
    fields = {"triangle", "polygon", "vertices", "corner_loops", "barycentric"}
    for row in markers:
        if (type(row) is not dict or row.keys() != fields
                or not _sample_index(row["triangle"]) or not _sample_index(row["polygon"])
                or any(type(row[key]) is not list or len(row[key]) != 3
                       or not all(_sample_index(v) for v in row[key]) for key in ("vertices", "corner_loops"))
                or not _sample_point(row["barycentric"]) or min(row["barycentric"]) <= 0
                or abs(sum(row["barycentric"])-1) > 1e-6):
            raise ValueError("local_refine_closeup_marker_invalid")
    if len({row["triangle"] for row in markers}) != len(markers):
        raise ValueError("local_refine_closeup_marker_invalid")


def _stamp(appearance):
    return sha256(json.dumps(appearance, sort_keys=True, allow_nan=False,
                             separators=(",", ":")).encode("utf8")).hexdigest()


def _camera_signature(config):
    # The optical view is an observational supplement to the original registration.
    return _stamp({key: value for key, value in config.items() if key not in {"first_view_set", "closeup"}})


def _packed_image(image):
    # The frozen studio subject uses packed stills. A stream, external path,
    # or edited pixel buffer cannot serve a persistent camera comparison.
    if image.is_dirty or not image.packed_files or image.source != "FILE":
        raise ValueError("local_refine_visual_texture_not_pinned_still")
    return [image.name_full, image.colorspace_settings.name, image.alpha_mode,
            [sha256(row.packed_file.data).hexdigest() for row in image.packed_files]]


def _typed(value):
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    try:
        return [_typed(item) for item in value]
    except TypeError:
        return None


def _properties(value):
    # Functional primitive RNA settings, not editor layout or display selection.
    return {prop.identifier: _typed(getattr(value, prop.identifier)) for prop in value.bl_rna.properties
            if not prop.is_readonly and prop.type in {"BOOLEAN", "INT", "FLOAT", "STRING", "ENUM"}
            and prop.identifier not in {"select", "width", "height", "location", "name", "label", "show_options",
                                        "show_preview", "show_texture", "hide"}}


def _node_tree(tree, ancestors=()):
    if tree is None:
        return None
    if tree in ancestors or tree.animation_data is not None:
        raise ValueError("local_refine_visual_animated_or_recursive_material")
    rows = []
    for node in tree.nodes:
        image, ramp, mapping = (getattr(node, field, None) for field in ("image", "color_ramp", "mapping"))
        pointer_extras = []
        if ramp is not None:
            pointer_extras.append([_properties(ramp), [[element.position, list(element.color)] for element in ramp.elements]])
        if mapping is not None and hasattr(mapping,"curves"):
            pointer_extras.append([_properties(mapping), [[_properties(p) for p in c.points] for c in mapping.curves]])
        rows.append([node.name, node.bl_idname, _properties(node),
                     [[socket.identifier, _typed(getattr(socket, "default_value", None))] for socket in node.inputs],
                     [[socket.identifier, _typed(getattr(socket, "default_value", None))] for socket in node.outputs],
                     _packed_image(image) if image is not None else None, pointer_extras,
                     _node_tree(getattr(node, "node_tree", None), (*ancestors, tree))])
    return [rows, [[link.from_node.name, link.from_socket.identifier, link.to_node.name,
                    link.to_socket.identifier, link.is_muted] for link in tree.links]]


def _array(collection, member, width, dtype):
    values = np.empty(len(collection) * width, dtype=dtype)
    collection.foreach_get(member, values)
    return sha256(values.tobytes()).hexdigest()


def _attributes(mesh):
    layers = []
    for item in mesh.color_attributes:
        layers.append([item.name, item.domain, item.data_type, _array(item.data, "color", 4, np.float32)])
    for item in mesh.uv_layers:
        layers.append([item.name, item.active_render, _array(item.uv, "vector", 2, np.float32)])
    return layers


def context(source, subject, geometry_sha, *, verified_shading=False):
    meshes, rows = [], []
    for obj in sorted(source.objects, key=lambda o: o.name_full):
        if obj.hide_render or obj.type in NO_GEOMETRY:
            continue
        if (len(meshes) >= 16 or obj.type != "MESH" or obj.library
                or (obj.modifiers and not (verified_shading and obj == subject))
                or obj.data.library or (obj != subject and obj.data.shape_keys)):
            raise ValueError("local_refine_visual_render_source_unqualified")
        mesh = obj.data
        mats = []
        for slot in obj.material_slots:
            material = slot.material
            if material is not None and material.animation_data is not None:
                raise ValueError("local_refine_visual_animated_or_recursive_material")
            mats.append([slot.link, material.name_full, _properties(material), _node_tree(material.node_tree)]
                        if material is not None else None)
        rows.append([obj.name_full, [list(row) for row in obj.matrix_world],
                     list(obj.color), mats, _attributes(mesh), _array(mesh.polygons, "material_index", 1, np.int32),
                     None if obj == subject else [_array(mesh.vertices, "co", 3, np.float32),
                                                   _array(mesh.loops, "vertex_index", 1, np.int32)]])
        meshes.append(obj)
    if subject not in meshes:
        raise ValueError("local_refine_visual_subject_missing")
    appearance = _stamp([source.name_full, source.frame_current, source.frame_subframe,
                         str(bpy.context.view_layer.name), rows])
    return meshes, appearance, _stamp([appearance, geometry_sha])


def configure_neutral_studio(scene):
    """Show geometry under an identical diagnostic light in before and draft frames."""
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.
    scene.view_settings.gamma = 1.
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.studio_light = "basic.sl"
    shading.color_type = "SINGLE"
    shading.single_color = (.63, .63, .63)
    shading.background_type = "WORLD"
    shading.show_shadows = True
    shading.show_cavity = False
    shading.show_specular_highlight = False


@contextmanager
def _studio(config, source, meshes):
    scene = bpy.data.scenes.new("Temporary local-refine review")
    world = camera_data = camera = None
    lamps = []
    try:
        neutral_studio = config.get("neutral_studio") is True
        current_light = config.get("coarse_current_scene") is True and not neutral_studio
        if current_light:
            scene.world = source.world
            for lamp in source.objects:
                if lamp.type == "LIGHT" and not lamp.hide_render:
                    scene.collection.objects.link(lamp)
            scene.view_settings.view_transform = source.view_settings.view_transform
            scene.view_settings.look = source.view_settings.look
            scene.view_settings.exposure = source.view_settings.exposure
            scene.view_settings.gamma = source.view_settings.gamma
        else:
            world = bpy.data.worlds.new("Temporary local-refine studio")
            scene.world = world
            world.use_nodes = True
            background = world.node_tree.nodes.get("Background")
            background.inputs["Color"].default_value = (.36, .36, .36, 1)
            background.inputs["Strength"].default_value = .5
            world.color = (.20, .20, .20)
        camera_data = bpy.data.cameras.new("Temporary local-refine camera")
        camera = bpy.data.objects.new(camera_data.name, camera_data)
        scene.collection.objects.link(camera)
        scene.camera = camera
        camera_data.type = "ORTHO"
        camera_data.clip_start, camera_data.clip_end = .01, 8
        aim = Vector(config["views"]["front"]["target"])
        recipe = () if current_light or neutral_studio else (
                ("key", (.52, -.34, .53), 18, .50), ("fill", (.42, .46, .16), 9, .58),
                ("top", (.02, 0, .55), 7, .38))
        for label, offset, power, size in recipe:
            data = bpy.data.lights.new("Temporary local-refine " + label, "AREA")
            light = bpy.data.objects.new(data.name, data)
            lamps.append((light, data))
            scene.collection.objects.link(light)
            light.location = aim + Vector(offset)
            light.rotation_euler = (aim - light.location).to_track_quat("-Z", "Y").to_euler()
            data.energy, data.size = power, size
        for obj in meshes:
            scene.collection.objects.link(obj)
        scene.frame_set(source.frame_current, subframe=source.frame_subframe)
        render = scene.render
        if neutral_studio:
            configure_neutral_studio(scene)
        else:
            render.engine = "BLENDER_EEVEE"
        render.resolution_x = render.resolution_y = config["size"]
        render.resolution_percentage = 100
        render.pixel_aspect_x = render.pixel_aspect_y = 1
        render.threads_mode, render.threads = "FIXED", 2
        render.film_transparent = False
        render.image_settings.file_format = "PNG"
        render.image_settings.color_mode = "RGB"
        render.image_settings.color_depth = "8"
        render.image_settings.compression = 20
        render.use_compositing = False
        render.use_sequencer = False
        if not neutral_studio:
            scene.eevee.taa_render_samples = 12
        yield scene, camera
    finally:
        bpy.data.scenes.remove(scene)
        if camera is not None:
            bpy.data.objects.remove(camera, do_unlink=True)
        if camera_data is not None:
            bpy.data.cameras.remove(camera_data)
        for light,data in lamps:
            bpy.data.objects.remove(light, do_unlink=True)
            bpy.data.lights.remove(data)
        if world is not None:
            bpy.data.worlds.remove(world)


def _camera_pose(pose):
    back = Vector(pose["back"]).normalized()
    right = Vector(pose.get("up", (0, 0, 1))).cross(back).normalized()
    up = back.cross(right)
    position = Vector(pose["position"]) if "position" in pose else Vector(pose["target"]) + 3 * back
    return position, Matrix((right, up, back)).transposed().to_euler()


def _set_camera(scene, camera, pose, size):
    camera.location, camera.rotation_euler = _camera_pose(pose)
    camera.data.ortho_scale = pose["scale"]
    scene.view_layers[0].update()
    return {"world_camera": [list(row) for row in camera.matrix_world], "scale": pose["scale"],
            "full_resolution": [size, size], "crop": pose["crop"]}


def _chunk(kind, data):
    payload = kind + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload))


def _without_render_annotations(source, path):
    # Blender stores the input path, work scene and timing in PNG text
    # chunks. Leave compressed image data and color profile bytes intact.
    data = source.read_bytes()
    with path.open("xb") as out:
        out.write(PNG)
        offset = len(PNG)
        while offset + 12 <= len(data):
            length, kind = struct.unpack_from(">I4s", data, offset)
            end = offset + length + 12
            if end > len(data):
                break
            if kind not in {b"tEXt", b"zTXt", b"iTXt", b"tIME"}:
                out.write(data[offset:end])
            if kind == b"IEND" and end == len(data):
                return
            offset = end
    raise ValueError("local_refine_visual_invalid_render_png_chunks")


def _crop(source, path, crop, size):
    image = bpy.data.images.load(str(source), check_existing=False)
    try:
        if tuple(image.size) != (size, size) or image.channels not in (3,4):
            raise ValueError("local_refine_visual_render_resolution_mismatch")
        image.colorspace_settings.name = "Non-Color"
        pixels = np.empty(size*size*4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        x0,y0,x1,y1 = crop
        rgb = np.rint(pixels.reshape(size,size,4)[::-1][y0:y1,x0:x1,:3]*255).astype(np.uint8)
        rows = b"".join(b"\x00" + row.tobytes() for row in rgb)
        data = PNG + _chunk(b"IHDR", struct.pack(">IIBBBBB", x1-x0, y1-y0, 8, 2, 0, 0, 0))
        data += _chunk(b"IDAT", zlib.compress(rows)) + _chunk(b"IEND", b"")
        with path.open("xb") as out:
            out.write(data)
    finally:
        bpy.data.images.remove(image)


def _rgb8_png_pixels(source, width, height, crop, deadline_ns):
    """Decode only the studio's RGB8 PNG, using file bytes and no live Blender IDs."""
    x0, y0, x1, y1 = crop
    if not (0 <= x0 < x1 <= width <= 1440 and 0 <= y0 < y1 <= height <= 1440):
        raise ValueError("local_refine_impact_png_crop_invalid")
    with Path(source).open("rb") as stream:
        data = stream.read(MAX_IMAGE_BYTES + 1)
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    if len(data) > MAX_IMAGE_BYTES or not data.startswith(PNG + _chunk(b"IHDR", header)):
        raise ValueError("local_refine_impact_png_studio_format_required")
    offset, compressed, color = 33, bytearray(), []
    while offset + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + length + 12
        if end > len(data):
            break
        if kind == b"IDAT":
            compressed.extend(data[offset+8:end-4])
        elif kind in {b"sRGB", b"gAMA", b"cHRM", b"iCCP"}:
            color.append(data[offset:end])
        elif kind == b"IEND" and length == 0 and end == len(data):
            break
        offset = end
    else:
        kind = None
    if kind != b"IEND" or not compressed or end != len(data) or length != 0:
        raise ValueError("local_refine_impact_png_chunks_invalid")
    stride = 3 * width + 1
    expected = stride * height
    decoder = zlib.decompressobj()
    raw = decoder.decompress(compressed, expected + 1)
    if len(raw) != expected or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError("local_refine_impact_png_pixel_count_invalid")
    columns = 3 * x1
    previous = bytearray(columns)
    rows = []
    for y in range(y1):
        if y % 16 == 0 and perf_counter_ns() >= deadline_ns:
            raise ValueError("local_refine_impact_deadline")
        f = raw[y * stride]
        row = bytearray(raw[y*stride + 1:y*stride + 1 + columns])
        if f == 1:
            row = np.cumsum(np.frombuffer(row, dtype=np.uint8).reshape(-1, 3),
                            axis=0, dtype=np.uint8).tobytes()
        elif f == 2:
            row = (np.frombuffer(row, dtype=np.uint8) + np.frombuffer(previous, dtype=np.uint8)).tobytes()
        elif f in (3, 4):
            for i in range(3):
                row[i] = (row[i] + (previous[i] // 2 if f == 3 else previous[i])) & 255
            if f == 3:
                for i in range(3, columns):
                    row[i] = (row[i] + (row[i-3] + previous[i]) // 2) & 255
            else:
                for i in range(3, columns):
                    left, above, upper_left = row[i-3], previous[i], previous[i-3]
                    pa, pb, pc = abs(above-upper_left), abs(left-upper_left), abs(left+above-2*upper_left)
                    predictor = left if pa <= pb and pa <= pc else above if pb <= pc else upper_left
                    row[i] = (row[i] + predictor) & 255
        elif f != 0:
            raise ValueError("local_refine_impact_png_filter_invalid")
        if y >= y0:
            rows.append(bytes(row[3*x0:columns]))
        previous = row
    return rows, color


def _studio_png_pixels(source, size, crop, deadline_ns):
    return _rgb8_png_pixels(source, size, size, crop, deadline_ns)


def _crop_studio_png(source, path, crop, size, deadline_ns):
    rows, color = _studio_png_pixels(source, size, crop, deadline_ns)
    x0, y0, x1, y1 = crop
    header = _chunk(b"IHDR", struct.pack(">IIBBBBB", x1-x0, y1-y0, 8, 2, 0, 0, 0))
    encoded = zlib.compress(b"".join(b"\x00" + row for row in rows))
    if perf_counter_ns() >= deadline_ns:
        raise ValueError("local_refine_impact_deadline")
    with path.open("xb") as output:
        output.write(PNG + header + b"".join(color) + _chunk(b"IDAT", encoded) + _chunk(b"IEND", b""))

def image_pin(path):
    size = path.stat().st_size
    if not 0 < size <= MAX_IMAGE_BYTES:
        raise ValueError("local_refine_visual_png_outside_bound")
    with path.open("rb") as source:
        head = source.read(24)
        if len(head) != 24 or head[:8] != PNG or head[8:16] != b"\x00\x00\x00\x0dIHDR":
            raise ValueError("local_refine_visual_render_did_not_write_png")
        width, height = struct.unpack(">II", head[16:24])
        if not (0 < width <= 1440 and 0 < height <= 1440):
            raise ValueError("local_refine_visual_png_dimensions_invalid")
        source.seek(0)
        digest = file_digest(source, "sha256").hexdigest()
    return {"path": str(path), "bytes": size, "sha256": digest, "width": width, "height": height}


def _render(config, source, meshes, folder, roles, guard):
    latest = {}
    if not roles:
        return latest
    with _studio(config, source, meshes) as (scene, camera):
        for role in roles:
            guard()
            pose = config["views"].get(role)
            if role == "closeup":
                closeup = config["closeup"]
                pose = {**config["views"]["target_angle"], "target": closeup["target"],
                        "scale": closeup["scale"], "crop": None}
                if "position" in closeup:
                    pose["position"] = closeup["position"]
            camera_receipt = _set_camera(scene, camera, pose, config["size"])
            full = folder / (role + "_full.png")
            scene.render.filepath = str(full)
            start = perf_counter_ns()
            complete = bpy.ops.render.render(write_still=True, scene=scene.name)
            render_ns = perf_counter_ns() - start
            guard()
            if complete != {"FINISHED"}:
                raise ValueError("local_refine_visual_render_incomplete")
            crop = pose["crop"]
            result = folder / (role + ".png")
            source_image = image_pin(full)
            start = perf_counter_ns()
            if crop is None:
                _without_render_annotations(full, result)
            else:
                _crop(full, result, crop, config["size"])
            crop_ns = perf_counter_ns() - start
            latest[role] = dict(image_pin(result), camera=camera_receipt, source_image=source_image,
                                render_ns=render_ns, crop_ns=crop_ns)
    return latest


def _json_write(path, data):
    with path.open("x", encoding="utf8") as out:
        json.dump(data, out, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _file_pin(path):
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"bytes": path.stat().st_size, "sha256": digest}


def _owned_snapshot(config, source, obj, geometry_sha, appearance, folder, roles, deadline_ns, *, native_identity=None):
    """Render from an actual current copy without scheduling a live graph render."""
    began = perf_counter_ns()
    original, full = Path(bpy.data.filepath).resolve(strict=True), folder / "render_snapshot.blend"
    if full.exists():
        raise ValueError("local_refine_visual_snapshot_output_already_exists")
    saved = bpy.ops.wm.save_as_mainfile(filepath=str(full), copy=True, check_existing=False, relative_remap=False)
    if saved != {"FINISHED"} or Path(bpy.data.filepath).resolve(strict=True) != original:
        raise ValueError("local_refine_visual_save_copy_failed")
    pinned = _file_pin(full)
    snapshot_ns = perf_counter_ns() - began
    facts, worker = _independent_render(config, full, pinned, obj.name, geometry_sha, appearance,
                                        folder, roles, deadline_ns, snapshot_ns=snapshot_ns,
                                        native_identity=native_identity)
    return facts["frames"], worker


def _independent_render(config, full, pinned, object_name, geometry_sha, appearance, folder, roles,
                        deadline_ns, *, snapshot_ns=0, native_identity=None, archive_coverage=None):
    helper = Path(__file__).resolve(strict=True)
    req = folder / "RENDER_REQUEST.json"
    _json_write(req, {"snapshot_path": str(full), "snapshot": pinned, "config": config, "roles": roles,
                      "object": object_name, "expected_geometry_sha256": geometry_sha,
                      "appearance_sha256": appearance, "native_identity": native_identity,
                      "source_gui_pid": os.getpid(), "deadline_ns": deadline_ns,
                      **({"archive_coverage": archive_coverage} if archive_coverage is not None else {})})
    env = {name: value for name, value in os.environ.items()
           if not name.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
    worker_began = perf_counter_ns()
    child = rc = None
    timed_out = False
    argv = [bpy.app.binary_path, "--background", "--factory-startup", "--disable-autoexec",
            "-t", str(RENDER_WORKER_THREADS), str(full),
            "--python-exit-code", "21", "--python", str(helper), "--", str(req)]
    try:
        with tempfile.TemporaryDirectory(prefix="render_profile_", dir=folder) as owned:
            profile = Path(owned).resolve(strict=True)
            if not profile.is_relative_to(folder.resolve(strict=True)):
                raise ValueError("local_refine_visual_profile_outside_owner")
            for key in ("BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS", "BLENDER_USER_DATAFILES",
                        "BLENDER_USER_EXTENSIONS", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP"):
                env[key] = str(profile)
            seconds = (deadline_ns - perf_counter_ns()) / 1e9
            if seconds <= 0:
                raise ValueError("local_refine_visual_background_deadline")
            with (folder / "RENDER.log").open("xb") as log:
                child = subprocess.Popen(argv, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                         stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                try:
                    rc = child.wait(timeout=seconds)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    child.kill()
                    rc = child.wait(timeout=5)
    finally:
        worker = {"pid": child.pid if child else None, "exit_code": rc, "timed_out": timed_out,
                  "reaped": child is not None and child.poll() is not None,
                  "profile_removed": "profile" in locals() and not profile.exists(),
                  "snapshot_ns": snapshot_ns, "background_wall_ns": perf_counter_ns() - worker_began,
                  "snapshot_sha256": pinned["sha256"]}
        _json_write(folder / "RENDER_PROCESS.json", {**worker, "argv": argv, "helper": _file_pin(helper)})
    out = folder / "RENDER_RESULT.json"
    if rc != 0 or not out.is_file() or not worker["reaped"] or not worker["profile_removed"]:
        raise ValueError("local_refine_visual_independent_renderer_failed")
    decoded = json.loads(out.read_bytes())
    if archive_coverage is not None:
        if (decoded != {"pid": child.pid, "geometry_sha256": geometry_sha, "archive_coverage": True}
                or pinned != _file_pin(full)):
            raise ValueError("local_refine_archive_coverage_not_verified")
        return decoded, worker
    if (set(decoded) != {"pid", "blender_version", "geometry_sha256", "appearance_sha256", "frames"}
            or decoded["pid"] == os.getpid() or decoded["pid"] != child.pid
            or (geometry_sha is not None and decoded["geometry_sha256"] != geometry_sha)
            or decoded["appearance_sha256"] != appearance
            or set(decoded["frames"]) != set(roles) or pinned != _file_pin(full)):
        raise ValueError("local_refine_visual_independent_state_not_verified")
    return decoded, worker


def verify_archive_coverage(spec, source):
    """Cold-read the registered archive without rendering or rewriting it."""
    path = Path(source["source"]["path"]).resolve(strict=True)
    pin = {key: source["source"][key] for key in ("bytes", "sha256")}
    stamp = [str(path), pin, source["geometry_sha256"], source["object_name"], source["frame"],
             source["units_m"], spec["session_id"]]
    key = "_human_eye_verified_ordered_archive"
    prior = bpy.app.driver_namespace.get(key)
    if _file_pin(path) != pin:
        raise ValueError("local_refine_archive_coverage_source_changed")
    if prior is not None and prior[0] == stamp:
        return {**prior[1], "reused": True}
    _, worker = _independent_render(None, path, pin, source["object_name"], source["geometry_sha256"],
                                     None, _visual_root(spec["output_root"]), (), spec["deadline_ns"],
                                     archive_coverage={"frame": source["frame"], "units_m": source["units_m"]})
    bpy.app.driver_namespace[key] = stamp, worker
    return {**worker, "reused": False}


def archive_identity(source, mesh):
    """The saved before and draft must cover the same frame and native faces."""
    return _stamp([source.frame_current, source.frame_subframe, source.unit_settings.system,
                   source.unit_settings.scale_length, mesh.matrix.tolist(),
                   [sha256(rows.tobytes()).hexdigest() for rows in (mesh.faces, mesh.loops, mesh.polygons)]])


def _visual_root(directory):
    directory = Path(directory).resolve(strict=True)
    root = directory / ".local_refine_views"
    root.mkdir(exist_ok=True)
    if root.resolve() != root:
        raise ValueError("local_refine_visual_output_scope_mismatch")
    owned = root / uuid4().hex
    owned.mkdir()
    return owned




def _mark_source_samples(source, obj, mesh, meshes, settings, camera, original, sparse, guard):
    metres = float(source.unit_settings.scale_length)
    if not math.isfinite(metres) or metres <= 0:
        raise ValueError("local_refine_closeup_units_invalid")
    span_mm = float(np.float32(camera["scale"]))*metres*1000
    outward = np.asarray(settings["outward"], dtype=np.float64)
    outward /= np.linalg.norm(outward)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    view_layer = bpy.context.view_layer
    visible = {item for item in source.objects if item.type not in NO_GEOMETRY
               and item.visible_get(view_layer=view_layer)}
    rays_qualified = visible == set(meshes) and not any(
        item.is_instance and item.object.type not in NO_GEOMETRY for item in depsgraph.object_instances)
    marks = []
    width, height = camera["full_resolution"]
    if camera["crop"] is not None:
        x0, y0, x1, y1 = camera["crop"]
        width, height = x1-x0, y1-y0
    world = mesh.world
    for row in settings["markers"]:
        guard()
        index = row["triangle"]
        if (index >= len(mesh.faces) or mesh.faces[index].tolist() != row["vertices"]
                or mesh.loops[index].tolist() != row["corner_loops"]
                or int(mesh.polygons[index]) != row["polygon"]):
            raise ValueError("local_refine_closeup_source_triangle_changed")
        point = np.asarray(row["barycentric"]) @ world[mesh.faces[index]]
        image_xy, full_xy = sparse.project_pixel(camera, point)
        _, angle_xy = sparse.project_pixel(original, point)
        if not (0 <= image_xy[0] < width and 0 <= image_xy[1] < height):
            ray = "marker_outside_frame"
        elif not rays_qualified:
            ray = "native_visibility_unqualified"
        elif sparse._visibility(source, depsgraph, obj, camera, point, outward, row["polygon"], metres*1000):
            ray = "same_open_triangle"
        else:
            ray = "occluded_or_unresolved"
        marks.append({**row, "full_xy": full_xy, "image_xy": image_xy, "original_angle_full_xy": angle_xy,
                      "point_world": point.tolist(), "native_source_ray": ray})
    return {"marks": marks, "optical_span_mm": span_mm,
            "sampling_px_per_mm": [size/span_mm for size in camera["full_resolution"]]}


def _mark_closeup(source, obj, mesh, meshes, config, frame, sparse, guard):
    """Project unchanged native marker identities in the close-up actually rendered."""
    camera = frame["camera"]
    original = sparse.camera_receipts(config)["target_angle"]
    if not np.array_equal(np.asarray(camera["world_camera"])[:3, :3],
                          np.asarray(original["world_camera"])[:3, :3]):
        raise ValueError("local_refine_closeup_view_direction_changed")
    sampling = _mark_source_samples(source, obj, mesh, meshes, config["closeup"], camera, original, sparse, guard)
    # Preserve the existing close-up receipt outside the regional action.
    if "regional_sampling" not in config:
        for mark in sampling["marks"]:
            del mark["image_xy"]
    frame["closeup_marker_sampling"] = sampling


def _sample_motion(before, current):
    marks = []
    for start, end in zip(before["marks"], current["marks"], strict=True):
        if start["triangle"] != end["triangle"]:
            raise ValueError("local_refine_closeup_source_triangle_changed")
        image_motion = np.asarray(end["full_xy"])-start["full_xy"]
        angle_motion = np.asarray(end["original_angle_full_xy"])-start["original_angle_full_xy"]
        marks.append({"triangle": start["triangle"], "before": start, "preview": end,
                      "motion_px": image_motion.tolist(), "original_angle_motion_px": angle_motion.tolist()})
    return marks


def _worker(request_path):
    """Independent Blender main thread. Load the copy and recheck source state."""
    import importlib
    import sys
    import types

    request_path = Path(request_path).resolve(strict=True)
    folder = request_path.parent
    job = json.loads(request_path.read_bytes())
    original = Path(job["snapshot_path"]).resolve(strict=True)
    if (Path(bpy.data.filepath).resolve(strict=True) != original or _file_pin(original) != job["snapshot"]
            or os.getpid() == job["source_gui_pid"]):
        raise ValueError("local_refine_visual_independent_snapshot_mismatch")
    package = types.ModuleType("_local_refine_visual_worker")
    package.__path__ = [str(Path(__file__).resolve(strict=True).parent)]
    sys.modules[package.__name__] = package
    native = importlib.import_module(package.__name__ + ".local_refine_native")
    source = bpy.context.scene
    obj = source.objects.get(job["object"])
    if obj is None:
        raise ValueError("local_refine_visual_subject_missing")
    if "archive_coverage" in job:
        proof = job["archive_coverage"]
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        inert = {"CAMERA", "LIGHT", "EMPTY"}
        if (obj.type != "MESH" or not obj.visible_get() or obj.hide_render
                or [source.frame_current, source.frame_subframe] != proof["frame"]
                or source.unit_settings.scale_length != proof["units_m"]
                or any(item != source and len(item.objects) for item in bpy.data.scenes)
                or any(item != obj and (item.type not in inert or item.instance_type != "NONE"
                        or item.instance_collection is not None or (item.type == "EMPTY" and item.data is not None))
                       for item in bpy.data.objects)
                or any(item.is_instance or (item.object.original != obj and item.object.type not in inert)
                       for item in graph.object_instances)
                or native.mesh_read(obj).geometry() != job["expected_geometry_sha256"]
                or _file_pin(original) != job["snapshot"]):
            raise ValueError("local_refine_archive_coverage_not_verified")
        _json_write(folder / "RENDER_RESULT.json", {"pid": os.getpid(),
                    "geometry_sha256": job["expected_geometry_sha256"], "archive_coverage": True})
        return
    config = validate(job["config"])
    roles = tuple(job["roles"])
    available = DETAIL + PORTRAIT + (CLOSEUP if "closeup" in config else ())
    if not roles or len(set(roles)) != len(roles) or not set(roles) <= set(available):
        raise ValueError("local_refine_visual_view_set_invalid")
    if job["native_identity"] is not None and obj.mode == "SCULPT" and bpy.context.view_layer.objects.active == obj:
        # Saved archives may remember an editor mode. The private worker leaves it only in memory.
        if bpy.ops.object.mode_set(mode="OBJECT") != {"FINISHED"}:
            raise ValueError("local_refine_visual_archive_mode_not_available")
    bpy.context.view_layer.update()
    identity = job["native_identity"]
    shading = isinstance(identity, dict) and set(identity) == {"local_shading"}
    if shading:
        layer = importlib.import_module(package.__name__ + ".local_refine_shading_native")
        actual = layer.signature(obj)
        if actual != identity["local_shading"]:
            raise ValueError("local_refine_visual_independent_shading_state_mismatch")
        geometry = actual["state_sha256"]
    else:
        mesh = native.mesh_read(obj)
        geometry = mesh.geometry()
    meshes, appearance, _ = context(source, obj, geometry, verified_shading=shading)
    wanted = job["expected_geometry_sha256"]
    if ((wanted is not None and geometry != wanted) or appearance != job["appearance_sha256"]
            or (identity is not None and not shading and archive_identity(source, mesh) != identity)):
        raise ValueError("local_refine_visual_independent_state_not_verified")

    def guard():
        if perf_counter_ns() >= job["deadline_ns"]:
            raise ValueError("local_refine_visual_background_deadline")

    if "registered_colour_surround" in config:
        surround = importlib.import_module(package.__name__ + ".local_refine_colour_surround")
        frames = surround.worker_render(source, obj, folder, config, roles, guard)
    elif "registered_colour_views" in config:
        colour = importlib.import_module(package.__name__ + ".local_refine_colour_render")
        frames = colour.draw(source, folder, config, roles, guard)
    else:
        frames = _render(config, source, meshes, folder, roles, guard)
    if config.get("seam_controls") is True:
        if config.get("coarse_current_scene") is not True or shading or "portrait" not in frames:
            raise ValueError("local_refine_visible_seam_render_source_unqualified")
        seam = importlib.import_module(package.__name__ + ".local_refine_visible_seam_worker")
        frames["portrait"]["render_controls"] = seam.controls(config,source,obj,meshes,folder,guard,render=_render)
    regional_marks = (not shading and "target_angle" in roles and "regional_sampling" in config
                      and "registered_colour_surround" not in config)
    closeup_marks = not shading and "closeup" in roles
    if closeup_marks or regional_marks:
        sparse = importlib.import_module(package.__name__ + ".local_refine_sparse")
    if closeup_marks:
        _mark_closeup(source, obj, mesh, meshes, config, frames["closeup"], sparse, guard)
    if regional_marks:
        frame = frames["target_angle"]
        camera = frame["camera"]
        frame["regional_marker_sampling"] = _mark_source_samples(
            source, obj, mesh, meshes, config["regional_sampling"], camera, camera, sparse, guard)
    if "portrait" in roles and not shading and config.get("coarse_current_scene") is not True:
        impact = importlib.import_module(package.__name__ + ".local_refine_impact")
        sidecar = impact.snapshot(mesh, meshes, obj, folder)
        if sidecar["status"] == "available":
            sidecar["pin"] = _file_pin(Path(sidecar["path"]))
        frames["portrait"]["impact_geometry"] = sidecar
    bpy.context.view_layer.update()
    current = layer.signature(obj) == actual if shading else native.mesh_read(obj).geometry() == geometry
    if (not current or context(source, obj, geometry, verified_shading=shading)[1] != appearance
            or _file_pin(original) != job["snapshot"]):
        raise ValueError("local_refine_visual_independent_state_changed")
    _json_write(folder / "RENDER_RESULT.json",
                {"pid": os.getpid(), "blender_version": bpy.app.version_string, "geometry_sha256": geometry,
                 "appearance_sha256": appearance, "frames": frames})


def prepare(config, source, obj, scope, directory, geometry_sha, deadline_ns):
    begin = perf_counter_ns()
    config = validate(config)
    _, appearance, signal = context(source, obj, geometry_sha)
    # Directory is bound to an already isolated, configured output root. File
    # names and state namespaces are process-generated.
    owned = _visual_root(directory)
    before = owned / "before"
    before.mkdir()
    actual, worker = _owned_snapshot(config, source, obj, geometry_sha, appearance, before,
                                     DETAIL + PORTRAIT, deadline_ns)
    closeup_state = ({"closeup_signature": _stamp(config["closeup"]),
                     "original_snapshot": _file_pin(before / "render_snapshot.blend")} if "closeup" in config else {})
    if closeup_state and closeup_state["original_snapshot"]["sha256"] != worker["snapshot_sha256"]:
        raise ValueError("local_refine_visual_independent_snapshot_mismatch")
    return {"config": config, "signature": _camera_signature(config), "appearance": appearance, "scope": scope,
            "root": owned, "baseline": actual, "base_geometry": geometry_sha, **closeup_state,
            "baseline_signal": signal, "baseline_wall_ns": perf_counter_ns() - begin,
            "baseline_worker": worker, "preview_cache": {}, "viewed": set()}


def preview_view(prepared, config, source, obj, preview_ref, geometry_sha, view_set, deadline_ns, *, registration=None):
    begin = perf_counter_ns()
    closeup_signature = _stamp(config["closeup"]) if "closeup" in config else None
    if _camera_signature(config) != prepared["signature"] or closeup_signature != prepared.get("closeup_signature"):
        raise ValueError("local_refine_visual_registration_changed")
    initial = preview_ref not in prepared["viewed"]
    view_set = _resolved_view_set(config, view_set, initial)
    roles = _capture_roles(view_set)
    _, appearance, signal = context(source, obj, geometry_sha)
    if appearance != prepared["appearance"]:
        raise ValueError("local_refine_visual_appearance_changed_rebind_required")
    before_work = {}
    if "closeup" in roles and "closeup" not in prepared["baseline"]:
        folder = prepared["root"] / uuid4().hex
        folder.mkdir()
        original = prepared["root"] / "before" / "render_snapshot.blend"
        facts, original_worker = _independent_render(config, original, prepared["original_snapshot"],
            obj.name, prepared["base_geometry"], appearance, folder, CLOSEUP, deadline_ns)
        prepared["baseline"].update(facts["frames"])
        before_frame = facts["frames"]["closeup"]
        before_work = {"baseline_closeup_worker": original_worker,
                       "new_baseline_closeup_render_ns": before_frame["render_ns"],
                       "new_baseline_closeup_pack_ns": before_frame["crop_ns"]}

    cache = prepared["preview_cache"].setdefault(signal, {})
    missing = [role for role in roles if role not in cache]
    worker = None
    if missing:
        folder = prepared["root"] / uuid4().hex
        folder.mkdir()
        latest, worker = _owned_snapshot(config, source, obj, geometry_sha, appearance, folder,
                                         tuple(missing), deadline_ns)
        cache.update(latest)
    result = _response(prepared, config, cache, roles, preview_ref, view_set, initial, appearance,
                       geometry_sha, signal, registration, deadline_ns)
    prepared["viewed"].add(preview_ref)
    new = len(missing)
    before_count = int(bool(before_work))
    result["work"] = {"baseline_renders_this_request": before_count, "preview_renders_this_request": new,
                      "image_reuses": 2 * len(roles) - new - before_count, "wall_ns": perf_counter_ns() - begin,
                      **before_work,
                      "baseline_first_capture_ns": prepared["baseline_wall_ns"], "baseline_first_renders": 3,
                      "new_preview_render_ns": sum(cache[role]["render_ns"] for role in missing),
                      "new_preview_crop_ns": sum(cache[role]["crop_ns"] for role in missing), "worker": worker}
    return result


def _resolved_view_set(config, choice, initial):
    view_set = choice if choice is not None else (config.get("first_view_set", "detail") if initial else "detail")
    if view_set in {"closeup", "decision"} and "closeup" not in config:
        raise ValueError("local_refine_closeup_registration_required")
    if view_set not in VIEW_SETS:
        if view_set not in {"impact", "visible_change", "decision"}:
            raise ValueError("local_refine_visual_view_set_invalid")
    return view_set


def _capture_roles(view_set):
    if view_set == "impact":
        return PORTRAIT
    if view_set == "visible_change":
        return DETAIL + PORTRAIT
    if view_set == "decision":
        return CLOSEUP + DETAIL + PORTRAIT
    return VIEW_SETS[view_set]


def _impact_response(prepared, config, baseline, current, result, registration, deadline_ns, *, outside_only=False):
    from . import local_refine_impact as impact
    records = {"before": baseline, "preview": current}
    if baseline["camera"] != current["camera"] or registration is None:
        raise ValueError("local_refine_impact_requires_same_registered_camera_and_region")
    if perf_counter_ns() >= deadline_ns:
        raise ValueError("local_refine_impact_deadline")
    decoded = {}
    for name, record in records.items():
        pinned = image_pin(Path(record["path"]))
        if any(record[k] != v for k, v in pinned.items()):
            raise ValueError("local_refine_visual_cached_pixels_changed")
        item = record.get("impact_geometry", {})
        if item.get("status") != "available":
            result["impact"] = {"status": "unresolved", "reason": item.get("reason", "native_render_support_missing")}
            return result
        path = Path(item["path"]).resolve(strict=True)
        if not path.is_relative_to(prepared["root"]) or _file_pin(path) != item["pin"]:
            raise ValueError("local_refine_impact_native_geometry_pin_changed")
        digest = result["base_geometry_sha256" if name == "before" else "evaluated_geometry_sha256"]
        decoded[name] = impact.load_snapshot(path, digest)
    key = _stamp([outside_only, [record["sha256"] for record in records.values()], [x["impact_geometry"]["pin"] for x in records.values()]])
    cached = prepared.setdefault("impact_cache", {}).get(key)
    reused = cached is not None
    if cached is None:
        facts = impact.inspect(decoded["before"], decoded["preview"], config, registration, deadline_ns, prefer_outside=outside_only)
        plots = {}
        if facts["status"] == "review_visible_region" and (not outside_only or facts["window"]["outside_both_local_frames"]):
            folder = prepared["root"] / uuid4().hex
            folder.mkdir()
            crop = facts["window"]["crop_xyxy"]
            for name, record in records.items():
                path = folder / ("impact_" + name + ".png")
                begin = perf_counter_ns()
                _crop_studio_png(record["path"], path, crop, config["size"], deadline_ns)
                plots[name] = dict(image_pin(path), camera={**record["camera"], "crop": crop},
                                   source_image=record["source_image"], render_ns=0,
                                   crop_ns=perf_counter_ns()-begin)
            facts.update(portrait_coordinate_origin="top_left", original_pixels_resampled=False,
                         placement_view="portrait", same_camera_before_and_current=True)
        elif facts["status"] == "zero_source_displacement":
            a, b = (records[x] for x in ("before", "preview"))
            size = config["size"]
            full = (0, 0, size, size)
            exact = a["sha256"] == b["sha256"] or (
                _studio_png_pixels(a["path"], size, full, deadline_ns)[0] ==
                _studio_png_pixels(b["path"], size, full, deadline_ns)[0])
            facts.update(portrait_rgb_exact=exact,
                         appearance="identical_pixels" if exact else "pixels_differ_without_native_point_motion")
        cached = (facts, plots)
        prepared["impact_cache"][key] = cached
    start = perf_counter_ns()
    facts, plots = cached
    for name, row in plots.items():
        if any(row[k] != v for k, v in image_pin(Path(row["path"])).items()):
            raise ValueError("local_refine_impact_cached_pixels_changed")
        digest = result["base_geometry_sha256" if name == "before" else "evaluated_geometry_sha256"]
        result["images"].append(dict(row, role="impact_" + name, view="impact", state=name,
                                     evaluated_geometry_sha256=digest, preview_ref=result["preview_ref"]))
    result["impact"] = facts
    result["impact_work"] = {"reused_geometry_and_crops": reused, "validated_crop_ns": perf_counter_ns()-start}
    return result


def _same_view_pixels(before, current, deadline_ns):
    if (before["view"], before["camera"], before["width"], before["height"]) != (
            current["view"], current["camera"], current["width"], current["height"]):
        return False
    # Both files were independently pinned before this comparison. Byte
    # equality implies equal pixels and color interpretation.
    if before["sha256"] == current["sha256"]:
        return True
    width, height = before["width"], before["height"]
    crop = (0, 0, width, height)
    old = _rgb8_png_pixels(before["path"], width, height, crop, deadline_ns)
    new = _rgb8_png_pixels(current["path"], width, height, crop, deadline_ns)
    return old == new


def _visible_change(prepared, config, cache, result, registration, deadline_ns):
    began = perf_counter_ns()
    pairs = dict(zip(DETAIL + PORTRAIT, zip(result["images"][::2], result["images"][1::2], strict=True), strict=True))
    equal = {role: _same_view_pixels(*pair, deadline_ns) for role, pair in pairs.items()}
    result["images"] = []
    _impact_response(prepared, config, prepared["baseline"]["portrait"], cache["portrait"],
                     result, registration, deadline_ns, outside_only=True)
    impact = result["impact"]
    outside = bool(result["images"])
    still = impact["status"] == "zero_source_displacement"
    same_geometry = result["base_geometry_sha256"] == result["evaluated_geometry_sha256"]
    full_studio_match = still and same_geometry and all(equal.values())
    if outside:
        classification = "outside_local_frames_witnessed"
    elif full_studio_match:
        classification = "same_in_registered_studio_views"
    elif still:
        classification = "appearance_or_geometry_comparison_unresolved"
    elif impact["status"] == "review_visible_region":
        classification = "source_motion_witnessed_in_local_frames"
    else:
        classification = "source_motion_or_visibility_unresolved"

    # The source-backed outside window goes first. A full-frame original is
    # useful when the supported statement is about the entire registered view.
    shown = (*PORTRAIT, *DETAIL) if still else DETAIL
    result["images"].extend(row for role in shown for row in pairs[role])
    result["visible_change"] = {
        "classification": classification,
        "view_order": (["impact"] if outside else []) + list(shown),
        "equal_pixels_and_color": equal,
        "coalesced_views": [role for role in shown if equal[role]],
        "same_registered_subject_geometry_digest": same_geometry,
        "appearance_basis": "same_pinned_materials_and_fixed_studio_render",
        "scope_limits": ["unregistered_views_and_hidden_surfaces_unresolved",
                         "original_scene_lighting_and_other_appearance_conditions_unresolved",
                         "source_motion_does_not_classify_visual_quality"],
        "analysis_ns": perf_counter_ns() - began,
    }
    if outside and not impact["window"]["entire_component_projected_inside_crop_with_visible_centres"]:
        result["visible_change"]["scope_limits"].append("outside_crop_contains_the_witnessed_portion_only")
    return result



def _response(prepared, config, cache, roles, preview_ref, view_set, initial, appearance, geometry_sha, signal,
              registration, deadline_ns):
    images = []
    for role in roles:
        for state, record, digest in (("before", prepared["baseline"][role], prepared["base_geometry"]),
                                       ("preview", cache[role], geometry_sha)):
            current = image_pin(Path(record["path"]))
            if any(record[k] != v for k,v in current.items()):
                raise ValueError("local_refine_visual_cached_pixels_changed")
            public = {key: value for key, value in record.items() if key != "impact_geometry"}
            images.append(dict(public, role=role + "_" + state, view=role, state=state,
                               evaluated_geometry_sha256=digest, preview_ref=preview_ref))
    result = {"status": "preview_view", "preview_ref": preview_ref, "scope_ref": prepared["scope"],
            "view_set": view_set, "initial_view": initial, "base_geometry_sha256": prepared["base_geometry"],
            "evaluated_geometry_sha256": geometry_sha, "render_appearance_sha256": appearance,
            "base_render_state_sha256": prepared["baseline_signal"], "preview_render_state_sha256": signal,
            "camera_registration_sha256": prepared["signature"], "images": images,
            "side_guide": config.get("sides", {"orientation": "Use screen-left and screen-right as shown."})}
    if view_set in {"closeup", "decision"}:
        before, current = (row["closeup_marker_sampling"] for row in images if row["view"] == "closeup")
        center_triangle = config["closeup"]["center_triangle"]
        center = next(mark["full_xy"] for mark in before["marks"] if mark["triangle"] == center_triangle)
        if np.max(np.abs(np.asarray(center)-config["size"]/2)) > .05:
            raise ValueError("local_refine_closeup_original_marker_not_centered")
        result["closeup_sampling"] = {"closeup_rerender": True, "optical_view_from": "target_angle",
              "center_triangle": center_triangle,
              "optical_span_mm": before["optical_span_mm"],
              "sampling_px_per_mm": before["sampling_px_per_mm"], "marks": _sample_motion(before, current),
              "notice": "Native series at the original oblique direction. Pair with the registered full view."}
    if "regional_sampling" in config and "target_angle" in roles:
        before, current = (record["regional_marker_sampling"] for record in
                           (prepared["baseline"]["target_angle"], cache["target_angle"]))
        result["regional_sampling"] = {"view": "target_angle", "marks": _sample_motion(before, current),
            "sampling_px_per_mm": before["sampling_px_per_mm"],
            "notice": "Motion in native pixels of the named source faces between the chosen draft and this preview."}
    if view_set == "impact":
        result.update(status="impact_view", images=[])
        return _impact_response(prepared, config, prepared["baseline"]["portrait"], cache["portrait"],
                                result, registration, deadline_ns)
    if view_set == "visible_change":
        return _visible_change(prepared, config, cache, result, registration, deadline_ns)
    return result


def _archive_context(spec, source, obj, mesh, current_file):
    config = validate(spec["visual"])
    _, appearance, signal = context(source, obj, mesh.geometry())
    native = archive_identity(source, mesh)
    before_file = Path(spec["review_file"]["path"])
    paths = {"before": before_file, "preview": current_file}
    pins = {name: _file_pin(path) for name, path in paths.items()}
    if (pins["before"]["sha256"] != spec["review_file"]["sha256"]
            or pins["preview"]["sha256"] != spec["expected_input_sha256"]):
        raise ValueError("local_refine_visual_saved_review_file_changed")
    identity = _stamp([pins, _stamp(config), signal, native])
    return config, appearance, signal, native, paths, pins, identity


def archive_receipt(spec, prepared, source, obj, mesh, current_file):
    _, _, _, _, _, pins, identity = _archive_context(spec, source, obj, mesh, current_file)
    if prepared["identity"] != identity or prepared["session_id"] != spec["session_id"]:
        raise ValueError("local_refine_visual_saved_review_state_changed")
    return {"status": "saved_draft_identity_verified", "read_only": True,
            "scope_ref": prepared["scope"], "before_sha256": pins["before"]["sha256"],
            "preview_sha256": pins["preview"]["sha256"], "evaluated_geometry_sha256": mesh.geometry()}


def archive_view(spec, state, source, obj, mesh, current_file):
    """Compare two pinned, saved states without applying edits to the live copy."""
    began = perf_counter_ns()
    config, appearance, signal, native, paths, pins, identity = _archive_context(
        spec, source, obj, mesh, current_file)
    prepared = state.get("archive_visual")
    if prepared is None:
        prepared = {"scope": "saved-review:" + uuid4().hex, "signature": _camera_signature(config),
                    "session_id": spec["session_id"],
                    "identity": identity, "root": _visual_root(spec["output_root"]), "viewed": False,
                    "baseline": {}, "preview": {}}
        state["archive_visual"] = prepared
    elif prepared["identity"] != identity or prepared["session_id"] != spec["session_id"]:
        raise ValueError("local_refine_visual_saved_review_state_changed")
    initial = not prepared["viewed"]
    view_set = _resolved_view_set(config, spec.get("view_set"), initial)
    roles = _capture_roles(view_set)
    workers = {}
    for name, key in (("before", "baseline"), ("preview", "preview")):
        cache = prepared[key]
        missing = tuple(role for role in roles if role not in cache)
        if not missing:
            continue
        folder = prepared["root"] / uuid4().hex
        folder.mkdir()
        wanted = mesh.geometry() if name == "preview" else prepared.get("base_geometry")
        facts, worker = _independent_render(config, paths[name], pins[name], obj.name, wanted, appearance,
                                            folder, missing, spec["deadline_ns"], native_identity=native)
        cache.update(facts["frames"])
        workers[name] = {**worker, "new_roles": list(missing)}
        if name == "before":
            prepared["base_geometry"] = facts["geometry_sha256"]
            prepared["baseline_signal"] = _stamp([appearance, prepared["base_geometry"]])
    result = _response(prepared, config, prepared["preview"], roles, spec["preview_ref"], view_set,
                       initial, appearance, mesh.geometry(), signal, spec["registration"], spec["deadline_ns"])
    basis_renders = len(workers.get("before", {}).get("new_roles", []))
    preview_renders = len(workers.get("preview", {}).get("new_roles", []))
    result["work"] = {"baseline_renders_this_request": basis_renders,
                      "preview_renders_this_request": preview_renders,
                      "image_reuses": 2 * len(roles) - basis_renders - preview_renders,
                      "wall_ns": perf_counter_ns() - began, "workers": workers}
    result["saved_state"] = {"before_sha256": pins["before"]["sha256"],
                             "preview_sha256": pins["preview"]["sha256"], "review_only": True}
    prepared["viewed"] = True
    return result


if __name__ == "__main__":
    import sys
    _worker(sys.argv[sys.argv.index("--") + 1])
