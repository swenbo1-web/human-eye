"""Temporary, fixed-camera eye views over the current native source."""
from __future__ import annotations

from contextlib import contextmanager
from time import perf_counter_ns

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

UP = Vector((0, 0, 1))
# The broad front framing and side angles are the previous public camera registration.
FRAMES = {
    "portrait": {"target": (-.51, 1.422, 1.505), "back": (1, 0, 0), "scale": .235},
    "front": {"target": (-.49, 1.4205, 1.505), "back": (1, 0, 0), "scale": .112},
    "target_angle": {"target": (-.51, 1.425, 1.503), "back": (1, .43, .07), "scale": .118},
    "reference_angle": {"target": (-.51, 1.415, 1.503), "back": (1, -.43, .07), "scale": .118},
}
EYES = {
    "reference": (-.48536406334685234, 1.399188791998673, 1.5057778386366083),
    "target": (-.4772753302159002, 1.43574434741478, 1.5057778386366083),
}
SIZE = 720
CROP = (204, 180)


def camera_in_scene(scene, camera, view):
    spec = FRAMES[view]
    back = Vector(spec["back"]).normalized()
    right = UP.cross(back).normalized()
    up = back.cross(right)
    camera.location = Vector(spec["target"]) + 3 * back
    camera.rotation_euler = Matrix((right, up, back)).transposed().to_euler()
    camera.data.ortho_scale = spec["scale"]
    scene.view_layers[0].update()
    return camera


def studio_lights(scene):
    aim = Vector(FRAMES["front"]["target"])
    items = []
    for label, offset, power, size in (
            ("key", (.52, -.34, .53), 18, .50),
            ("fill", (.42, .46, .16), 9, .58),
            ("top", (.02, .00, .55), 7, .38)):
        data = bpy.data.lights.new(f"Local inspection {label}", "AREA")
        light = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(light)
        light.location = aim + Vector(offset)
        light.rotation_euler = (aim - light.location).to_track_quat("-Z", "Y").to_euler()
        data.energy, data.size = power, size
        items.append(light)
    return items


@contextmanager
def studio():
    scene = bpy.data.scenes.new("Private local inspection")
    world = scene.world = bpy.data.worlds.new("Private local studio")
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (.36, .36, .36, 1)
    background.inputs["Strength"].default_value = .5
    world.color = (.20, .20, .20)
    camera_data = bpy.data.cameras.new("Private registered viewpoint")
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera_data.type = "ORTHO"
    camera_data.clip_start, camera_data.clip_end = .01, 8
    lighting = studio_lights(scene)
    render = scene.render
    render.resolution_x = render.resolution_y = SIZE
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    render.threads_mode, render.threads = "FIXED", 2
    render.film_transparent = False
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.color_depth = "8"
    render.image_settings.compression = 20
    render.use_compositing = False
    render.use_sequencer = False
    scene.eevee.taa_render_samples = 12
    shade = scene.display.shading
    shade.light = "STUDIO"
    shade.color_type = "SINGLE"
    shade.single_color = (.61, .61, .61)
    shade.background_type = "WORLD"
    shade.show_shadows = True
    # Avoid adding screen-space cavity marks to an already subtle indentation.
    shade.show_cavity = False
    try:
        yield scene, camera
    finally:
        light_data = [obj.data for obj in lighting]
        bpy.data.scenes.remove(scene)
        for obj in [camera, *lighting]:
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.cameras.remove(camera_data)
        for data in light_data:
            bpy.data.lights.remove(data)
        bpy.data.worlds.remove(world)


def project(scene, camera, world):
    point = world_to_camera_view(scene, camera, Vector(world))
    return [point.x * SIZE, (1 - point.y) * SIZE]


def crop_window(center):
    x, y = center
    width, height = CROP
    left = max(0, min(SIZE - width, round(x) - width // 2))
    top = max(0, min(SIZE - height, round(y + 16) - height // 2))
    return [left, top, left + width, top + height]


def render_view(scene, camera, role, style, output):
    camera_in_scene(scene, camera, role)
    scene.render.engine = "BLENDER_EEVEE" if style == "material" else "BLENDER_WORKBENCH"
    scene.render.filepath = str(output)
    start = perf_counter_ns()
    bpy.ops.render.render(write_still=True, scene=scene.name)
    return {"view": role, "style": style, "world_camera": [list(row) for row in camera.matrix_world],
            "scale": FRAMES[role]["scale"], "resolution": [SIZE, SIZE],
            "eyes": {which: project(scene, camera, anchor) for which, anchor in EYES.items()},
            "render_ns": perf_counter_ns() - start, "file": output.name}
