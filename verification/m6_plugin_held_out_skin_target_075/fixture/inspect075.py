"""Import the two pinned scans and render orthographic anatomical intake views."""
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Matrix, Vector
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_visible_seam_reference_072"/"independent"))
from fixture import column,pin,put,read

AXES={"+X":((1,0,0),(0,0,1)),"-X":((-1,0,0),(0,0,1)),
      "+Y":((0,1,0),(0,0,1)),"-Y":((0,-1,0),(0,0,1)),
      "+Z":((0,0,1),(0,1,0)),"-Z":((0,0,-1),(0,1,0))}


def import_scan(source,kind):
    delete=set(bpy.data.objects)
    scene=bpy.context.scene
    if kind=="artec":
        bpy.ops.wm.ply_import(filepath=source["path"])
    else:
        bpy.ops.import_scene.gltf(filepath=source["path"])
    new=[x for x in bpy.data.objects if x not in delete and x.type=="MESH" and x.name in scene.objects]
    if len(new)!=1:
        raise ValueError("Expected one world-registered mesh")
    obj=new[0]
    for existing in delete:
        bpy.data.objects.remove(existing,do_unlink=True)
    bpy.context.view_layer.update()
    m=obj.data
    m.calc_loop_triangles()
    matrix=np.asarray(obj.matrix_world,dtype=float)
    points=column(m.vertices,"co",3,np.float32).astype(float)@matrix[:3,:3].T+matrix[:3,3]
    faces=column(m.loop_triangles,"vertices",3,np.int32)
    topology={"polygons":column(m.loop_triangles,"polygon_index",1,np.int32),
              "loops":column(m.loop_triangles,"loops",3,np.int32),
              "edges":column(m.edges,"vertices",2,np.int32),
              "slots":column(m.polygons,"material_index",1,np.int32),
              "smooth":column(m.polygons,"use_smooth",1,np.bool_),
              **{f"uv_{idx}":column(uv.uv,"vector",2,np.float32) for idx,uv in enumerate(m.uv_layers)}}
    return obj,points,faces,topology


def set_render(scene,size):
    scene.render.engine="BLENDER_WORKBENCH"
    scene.render.resolution_x=scene.render.resolution_y=size
    scene.render.resolution_percentage=100
    scene.render.film_transparent=False
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB"
    scene.display.render_aa="8"
    look=scene.display.shading
    look.light="STUDIO"
    look.studiolight_rotate_z=0.
    look.color_type="SINGLE"
    look.single_color=(.65,.60,.56)
    look.show_cavity=True
    look.cavity_type="BOTH"
    look.curvature_ridge_factor=1.
    look.curvature_valley_factor=1.2
    look.background_type="WORLD"
    scene.world.color=(.045,.045,.045)
    scene.view_settings.view_transform="Standard"


def add_camera(scene,name,center,back,up,scale):
    back=Vector(back).normalized()
    right=Vector(up).cross(back).normalized()
    up=back.cross(right)
    rotation=Matrix((right,up,back)).transposed().to_4x4()
    center=Vector(center)
    rotation.translation=center+back*scale*2
    camera=bpy.data.objects.new(name,bpy.data.cameras.new(name))
    scene.collection.objects.link(camera)
    camera.matrix_world=rotation
    camera.data.type="ORTHO"
    camera.data.ortho_scale=scale
    camera.data.clip_end=scale*6.
    return camera


def render(scene,path,camera):
    began=perf_counter_ns()
    scene.camera=camera
    scene.render.filepath=str(path)
    if bpy.ops.render.render(write_still=True)!={"FINISHED"}:
        raise ValueError("Blender failed to render a native intake view")
    return {"file":pin(path),"camera":np.asarray(camera.matrix_world,dtype=float).tolist(),
            "scale":float(camera.data.ortho_scale),"size":scene.render.resolution_x,"time_ns":perf_counter_ns()-began}


def main(p):
    began=perf_counter_ns()
    job=read(p)
    if pin(job["source"]["path"])!=job["source"]:
        raise ValueError("Pinned scan changed")
    obj,points,faces,topology=import_scan(job["source"],job["kind"])
    scene=bpy.context.scene
    extent=np.ptp(points,axis=0)
    center=(points.min(axis=0)+points.max(axis=0))/2
    scale=1.135*float(extent.max())
    set_render(scene,640)
    frames={}
    for label,(back,up) in AXES.items():
        camera=add_camera(scene,label,center,back,up,scale)
        frames[label]=render(scene,p.parent/(label.replace("+","pos").replace("-","neg")+".png"), camera)
    data=p.parent/"HEALTHY_NATIVE.npz"
    np.savez_compressed(data,positions=points,faces=faces,**topology)
    result={"source":job["source"],"kind":job["kind"],"native_record":pin(data),"vertices":len(points),
            "triangles":len(faces),"color_attributes":[row.name for row in obj.data.color_attributes],
            "uv_layers":[row.name for row in obj.data.uv_layers],"materials":[row.name for row in obj.data.materials],
            "has_custom_normal":obj.data.has_custom_normals,"extent":extent.tolist(),"center":center.tolist(),
            "views":frames,"wall_ns":perf_counter_ns()-began}
    put(p.parent/"INTAKE.json",result)


if __name__=="__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
