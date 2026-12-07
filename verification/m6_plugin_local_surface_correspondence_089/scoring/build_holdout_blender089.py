"""Create and cold-check owned holdout Blender files. Run exclusively under Blender."""
import json
from pathlib import Path
import sys

import bpy
import numpy as np


def actual_mesh(path, name):
    if bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) != {"FINISHED"}:
        raise ValueError("Unable to open the pinned private source")
    surface = bpy.context.scene.objects[name]
    if (surface.type != "MESH" or surface.modifiers or surface.data.shape_keys or surface.data.uv_layers or
            surface.data.users != 1 or len(surface.data.materials) != 1 or not np.array_equal(np.asarray(surface.matrix_world), np.eye(4)) or
            bpy.context.scene.unit_settings.scale_length != 1 or bpy.context.scene.frame_current != 1 or bpy.context.scene.frame_subframe):
        raise ValueError("The exact authored input does not have the required native mesh/pose or a single skin material")
    return surface


def arrays(obj):
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    mesh.calc_loop_triangles()
    points = np.empty((len(mesh.vertices), 3), dtype=np.float32)
    faces = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
    slots = np.empty(len(faces), dtype=np.int32)
    mesh.vertices.foreach_get("co", points.ravel())
    mesh.loop_triangles.foreach_get("vertices", faces.ravel())
    mesh.loop_triangles.foreach_get("material_index", slots)
    if np.any(slots) or mesh.uv_layers or any(poly.loop_total != 3 for poly in mesh.polygons):
        raise ValueError("The visible native mesh does not consist solely of original single-skin triangles")
    return points, faces


def write_positions(mesh, positions):
    mesh.vertices.foreach_set("co", np.ascontiguousarray(positions).ravel())
    mesh.update()
    bpy.context.view_layer.update()


def install_triangles(obj, points, faces, native_shading):
    original = obj.data
    skin = original.materials[0]
    mesh = bpy.data.meshes.new("Skin mesh")
    mesh.vertices.add(len(points))
    mesh.vertices.foreach_set("co", points.ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set("vertex_index", faces.ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(0, faces.size, 3, dtype=np.int32))
    mesh.polygons.foreach_set("use_smooth", native_shading)
    mesh.update(calc_edges=True)
    mesh.materials.append(skin)
    if mesh.validate(verbose=False):
        raise ValueError("Authored fan needed Blender repair")
    obj.data = mesh
    bpy.data.meshes.remove(original)
    bpy.context.view_layer.update()


def save_checked(path, object_name, points, faces):
    if path.exists() or not path.parent.is_dir():
        raise ValueError("Private Blender output may only be created in its new reserved directory")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
    if bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True, check_existing=False) != {"FINISHED"}:
        raise ValueError("Private editable Blender file not saved")
    opened = actual_mesh(path, object_name)
    native = arrays(opened)
    if not all(np.array_equal(left, right) for left, right in zip(native, (points, faces), strict=True)):
        raise ValueError("Native coordinates or ordered triangles changed on reopening")
    return native


def run(phase, config):
    place = Path(config["work"]).resolve(strict=True)
    old, current = config["sources"]["historical"], config["sources"]["current"]
    native = config["name"]
    if phase == "extract":
        for role, source in (("current", current), ("historical", old)):
            obj = actual_mesh(Path(source["path"]), native)
            points, faces = arrays(obj)
            smooth = np.empty(len(faces), dtype=np.bool_)
            obj.data.polygons.foreach_get("use_smooth", smooth)
            with (place/(role+"_native.npz")).open("xb") as file:
                np.savez_compressed(file, world=points, faces=faces, smooth=smooth)
        return
    public = Path(config["public"]).resolve(strict=True)
    with np.load(place/"CONSTRUCTION_PRIVATE.npz",allow_pickle=False) as inputs:
        current_points, old_points, current_faces, old_faces, old_smooth = (
            np.ascontiguousarray(inputs[key]) for key in ("current_xyz", "old_xyz", "current_faces", "old_faces", "old_smooth"))
    obj = actual_mesh(Path(current["path"]), native)
    if not np.array_equal(arrays(obj)[1], current_faces):
        raise ValueError("Positive held current native order changed before authoring")
    write_positions(obj.data, current_points)
    current_native = save_checked(public/"CURRENT.blend",native,current_points,current_faces)
    obj = actual_mesh(Path(old["path"]), native)
    install_triangles(obj,old_points,old_faces,old_smooth)
    old_native = save_checked(public/"HISTORY.blend",native,old_points,old_faces)
    # These are independent private readbacks from the files just opened in Blender.
    for role, (points, faces) in (("current", current_native),("historical", old_native)):
        with (place/(role+"_fresh.npz")).open("xb") as file:
            np.savez_compressed(file,world=points,faces=faces)
    print("089_NATIVE_PRIVATE_COMPLETE", flush=True)


if __name__ == "__main__":
    mode, path = sys.argv[sys.argv.index("--") + 1:]
    run(mode, json.loads(Path(path).read_bytes()))
