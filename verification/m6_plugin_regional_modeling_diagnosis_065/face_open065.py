"""Read the source pose and render broad face context from genuinely opened Blender files."""
from hashlib import sha256
from pathlib import Path
import json
import os
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector


def sha(file):
    return sha256(file.read_bytes()).hexdigest()


def save(path, value):
    with path.open("x",encoding="utf8") as out:
        json.dump(value,out,ensure_ascii=False,indent=2)


def broad(world):
    lo=[min(point[axis] for point in world) for axis in range(3)]
    hi=[max(point[axis] for point in world) for axis in range(3)]
    return [lo,hi]


def views(scene,obj,role):
    if role!="fengchi":
        camera=scene.camera
        if camera is None or camera.data.type!="ORTHO":
            raise ValueError("Face control lacks its actual public front camera")
        return [("front",camera.matrix_world.copy(),float(camera.data.ortho_scale))]
    lo,hi=broad([obj.matrix_world @ Vector(corner) for corner in obj.bound_box])
    upper=Vector(((lo[0]+hi[0])/2,(lo[1]+hi[1])/2,hi[2]-.095))
    transforms=[]
    from mathutils import Matrix
    for name,back in (("pos_x",(1,0,0)),("neg_x",(-1,0,0)),("pos_y",(0,1,0)),("neg_y",(0,-1,0))):
        axis=Vector(back)
        transform=(-axis).to_track_quat("-Z","Y").to_matrix().to_4x4()
        transform.translation=upper+axis*2
        transforms.append((name,transform,.28))
    return transforms


def bracket_lights(scene,target,back,right,up,variant):
    for light in scene.objects:
        if light.type=="LIGHT":
            light.hide_render=True
    changes=((.35,.40,600),(-.50,.20,210)) if variant=="lighting_only" else ((-.4,.45,430),(.45,.3,250))
    for index,(x,y,power) in enumerate(changes):
        panel=bpy.data.lights.new(f"065 broad task light {index}",type="AREA")
        panel.energy=power
        panel.shape="DISK"
        panel.size=.85
        lamp=bpy.data.objects.new(panel.name,panel)
        scene.collection.objects.link(lamp)
        lamp.location=target+back*.7+right*x+up*y
        lamp.rotation_euler=(target-lamp.location).to_track_quat("-Z","Y").to_euler()
    return changes


def main(job_path):
    t0=perf_counter_ns()
    data=json.loads(job_path.read_bytes())
    file=Path(bpy.data.filepath).resolve(strict=True)
    if file!=Path(data["input"]).resolve(strict=True) or sha(file)!=data["sha256"]:
        raise ValueError("Incorrect real Blender source")
    bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
    scene=bpy.context.scene
    subjects=[obj for obj in scene.objects if obj.type=="MESH" and not obj.hide_get() and not obj.hide_render]
    if len(subjects)!=1:
        raise ValueError("Expected one independently registered visible coarse character")
    obj=subjects[0]
    want=views(scene,obj,data["role"])
    scene.render.engine="BLENDER_EEVEE"
    scene.render.resolution_x=scene.render.resolution_y=700
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB"
    scene.render.film_transparent=False
    scene.view_settings.exposure=-2.
    receipts={}
    for name,pose,scale in want:
        view=bpy.data.cameras.new("065 broad orthographic observation")
        view.type="ORTHO"
        view.ortho_scale=scale
        view.clip_start=.001
        view.clip_end=20.
        cam=bpy.data.objects.new(view.name,view)
        scene.collection.objects.link(cam)
        cam.matrix_world=pose
        scene.camera=cam
        back=pose.to_3x3().col[2]
        right=pose.to_3x3().col[0]
        up=pose.to_3x3().col[1]
        distance=2. if data["role"]=="fengchi" else float((pose.translation-obj.matrix_world.translation).dot(back))
        lights=bracket_lights(scene,pose.translation-back*distance,back,right,up,data["role"])
        image=job_path.parent/(name+".png")
        scene.render.filepath=str(image)
        begin=perf_counter_ns()
        bpy.ops.render.render(write_still=True)
        receipts[name]={"matrix_world":[list(row) for row in cam.matrix_world],"orthographic_scale":float(view.ortho_scale),
                        "clip":[view.clip_start,view.clip_end],"resolution":[700,700],"lights":lights,"exposure":-2.,
                        "image":{"path":str(image),"sha256":sha(image),"bytes":image.stat().st_size},"elapsed_ns":perf_counter_ns()-begin}
        if name in {"front","pos_x"}:
            neutral=job_path.parent/(name+"_neutral.png")
            workbench=scene.display.shading
            workbench.light="STUDIO"
            workbench.color_type="SINGLE"
            workbench.single_color=(.68,.68,.68)
            workbench.show_shadows=False
            workbench.show_cavity=False
            scene.render.engine="BLENDER_WORKBENCH"
            scene.view_settings.exposure=0.
            scene.render.filepath=str(neutral)
            bpy.ops.render.render(write_still=True)
            scene.render.engine="BLENDER_EEVEE"
            scene.view_settings.exposure=-2.
            receipts[name]["neutral_visual_protection_only"]={"path":str(neutral),"sha256":sha(neutral),"bytes":neutral.stat().st_size}
            if name=="pos_x":
                scope=bpy.context.evaluated_depsgraph_get()
                visible=obj.evaluated_get(scope).data
                rows=[]
                for py in (312,350,367,389,412,438):
                    for px in (252,272,311,333,357,391,416):
                        origin=pose.translation+right*((px-350)*scale/700)+up*((350-py)*scale/700)
                        h,_,normal,poly,who,_=scene.ray_cast(scope,origin,-back,distance=20.)
                        same=bool(h and who.original==obj and poly>=0)
                        rows.append({"xy":[px,py],"subject":same,
                              "surface_material":obj.material_slots[visible.polygons[poly].material_index].name if same else None,
                              "outward_incidence":float(normal.dot(back)) if same else None})
                receipts[name]["public_coarse_material_spot_samples"]=rows
        bpy.data.objects.remove(cam,do_unlink=True)
        bpy.data.cameras.remove(view)
    save(job_path.parent/"RESULT.json",{"status":"read_only_broad_native_render","source":"original_geometry_no_scoring_data",
        "source_file":str(file),"source_sha256":data["sha256"],"source_unchanged":sha(file)==data["sha256"],"pid":os.getpid(),
        "pose":{"scene":scene.name,"view_layer":bpy.context.view_layer.name,"frame":[scene.frame_current,scene.frame_subframe],
                "units_m":scene.unit_settings.scale_length,"object":obj.name,"original_material_slots":[slot.name for slot in obj.material_slots],
                "world_bbox":broad([obj.matrix_world@Vector(corner) for corner in obj.bound_box])},
        "images":receipts,"writes_blend":0,"wall_ns":perf_counter_ns()-t0})


if __name__=="__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
