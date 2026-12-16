"""Own just the new colour layer and preserve the original material/image datablocks."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from uuid import uuid4
import zlib

import bpy
import numpy as np

from . import local_refine_appearance_surface as source
from . import local_refine_native as native
from .local_refine_appearance_surface import require


TOGGLE = "Human Eye - Local Colour"


def _write_png(path, pixels):
    height, width, _ = pixels.shape

    def chunk(name, value):
        return struct.pack(">I", len(value)) + name + value + struct.pack(">I", zlib.crc32(name + value))

    data = b"".join(b"\x00" + row.tobytes() for row in pixels[::-1])
    with path.open("xb") as stream:
        stream.write(b"\x89PNG\r\n\x1a\n")
        stream.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)))
        stream.write(chunk(b"sRGB", b"\x00"))
        stream.write(chunk(b"IDAT", zlib.compress(data)))
        stream.write(chunk(b"IEND", b""))


def _material_rows(obj):
    return source.column(obj.data.polygons, "material_index", 1, np.int32).ravel()


def _digest(array):
    return sha256(array.tobytes()).hexdigest()


def _layer_detail(obj, bound):
    require(bound["slot"] < len(obj.material_slots), "owned_material_slot_missing")
    material = obj.material_slots[bound["slot"]].material
    require(material and material.name == bound["layer"] and material.node_tree,
            "owned_material_changed")
    tree = material.node_tree
    mode = bound.get("texel_interpolation", "Closest")
    original_material = obj.material_slots[bound["old_slot"]].material
    _, original_node, _ = source.route(original_material, bound["uv_map"])
    require(original_node.interpolation == mode, "original_texture_sampler_changed")
    switch = tree.nodes.get(TOGGLE)
    require(switch and switch.type == "MIX_RGB" and switch.blend_type == "MIX" and not switch.mute
            and not switch.inputs[0].is_linked and len(switch.outputs[0].links) == 1,
            "editable_mix_switch_unverified")
    link, = switch.outputs[0].links
    require(link.is_valid and not link.is_muted and link.to_socket.name == "Base Color"
            and link.to_node.type == "BSDF_PRINCIPLED", "editable_switch_not_connected_to_base_colour")
    images = []
    uv_origin = []
    for socket in list(switch.inputs)[1:3]:
        require(len(socket.links) == 1, "editable_switch_input_missing")
        tex_link, = socket.links
        node = tex_link.from_node
        require(node.type == "TEX_IMAGE" and node.image and not node.mute and tex_link.is_valid
                and not tex_link.is_muted and tex_link.from_socket.name == "Color"
                and node.interpolation == mode and node.extension == "CLIP" and node.projection == "FLAT"
                and (mode != "Linear" or node.image.alpha_mode == "STRAIGHT")
                and len(node.inputs["Vector"].links) == 1, "editable_switch_texture_route_changed")
        uv_link, = node.inputs["Vector"].links
        require(uv_link.from_node.type == "UVMAP" and uv_link.from_node.uv_map == bound["uv_map"]
                and not uv_link.from_node.from_instancer and not uv_link.from_node.mute
                and uv_link.is_valid and not uv_link.is_muted, "editable_switch_uv_changed")
        uv_origin.append(uv_link.from_node)
        images.append(node.image)
    require(uv_origin[0] == uv_origin[1] and images[0] == original_node.image and images[0].name == bound["original_tex"]
            and images[1].name == bound["new_tex"] and source.packed_sha(images[0]) == bound["initial_image_sha256"]
            and source.packed_sha(images[1]) == bound["new_image_sha256"], "owned_texture_bytes_changed")
    return material, switch, images


def install(registration, obj, measured, folder):
    rows = measured["materials"]
    face_ids = measured["faces"]
    old_slot = registration["material_slot"]
    slot = len(obj.material_slots)
    original_material = obj.material_slots[old_slot].material
    after = folder / "corrected-colour.png"
    _write_png(after, measured["after"])
    image = bpy.data.images.load(str(after), check_existing=False)
    material = None
    attached = False
    try:
        image.pack()
        require(np.array_equal(source.pixels(image), measured["after"]), "private_corrected_png_roundtrip_mismatch")
        material = original_material.copy()
        material.name = TOGGLE
        shader, old_texture, uv = source.route(material, registration["uv_map"])
        require(old_texture.image.name == measured["original_tex"] and material.node_tree.nodes.get(TOGGLE) is None
                and old_texture.interpolation == measured["texel_interpolation"],
                "clone_input_not_registered")
        nodes, links = material.node_tree.nodes, material.node_tree.links
        new_texture = nodes.new("ShaderNodeTexImage")
        new_texture.label = "Packed restored colour"
        new_texture.image = image
        new_texture.interpolation, new_texture.extension, new_texture.projection = old_texture.interpolation, "CLIP", "FLAT"
        switch = nodes.new("ShaderNodeMixRGB")
        switch.name = TOGGLE
        switch.label = "Local Colour | 0 original / 1 restored"
        switch.inputs[0].default_value = 1.
        links.new(uv.outputs["UV"], new_texture.inputs["Vector"])
        links.new(old_texture.outputs["Color"], switch.inputs[1])
        links.new(new_texture.outputs["Color"], switch.inputs[2])
        links.new(switch.outputs[0], shader.inputs["Base Color"])
        obj.data.materials.append(material)
        attached = True
        for face in face_ids:
            obj.data.polygons[face].material_index = slot
        obj.data.update()
        bpy.context.view_layer.update()
        expected = rows.copy()
        expected[face_ids] = slot
        return {"layer": material.name, "old_slot": old_slot, "slot": slot, "faces": face_ids,
                "texel_interpolation": old_texture.interpolation,
                "uv_map": registration["uv_map"], "original_tex": old_texture.image.name, "new_tex": image.name,
                "initial_image_sha256": source.packed_sha(old_texture.image), "new_image_sha256": source.packed_sha(image),
                "original_materials_sha256": _digest(rows), "layer_materials_sha256": _digest(expected),
                "geometry": measured["geometry"], "shape_keys": measured["keys"], "patch_file": str(after)}
    except BaseException:
        if attached:
            for face in face_ids:
                obj.data.polygons[face].material_index = old_slot
            obj.data.materials.pop(index=slot)
        if material is not None and material.users == 0:
            bpy.data.materials.remove(material)
        if image.users == 0:
            bpy.data.images.remove(image)
        bpy.context.view_layer.update()
        raise


def check_installed(obj, measured, bound, current):
    _, switch, images = _layer_detail(obj, bound)
    require(switch.inputs[0].default_value == 1. and _digest(current["materials"]) == bound["layer_materials_sha256"]
            and current["protected"] == measured["geometry"] and current["shape_keys"] == measured["keys"]
            and np.array_equal(source.pixels(images[0]), measured["before"])
            and np.array_equal(source.pixels(images[1]), measured["after"]),
            "geometry_normal_texture_or_material_protection_failed")


def remove(obj, bound):
    material, _, images = _layer_detail(obj, bound)
    rows = _material_rows(obj)
    slot = bound["slot"]
    require(obj.data.users == 1 and len(obj.material_slots) == slot + 1 and material.users == 1
            and images[1].users == 1 and np.flatnonzero(rows == slot).tolist() == bound["faces"],
            "cannot_remove_layer_without_affecting_external_edits")
    for face in bound["faces"]:
        obj.data.polygons[face].material_index = bound["old_slot"]
    obj.data.materials.pop(index=slot)
    bpy.data.materials.remove(material)
    bpy.data.images.remove(images[1])
    obj.data.update()
    bpy.context.view_layer.update()


def commit(spec, store, obj, draft, current, root, original, path, receipt):
    stage = root / ("." + uuid4().hex + ".blend")
    stage_receipt = stage.with_suffix(".json")
    identity = native.result_identity(spec)
    try:
        native.guard_deadline(spec)
        native.save_staged_blend(stage, original)
        bound = {key: value for key, value in draft["bound"].items() if key != "patch_file"}
        result = {"status": "saved", "preview_ref": draft["ref"], "review_ref": draft["review"],
                  "colour_photos": {
                      "registration": native.fingerprint([spec[k] for k in (
                          "session_id", "expected_input_sha256", "skin_appearance", "visual")]),
                      "baseline": draft["source"]["state"], "active": draft["identity"],
                      "review_sha256": [draft[state][view]["sha256"] for view in ("front", "target_angle")
                                        for state in ("before", "after")]},
                  "operation_id": spec["operation_id"], "layer": bound["layer"], "object": obj.name,
                  "saved_host_pid": os.getpid(), "path": str(path), "saved_sha256": native.file_hash(stage),
                  "bytes": stage.stat().st_size, "reopen": "verification_pending",
                  "base_geometry_sha256": current["geometry_sha"], "evaluated_geometry_sha256": current["geometry_sha"],
                  "shape_key_coordinate_sha256": current["shape_keys"], "colour_delivery": bound,
                  "changed_texels": draft["source"]["texel_count"], "image_dependencies": "both images packed",
                  "toggle": {"material": bound["layer"], "node": TOGGLE, "input": "Fac", "original": 0, "restored": 1},
                  "next_requests": {"verify_saved": {"op": "verify_delivery", "session_id": spec["session_id"],
                                                      "operation_id": spec["operation_id"]}}}
        with stage_receipt.open("x", encoding="utf8") as handle:
            json.dump({"identity": identity, "result": result}, handle, allow_nan=False, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        native.guard_deadline(spec)
        os.link(stage, path)
        try:
            os.link(stage_receipt, receipt)
        except OSError:
            if path.samefile(stage):
                path.unlink()
            raise
        store["commits"][spec["operation_id"]] = (identity, result)
        store.update(active=None, assessment=None)
        return result
    finally:
        stage.unlink(missing_ok=True)
        stage_receipt.unlink(missing_ok=True)


def inspect(request, obj, file):
    """Reopen and independently exercise the editable, packed colour switch."""
    bound = request["colour"]
    current = source.surface(obj, bound["uv_map"])
    material, switch, images = _layer_detail(obj, bound)
    on = switch.inputs[0].default_value
    original_rows = current["materials"].copy()
    original_rows[bound["faces"]] = bound["old_slot"]
    pointers_exact = (material.name == request["layer"]
                      and np.flatnonzero(current["materials"] == bound["slot"]).tolist() == bound["faces"]
                      and _digest(original_rows) == bound["original_materials_sha256"]
                      and _digest(current["materials"]) == bound["layer_materials_sha256"])
    _, original_node, _ = source.route(obj.material_slots[bound["old_slot"]].material, bound["uv_map"])
    original, restored = None, None
    try:
        switch.inputs[0].default_value = 0.
        _, read_off, dependencies = _layer_detail(obj, bound)
        if read_off.inputs[0].default_value == 0. and dependencies[0] == original_node.image:
            original = source.packed_sha(dependencies[0])
    finally:
        switch.inputs[0].default_value = on
    _, read_on, dependencies = _layer_detail(obj, bound)
    if read_on.inputs[0].default_value == 1.:
        restored = source.packed_sha(dependencies[1])
    scene = bpy.context.scene
    checks = {"independent_blender_process": os.getpid() != request["saved_host_pid"],
              "same_registered_pose": [scene.frame_current, scene.frame_subframe] == request["frame"]
              and scene.unit_settings.scale_length == request["units_m"],
              "same_editable_mesh_and_keys": current["protected"] == bound["geometry"]
              and current["shape_keys"] == bound["shape_keys"] and not obj.modifiers,
              "same_selected_material_and_images": all(images[i] == dependencies[i] for i in range(2)) and on == 1.,
              "only_permitted_material_assignments": pointers_exact,
              "paint_off_reads_original_image": original == bound["initial_image_sha256"],
              "paint_restored_exact": restored == bound["new_image_sha256"]}
    return {"object": obj.name, "layer": request["layer"], "path": str(file), "pid": os.getpid(),
            "texel_interpolation": original_node.interpolation,
            "checks": checks, "texture_hash_by_switch": {"0": original, "1": restored}}
