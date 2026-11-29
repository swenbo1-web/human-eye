"""Private read-only measurement called in the owned Blender main thread."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import bpy
import numpy as np


def matrix(value):
    return [list(row) for row in value]


def vector_rows(collection, property_name, width, dtype):
    result = np.empty(len(collection)*width, dtype=dtype)
    if len(result):
        collection.foreach_get(property_name, result)
    return result.reshape(-1, width) if width != 1 else result


def attributes(mesh, output):
    result = []
    direct = {"custom_normal", ".custom_normal", "sharp_face", "sharp_edge"}
    for index, attr in enumerate(mesh.attributes):
        if attr.name not in direct:
            continue
        data = attr.data
        row = {"name": attr.name, "domain": attr.domain, "type": attr.data_type, "length": len(data)}
        if len(data):
            field = next((name for name in ("vector", "value")
                          if name in data[0].bl_rna.properties.keys()), None)
            if field:
                values = [getattr(item, field) for item in data]
                array = np.asarray([item if isinstance(item, (int, float, bool)) else tuple(item)
                                    for item in values])
                if array.dtype.hasobject:
                    raise ValueError("unserializable_native_normal_data")
                output[f"attr_{index}"] = array
                row["array"] = f"attr_{index}"
        result.append(row)
    return result


def read_edit_mesh(mesh):
    import bmesh
    bme = bmesh.from_edit_mesh(mesh)
    verts = sorted(((v.index, tuple(v.co)) for v in bme.verts), key=lambda row: row[0])
    coordinates = {"local": np.asarray([coord for _, coord in verts], dtype=np.float32).reshape(-1, 3),
                   "source_vertex_ids": np.asarray([idx for idx, _ in verts], dtype=np.int32)}
    ids = coordinates["source_vertex_ids"]
    stable = np.array_equal(ids, np.arange(len(ids))) and len(ids) == len(mesh.vertices)
    observed = {"mode": "edit_mesh", "stable_source_vertex_ids": bool(stable),
                "native_corner_normals_available": False, "vertices": len(ids),
                "faces": len(bme.faces), "edges": len(bme.edges)}
    return observed, coordinates


def mesh_packet(obj):
    mesh = obj.data
    if mesh.is_editmode:
        return read_edit_mesh(mesh)
    values = {"local": vector_rows(mesh.vertices, "co", 3, np.float32),
              "source_vertex_ids": np.arange(len(mesh.vertices), dtype=np.int32),
              "edges": vector_rows(mesh.edges, "vertices", 2, np.int32),
              "loop_vertex": vector_rows(mesh.loops, "vertex_index", 1, np.int32),
              "loop_edge": vector_rows(mesh.loops, "edge_index", 1, np.int32),
              "polygon_loop_start": vector_rows(mesh.polygons, "loop_start", 1, np.int32),
              "polygon_loop_total": vector_rows(mesh.polygons, "loop_total", 1, np.int32),
              "polygon_material": vector_rows(mesh.polygons, "material_index", 1, np.int32),
              "corner_normal": vector_rows(mesh.corner_normals, "vector", 3, np.float32)}
    return {"mode": "native_mesh", "stable_source_vertex_ids": True,
            "native_corner_normals_available": True, "has_custom_normals": bool(mesh.has_custom_normals),
            "vertices": len(mesh.vertices), "faces": len(mesh.polygons), "edges": len(mesh.edges),
            "native_normal_attributes": attributes(mesh, values)}, values


def scene_view(scene):
    views = []
    screen = bpy.context.screen
    if screen:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            space = area.spaces.active
            region = space.region_3d
            if region:
                views.append({"area_size": [area.width, area.height], "perspective": region.view_perspective,
                              "location": list(region.view_location), "rotation": list(region.view_rotation),
                              "distance": region.view_distance, "view_matrix": matrix(region.view_matrix),
                              "perspective_matrix": matrix(region.perspective_matrix), "shading": space.shading.type})
    camera = scene.camera
    render = scene.render
    return {"scene": scene.name, "render": [render.engine, render.resolution_x, render.resolution_y,
                                           render.resolution_percentage, render.film_transparent],
            "camera": camera.name if camera else None, "viewports": views, "frame": scene.frame_current,
            "subframe": scene.frame_subframe}


def run():
    began, cpu = perf_counter_ns(), process_time_ns()
    if os.getpid() != EXPECTED_PID:
        raise ValueError("wrong_owned_native_process")
    target = Path(OUTPUT_DIRECTORY).resolve(strict=True)
    private_root = Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016").resolve(strict=True)
    if not target.is_relative_to(private_root) or target == private_root:
        raise ValueError("audit_destination_outside_current_run")
    scene = bpy.context.scene
    arrays, objects = {}, []
    for number, obj in enumerate(sorted(scene.objects, key=lambda item: item.name)):
        item = {"name": obj.name, "type": obj.type, "session_uid": str(obj.session_uid),
                "matrix": matrix(obj.matrix_world), "layer_visible": bool(obj.visible_get()),
                "hidden_in_render": bool(obj.hide_render), "hidden_in_viewport": bool(obj.hide_viewport)}
        if obj.type == "MESH":
            note, values = mesh_packet(obj)
            prefix = f"m{number:03d}_"
            arrays.update({prefix + key: value for key, value in values.items()})
            item.update(data=obj.data.name, materials=[entry.name if entry else None for entry in obj.data.materials],
                        array_prefix=prefix, shape_keys=bool(obj.data.shape_keys), mesh=note,
                        modifiers=[{"name": value.name, "type": value.type, "viewport": value.show_viewport,
                                    "render": value.show_render} for value in obj.modifiers])
        elif obj.type == "CAMERA":
            item.update(camera={"type": obj.data.type, "lens": obj.data.lens, "ortho_scale": obj.data.ortho_scale,
                                "shift": [obj.data.shift_x, obj.data.shift_y], "clip": [obj.data.clip_start, obj.data.clip_end]})
        elif obj.type == "LIGHT":
            item.update(light={"type": obj.data.type, "energy": obj.data.energy, "color": list(obj.data.color)})
        objects.append(item)
    observed = {"scope": "owned_live_native_readonly", "pid": os.getpid(), "filepath": bpy.data.filepath,
                "view": scene_view(scene), "objects": objects, "began_ns": began, "phase": PHASE}
    with (target / "NATIVE.npz").open("xb") as output:
        np.savez(output, **arrays)
    observed["native_cpu_ns"] = process_time_ns()-cpu
    observed["native_wall_ns"] = perf_counter_ns()-began
    serialized = json.dumps(observed, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    with (target / "NATIVE.json").open("xb") as output:
        output.write(serialized)
    print("NATIVE_AUDIT=" + json.dumps({"pid": os.getpid(), "metadata_digest": sha256(serialized).hexdigest(),
                                       "native_cpu_ns": observed["native_cpu_ns"],
                                       "native_wall_ns": observed["native_wall_ns"]}, separators=(",", ":")))


if "OUTPUT_DIRECTORY" in globals():
    run()
