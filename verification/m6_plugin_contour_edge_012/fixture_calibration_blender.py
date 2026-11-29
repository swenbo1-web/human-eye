"""Generate/read back the small independent zero-model 012 client calibration asset."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import bpy

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_reference_contour_011"))
from fixture_native import camera_facts, object_facts, write_json
from fixture_render import configure_front, render_front


def build(folder):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16,ring_count=8,radius=.169,location=(0,0,.50))
    orb=bpy.context.object
    orb.name="Sample"
    orb.data.materials.clear()
    bpy.ops.mesh.primitive_cube_add(size=.13,location=(0,.28,.42))
    block=bpy.context.object
    block.name="Marker"
    block.data.materials.clear()
    scene=bpy.context.scene
    configure_front(scene,dict(target=[0,0,.5],offset=[3,0,0],scale=1.10,resolution=[1000,1400]))
    scene.render.filepath="//preview.png"
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/"current.blend"),relative_remap=False)
    render_front(folder/"reference.png")


def reopen(folder):
    scene=bpy.context.scene
    meshes=[o for o in scene.objects if o.type=="MESH"]
    assert sorted(o.name for o in meshes)==["Marker","Sample"]
    bpy.context.view_layer.update()
    write_json(folder/"NATIVE.json",dict(status="independently_reopened",
        camera=camera_facts(scene), mesh_facts=[object_facts(o) for o in meshes],
        loaded_basename=Path(bpy.data.filepath).name, purpose="common read-only tool calibration"))
    render_front(folder/"validating_front.png")


if __name__=="__main__":
    task, folder=sys.argv[sys.argv.index("--")+1:]
    {"build":build,"reopen":reopen}[task](Path(folder))
