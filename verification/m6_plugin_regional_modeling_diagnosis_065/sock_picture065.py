"""Capture original v7 legs from fixed ordinary orthographic views in both poses."""

from hashlib import file_digest
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np


def sha(file):
    with Path(file).open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def run(out,frozen,arrays):
    started=perf_counter_ns()
    setup=json.loads(frozen.read_bytes())
    scene=bpy.context.scene
    source=Path(bpy.data.filepath)
    if sha(source)!=setup["source_sha256"]:
        raise ValueError("Camera capture must load exactly the frozen v7 source")
    body=scene.objects[setup["object_name"]]
    current=(scene.frame_current,scene.frame_subframe)
    camera=bpy.data.objects.new("065 QA camera",bpy.data.cameras.new("065 QA camera"))
    scene.collection.objects.link(camera)
    camera.data.type="ORTHO"
    scene.camera=camera
    scene.render.engine="BLENDER_WORKBENCH"
    scene.render.resolution_x=900
    scene.render.resolution_y=900
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    scene.render.film_transparent=False
    shade=scene.display.shading
    shade.color_type="SINGLE"
    shade.single_color=(.65,.67,.70)
    shade.light="STUDIO"
    shade.show_shadows=True
    shade.show_cavity=True
    shade.show_specular_highlight=False
    shade.background_type="WORLD"
    local=np.load(arrays,allow_pickle=False)
    transform=np.asarray(setup["rest_matrix_world"])
    originals=local["local"]@transform[:3,:3].T+transform[:3,3]
    membership=np.zeros(len(originals),dtype=bool)
    for leg in setup["bounds"]:
        a,b=map(np.asarray,(leg["above_ankle"],leg["above_knee"]))
        d=b-a
        assert np.dot(d,d)>0
        q=originals-a-np.clip((originals-a)@d/np.dot(d,d),0.,1.)[:,None]*d
        membership|=np.linalg.norm(q,axis=1)<=leg["radius_m"]
    extents=[]
    for name in ("posed_world","flex_posed_world"):
        points=local[name][membership]
        extents.append(np.asarray([points.min(axis=0),points.max(axis=0)]))
    dimensions=np.max([bounds[1]-bounds[0] for bounds in extents],axis=0)
    zoom=1.15*float(max(dimensions))
    evidence=[]

    def view(denomination,frame,center,view_dir,scale):
        begin=perf_counter_ns()
        scene.frame_set(frame)
        center=Vector(center)
        orientation=Vector(view_dir).normalized()
        camera.location=center+orientation*4.
        camera.rotation_euler=(-orientation).to_track_quat("-Z","Y").to_euler()
        camera.data.ortho_scale=scale
        frame_stamp={"position":list(camera.location),"rotation":list(camera.rotation_euler),"scale":scale}
        file=out/f"{denomination}.png"
        scene.render.filepath=str(file)
        bpy.ops.render.render(write_still=True)
        evidence.append({"name":denomination,"frame":frame,"camera":frame_stamp,"path":str(file),
                         "sha256":sha(file),"wall_ns":perf_counter_ns()-begin})

    for frame,bounds in zip(setup["pose_frames"],extents,strict=True):
        center=bounds.mean(axis=0)
        view(f"frame_{frame}_front",frame,center,(0,-1,0),zoom)
        view(f"frame_{frame}_back",frame,center,(0,1,0),zoom)
    scene.frame_set(setup["pose_frames"][0])
    actual=body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    bounds=np.asarray([list(actual.matrix_world@Vector(corner)) for corner in actual.bound_box])
    view("original_overview",setup["pose_frames"][0],(bounds.min(axis=0)+bounds.max(axis=0))/2.,
         (.13,-1.,.06),float(np.max(np.ptp(bounds,axis=0))*1.15))
    scene.frame_set(current[0],subframe=current[1])
    if sha(source)!=setup["source_sha256"]:
        raise ValueError("Camera capture changed disk source")
    with (out/"ACTUAL_PICTURES.json").open("x",encoding="utf8") as stream:
        json.dump({"status":"read_only_native_v7_rendered","source_sha256":sha(source),"images":evidence,
                   "actual_renders":len(evidence),"world_scale_m":zoom,"frozen_pose_scope":sha(frozen),
                   "source_unchanged":True,"wall_ns":perf_counter_ns()-started},stream,indent=2)


if __name__=="__main__":
    output,freeze,arrays=[Path(v) for v in sys.argv[sys.argv.index("--")+1:]]
    run(output,freeze,arrays)
