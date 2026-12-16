"""Verify the entire current document and measure one exact two-view surface point."""

import hashlib
import json
from pathlib import Path

import numpy as np


RAY_TOLERANCE_MM = 0.008
MIN_FACING = 0.15


class Unknown(ValueError):
    """The live document or the requested point could not be established."""


def _require(ok, reason):
    if not ok:
        raise Unknown(reason)


def _pin(array):
    a = np.ascontiguousarray(array)
    return dict(shape=list(a.shape), dtype=a.dtype.str, sha256=hashlib.sha256(a.tobytes()).hexdigest())


def _digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    return hashlib.sha256(raw).hexdigest()


def _ray(world, triangles, view, clip, units, *, pixel=None, target=None):
    """Independent of Blender's float ray, check all projected triangles in double precision."""
    transform = np.asarray(view["world_camera"], dtype=np.float64)
    rotation = transform[:3, :3]
    _require(np.allclose(rotation.T @ rotation, np.eye(3), rtol=0, atol=2e-7)
             and np.linalg.det(rotation) > 0, "camera_is_not_rigid")
    center = transform[:3, 3]
    width = view["full_resolution"][0]
    step = view["scale"] / width
    inverse = np.linalg.inv(rotation)
    if target is not None:
        x, y, _ = inverse @ (target - center)
        pixel = [float(width / 2 + x / step), float(width / 2 - y / step)]
    _require(all(0 <= value < width for value in pixel), "out_of_view")
    x, y = (np.asarray(pixel) - width / 2) * step
    origin = center + rotation[:, 0] * x - rotation[:, 1] * y
    forward = -rotation[:, 2]
    forward /= np.linalg.norm(forward)
    # In camera space every orthographic ray has constant x and y. Include closed
    # triangle boundaries so that shared edges cannot pick an arbitrary side.
    uv = ((world - origin) @ inverse[:2].T)[triangles]
    p, q, r = uv.transpose(1, 0, 2)
    def area(a, b):
        return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]

    determinant = area(q - p, r - p)
    possible = (uv.min(axis=1) <= 0).all(axis=1) & (uv.max(axis=1) >= 0).all(axis=1)
    _require(not (possible & (np.abs(determinant) <= 1e-18)).any(), "unresolved_projected_edge")
    ids = np.flatnonzero(possible)
    weights = np.column_stack((area(q[ids], r[ids]), area(r[ids], p[ids]), area(p[ids], q[ids])))
    weights /= determinant[ids, None]
    inside = (weights >= -1e-10).all(axis=1)
    ids, weights = ids[inside], weights[inside]
    points = (world[triangles[ids]] * weights[:, :, None]).sum(axis=1)
    depths = (points - origin) @ forward
    valid = np.flatnonzero((depths >= clip[0]) & (depths <= clip[1]))
    _require(len(valid), "no_first_surface")
    i = valid[depths[valid].argmin()]
    first = int(ids[i])
    _require(np.count_nonzero((depths[valid] - depths[i]) * units * 1000 <= RAY_TOLERANCE_MM) == 1
             and weights[i].min() > 1e-10, "ambiguous_first_surface")
    a, b, c = world[triangles[first]]
    normal = np.cross(b - a, c - a)
    _require(-normal @ forward > MIN_FACING * np.linalg.norm(normal), "grazing_or_back_facing")
    proof = dict(pixel=pixel, triangle=first, barycentric=weights[i].tolist(),
                 depth_m=float(depths[i] * units))
    return origin, forward, points[i], proof


def _camera(cam, graph):
    current = cam.evaluated_get(graph)
    lens = current.data
    return dict(name=cam.name, world_camera=[list(row) for row in current.matrix_world],
                projection=lens.type, scale=lens.ortho_scale, shift=[lens.shift_x, lens.shift_y],
                clip=[lens.clip_start, lens.clip_end], dof=lens.dof.use_dof, sensor_fit=lens.sensor_fit)


def _scene(spec, host):
    from . import local_refine_native as native
    from . import local_refine_visual as visual

    cfg = spec["current_reference"]
    bpy = host.bpy
    # A normal open of the same file can replace Blender's underlying scene
    # and layer IDs. Refresh the resident host before binding this generation.
    graph = host._depsgraph()
    data, scene, layer = bpy.data, bpy.context.scene, bpy.context.view_layer
    path = Path(spec["armed_input"])
    _require(data.is_saved and not data.is_dirty and Path(data.filepath).resolve(strict=True) == path
             and path.stat().st_size <= 64000000 and native.file_hash(path) == spec["expected_input_sha256"],
             "document_changed")
    _require(not data.libraries and host.scene == scene and host.view_layer == layer
             and [scene.frame_current, scene.frame_subframe] == cfg["frame"]
             and scene.unit_settings.scale_length == cfg["units_m"] and len(scene.objects) <= 128,
             "scene_changed")
    obj = scene.objects.get(cfg["object_name"])
    _require(obj is not None and obj.type == "MESH" and all(
        other == obj or other.type in ("CAMERA", "LIGHT", "EMPTY") for other in scene.objects),
        "scene_membership_changed")
    identity = host._identity_metadata([obj])
    _require(identity and obj.data.session_uid and obj.mode == "OBJECT" and obj.visible_get(view_layer=layer)
             and not obj.hide_render and not any(c.hide_render for c in obj.users_collection)
             and not any((obj.modifiers, obj.parent, obj.constraints, obj.animation_data,
                          obj.data.shape_keys, obj.is_instancer)), "unsupported_evaluation")
    _require(not any(i.is_instance for i in graph.object_instances), "unexpected_instance")
    render, shading = scene.render, scene.display.shading
    resolution = [render.resolution_x, render.resolution_y]
    nodes = getattr(scene, "compositing_node_group", None)
    editor = scene.sequence_editor
    _require(render.engine == "BLENDER_WORKBENCH" and resolution == cfg["views"]["front"]["full_resolution"]
             and [v.name for v in scene.view_layers if v.use] == [layer.name]
             and not any((render.use_border, render.use_crop_to_border, render.use_multiview, render.use_freestyle,
                          render.use_stamp, render.film_transparent, shading.show_xray, shading.show_backface_culling,
                          render.pixel_aspect_x != 1, render.pixel_aspect_y != 1, render.resolution_percentage != 100,
                          layer.material_override, render.use_compositing and nodes and len(nodes.nodes),
                          render.use_sequencer and editor and len(editor.strips_all))), "display_changed")
    cameras = [_camera(camera, graph) for camera in scene.objects if camera.type == "CAMERA"]
    clips = {}
    for role, view in cfg["views"].items():
        matching = [c for c in cameras if c["world_camera"] == view["world_camera"]
                    and c["projection"] == "ORTHO" and c["scale"] == view["scale"]
                    and c["shift"] == [0, 0] and not c["dof"] and c["sensor_fit"] == "AUTO"]
        _require(len(matching) == 1 and (role != "front" or scene.camera and scene.camera.name == matching[0]["name"]),
                 "view_camera_changed")
        clips[role] = matching[0]["clip"]
    base = obj.data
    _require(3 <= len(base.vertices) <= 16384 and 0 < len(base.polygons) <= 32768
             and len(base.loops) <= 98304 and len(base.edges) <= 98304 and len(obj.material_slots) <= 64,
             "geometry_budget")
    mesh = native.mesh_read(obj)
    _require(0 < len(mesh.faces) <= 32768 and mesh.geometry() == cfg["geometry_sha256"], "geometry_changed")
    meshes, appearance, _ = visual.context(scene, obj, cfg["geometry_sha256"])
    _require(meshes == [obj] and appearance == cfg["appearance_sha256"], "appearance_changed")
    current = obj.evaluated_get(graph).data
    slots = native.coordinates(current.loop_triangles, "material_index", 1, np.int32)
    edges = native.coordinates(current.edges, "vertices", 2, np.int32)
    _require(all(slot.material for slot in obj.material_slots)
             and max(cfg["skin_material_slots"]) < len(obj.material_slots), "material_changed")
    materials = [dict(name=s.material.name, rgba=list(s.material.diffuse_color), cull=s.material.use_backface_culling)
                 for s in obj.material_slots]
    display = host._display_snapshot([obj])
    _require(display and display["status"] == "captured", "display_unverified")
    world = mesh.world
    arrays = dict(world=_pin(world), triangles=_pin(mesh.faces), triangle_loops=_pin(mesh.loops),
                  polygons=_pin(mesh.polygons), material_slots=_pin(slots))
    # Match the canonical M4 receipt, computed from this M6 read. Runtime IDs,
    # object names and local paths are never accepted from the tool caller.
    binding = dict(schema="m4.live_registration.v1", read_only=True, execution_authority=False,
                   source_bytes=path.stat().st_size, source_sha256=spec["expected_input_sha256"],
                   scene=scene.name, active_layer=layer.name, frame=cfg["frame"], units_m=cfg["units_m"],
                   object_name=obj.name, identity=identity, mesh_instance=base.session_uid, arrays=arrays,
                   edges=_pin(edges), object_matrix=mesh.matrix.tolist(), materials=materials,
                   display=display["sha256"], resolution=resolution, cameras=cameras, active_camera=scene.camera.name)
    return binding, obj, mesh, world, slots, clips, graph


def _point(scene, obj, mesh, world, slots, clips, graph, cfg, pixel):
    from mathutils import Vector

    units = cfg["units_m"]
    views = {}
    target = None
    for role in ("front", "oblique"):
        origin, direction, point, proof = _ray(world, mesh.faces, cfg["views"][role], clips[role], units,
                                               pixel=pixel, target=target)
        tri = proof["triangle"]
        _require(int(slots[tri]) in cfg["skin_material_slots"], "unregistered_first_layer")
        hit, pos, normal, face, owner, _ = scene.ray_cast(
            graph, Vector(origin), Vector(direction), distance=clips[role][1])
        error = float(np.linalg.norm(np.asarray(pos) - point) * units * 1000) if hit else None
        _require(hit and owner.original == obj and face == mesh.polygons[tri]
                 and np.asarray(normal) @ direction < -MIN_FACING and error <= RAY_TOLERANCE_MM,
                 "native_first_hit_disagrees")
        if target is not None:
            _require(tri == views["front"]["triangle"] and
                     np.linalg.norm(point - target) * units * 1000 <= RAY_TOLERANCE_MM,
                     "other_view_cannot_confirm_same_point")
        else:
            target = point
        views[role] = dict(proof, native_hit_error_mm=error)
    front = views["front"]
    tri = front["triangle"]
    return dict(status="observed", triangle=tri, polygon=int(mesh.polygons[tri]),
                ordered_vertices=mesh.faces[tri].tolist(), loop_indices=mesh.loops[tri].tolist(),
                material_slot=int(slots[tri]), barycentric=front["barycentric"],
                world_m=(target * units).tolist(), **views)


def dispatch(spec, host):
    from . import local_refine_native as native

    native.guard_deadline(spec)
    try:
        binding, obj, mesh, world, slots, clips, graph = _scene(spec, host)
        cfg, pixel = spec["current_reference"], spec["pixel"]
        result = {"status": "photo_ready"}
        if pixel is not None:
            try:
                result = _point(host.scene, obj, mesh, world, slots, clips, graph, cfg, pixel)
            except Unknown as exc:
                result = dict(status="unknown", reason=str(exc))
            result["pixel"] = pixel
        _require(not host.bpy.data.is_dirty and host._identity_metadata([obj]) == binding["identity"],
                 "live_document_expired")
        native.guard_deadline(spec)
        return dict(result, binding_sha256=_digest(binding), source_sha256=binding["source_sha256"],
                    geometry_sha256=cfg["geometry_sha256"], units_m=cfg["units_m"], frame=cfg["frame"])
    except Unknown as exc:
        return dict(status="unknown", reason=str(exc))
    except (OSError, ValueError, RuntimeError, KeyError, AttributeError, ReferenceError, ArithmeticError):
        return dict(status="unknown", reason="current_scene_unverified")
