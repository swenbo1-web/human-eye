"""Render physical 1440 near views from one read-only private Blender source."""

from contextlib import contextmanager
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from time import perf_counter_ns as now
from types import ModuleType

import bpy
from mathutils import Matrix, Vector


def pin(path):
    with path.open("rb") as stream:
        from hashlib import file_digest
        return {"path": str(path.resolve()), "sha256": file_digest(stream, "sha256").hexdigest(),
                "bytes": path.stat().st_size}


def load_source(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def neutral_material():
    material = bpy.data.materials.new("Same-light display material")
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (.65, .65, .65, 1.)
    shader.inputs["Roughness"].default_value = .74
    shader.inputs["Specular IOR Level"].default_value = .16
    return material


@contextmanager
def face_studio(scene, obj, job):
    for light in scene.objects:
        if light.type == "LIGHT":
            light.hide_render = True
    camera_data = bpy.data.cameras.new("Optical inspection camera")
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera_data.type = "ORTHO"
    camera_data.clip_start, camera_data.clip_end = .001, 20.
    front = Matrix(job["front"]["matrix"])
    back, right, up = front.to_3x3().col[2], front.to_3x3().col[0], front.to_3x3().col[1]
    center = sum((obj.matrix_world @ Vector(corner) for corner in obj.bound_box), Vector()) / 8
    distance = (front.translation - center).dot(back)
    aim = front.translation - distance * back
    camera_data.ortho_scale = job["front"]["scale"]
    for number, (x, y, power) in enumerate(job["lighting"], 1):
        data = bpy.data.lights.new(f"Fixed area light {number}", "AREA")
        current = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(current)
        current.location = aim + back * .6 + right * x + up * y
        current.rotation_euler = (aim - current.location).to_track_quat("-Z", "Y").to_euler()
        data.energy, data.shape, data.size = power, "DISK", .65
    scene.view_settings.exposure = -2.
    scene.eevee.taa_render_samples = 12
    views = {"front": {"matrix": [list(row) for row in front], "scale": float(camera_data.ortho_scale)}}
    from math import radians
    for name, slope in (("oblique_a", -24), ("oblique_b", 24)):
        rotate = Matrix.Rotation(radians(slope), 4, up)
        view = rotate @ front
        view.translation = aim + distance * (rotate.to_3x3() @ back)
        views[name] = {"matrix": [list(row) for row in view], "scale": float(camera_data.ortho_scale)}
    yield scene, camera, views


@contextmanager
def wind_studio(scene, obj, job):
    renderer = load_source("fixed_camera048", job["render_048_studio"])
    renderer.SIZE = job["size"]
    with renderer.studio() as (owned, camera):
        owned.collection.objects.link(obj)
        views = {}
        for name, view in (("front", "front"), ("oblique_a", "reference_angle"), ("oblique_b", "target_angle")):
            renderer.camera_in_scene(owned, camera, view)
            views[name] = {"matrix": [list(row) for row in camera.matrix_world], "scale": renderer.FRAMES[view]["scale"]}
        old = job["archive_front_receipt"]
        assert all(abs(a-b) <= 1e-7 for actual, stored in zip(views["front"]["matrix"], old["world_camera"], strict=True)
                   for a, b in zip(actual, stored, strict=True))
        assert views["front"]["scale"] == old["scale"]
        yield owned, camera, views


def run(job, directory):
    from shutil import copyfile

    start = now()
    sys.modules["human_eye_plugin"] = package = ModuleType("human_eye_plugin")
    package.__path__ = [str(Path(job["project"]) / "human_eye_plugin")]
    from human_eye_plugin import local_refine_native as native
    from human_eye_plugin.regional_face_observation import stable_native_binding
    from human_eye_plugin.regional_modeling_native import _identity
    scrub = load_source("original_png_metadata048", job["render_048"]).sanitize_png
    scene = bpy.context.scene
    obj = scene.objects[job["object"]]
    source = Path(bpy.data.filepath)
    assert pin(source)["sha256"] == job["sha256"]
    if obj.mode != "OBJECT":
        assert bpy.context.view_layer.objects.active == obj
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    identity = stable_native_binding(_identity(scene, obj, native))
    studio = wind_studio if job.get("archive_front_receipt") else face_studio
    results = {}
    with studio(scene, obj, job) as (owned, camera, views):
        owned.render.engine = "BLENDER_EEVEE"
        owned.render.resolution_x = owned.render.resolution_y = job["size"]
        owned.render.resolution_percentage = 100
        owned.render.image_settings.file_format = "PNG"
        owned.render.image_settings.color_mode = "RGB"
        owned.render.film_transparent = False
        owned.render.image_settings.compression = 60
        size = job["size"]
        for role in ("front", "oblique_a", "oblique_b", "neutral"):
            destination = directory / f"{role}.png"
            if role == "front" and job.get("archive_front_receipt"):
                archive = job["archive_front_receipt"]
                origin = Path(archive["file"]["path"])
                assert pin(origin) == archive["file"] and archive["resolution"] == [size, size]
                copyfile(origin, destination)
                results[role] = {**pin(destination), "width": size, "height": size, "reuse_of": pin(origin), "render_ns": 0}
                continue
            model = views["front" if role == "neutral" else role]
            camera.matrix_world = Matrix(model["matrix"])
            camera.data.ortho_scale = model["scale"]
            if role == "neutral":
                owned.view_layers[0].material_override = neutral_material()
            raw = directory / f"{role}.blender.png"
            owned.render.filepath = str(raw)
            before = now()
            bpy.ops.render.render(write_still=True, scene=owned.name)
            elapsed = now() - before
            scrub(raw, destination)
            results[role] = {**pin(destination), "width": size, "height": size,
                             "native_raster": pin(raw), "render_ns": elapsed}
    assert pin(source)["sha256"] == job["sha256"] and stable_native_binding(_identity(scene,obj,native)) == identity
    with (directory / "RENDER.json").open("x", encoding="utf8") as fp:
        json.dump({"status": "pass_readonly_source_bound_original_views", "views": views, "images": results,
                   "input": pin(source), "render_geometry_binding": identity, "units_m": scene.unit_settings.scale_length,
                   "actual_light_only_change": job.get("lighting"), "neutral": "EEVEE material override, original camera and lights",
                   "front_pose": scene.frame_current, "source_file_unchanged": True, "wall_ns": now()-start},
                  fp, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    path = Path(sys.argv[sys.argv.index("--")+1])
    run(json.loads(path.read_bytes()), path.parent)
