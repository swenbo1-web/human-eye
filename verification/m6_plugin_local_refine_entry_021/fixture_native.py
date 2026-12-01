"""Independent factory Blender readback of a real 021 before file or delivered copy."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_scene_find_local_pull_017/wind"))
from prepare_wind import fixture, labels, original_render
from wind_mesh import current, rows
from wind_native import native_packet

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021").resolve()
VIEWS=("front","target_angle","portrait")
pin, save = fixture.file_pin, fixture.save

def read(path):
    return json.loads(Path(path).read_bytes())


def key_arrays(obj):
    data = obj.data
    keys = data.shape_keys
    if keys is None:
        return [], np.zeros((0,len(data.vertices),3),dtype=np.float32)
    descriptors, coords = [], []
    for key in keys.key_blocks:
        positions = rows(key.data,"co",3,np.float32)
        descriptors.append({"name":key.name, "value":key.value, "mute":key.mute,
                            "relative_to":key.relative_key.name if key.relative_key else None,
                            "vertex_group":key.vertex_group, "slider_min":key.slider_min, "slider_max":key.slider_max,
                            "coordinates_sha256":hashlib.sha256(positions.tobytes()).hexdigest()})
        coords.append(positions)
    return descriptors,np.stack(coords)


def frames(scene, output):
    original_render.SIZE=1440
    original_render.CROP=(408,360)
    for_render=[obj for obj in scene.objects if obj.type=="MESH" and not obj.hide_render]
    result={}
    with original_render.studio() as (studio, camera):
        for obj in for_render:
            studio.collection.objects.link(obj)
        studio.frame_set(scene.frame_current, subframe=scene.frame_subframe)
        for view in VIEWS:
            path=output/f"{view}.png"
            frame=original_render.render_view(studio,camera,view,"material",path)
            result[view]={**frame, "image":pin(path), "target_crop":original_render.crop_window(frame["eyes"]["target"])}
    return result


def exercise_registered_key(obj, original, name):
    keys=obj.data.shape_keys
    active=keys.key_blocks.get(name) if name and keys else None
    if active is None or not active.value or active.is_property_readonly("value"):
        return None
    saved=active.value
    initial_ns=perf_counter_ns()
    try:
        active.value=0.0
        obj.data.update()
        bpy.context.view_layer.update()
        disabled=current(obj).digest
    finally:
        active.value=saved
        obj.data.update()
        bpy.context.view_layer.update()
    return {"key":active.name,"reopened_initial_value":saved,"disabled_value_used":0.0,
            "zero_weight_geometry_sha256":disabled,"restored_value":active.value,
            "restored_geometry_exact":current(obj).digest==original.digest,
            "wall_ns":perf_counter_ns()-initial_ns}


def owned_objects(scene):
    return [{"name":obj.name,"type":obj.type,"transform":[list(row) for row in obj.matrix_world],
             "hide_viewport":obj.hide_viewport, "hide_render":obj.hide_render,
             "custom_properties":{key:repr(obj[key]) for key in obj.keys()}} for obj in sorted(scene.objects,key=lambda i:i.name)]


def run(job):
    before,cpu=perf_counter_ns(),process_time_ns()
    job=Path(job).resolve(strict=True)
    req=read(job)
    inp=pin(bpy.data.filepath)
    output=job.parent
    if (not output.is_relative_to(ROOT/"fixture") or not Path(inp["path"]).is_relative_to(ROOT)
            or inp!=req["input"]):
        raise ValueError("Independent inspector requires the registered isolated copy")
    scope=read(ROOT/"fixture/REGISTRATION.json")
    scene=bpy.context.scene
    obj=scene.objects.get(scope["object_name"])
    if obj is None or obj.type!="MESH":
        raise ValueError("Named source object disappeared on independent reopen")
    start_mode=obj.mode
    if start_mode!="OBJECT":
        if bpy.context.view_layer.objects.active!=obj or start_mode!="SCULPT":
            raise ValueError("Unexpected native editing mode on reopen")
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    accepted=current(obj)
    points=output/"EVALUATED.npz"
    native_packet(points,accepted)
    descriptors,coords=key_arrays(obj)
    data=output/"SHAPE_KEYS.npz"
    with data.open("xb") as target:
        np.savez_compressed(target,key_coordinates=coords)
    survey=fixture.survey({"object":obj.name},output)
    properties=labels.functional_state(obj)
    attrs=owned_objects(scene)
    states={"input":inp,"pid":os.getpid(),"blender":bpy.app.version_string,
            "saved_source_object":obj.name,"object_session_uid":int(obj.session_uid),
            "origin_mode":start_mode,"read_mode":obj.mode,"registered_frame":[scene.frame_current,scene.frame_subframe],
            "meters_per_scene_unit":scene.unit_settings.scale_length,"mesh_datablock":obj.data.name,
            "active_shape_key_index":obj.active_shape_key_index,
            "active_key_editable": bool(obj.data.shape_keys and obj.active_shape_key and obj.data.library is None
                                        and not obj.active_shape_key.is_property_readonly("value")),
            "key_blocks":descriptors,"key_coordinates":pin(data),"base_survey":survey,
            "mesh_functional_state":properties,"mesh_input_arrays":pin(points),
            "evaluated_geometry_sha256":accepted.digest,
            "evaluated_positions_sha256":hashlib.sha256(accepted.points.tobytes()).hexdigest(),
            "scene_objects":attrs,
            "scene_custom_properties":{key:scene[key] for key in scene.keys()}}
    states["independent_editable_key_check"]=exercise_registered_key(obj,accepted,req["exercise_key"])
    if req["render"]:
        states["views"]=frames(scene,output)
    if inp!=pin(bpy.data.filepath) or current(obj).digest!=accepted.digest or owned_objects(scene)!=attrs:
        raise ValueError("The independent renderer or inspector changed its native material")
    states.update(wall_ns=perf_counter_ns()-before,cpu_ns=process_time_ns()-cpu)
    save(output/"NATIVE_REOPEN.json",states)


if __name__=="__main__":
    run(sys.argv[sys.argv.index("--")+1])
