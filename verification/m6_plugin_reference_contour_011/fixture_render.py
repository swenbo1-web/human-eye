"""Configure and render the public front camera in an isolated Blender scene."""

from __future__ import annotations

import bpy
from mathutils import Vector


def configure_front(scene, registration):
    camera_data = bpy.data.cameras.new("Reference camera")
    camera = bpy.data.objects.new("Reference camera", camera_data)
    scene.collection.objects.link(camera)
    target = Vector(registration["target"])
    offset = Vector(registration["offset"])
    camera.location = target + offset
    camera.rotation_euler = (-offset).to_track_quat("-Z", "Y").to_euler()
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = registration["scale"]
    camera_data.clip_start = 0.01
    camera_data.clip_end = 10
    scene.camera = camera

    for obj in scene.objects:
        if obj.type == "LIGHT":
            obj.hide_render = True
    world = bpy.data.worlds.new("Reference environment")
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (.69, .71, .75, 1)
    background.inputs["Strength"].default_value = .38
    lights = (("Key", (1.5, -1.6, 2), 95, 1.6),
              ("Fill", (1.8, 1.8, 1.3), 55, 1.8),
              ("Rim", (-1.2, .8, 2.2), 85, 1.1))
    for label, location, energy, size in lights:
        data = bpy.data.lights.new(label, "AREA")
        obj = bpy.data.objects.new(label, data)
        scene.collection.objects.link(obj)
        obj.location = location
        obj.rotation_euler = (Vector((0, 0, .6))-obj.location).to_track_quat("-Z", "Y").to_euler()
        data.energy, data.size = energy, size
        data.shape = "DISK"
    scene.render.resolution_x, scene.render.resolution_y = registration["resolution"]
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 25
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 12
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    bpy.context.view_layer.update()


def render_front(path, scene=None):
    """Render the saved public scene.camera, including actual visible clutter."""
    scene = scene or bpy.context.scene
    previous_path = scene.render.filepath
    try:
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
    finally:
        scene.render.filepath = previous_path
