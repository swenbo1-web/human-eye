"""Native-only creation and readback for the independently sourced Yanyite fixture."""

from hashlib import sha256
from math import cos, radians, sin
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

HERE=Path(__file__).resolve().parent
VERIFY=HERE.parents[2]
sys.path.insert(0,str(VERIFY/"m6_plugin_reference_contour_011"))
from fixture_native import native_arrays,camera_facts, write_json
from fixture_render import render_front

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite").resolve()


def pin(path):
    p=Path(path).resolve(strict=True)
    return dict(path=str(p),bytes=p.stat().st_size,sha256=sha256(p.read_bytes()).hexdigest())


def mesh_body():
    bodies=[o for o in bpy.context.scene.objects if o.type=="MESH" and len(o.data.vertices)==27304 and not o.hide_render]
    if len(bodies)!=1:
        raise ValueError("Frozen true Yanyite body mesh not found")
    return bodies[0]


def shade(mesh):
    return np.asarray([tuple(c.vector) for c in mesh.corner_normals],dtype=np.float32)


def raw_custom(mesh):
    attr=mesh.attributes.get("custom_normal")
    return np.asarray([tuple(x.value) for x in attr.data],dtype=np.int16) if attr else np.empty((0,2),dtype=np.int16)


def push_depth(obj,spec,enabled=True):
    input_=native_arrays(obj)
    x,y,z=input_["world"].T
    y0,z0=spec["plane_center_yz"]
    u=((y-y0)/spec["radii_yz"][0])**2+((z-z0)/spec["radii_yz"][1])**2
    radial=np.maximum(0.,1.-u)**2*(x>=spec["forward_x_lower"])
    local=input_["local"].copy()
    if enabled:
        inv=obj.matrix_world.inverted()
        for v in np.flatnonzero(radial>0):
            x1,y1,z1=input_["world"][v]
            local[v]=inv@Vector((x1-spec["amplitude"]*radial[v],y1,z1))
        obj.data.vertices.foreach_set("co",np.ascontiguousarray(local).reshape(-1))
        obj.data.update()
        bpy.context.view_layer.update()
    return radial


def tilt_custom_normals(obj,weights,angle_deg):
    mesh=obj.data
    loop_ids=np.asarray([loop.vertex_index for loop in mesh.loops])
    changed=weights[loop_ids]>0
    original_encoded=raw_custom(mesh)
    object_matrix=np.asarray(obj.matrix_world,dtype=np.float64)[:3,:3]
    inverse=np.linalg.inv(object_matrix)
    # row normals transform by inverse transpose of the usual column map
    old=shade(mesh).astype(np.float64)
    world=old@inverse
    world/=np.linalg.norm(world,axis=1)[:,None]
    angle=np.deg2rad(angle_deg*weights[loop_ids])
    c,s=np.cos(angle),np.sin(angle)
    wx,wy,wz=world.T
    tilt=np.column_stack((c*wx+s*wz,wy,-s*wx+c*wz))
    local=tilt@object_matrix
    local/=np.linalg.norm(local,axis=1)[:,None]
    if len(original_encoded):
        local[~changed]=old[~changed]
    else:
        local[~changed]=0.
    mesh.normals_split_custom_set(local.tolist())
    if len(original_encoded):
        encoded=mesh.attributes["custom_normal"]
        for i in np.flatnonzero(~changed):
            if tuple(encoded.data[i].value)!=tuple(original_encoded[i]):
                encoded.data[i].value=tuple(int(value) for value in original_encoded[i])
    mesh.update()
    bpy.context.view_layer.update()


def install_cameras_and_lights(job):
    scene=bpy.context.scene
    for obj in list(scene.objects):
        if obj.type in {"CAMERA","LIGHT"}:
            bpy.data.objects.remove(obj,do_unlink=True)
    for view in job["views"]:
        theta=radians(view["degrees"])
        direction=Vector((cos(theta),sin(theta),0.))
        camera=bpy.data.objects.new(view["name"],bpy.data.cameras.new(view["name"]))
        scene.collection.objects.link(camera)
        camera.location=Vector(job["center"])+direction*0.50
        camera.rotation_euler=(-direction).to_track_quat("-Z","Y").to_euler()
        camera.data.type="ORTHO"
        camera.data.ortho_scale=job["scale"]
        camera.data.clip_start=0.001
        camera.data.clip_end=3.0
    scene.camera=scene.objects[job["views"][0]["name"]]
    for i,setting in enumerate(job["lights"],1):
        enabled=f"Light {i:02}"
        lamp=bpy.data.objects.new(enabled,bpy.data.lights.new(enabled,"AREA"))
        scene.collection.objects.link(lamp)
        lamp.location=setting["location"]
        lamp.rotation_euler=(Vector(job["center"])-lamp.location).to_track_quat("-Z","Y").to_euler()
        lamp.data.size=setting["size"]
        lamp.data.shape="DISK"
        lamp.data.energy=setting["energy"]
    world=bpy.data.worlds.new("Environment")
    world.use_nodes=True
    scene.world=world
    n=world.node_tree.nodes["Background"]
    n.inputs["Color"].default_value=(.32,.32,.32,1.)
    n.inputs["Strength"].default_value=.20
    scene.render.engine="BLENDER_EEVEE"
    scene.eevee.taa_render_samples=24
    scene.render.resolution_x=scene.render.resolution_y=job["width"]
    scene.render.resolution_percentage=100
    scene.render.pixel_aspect_x=scene.render.pixel_aspect_y=1
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGBA"
    scene.render.film_transparent=False
    scene.render.use_compositing=scene.render.use_sequencer=False
    scene.render.filepath="//review.png"
    scene.view_settings.view_transform="AgX"
    scene.view_settings.look="None"
    scene.view_settings.exposure=0.
    scene.view_settings.gamma=1.
    bpy.context.view_layer.update()


def neutralize(obj):
    if bpy.data.libraries or bpy.data.texts:
        raise ValueError("Unapproved source scripts or linked archives")
    obj.name="Character"
    obj.data.name="Mesh"
    for obj_in_scene in bpy.context.scene.objects:
        for key in list(obj_in_scene.keys()):
            del obj_in_scene[key]
    for n,material in enumerate(obj.data.materials,1):
        if material:
            material.name=f"Material {n:02}"
    for i,img in enumerate([x for x in bpy.data.images if x.source=="FILE"],1):
        if not img.packed_files:
            raise ValueError("Unpacked original Yanyite texture")
        ext=Path(img.filepath).suffix.lower() or ".png"
        img.name=f"Texture {i:02}"
        img.filepath=f"//textures/{i:02}{ext}"
        for item in img.packed_files:
            item.filepath=img.filepath


def create(job,output):
    scene=bpy.context.scene
    body=mesh_body()
    install_cameras_and_lights(job)
    neutralize(body)
    weights=push_depth(body,job["geometry"],job["geometry_on"])
    if job["normals_on"]:
        tilt_custom_normals(body,weights,job["normal_angle"])
    if job["light_on"]:
        scene.objects["Light 01"].data.energy=job["light_alternate_energy"]
    dest=Path(job["destination"]).resolve()
    if not dest.is_relative_to(ROOT/"public") or dest.exists():
        raise ValueError("Prepared scene save escaped owned fixture publication")
    dest.parent.mkdir(parents=True,exist_ok=True)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(dest),compress=True,relative_remap=False)
    return dict(saved=pin(dest))


def audited_arrays(obj):
    arr=native_arrays(obj)
    mesh=obj.data
    n=arr["world"]
    triangles=arr["triangles"]
    p=n[triangles]
    geom=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
    length=np.linalg.norm(geom,axis=1)
    valid=length>0
    geom[valid]/=length[valid,None]
    normals=shade(mesh)
    m=np.asarray(obj.matrix_world,dtype=np.float64)
    worldnorm=normals@np.linalg.inv(m[:3,:3])
    normlength=np.linalg.norm(worldnorm,axis=1)
    ok=normlength>0
    worldnorm[ok]/=normlength[ok,None]
    arr.update(evaluated_shading_corner=normals,world_shading_corner=worldnorm,
               custom_encoded_corner=raw_custom(mesh),world_triangle_normals=geom,
               triangle_loops=np.asarray([tuple(t.loops) for t in mesh.loop_triangles],dtype=np.int32),
               matrix_world=m)
    for i,layer in enumerate(mesh.uv_layers):
        arr[f"uv_{i}"]=np.asarray([tuple(item.vector) for item in layer.uv],dtype=np.float32)
    evalm=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    assert np.array_equal(np.asarray([tuple(v.co) for v in evalm.vertices],dtype=np.float32),arr["local"])
    return arr


def plane_pixels(job,camera):
    scene=bpy.context.scene
    geometry=job["geometry"]
    center=Vector((.045,*geometry["plane_center_yz"]))
    xy=world_to_camera_view(scene,camera,center)
    resolution=job["width"]
    cx,cy=round(xy.x*resolution),round((1-xy.y)*resolution)
    return [[cx+x,cy+y] for y in range(-36,37,12) for x in range(-36,37,12)], [cx,cy]


def native_rays(scene,camera,arr,pixels):
    width,height=scene.render.resolution_x,scene.render.resolution_y
    graph=bpy.context.evaluated_depsgraph_get()
    ndc=(camera.calc_matrix_camera(graph,x=width,y=height)@camera.matrix_world.inverted()).inverted()
    forward=camera.matrix_world.to_3x3()@Vector((0,0,-1))
    world=arr["world"]
    rows=arr["triangles"]
    bvh=BVHTree.FromPolygons([Vector(x) for x in world],rows.tolist(),all_triangles=True)
    output=[]
    for x,y in pixels:
        h=ndc@Vector((2*(x+.5)/width-1,1-2*(y+.5)/height,-1,1))
        origin=h.xyz/h.w
        hit,xyz,n,face,obj,_=scene.ray_cast(graph,origin,forward)
        point,_,tri,d=bvh.ray_cast(origin,forward)
        item=dict(pixel=[x,y],status="unresolved")
        if hit and obj==mesh_body() and point is not None and int(arr["polygon_ids"][tri])==int(face) and (xyz-point).length<2e-5:
            a,b,c=world[rows[tri]]
            v,w=np.linalg.lstsq(np.column_stack((b-a,c-a)),np.asarray(point)-a,rcond=None)[0]
            u=np.asarray([1.-v-w,v,w])
            nl=arr["world_shading_corner"][arr["triangle_loops"][tri]]
            weighted=u@nl
            assert np.linalg.norm(u@world[rows[tri]]-np.asarray(point))<=2e-5
            item.update(status="visible_same_native_character",triangle=int(tri),polygon=int(face),vertices=rows[tri].tolist(),
                        point_world=list(point),depth=float(d),barycentrics=u.tolist(),
                        geometry_normal=arr["world_triangle_normals"][tri].tolist(),
                        shading_normal=(weighted/np.linalg.norm(weighted)).tolist())
        output.append(item)
    return output


def reopen(job,output):
    body=mesh_body()
    scene=bpy.context.scene
    arr=audited_arrays(body)
    with (output/"NATIVE.npz").open("xb") as f:
        np.savez_compressed(f,**arr)
    lights=[dict(name=o.name,world=[list(z) for z in o.matrix_world],energy=o.data.energy,size=o.data.size,
                 color=list(o.data.color)) for o in sorted(scene.objects,key=lambda a:a.name) if o.type=="LIGHT"]
    camera={}
    for role,view in enumerate(job["views"]):
        scene.camera=scene.objects[view["name"]]
        bpy.context.view_layer.update()
        shots=output/f"{role+1:02}.png"
        render_front(shots)
        pixels,center=plane_pixels(job,scene.camera)
        f=camera_facts(scene)
        f["ortho_scale"]=f["scale"]
        camera[view["role"]]=dict(setup=f,image=pin(shots),pixels=pixels,center=center,
                                  rays=native_rays(scene,scene.camera,arr,pixels))
        if job.get("repeat_reference") and role==0:
            render_front(output/"repeat.png")
    return dict(subject=body.name,lights=lights,were_custom_normals=body.data.has_custom_normals,
                native=pin(output/"NATIVE.npz"),views=camera,
                metadata=dict(materials=[m.name for m in body.data.materials if m],
                   images=[dict(name=i.name,source=i.source,relative=i.filepath,
                       packed_hints=[x.filepath for x in i.packed_files],
                       packed_sha256=[sha256(x.packed_file.data).hexdigest() for x in i.packed_files])
                       for i in bpy.data.images if i.source=="FILE"]))


if __name__=="__main__":
    begin,cpu=perf_counter_ns(),process_time_ns()
    path=Path(sys.argv[sys.argv.index("--")+1]).resolve(strict=True)
    assert path.parent.is_relative_to(ROOT/"private")
    spec=json.loads(path.read_bytes())
    assert pin(bpy.data.filepath)==spec["input"]
    proof=create(spec,path.parent) if spec["action"]=="prepare" else reopen(spec,path.parent)
    assert pin(spec["input"]["path"])==spec["input"]
    write_json(path.parent/"RESULT.json",dict(source=spec["input"],pid=os.getpid(),facts=proof,
             wall_ns=perf_counter_ns()-begin,cpu_ns=process_time_ns()-cpu))
