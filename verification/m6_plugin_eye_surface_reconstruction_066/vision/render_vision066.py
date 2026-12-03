"""Render registered unmarked source views in an owned background Blender."""

from hashlib import sha256
from math import radians
from pathlib import Path
import json
import os
import sys
from time import perf_counter_ns as now
from types import ModuleType

import bpy
from mathutils import Matrix, Vector


def pin(path):
    return {"path": str(path.resolve()), "sha256": sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}


def go(job):
    started = now()
    package = ModuleType("human_eye_plugin")
    package.__path__ = [str(Path(job["runtime_source"]) / "human_eye_plugin")]
    sys.modules[package.__name__] = package
    from human_eye_plugin import local_refine_native as native
    from human_eye_plugin.regional_face_observation import stable_native_binding
    from human_eye_plugin.regional_modeling_native import _identity

    scene = bpy.context.scene
    obj = scene.objects[job["object"]]
    original = Path(bpy.data.filepath)
    assert pin(original)["sha256"] == job["input_sha256"]
    if obj.mode != "OBJECT":
        assert bpy.context.view_layer.objects.active == obj
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    binding = stable_native_binding(_identity(scene, obj, native))
    matrix = Matrix(job["front"]["matrix"])
    scale = job["front"]["scale"]
    span = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    center = sum(span, Vector()) / len(span)
    back = matrix.to_3x3().col[2]
    depth = (matrix.translation - center).dot(back)
    aim = matrix.translation - depth * back
    views = {"front": matrix}
    for name, angle in (("oblique_a", -24), ("oblique_b", 24)):
        rot = Matrix.Rotation(radians(angle), 4, matrix.to_3x3().col[1])
        view = rot @ matrix
        view.translation = aim + depth * (rot.to_3x3() @ back)
        views[name] = view

    for lamp in scene.objects:
        if lamp.type == "LIGHT":
            lamp.hide_render = True
    energy = job["lighting"]["energy"]
    lights = []
    right, up = matrix.to_3x3().col[:2]
    for index, (x, y, power) in enumerate(job["lighting"]["layout"]):
        data = bpy.data.lights.new(f"read-only study lamp {index}", type="AREA")
        data.energy = energy * power
        data.shape = "DISK"
        data.size = .65
        lamp = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(lamp)
        lamp.location = aim + back * .6 + right * x + up * y
        lamp.rotation_euler = (aim - lamp.location).to_track_quat("-Z", "Y").to_euler()
        lights.append({"power": data.energy, "location": list(lamp.location)})
    camera = bpy.data.cameras.new("read-only study camera")
    camera.type = "ORTHO"
    camera.ortho_scale = scale
    camera.clip_start = .001
    camera.clip_end = 20.
    target = bpy.data.objects.new(camera.name, camera)
    scene.collection.objects.link(target)
    scene.camera = target
    scene.render.resolution_x = scene.render.resolution_y = job["size"]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.view_settings.exposure = job["lighting"]["exposure"]
    images = {}
    for name in (*views, "neutral"):
        target.matrix_world = views["front" if name == "neutral" else name]
        scene.render.engine = "BLENDER_EEVEE"
        if name == "neutral":
            shading = scene.display.shading
            shading.light = "STUDIO"
            shading.color_type = "SINGLE"
            shading.single_color = (.68, .68, .68)
            shading.show_shadows = False
            shading.show_cavity = False
            scene.view_settings.exposure = 0.
            scene.render.engine = "BLENDER_WORKBENCH"
        out = Path(job["directory"]) / f"{name}.png"
        scene.render.filepath = str(out)
        render_start = now()
        bpy.ops.render.render(write_still=True)
        images[name] = {**pin(out), "render_ns": now() - render_start, "width": job["size"], "height": job["size"]}
    assert stable_native_binding(_identity(scene, obj, native)) == binding and pin(original)["sha256"] == job["input_sha256"]
    summary = {"status": "pass_readonly_source_bound_original_views", "pid": os.getpid(), "duration_ns": now() - started,
               "input": pin(original), "render_geometry_binding": binding, "lights": lights,
               "render_settings": job["lighting"], "native_material_views": ["front", "oblique_a", "oblique_b"],
               "neutral_is_workbench_override": True, "images": images,
               "views": {name: {"matrix": [list(row) for row in view], "scale": scale} for name, view in views.items()}}
    with (Path(job["directory"]) / "RENDER.json").open("x", encoding="utf-8") as fp:
        json.dump(summary, fp, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    path = Path(sys.argv[sys.argv.index("--") + 1])
    go(json.loads(path.read_bytes()))
