"""Native checkbox render sanity check on the closed private Wind file."""

import importlib.util
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def main():
    src, dst = [Path(item) for item in sys.argv[sys.argv.index("--") + 1:]]
    dst.mkdir(exist_ok=False)
    import_spec = importlib.util.spec_from_file_location("shading_native", src)
    shading = importlib.util.module_from_spec(import_spec)
    import_spec.loader.exec_module(shading)
    scene = bpy.context.scene
    subject = next(o for o in scene.objects if o.type == "MESH")
    layer = next(m.name for m in subject.modifiers if shading.is_layer(m))
    camera_data = bpy.data.cameras.new("069 Native Quarter Camera")
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = .03
    camera_data.clip_start = .001
    evaluated = subject.evaluated_get(bpy.context.evaluated_depsgraph_get())
    evaluated.data.calc_loop_triangles()
    poly = evaluated.data.loop_triangles[50570]
    target = subject.matrix_world @ (sum((evaluated.data.vertices[v].co for v in poly.vertices), Vector((0, 0, 0))) / 3)
    camera.location = target + Vector((.5, -.075, .06))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    for loc, energy, size in (((.5, -.12, .2), 45, .2), ((.4, .1, .2), 18, .45)):
        data = bpy.data.lights.new("069 Native Check", "AREA")
        light = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(light)
        light.location = target + Vector(loc)
        light.rotation_euler = (target - light.location).to_track_quat("-Z", "Y").to_euler()
        data.energy, data.size = energy, size
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = scene.render.resolution_y = 640
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.render.use_compositing = False
    states = {}
    for tag, value in (("off", False), ("on", True), ("off_repeat", False)):
        shading.toggle(subject, layer, value)
        states[tag] = shading.signature(subject)
        scene.render.filepath = str(dst / f"{tag}.png")
        bpy.ops.render.render(write_still=True)
    assert states["off"] == states["off_repeat"]
    assert states["off"]["static_sha256"] == states["on"]["static_sha256"]
    with (dst / "RENDER.json").open("x", encoding="utf-8") as output:
        json.dump({"camera": [list(row) for row in camera.matrix_world], "scale": camera_data.ortho_scale,
                   "states": states, "scope": "Native checkbox integration sanity; not predetermined art scoring"},
                  output, indent=2)


main()
