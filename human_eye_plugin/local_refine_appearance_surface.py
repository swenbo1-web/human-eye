"""Native material and geometric evidence used by the local colour editor."""
from hashlib import sha256
from pathlib import Path
from struct import unpack
from zipfile import ZipFile

import bpy
from mathutils import Vector
import numpy as np

from . import local_refine_native as native
from . import local_refine_occlusion as occlusion
from . import local_refine_shading_native as shading
from . import local_refine_visual as visual
from .local_refine_coarse_eye_native import Camera


# Limits belong only to the registered colour editor. The existing
# evaluated-scene budget separately includes other objects and blockers.
MAX_COLOUR_FACES = 300_000
MAX_COLOUR_EDGE = 4096
MAX_ATLAS_BYTES = 32 * 1024 * 1024


def require(condition, reason):
    native.require(condition, "local_refine_colour_" + reason)


def source_file(pin):
    path = Path(pin["path"])
    require(path.resolve(strict=True) == path and native.file_hash(path) == pin["sha256"], "source_file_changed")
    return path


def column(collection, member, width, dtype):
    values = np.empty(len(collection) * width, dtype=dtype)
    collection.foreach_get(member, values)
    return values.reshape(-1, width)


def light_numbers(scene):
    world = list(scene.world.color) if scene.world else [0., 0., 0.]
    for obj in sorted(scene.objects, key=lambda row: row.name_full):
        if obj.type == "LIGHT":
            world.extend((float(obj.hide_render), obj.data.energy, *obj.data.color))
            world.extend(value for row in obj.matrix_world for value in row)
    return np.array(world, dtype=np.float64)


def light_state(scene):
    world = scene.world
    return native.fingerprint([
        light_numbers(scene).tolist(),
        None if world is None else [world.name, visual._properties(world), visual._node_tree(world.node_tree)],
        [[obj.name, obj.hide_get(), obj.hide_render, visual._properties(obj.data),
          visual._node_tree(obj.data.node_tree)] for obj in sorted(scene.objects, key=lambda item: item.name_full)
         if obj.type == "LIGHT"],
        visual._properties(scene.view_settings),
    ])


def surface(obj, uv_name):
    mesh = obj.data
    require(len(mesh.polygons) <= MAX_COLOUR_FACES and len(mesh.loops) == 3 * len(mesh.polygons),
            "active_uv_or_native_triangle_layout_unverified")
    state = shading.snapshot(obj)
    uv_map = mesh.uv_layers.get(uv_name)
    loops = state["triangle_loops"]
    require(uv_map is not None and mesh.uv_layers.active == uv_map and uv_map.active_render
            and len(mesh.polygons) == len(state["triangles"])
            and np.array_equal(state["polygon_map"], np.arange(len(mesh.polygons))),
            "active_uv_or_native_triangle_layout_unverified")
    uv = column(uv_map.uv, "vector", 2, np.float32)
    require(np.all(np.isfinite(uv)) and np.all((uv >= 0.) & (uv <= 1.)), "uv_outside_single_image")
    world = np.array(obj.matrix_world, dtype=np.float64)
    return {"points": state["points"], "faces": state["triangles"], "loops": loops, "normals": state["normals"],
            "materials": column(mesh.polygons, "material_index", 1, np.int32).ravel(), "uv": uv,
            "world": world, "lighting": light_numbers(bpy.context.scene),
            "world_points": state["points"] @ world[:3, :3].T + world[:3, 3],
            "protected": {**{key: shading._stamp(state[key]) for key in ("points", "raw", "base_raw", "normals",
                                                                         "triangles", "triangle_loops")},
                          "active_uv": shading._stamp(uv)},
            "shape_keys": state["shape_key_sha256"], "geometry_sha": native.mesh_read(obj).geometry()}


def read_state(pin, current):
    path = source_file(pin)
    required = ("points", "faces", "uv", "normals", "materials", "world", "lighting")
    require(path.stat().st_size <= 16 * 1024 * 1024, "native_archive_too_large")
    # Bound decompression as well as the existing compressed-file limit.
    with ZipFile(path) as archive:
        members = archive.infolist()
        require(sum(m.file_size for m in members) <= 64 * 1024 * 1024
                and len({m.filename for m in members}) == len(members), "native_archive_layout_unverified")
    with np.load(path, allow_pickle=False) as rows:
        require(set(required) <= set(rows.files), "native_archive_fields_unverified")
        # Registrations predating sampler-aware inspection supported only Closest.
        # A new filter needs an explicit pin on both the subject and its reference.
        mode = rows["texel_interpolation"] if "texel_interpolation" in rows.files else np.array("Closest")
        require(mode.shape == () and mode.dtype.kind == "U" and mode.item() == current["texel_interpolation"],
                "registered_sampler_mismatch")
        archived = {key: rows[key] for key in required}
    for key, expected in archived.items():
        if key == "materials" and expected.shape == (len(current[key]), 1):
            archived[key] = expected.ravel()
            expected = archived[key]
        require(expected.dtype.kind in "fiu" and np.isfinite(expected).all()
                and (key == "lighting" or expected.shape == current[key].shape),
                "native_archive_field_layout_mismatch")
    return archived


def exact_source(current, archived):
    return all(np.array_equal(current[key], part) for key, part in archived.items())


def route(material, uv_name):
    require(material is not None and material.library is None and material.animation_data is None
            and material.use_nodes and material.node_tree is not None and material.node_tree.animation_data is None,
            "material_graph_unverified")
    tree = material.node_tree
    outputs = [node for node in tree.nodes if node.type == "OUTPUT_MATERIAL" and node.is_active_output]

    def incoming(socket, kind, port):
        link, = socket.links
        node = link.from_node
        require(node.type == kind and link.is_valid and not link.is_muted and not node.mute
                and link.from_socket.identifier == port, "material_connected_input_unverified")
        return node

    require(len(outputs) == 1 and not outputs[0].inputs["Displacement"].is_linked
            and not outputs[0].inputs["Volume"].is_linked, "material_output_unverified")
    require(len(outputs[0].inputs["Surface"].links) == 1, "material_surface_unverified")
    shader = incoming(outputs[0].inputs["Surface"], "BSDF_PRINCIPLED", "BSDF")
    require([socket.name for socket in shader.inputs if socket.is_linked] == ["Base Color"]
            and shader.inputs["Alpha"].default_value == 1, "material_base_colour_path_not_direct")
    texture = incoming(shader.inputs["Base Color"], "TEX_IMAGE", "Color")
    require(texture.interpolation in {"Closest", "Linear"} and texture.extension == "CLIP" and texture.projection == "FLAT"
            and len(texture.inputs["Vector"].links) == 1, "sampler_footprint_unverified")
    uv_node = incoming(texture.inputs["Vector"], "UVMAP", "UV")
    require(uv_node.uv_map == uv_name and not uv_node.from_instancer and texture.image is not None,
            "connected_uv_map_unverified")
    if texture.interpolation == "Linear":
        # The measured single-level filter is specific to this Cycles CPU route.
        scene = bpy.context.scene
        require(bpy.app.version[:2] == (5, 2) and scene.render.engine == "CYCLES"
                and scene.cycles.device == "CPU" and not scene.cycles.shading_system
                and not scene.render.use_simplify and not scene.render.use_motion_blur
                and texture.image.alpha_mode == "STRAIGHT", "linear_filter_support_unverified")
    return shader, texture, uv_node


def packed_sha(image):
    require(image.source == "FILE" and len(image.packed_files) == 1 and not image.is_dirty
            and not image.is_float and image.colorspace_settings.name == "sRGB", "image_is_not_packed_srgb_still")
    packed = image.packed_files[0].packed_file
    require(packed.size <= MAX_ATLAS_BYTES, "registered_texture_too_large")
    return sha256(packed.data).hexdigest()


def pixels(image):
    width, height = image.size[:]
    require(16 <= width <= MAX_COLOUR_EDGE and 16 <= height <= MAX_COLOUR_EDGE and image.channels == 4
            and not image.is_float and image.colorspace_settings.name == "sRGB", "image_pixel_format_unverified")
    data = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(data)
    require(np.isfinite(data).all() and np.all((0 <= data) & (data <= 1)), "image_pixel_values_unverified")
    np.multiply(data, 255, out=data)
    np.rint(data, out=data)
    return data.reshape(height, width, 4).astype(np.uint8)


def archived_pixels(pin):
    path = source_file(pin)
    require(path.stat().st_size <= MAX_ATLAS_BYTES, "registered_texture_too_large")
    with path.open("rb") as stream:
        header = stream.read(24)
    require(len(header) == 24 and header[:16] == b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR",
            "registered_texture_header_unverified")
    dimensions = unpack(">II", header[16:])
    require(all(16 <= side <= MAX_COLOUR_EDGE for side in dimensions), "image_pixel_format_unverified")
    # Temporary decoding uses Blender's actual byte-backed sRGB image path.
    loaded = bpy.data.images.load(str(path), check_existing=False)
    try:
        require(tuple(loaded.size) == dimensions, "registered_texture_decode_size_changed")
        return pixels(loaded)
    finally:
        bpy.data.images.remove(loaded)


def cameras(registration):
    result = {}
    for role, record in registration["photos"].items():
        camera = Camera(record["camera"])
        basis = np.array([camera.right, camera.up, camera.back])
        require(np.max(np.abs(basis @ basis.T - np.eye(3))) <= 1e-5 and np.linalg.det(basis) > 0.,
                "camera_not_orthographic_orthonormal")
        result[role] = camera
    return result


def at_pixel(scene, graph, cam, xy, obj, current, slot):
    hit, point, normal, face, owner, _ = cam.ray(scene, graph, xy)
    if not hit:
        return {"status": "miss"}
    if owner.original != obj or not 0 <= face < len(current["faces"]):
        return {"status": "other_first_layer", "first_object": owner.name, "first_polygon": face}
    if current["materials"][face] != slot or np.dot(normal, cam.back) <= .1:
        return {"status": "not_registered_skin", "first_polygon": face}
    coords = current["world_points"][current["faces"][face]]
    basis = (coords[1:] - coords[0]).T
    partial = np.linalg.lstsq(basis, np.asarray(point) - coords[0], rcond=None)[0]
    bary = np.r_[1 - partial.sum(), partial]
    if bary.min() <= 1e-5:
        return {"status": "native_triangle_edge_ambiguous", "first_polygon": face}
    return {"status": "registered_skin", "source_polygon": face, "position_world": list(point),
            "barycentric": bary.tolist(), "uv": (bary @ current["uv"][current["loops"][face]]).tolist()}


def visibility(spec, obj, current, by_view, faces):
    scene = bpy.context.scene
    support = native.capture_contact()
    item = support.get("meshes", {}).get(("object", obj.name_full))
    require(item is not None and np.array_equal(item["triangles"], current["faces"])
            and np.array_equal(item["loops"], current["loops"]), "evaluated_visibility_mapping_unverified")
    patches = {}
    # At least a metre of registered finite view depth for the head-scale orthographic fixture.
    for view, cam in by_view.items():
        patches[view] = occlusion.check(
            support, ("object", obj.name_full), np.zeros(len(current["points"]), dtype=bool),
            origin=cam.position.tolist(), direction=(-cam.back).tolist(), reach=5.,
            tolerance=native.POSITION_TOLERANCE_M / scene.unit_settings.scale_length,
            metres=scene.unit_settings.scale_length, guard=lambda: native.guard_deadline(spec), prefilter=True,
            surface_rows=faces)
    return patches


def footprint(triangle, width, height, interpolation="Closest"):
    """Diagnostic face coverage only. Write permission requires exact clipped uses."""
    coords = triangle.astype(np.float64) * (width, height)
    extra = .5 if interpolation == "Linear" else 0.
    lower = np.maximum(0, np.floor(coords.min(axis=0) - extra - 1e-9).astype(int))
    upper = np.minimum((width - 1, height - 1), np.floor(coords.max(axis=0) + extra + 1e-9).astype(int))
    require(int(np.prod(upper - lower + 1)) <= 40_000, "single_face_texel_budget_unverified")
    x, y = np.meshgrid(np.arange(lower[0], upper[0] + 1), np.arange(lower[1], upper[1] + 1))
    centres = np.column_stack((x.ravel() + .5, y.ravel() + .5))
    edges = np.roll(coords, -1, axis=0) - coords
    axes = np.column_stack((edges[:, 1], -edges[:, 0]))
    require(abs(np.linalg.det(edges[:2])) > 1e-8, "degenerate_uv_face")
    projection = coords @ axes.T
    origin = centres @ axes.T
    half = (.5 + extra) * np.abs(axes).sum(axis=1)
    hit = ((origin + half >= projection.min(axis=0) - 1e-9)
           & (origin - half <= projection.max(axis=0) + 1e-9)).all(axis=1)
    return y.ravel()[hit], x.ravel()[hit]


def texels_for_owners(spec, current, faces, before, reference):
    selected = np.zeros(before.shape[:2], dtype=bool)
    owners = []
    height, width = selected.shape
    footprints = 0
    for face in faces:
        native.guard_deadline(spec)
        y, x = footprint(current["uv"][current["loops"][face]], width, height, current["texel_interpolation"])
        footprints += len(y)
        require(footprints <= 180_000, "total_texel_budget_unverified")
        different = np.any(before[y, x] != reference[y, x], axis=1)
        if different.any():
            selected[y[different], x[different]] = True
            owners.append(face)
    require(np.count_nonzero(selected) <= 12_000, "edit_texel_budget_unverified")
    return selected, owners
