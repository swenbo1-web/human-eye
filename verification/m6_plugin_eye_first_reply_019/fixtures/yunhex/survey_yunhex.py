"""Survey the supplied Yunhex source in a separate non-writing Blender process."""

from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np


SOURCE_SHA = "f25116e94a56018afa97f2f3bd12307934b4103d972526a329f5ca3c36d48b3f"
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019/fixtures/yunhex").resolve()


def pin(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return {"path": str(path), "bytes": len(data), "sha256": sha256(data).hexdigest()}


def write(path, body):
    with Path(path).open("x", encoding="utf8") as stream:
        json.dump(body, stream, ensure_ascii=False, indent=2, allow_nan=False)


def points(obj):
    world = np.array(obj.matrix_world, dtype=np.float64)
    local = np.array([tuple(v.co) for v in obj.data.vertices], dtype=np.float64)
    return local @ world[:3,:3].T + world[:3,3]


def snapshot(out):
    start = perf_counter_ns()
    source = pin(bpy.data.filepath)
    if source["sha256"] != SOURCE_SHA or source["bytes"] != 11841644:
        raise ValueError("The supplied Yunhex archive hash or size differs")
    scene = bpy.context.scene
    objects = []
    for obj in scene.objects:
        row = {"name":obj.name,"type":obj.type,"data":obj.data.name if obj.data else None,
               "hide_render":obj.hide_render,"hide_viewport":obj.hide_viewport,
               "properties":list(obj.keys()),"modifiers":[[m.type,m.show_render] for m in obj.modifiers],
               "matrix":[list(k) for k in obj.matrix_world]}
        if obj.type == "MESH" and len(obj.data.vertices):
            coords = points(obj)
            row.update(vertices=len(coords), faces=len(obj.data.polygons),
                       bounds=[coords.min(axis=0).tolist(),coords.max(axis=0).tolist()],
                       uv_layers=list(obj.data.uv_layers.keys()), shape_keys=list(obj.data.shape_keys.key_blocks.keys())
                       if obj.data.shape_keys else [], materials=[m.name for m in obj.data.materials],
                       has_custom_normal=obj.data.has_custom_normals)
        objects.append(row)
    imgs = [{"name":i.name,"source":i.source,"path":i.filepath,"packed":[sha256(p.packed_file.data).hexdigest()
              for p in i.packed_files],"users":i.users} for i in bpy.data.images]
    payload = {"source":source,"pid":os.getpid(),"scene":scene.name,"mesh_material_users":objects,
               "metadata":{"texts":list(bpy.data.texts.keys()),"libraries":list(bpy.data.libraries.keys()),
                           "images":imgs},"blender":bpy.app.version_string,"unit":scene.unit_settings.scale_length}
    write(out / "SOURCE.json", payload)
    candidates = [o for o in scene.objects if o.type == "MESH" and not o.hide_render and len(o.data.vertices)>1000]
    obj = max(candidates,key=lambda o:len(o.data.vertices))
    vs = points(obj)
    low, high = vs.min(axis=0),vs.max(axis=0)
    z = high[2] - .095
    top = vs[vs[:,2]>=z-.055]
    cx, cy = ((top.min(axis=0)+top.max(axis=0))/2)[:2]
    target = Vector((cx,cy,z))
    camera = bpy.data.objects.new("Survey Camera",bpy.data.cameras.new("Survey Camera"))
    scene.collection.objects.link(camera)
    camera.data.type, camera.data.ortho_scale = "ORTHO", .32
    camera.data.clip_start,camera.data.clip_end = .001,3
    scene.camera=camera
    scene.render.engine="BLENDER_WORKBENCH"
    scene.render.resolution_x=scene.render.resolution_y=520
    scene.render.resolution_percentage=100
    scene.render.use_compositing=scene.render.use_sequencer=False
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB"
    scene.display.shading.light="STUDIO"
    scene.display.shading.color_type="SINGLE"
    scene.display.shading.show_cavity=True
    scene.display.shading.show_shadows=False
    scene.display.shading.single_color=(.6,.64,.69)
    scene.view_settings.view_transform="Standard"
    for key, direction in (("plus_x",(1,0,0)), ("minus_x",(-1,0,0)), ("plus_y",(0,1,0)), ("minus_y",(0,-1,0))):
        vec=Vector(direction)
        camera.location=target+.62*vec
        camera.rotation_euler=(-vec).to_track_quat("-Z","Y").to_euler()
        bpy.context.view_layer.update()
        scene.render.filepath=str(out/(key+".png"))
        bpy.ops.render.render(write_still=True)
        payload.setdefault("views",{})[key]={"matrix_world":[list(k) for k in camera.matrix_world],
            "ortho_scale":camera.data.ortho_scale,"resolution":[520,520],"image":pin(scene.render.filepath)}
    payload.update(survey_subject=obj.name,target=list(target),wall_ns=perf_counter_ns()-start)
    write(out/"SURVEY.json",payload)


if __name__ == "__main__":
    out=Path(sys.argv[sys.argv.index("--")+1]).resolve(strict=True)
    if not out.is_relative_to(RAW):
        raise ValueError("Survey outside its private evidence root")
    snapshot(out)
