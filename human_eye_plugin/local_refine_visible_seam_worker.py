"""Render a bounded set of controlled views on the private worker's in-memory copy."""
import bpy
from mathutils import Vector
import numpy as np


def _front(config,source,meshes,folder,guard,render,name):
    directory = folder/name
    directory.mkdir()
    return render(config,source,meshes,directory,("portrait",),guard)["portrait"]


def _normal_control(config,source,obj,meshes,folder,guard,render):
    mesh = obj.data
    stored = mesh.attributes.get("custom_normal")
    if not mesh.has_custom_normals:
        return {"status":"no_authored_normals_present"}
    if (stored is None or stored.data_type != "INT16_2D" or stored.domain != "CORNER"
            or mesh.users != 1 or obj.modifiers or obj.mode != "OBJECT"):
        return {"status":"authored_normals_control_unverified"}
    encoded = np.empty(2*len(stored.data),dtype=np.int32)
    stored.data.foreach_get("value",encoded)
    mesh.attributes.remove(stored)
    mesh.update()
    bpy.context.view_layer.update()
    try:
        if mesh.has_custom_normals:
            raise ValueError("visible_seam_authored_normal_control_could_not_disable")
        photo = _front(config,source,meshes,folder,guard,render,"normal_only")
    finally:
        restored = mesh.attributes.new("custom_normal","INT16_2D","CORNER")
        restored.data.foreach_set("value",encoded)
        mesh.update()
        bpy.context.view_layer.update()
    checked = np.empty_like(encoded)
    restored.data.foreach_get("value",checked)
    if not mesh.has_custom_normals or not np.array_equal(checked,encoded):
        raise ValueError("visible_seam_original_authored_normals_not_restored")
    return {"status":"rendered","only":"custom_corner_normals_disabled","frame":photo}


def _lighting_control(config,source,meshes,folder,guard,render):
    allowed = [obj for obj in source.objects if obj.type == "LIGHT" and not obj.hide_render
               and not obj.parent and not obj.constraints and not obj.animation_data
               and obj.data.type in {"AREA","POINT","SPOT"} and obj.data.energy > 0]
    if not allowed:
        return {"status":"no_qualified_static_local_light"}
    lamp = min(allowed,key=lambda item:(-item.data.energy,item.name_full))
    saved = lamp.location.copy()
    camera = config["views"]["portrait"]
    up, back = Vector(camera["up"]),Vector(camera["back"])
    step = camera["scale"]*(.85*up.cross(back).normalized()+.25*up)
    lamp.location = saved + step
    bpy.context.view_layer.update()
    try:
        photo = _front(config,source,meshes,folder,guard,render,"lighting_only")
    finally:
        lamp.location = saved
        bpy.context.view_layer.update()
    if lamp.location != saved:
        raise ValueError("visible_seam_original_light_not_restored")
    return {"status":"rendered","only":"one_static_light_translation","lamp":lamp.name_full,
            "translation_world":list(step),"frame":photo}


def controls(config,source,obj,meshes,folder,guard,*,render):
    repeat = _front(config,source,meshes,folder,guard,render,"repeat")
    normal = _normal_control(config,source,obj,meshes,folder,guard,render)
    lighting = _lighting_control(config,source,meshes,folder,guard,render)
    return {"repeat":{"status":"rendered","only":"identical_settings","frame":repeat},
            "normal_only":normal,"lighting_only":lighting}
