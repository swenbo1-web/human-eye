"""Render unmarked source poses with the actual evaluated triangles and registered cameras."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

import bpy
from mathutils import Matrix
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage095 import RAW, pin, save


def arrays(actor):
    values = np.empty((len(actor.data.vertices), 3), dtype="<f4")
    actor.data.vertices.foreach_get("co", values.ravel())
    world = np.asarray(actor.matrix_world, dtype="<f8")
    return values, world


def pose_hash(entry, data):
    h = sha256()
    for role in ("sleeve", "arm"):
        actor = data[entry["objects"][role]]
        local, world = arrays(actor)
        h.update(local.tobytes())
        h.update(world.tobytes())
    return h.hexdigest()


def colours():
    groups = ()
    for role, colour in (("rest", (.37, .40, .43, 1.)), ("sleeve", (.12, .41, .74, 1.)),
                         ("arm", (.73, .47, .31, 1.)), ("foreground", (.31, .30, .34, 1.))):
        material = bpy.data.materials.new("095 " + role)
        material.diffuse_color = colour
        groups += (material,)
    return groups


def stage_actor(scene, source, groups, native_faces):
    local, world = arrays(source)
    vertices = local.astype(np.float64) @ world[:3, :3].T + world[:3, 3]
    mesh = bpy.data.meshes.new("Frozen native display")
    mesh.from_pydata(vertices, [], [tuple(poly.vertices) for poly in source.data.polygons])
    mesh.update()
    for mat in groups:
        mesh.materials.append(mat)
    ids = np.zeros(len(mesh.polygons), dtype=np.int32)
    if source.original.name == "Foreground":
        ids[:] = 3
    for i, role in ((1, "sleeve"), (2, "arm")):
        ids[list(native_faces.get(role, []))] = i
    mesh.polygons.foreach_set("material_index", ids)
    mesh.polygons.foreach_set("use_smooth", np.full(len(ids), True, dtype=bool))
    actor = bpy.data.objects.new(source.original.name + " display", mesh)
    scene.collection.objects.link(actor)
    return actor, mesh


def one_frame(directory, source, entry, frame, faces):
    source.frame_set(int(frame), subframe=frame - int(frame))
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    names = set(entry["objects"].values())
    selected = {name: source.objects[name].evaluated_get(graph) for name in names}
    scene = bpy.data.scenes.new("095 controlled lens")
    materials = colours()
    camera_data = bpy.data.cameras.new("Same registered camera")
    camera_data.type = "ORTHO"
    camera_data.clip_start, camera_data.clip_end = .003, 20.
    camera = bpy.data.objects.new("Same registered camera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.engine = "BLENDER_WORKBENCH"
    display = scene.display.shading
    display.light = "STUDIO"
    display.studiolight_rotate_z = .15
    display.color_type = "MATERIAL"
    display.background_type, display.background_color = "VIEWPORT", (.07, .08, .095)
    display.show_shadows = False
    display.show_cavity = False
    display.show_specular_highlight = False
    display.show_object_outline = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 30
    scene.render.threads_mode, scene.render.threads = "FIXED", 2
    scene.render.resolution_percentage = 100
    scene.display.render_aa = "16"
    scene.view_settings.view_transform = "Standard"
    participants = {}
    for role, name in entry["objects"].items():
        participants.setdefault(name, {})[role] = faces[role]
    if "Foreground" in source.objects:
        selected["Foreground"] = source.objects["Foreground"].evaluated_get(graph)
    digest = pose_hash(entry, selected)
    display_objects = [stage_actor(scene, obj, materials, participants.get(name, {}))
                       for name, obj in selected.items()]
    outputs = {}
    for role, settings in entry["views"].items():
        camera_data.ortho_scale = settings["scale"]
        camera.matrix_world = Matrix(settings["world_camera"])
        scene.render.resolution_x, scene.render.resolution_y = settings["full_resolution"]
        scene.view_layers[0].update()
        target = directory / (str(frame).replace(".", "_") + "_" + role + ".png")
        take = time.perf_counter_ns()
        scene.render.filepath = str(target)
        assert bpy.ops.render.render(write_still=True, scene=scene.name) == {"FINISHED"}
        outputs[role] = {**pin(target), "pose_sha256": digest,
                         "camera": {key: settings[key] for key in ("world_camera", "scale", "full_resolution")},
                         "capture_mode": "evaluated_native_source_workbench_part_colours",
                         "render_wall_ns": time.perf_counter_ns() - take}
    bpy.data.scenes.remove(scene)
    bpy.data.objects.remove(camera, do_unlink=True)
    bpy.data.cameras.remove(camera_data)
    for actor, mesh in display_objects:
        bpy.data.objects.remove(actor, do_unlink=True)
        bpy.data.meshes.remove(mesh)
    for item in materials:
        bpy.data.materials.remove(item)
    return outputs


def stage(directory, target):
    public = json.loads((directory / "BASE.json").read_bytes())
    start = time.perf_counter_ns()
    target.mkdir(exist_ok=False)
    for name, case in public["cases"].items():
        leaf = target / name
        leaf.mkdir()
        blend = Path(case["blend"]["path"])
        assert pin(blend) == case["blend"]
        bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False)
        scene = bpy.context.scene
        with np.load(case["registration"]["path"], allow_pickle=False) as data:
            polygons = {role: data[role + "_polygons"].tolist() for role in ("sleeve", "arm")}
        case["photos"] = {str(f): one_frame(leaf, scene, case, f, polygons) for f in (49, 49.5, 50)}
        assert pin(blend) == case["blend"]
    public["photo_run_wall_ns"] = time.perf_counter_ns() - start
    save(directory / "PUBLIC.json", public)


if __name__ == "__main__":
    release, output = (Path(value).resolve() for value in sys.argv[sys.argv.index("--") + 1:])
    assert release.parent == RAW.resolve() and output.parent == release
    stage(release, output)
