"""Build or independently reopen private native geometry fixtures."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.frame_set(1)
    return scene


def mesh_obj(scene, name, vertices, faces):
    mesh = bpy.data.meshes.new("Surface_" + name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return obj


def open_source(path):
    result = bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    if result != {"FINISHED"}:
        raise RuntimeError("source file open failed")


def save_scene(path):
    if path.exists():
        raise FileExistsError(path)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.view_layer.update()
    result = bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False)
    if result != {"FINISHED"} or not path.is_file():
        raise RuntimeError("native fixture save failed")


def x_fixture(source, changes):
    open_source(source)
    objects = sorted(bpy.context.scene.objects, key=lambda item: item.name)
    if len(objects) != len(changes) or any(obj.type != "MESH" or len(obj.data.vertices) != 3 for obj in objects):
        raise ValueError("R1 native triangle source changed")
    for index, (obj, row) in enumerate(zip(objects, changes), start=1):
        name, height = row
        obj.name = name
        obj.data.name = f"Surface_{index:02}"
        for vertex in obj.data.vertices:
            vertex.co.z = height / 1024
        obj.data.update()
        obj.select_set(False)
    bpy.context.view_layer.objects.active = None


def local_control(boxes):
    scene = reset()
    vertices = [(x, y, z) for x in (-1/64, 1/64) for y in (-1/32, 1/32) for z in (-1/16, 1/16)]
    faces = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4),
             (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    for name, x_center in boxes:
        obj = mesh_obj(scene, name, vertices, faces)
        obj.location.x = x_center / 1024


def undecided_control(objects):
    scene = reset()
    seeds = [(-1, 1, 0), (1, -1, 0), (-1, 1, 1)]
    for name, offset_n, face_count in objects:
        vertices = [point for face in range(face_count) for point in seeds]
        # Copy of the prior real unresolved control's conservative seed setup.
        if face_count > 1:
            vertices[:3] = [(x, y, z+8) for x, y, z in seeds]
        faces = [(3*i, 3*i+1, 3*i+2) for i in range(face_count)]
        obj = mesh_obj(scene, name, vertices, faces)
        obj.location.x = obj.location.y = offset_n / 32


def generate(plan, root):
    assets = root / "assets"
    for case, changes in plan["x_states"].items():
        x_fixture(plan["r1_source"]["path"], changes)
        save_scene(assets / (case + ".blend"))
    open_source(plan["assembly_source"]["path"])
    save_scene(assets / "Y.blend")
    local_control(plan["local_boxes"])
    save_scene(assets / "C1.blend")
    undecided_control(plan["partial_faces"])
    save_scene(assets / "C2.blend")


def digest(rows, dtype):
    return hashlib.sha256(np.asarray(rows, dtype=dtype).tobytes(order="C")).hexdigest()


def readback(path, out):
    open_source(path)
    scene = bpy.context.scene
    layer = bpy.context.view_layer
    graph = bpy.context.evaluated_depsgraph_get()
    scale = scene.unit_settings.scale_length
    rows, geometry = {}, {}
    for obj in sorted(scene.objects, key=lambda item: item.name):
        visible = obj.visible_get(view_layer=layer)
        if obj.type != "MESH" or obj.modifiers or obj.parent:
            raise ValueError("fixture requires native unmodified meshes")
        evaluated = obj.evaluated_get(graph)
        matrix = [list(row) for row in evaluated.matrix_world]
        mesh = evaluated.to_mesh()
        try:
            native = np.empty(3*len(mesh.vertices), dtype=np.float32)
            mesh.vertices.foreach_get("co", native)
            local = native.reshape((-1, 3)).astype(np.float64)
            trans = np.asarray(matrix, dtype=np.float64)
            # Exactly the pinned 036 GUI QA arithmetic for digest comparison.
            world = (((local[:, 0, None]*trans[None, :3, 0]+local[:, 1, None]*trans[None, :3, 1])
                      + local[:, 2, None]*trans[None, :3, 2])+trans[None, :3, 3])*scale
            mesh.calc_loop_triangles()
            index = np.empty(3*len(mesh.loop_triangles), dtype=np.int32)
            mesh.loop_triangles.foreach_get("vertices", index)
            faces = index.reshape((-1, 3))
            rows[obj.name] = {
                "vertices_local": local.tolist(), "vertices_world": world.tolist(),
                "triangles": faces.tolist(), "matrix_world": matrix, "visible": visible,
                "custom_property_keys": list(obj.keys()),
            }
            geometry[obj.name] = {
                "type": "MESH", "matrix": matrix, "visible": visible, "vertices": len(local), "triangles": len(faces),
                "local_sha256": digest(local, "<f8"), "world_sha256": digest(world, "<f8"),
                "triangles_sha256": digest(faces, "<i4"),
            }
        finally:
            evaluated.to_mesh_clear()
    result = dict(frame=scene.frame_current, subframe=scene.frame_subframe, scale=scale,
                  pid=os.getpid(), bpy_version=bpy.app.version_string, background=bpy.app.background,
                  asset=str(Path(bpy.data.filepath).resolve()), geometry=geometry, objects=rows)
    with out.open("x", encoding="utf8") as handle:
        json.dump(result, handle, separators=(",", ":"), allow_nan=False)
        handle.write("\n")


if __name__ == "__main__":
    mode, plan_path = sys.argv[sys.argv.index("--")+1:]
    plan_path = Path(plan_path).resolve(strict=True)
    root = plan_path.parent
    plan = json.loads(plan_path.read_bytes())
    if mode == "generate":
        generate(plan, root)
    elif mode == "readback":
        for case in plan["assets"]:
            readback(root/"assets"/(case+".blend"), root/"native"/(case+".json"))
    else:
        raise ValueError("unrecognized fixture step")
