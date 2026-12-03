"""Read one of the two fixed public files and render its registered named cameras."""
from pathlib import Path
from hashlib import sha256
from time import perf_counter_ns
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector


def flat(seq, key, width, dtype):
    values = np.empty(len(seq)*width, dtype=dtype)
    seq.foreach_get(key, values)
    return values.reshape(len(seq), width) if width != 1 else values


def relative(path):
    with path.open("rb") as stream:
        return sha256(stream.read()).hexdigest()


def pixel_ray(camera, pixel, size):
    w, h = size
    x, y = pixel
    scale = camera.data.ortho_scale / w
    start = camera.matrix_world @ Vector(((x+.5-w/2)*scale, (h/2-y-.5)*scale, 0.))
    direction = camera.matrix_world.to_3x3() @ Vector((0.,0.,-1.))
    return start, direction.normalized()


def point_weights(point, triangle):
    a, b, c = triangle
    weights, _, _, _ = np.linalg.lstsq(np.column_stack((b-a,c-a)), np.asarray(point)-a, rcond=None)
    u, v = weights
    return np.array((1-u-v, u, v))


def main(input_job):
    start = perf_counter_ns()
    job = json.loads(input_job.read_bytes())
    work = input_job.parent
    initial = Path(bpy.data.filepath).resolve(strict=True)
    if initial != Path(job["owned"]).resolve(strict=True) or relative(initial) != job["sha256"]:
        raise RuntimeError("Exact reopened private copy identity failed")
    bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
    scene = bpy.context.scene
    layer = bpy.context.view_layer
    obj = scene.objects[job["subject"]]
    dep = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(dep)
    mesh = evaluated.data
    mesh.calc_loop_triangles()
    local = flat(mesh.vertices, "co", 3, np.float32)
    base_local = flat(obj.data.vertices, "co", 3, np.float32)
    tri = flat(mesh.loop_triangles, "vertices", 3, np.int32)
    loops = flat(mesh.loop_triangles, "loops", 3, np.int32)
    polys = flat(mesh.loop_triangles, "polygon_index", 1, np.int32)
    materials = flat(mesh.polygons, "material_index", 1, np.int32)[polys]
    edges = flat(obj.data.edges, "vertices", 2, np.int32)
    corner = flat(mesh.corner_normals, "vector", 3, np.float32)
    matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
    world = local @ matrix[:3,:3].T + matrix[:3,3]
    keys = obj.data.shape_keys
    groups = {row.name: row.index for row in obj.vertex_groups}
    visibility = {name: {"type": scene.objects[name].type,
                         "render_visible": not scene.objects[name].hide_render,
                         "viewport_visible": scene.objects[name].visible_get(view_layer=layer)}
                  for name in sorted(layer.objects.keys())}
    cameras = {}
    for role, described in job["views"].items():
        camera = scene.objects[described["name"]]
        if camera.type != "CAMERA" or camera.data.type != "ORTHO" or not np.allclose(
                np.asarray(camera.matrix_world), np.asarray(described["matrix_world"]), rtol=0., atol=1e-7) or not math.isclose(
                camera.data.ortho_scale, described["ortho_scale"], rel_tol=0., abs_tol=1e-9):
            raise RuntimeError("Authorized named original camera does not match reopened native camera")
        cameras[role] = {**described, "actual_camera_type": camera.data.type, "actual_clip_start": camera.data.clip_start,
                         "actual_clip_end": camera.data.clip_end}
    accepted = job["anchor"]
    camera = scene.objects[cameras["front"]["name"]]
    start_ray, direction = pixel_ray(camera, accepted["pixel"], cameras["front"]["resolution"])
    hit, point, normal, polygon, hit_object, pose = scene.ray_cast(dep, start_ray, direction)
    if not hit or not hit_object or hit_object.original.name != obj.name:
        first = {"status": "unknown", "hit": bool(hit), "object": hit_object.original.name if hit_object else None}
    else:
        witnessed = []
        for face in np.nonzero(polys == polygon)[0]:
            target = world[tri[face]]
            w = point_weights(point, target)
            gap = np.linalg.norm(w @ target - np.asarray(point))
            if np.min(w) >= -1e-6 and gap <= 1e-6:
                witnessed.append({"native_triangle": int(face), "polygon": int(polygon), "vertices": tri[face].tolist(),
                                  "material_slot": int(materials[face]), "barycentric": w.tolist(), "residual_native_units": float(gap)})
        first = {"status": "measured" if witnessed else "unknown", "object": obj.name, "point": list(point),
                 "normal": list(normal), "polygon": polygon, "native": witnessed}
    arrays = None
    if job["stage"] == "current":
        memberships = {f"group_{index}": np.zeros(len(obj.data.vertices), dtype=np.float32) for index in groups.values()}
        for vertex in obj.data.vertices:
            for subgroup in vertex.groups:
                memberships[f"group_{subgroup.group}"][vertex.index] = subgroup.weight
        output = work/"NATIVE.npz"
        with output.open("xb") as stream:
            np.savez_compressed(stream, world=world, local=local, base_local=base_local, triangles=tri,
                                triangle_loops=loops, polygons=polys, edges=edges, material_slots=materials,
                                matrix=matrix, corner_normals=corner,
                                **memberships)
        arrays = {"file": str(output), "sha256": relative(output)}
    native = {"status": "captured", "stage": job["stage"], "source_sha256": job["sha256"], "pid": os.getpid(),
              "scene": scene.name, "view_layer": layer.name, "object": obj.name, "mesh_name": obj.data.name,
              "frame": [scene.frame_current, scene.frame_subframe], "length_system": scene.unit_settings.system,
              "unit_scale_metres": scene.unit_settings.scale_length, "matrix": matrix.tolist(),
              "vertices": len(local), "triangles": len(tri), "layers": [slot.name for slot in obj.material_slots],
              "modifiers": [mod.type for mod in obj.modifiers], "vertex_groups": groups, "editable_object_data": {
                   "linked": obj.data.library is not None, "shape_keys": [] if keys is None else [
                       {"name": key.name, "value": key.value, "relative": key.relative_key.name} for key in keys.key_blocks]},
              "cameras": cameras, "first_anchor_actual": first, "visible_objects": visibility, "arrays": arrays,
              "native_wall_ns": perf_counter_ns()-start}
    with (work/"NATIVE.json").open("x", encoding="utf8") as out:
        json.dump(native, out, indent=2)
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    pictures = {}
    for resolution in (640, 1280):
        for role, described in cameras.items():
            camera = scene.objects[described["name"]]
            scene.camera = camera
            scene.render.resolution_x = scene.render.resolution_y = resolution
            path = work/f"{role}_{resolution}.png"
            scene.render.filepath = str(path)
            began = perf_counter_ns()
            bpy.ops.render.render(write_still=True)
            pictures[f"{role}_{resolution}"] = {"path": str(path), "sha256": relative(path), "bytes": path.stat().st_size,
                                              "render_wall_ns": perf_counter_ns()-began,
                                              "projection_change_from_public": False}
    with (work/"PICTURES.json").open("x", encoding="utf8") as out:
        json.dump(pictures, out, indent=2)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]))

