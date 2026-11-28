"""Generate or independently read the R1 preflight Blender source."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import sys

import bpy

FOCAL = "Anchor_371"
# All coordinate fractions round-trip through a Blender binary32 mesh exactly.
PROJECTION = ((-1 / 16, -1 / 32), (3 / 32, -1 / 64), (1 / 64, 5 / 64))
OBJECTS = (
    ("Anchor_371", 19),
    ("Kado_68V", 133),
    ("Zeni_47C", 69),
    ("Miro_19Q", 50),
    ("Teva_53X", 101),
    ("Ralo_81J", 4),
)


def build(destination):
    if destination.exists():
        raise FileExistsError(destination)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.frame_set(1)
    for index, (name, z) in enumerate(OBJECTS):
        mesh = bpy.data.meshes.new(f"Mesh_{index + 1:02}")
        mesh.from_pydata([(x, y, z / 1024) for x, y in PROJECTION], [], [(0, 1, 2)])
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    bpy.data.objects[FOCAL].select_set(True)
    bpy.context.view_layer.objects.active = bpy.data.objects[FOCAL]
    bpy.context.preferences.filepaths.save_version = 0
    result = bpy.ops.wm.save_as_mainfile(filepath=str(destination), check_existing=False)
    if result != {"FINISHED"} or not destination.is_file():
        raise RuntimeError("private fixture save failed")


def digest_rows(rows, code):
    flat = [component for row in rows for component in row]
    return hashlib.sha256(struct.pack(f"<{len(flat)}{code}", *flat)).hexdigest()


def readback(destination):
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    layer = bpy.context.view_layer
    scale = float(scene.unit_settings.scale_length)
    objects = {}
    geometry = {}
    for obj in scene.objects:
        native = obj.evaluated_get(graph)
        if obj.type != "MESH" or obj.modifiers or obj.get("answer") is not None:
            raise ValueError("unexpected fixture object or metadata")
        mesh = native.to_mesh()
        try:
            local = [list(v.co) for v in mesh.vertices]
            world = [list(scale * (native.matrix_world @ v.co)) for v in mesh.vertices]
            mesh.calc_loop_triangles()
            faces = [list(face.vertices) for face in mesh.loop_triangles]
            matrix = [list(row) for row in native.matrix_world]
            objects[obj.name] = dict(
                vertices_local=local, vertices_world=world, triangles=faces, matrix_world=matrix,
                visible=obj.visible_get(view_layer=layer), mesh_name=mesh.name, custom_property_keys=list(obj.keys()),
            )
            geometry[obj.name] = dict(
                type="MESH", vertices=len(local), triangles=len(faces), matrix=matrix,
                visible=obj.visible_get(view_layer=layer), local_sha256=digest_rows(local, "d"),
                world_sha256=digest_rows(world, "d"), triangles_sha256=digest_rows(faces, "i"),
            )
        finally:
            native.to_mesh_clear()
    result = dict(
        blender_version=bpy.app.version_string, blender_background=bpy.app.background,
        saved_asset=str(Path(bpy.data.filepath).resolve()), frame=scene.frame_current,
        subframe=scene.frame_subframe, scale=scale, geometry=geometry, objects=objects,
    )
    with destination.open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")


def main():
    mode, output = sys.argv[sys.argv.index("--") + 1:]
    path = Path(output).resolve()
    if mode == "generate":
        build(path)
    elif mode == "readback":
        readback(path)
    else:
        raise ValueError(f"unknown stage {mode}")


if __name__ == "__main__":
    main()
