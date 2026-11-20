"""Construct an isolated synthetic nonunit-transform mesh for real I/O tests."""

import argparse
import json
from pathlib import Path
import sys
import time
import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from blender_common import execution_metadata,file_identity,output_path,write_json


def main():
    started,cpu=time.perf_counter(),time.process_time()
    parser=argparse.ArgumentParser()
    parser.add_argument("--job",required=True)
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    job=json.loads(Path(args.job).read_bytes())
    target=output_path(job["output_blend"],require_new=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    n=10
    vertices=[((x-4.5)*.018,(y-4.5)*.018,0.) for y in range(n) for x in range(n)]
    faces=[]
    for y in range(n-1):
        for x in range(n-1):
            i=y*n+x
            faces.extend(((i,i+1,i+n+1),(i,i+n+1,i+n)))
    mesh=bpy.data.meshes.new("mesh")
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    values=mesh.attributes.new("m6_source_id","INT","POINT")
    values.data.foreach_set("value",np.arange(len(vertices),dtype=np.int32))
    obj=bpy.data.objects.new("surface",mesh)
    scene=bpy.context.scene
    scene.collection.objects.link(obj)
    obj.location=(.612,-.533,.437)
    obj.rotation_euler=(.43,-.28,.31)
    obj.scale=(.71,1.29,.91)
    bpy.context.view_layer.objects.active=obj
    obj.select_set(True)
    bpy.context.view_layer.update()
    material=bpy.data.materials.new("material")
    material.diffuse_color=(.65,.65,.65,1.)
    mesh.materials.append(material)
    if scene.world is None:
        scene.world=bpy.data.worlds.new("world")
    scene.render.threads_mode="FIXED"
    scene.render.threads=1
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(target),check_existing=False,relative_remap=False)
    write_json(job["receipt_path"],dict(status="saved",output_blend=file_identity(target),
        execution=execution_metadata(__file__,started,cpu)))
    print("Synthetic surface saved")


if __name__=="__main__":
    main()
