"""Capture native Blender mesh facts for fixture freezing and independent reopen."""

from __future__ import annotations

import hashlib
import json

import bpy
import numpy as np


def write_json(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def array_hash(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def matrix_rows(m):
    return [list(row) for row in m]


def native_arrays(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    world = np.array([obj.matrix_world @ v.co for v in mesh.vertices], dtype=np.float64)
    local = np.array([v.co[:] for v in mesh.vertices], dtype=np.float32)
    loops = np.array([l.vertex_index for l in mesh.loops], dtype=np.int32)
    polys = np.array([(p.loop_start, p.loop_total, p.material_index) for p in mesh.polygons], dtype=np.int32)
    triangles = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype=np.int32)
    polygon_ids = np.array([t.polygon_index for t in mesh.loop_triangles], dtype=np.int32)
    edges = np.array([e.vertices[:] for e in mesh.edges], dtype=np.int32)
    return dict(local=local, world=world, triangles=triangles, polygon_ids=polygon_ids,
                edges=edges, loops=loops, polys=polys)


def camera_facts(scene):
    dg = bpy.context.evaluated_depsgraph_get()
    camera = scene.camera
    render = scene.render
    width, height = render.resolution_x, render.resolution_y
    return dict(name=camera.name, type=camera.data.type,
                resolution=[width, height], percent=render.resolution_percentage,
                scale=camera.data.ortho_scale, aspect=[render.pixel_aspect_x, render.pixel_aspect_y],
                clip=[camera.data.clip_start, camera.data.clip_end],
                matrix_world=matrix_rows(camera.matrix_world),
                matrix_clip=matrix_rows(camera.calc_matrix_camera(dg, x=width, y=height,
                    scale_x=render.pixel_aspect_x, scale_y=render.pixel_aspect_y)),
                engine=render.engine, samples=scene.eevee.taa_render_samples,
                film_transparent=render.film_transparent, mode=render.image_settings.color_mode,
                frame=scene.frame_current, subframe=scene.frame_subframe)


def object_facts(obj):
    data = dict(name=obj.name, type=obj.type, matrix=matrix_rows(obj.matrix_world),
        hide_viewport=obj.hide_viewport, hide_render=obj.hide_render, hidden_in_layer=obj.hide_get())
    if obj.type != "MESH":
        return data
    arrays = native_arrays(obj)
    data.update(vertices=len(arrays["local"]), triangles=len(arrays["triangles"]),
        polygons=len(arrays["polys"]), array_hashes={key: array_hash(v) for key,v in arrays.items()},
        materials=[slot.material.name if slot.material else None for slot in obj.material_slots],
        uvs={uv.name: array_hash(np.array([v.uv[:] for v in uv.data], dtype=np.float32)) for uv in obj.data.uv_layers},
        library=obj.library.filepath if obj.library else None,
        modifiers=[m.type for m in obj.modifiers], has_shape_keys=obj.data.shape_keys is not None)
    return data


def capture_native(path, body_name):
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    body = scene.objects[body_name]
    arrays = native_arrays(body)
    evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    try:
        evaluated.calc_loop_triangles()
        coords = np.array([v.co[:] for v in evaluated.vertices], dtype=np.float32)
        tri = np.array([t.vertices[:] for t in evaluated.loop_triangles], dtype=np.int32)
        source = np.array([t.polygon_index for t in evaluated.loop_triangles], dtype=np.int32)
        assert np.array_equal(coords, arrays["local"])
        assert np.array_equal(tri, arrays["triangles"])
        assert np.array_equal(source, arrays["polygon_ids"])
    finally:
        body.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
    if (len(arrays["local"]), len(arrays["triangles"])) != (27304, 53264):
        raise ValueError("Native source rows differ from the fixed asset")
    with path.with_suffix(".npz").open("xb") as stream:
        np.savez_compressed(stream, **arrays)
    value = dict(file=bpy.data.filepath, scene=scene.name, body=body.name, native_evaluated_exact=True,
        camera=camera_facts(scene), objects=[object_facts(o) for o in scene.objects],
        images=[{"name": i.name, "packed": i.packed_file is not None, "size": list(i.size)}
                for i in bpy.data.images if i.source == "FILE"])
    write_json(path.with_suffix(".json"), value)
    return value
