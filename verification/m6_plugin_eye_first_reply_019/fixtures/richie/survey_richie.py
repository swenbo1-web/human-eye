"""Read-only source/camera discovery for the fixed Richie archive."""

import json
from pathlib import Path
from time import perf_counter_ns
import math
import os
import sys

import bpy
from mathutils import Vector


def main(out):
    start = perf_counter_ns()
    subject = max((o for o in bpy.context.scene.objects if o.type == "MESH"),
                  key=lambda o: len(o.data.vertices))
    scene = bpy.context.scene
    result = dict(input=bpy.data.filepath, pid=os.getpid(),
                  subject=subject.name, source_scene=scene.name, declutter_objects=[],
                  save_camera=scene.camera.name if scene.camera else None,
                  lights=[dict(name=o.name,type=o.data.type,location=list(o.location))
                          for o in scene.objects if o.type=="LIGHT"],
                  scene_units=dict(system=scene.unit_settings.system,scale_length=scene.unit_settings.scale_length),
                  images=[dict(name=i.name, source=i.source, path=i.filepath,
                               packed=[p.filepath for p in i.packed_files], size=list(i.size))
                          for i in bpy.data.images if i.source=="FILE"])
    for obj in scene.objects:
        row=dict(name=obj.name,type=obj.type,matrix=[list(x) for x in obj.matrix_world],hide_render=obj.hide_render,
                 vertex_groups=[g.name for g in obj.vertex_groups],modifiers=[x.type for x in obj.modifiers])
        if obj.type=="MESH":
            mesh=obj.data
            x=[obj.matrix_world @ Vector(tuple(y)) for y in obj.bound_box]
            row.update(vertices=len(mesh.vertices),polygons=len(mesh.polygons), custom=mesh.has_custom_normals,
                       uv=[layer.name for layer in mesh.uv_layers], bounds=[[min(p[d] for p in x) for d in range(3)],
                                                   [max(p[d] for p in x) for d in range(3)]])
        result["declutter_objects"].append(row)
    with (out/"SURVEY.json").open("x",encoding="utf8") as fp:
        json.dump(result,fp,ensure_ascii=False,indent=2)
    for o in scene.objects:
        if o != subject and o.type == "MESH":
            o.hide_render = True
    scene.render.engine="BLENDER_WORKBENCH"
    scene.display.shading.light="STUDIO"
    scene.display.shading.color_type="TEXTURE"
    scene.display.shading.show_shadows=False
    scene.display.shading.show_cavity=False
    scene.render.resolution_x=scene.render.resolution_y=512
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    scene.render.film_transparent=False
    scene.render.use_compositing=False
    scene.render.use_sequencer=False
    matrix=subject.matrix_world
    bounds=[matrix@Vector(tuple(v)) for v in subject.bound_box]
    low,high=(Vector([func(x[i] for x in bounds) for i in range(3)]) for func in (min,max))
    height=high.z-low.z
    target=(low+high)/2
    target.z=high.z-.10*height
    cam=bpy.data.objects.new("Survey camera",bpy.data.cameras.new("Survey"))
    scene.collection.objects.link(cam)
    scene.camera=cam
    cam.data.type="ORTHO"
    cam.data.ortho_scale=.31*height
    cam.data.clip_start=.001*height
    cam.data.clip_end=4*height
    for k,theta in enumerate((0,90,180,270),1):
        offset=Vector((math.cos(math.radians(theta)),math.sin(math.radians(theta)),0))*height
        cam.location=target+offset
        cam.rotation_euler=(-offset).to_track_quat("-Z","Y").to_euler()
        bpy.context.view_layer.update()
        scene.render.filepath=str(out/f"{k:02}.png")
        bpy.ops.render.render(write_still=True)
    (out/"EXIT.json").write_text(json.dumps(dict(pid=os.getpid(),elapsed_ns=perf_counter_ns()-start)),encoding="utf8")


if __name__=="__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
