"""Render the precise authorized crop framing with the actual production camera."""
from pathlib import Path
from importlib import import_module
from types import ModuleType
from hashlib import sha256
from time import perf_counter_ns
import json
import os
import sys

import bpy
import numpy as np

VISUAL_SHA = "781c2bd4ccf0c982b6c5cef632c58f0a5af1188f0367ab979f9518c8ef485c6c"


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    with path.open("x",encoding="utf8") as out:
        json.dump(value,out,indent=2)


def main(job_path):
    job=json.loads(job_path.read_bytes())
    work=job_path.parent
    snap=Path(bpy.data.filepath).resolve(strict=True)
    public_visual=Path(job["visual"])
    if sha(snap)!=job["source_sha256"] or sha(public_visual)!=VISUAL_SHA:
        raise ValueError("Tight render input or calibration changed")
    bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
    package=ModuleType("_m6_yanyite_public_read")
    package.__path__=[str(Path(job["product"])/"human_eye_plugin")]
    sys.modules[package.__name__]=package
    visual=import_module(package.__name__+".local_refine_visual")
    native=import_module(package.__name__+".local_refine_native")

    scene=bpy.context.scene
    obj=scene.objects[job["subject"]]
    if obj.mode!="OBJECT":
        raise ValueError("Actual input object mode is not eligible for ordinary shape control")
    stock=native.mesh_read(obj)
    geometry={"status":"read", "subject":obj.name,"file_sha256":job["source_sha256"],"role":job["role"],
              "frame":[scene.frame_current,scene.frame_subframe],"units_m":scene.unit_settings.scale_length,
              "evaluated_geometry_sha256":stock.geometry() if job["role"]=="current" else None,
              "authored_normals_present":stock.authored is not None,
              "authored_normal_bytes_sha256":sha256(stock.authored.tobytes()).hexdigest() if stock.authored is not None and job["role"]=="current" else None,
              "authored_normal_digest":native.arrays_digest(stock.authored) if job["role"]=="current" else None,
              "pid":os.getpid(),"geometry_code":str(Path(native.__file__).resolve()),
              "camera_code":str(Path(visual.__file__).resolve())}
    dump(work/"GEOMETRY.json",geometry)
    config=visual.validate(json.loads(public_visual.read_bytes()))
    size=config["size"]
    scene.render.engine="BLENDER_EEVEE"
    scene.render.resolution_percentage=100
    scene.render.resolution_x=scene.render.resolution_y=size
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB"
    scene.render.film_transparent=False
    camera_data=bpy.data.cameras.new("060 calibrated public camera")
    camera_data.type="ORTHO"
    camera_data.clip_start=.001
    camera_data.clip_end=100.
    camera=bpy.data.objects.new("060 calibrated public camera",camera_data)
    scene.collection.objects.link(camera)
    scene.camera=camera
    reports={}
    for role in ("front","target_angle"):
        readback=visual._set_camera(scene,camera,config["views"][role],size)
        before=perf_counter_ns()
        image=work/(role+".png")
        scene.render.filepath=str(image)
        bpy.ops.render.render(write_still=True)
        reports[role]={"camera_readback":readback,"path":str(image),"sha256":sha(image),"bytes":image.stat().st_size,
                       "render_wall_ns":perf_counter_ns()-before,"full_original":True}
    dump(work/"CAMERAS.json",reports)


if __name__=="__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))

