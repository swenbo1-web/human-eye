"""Factory Blender builder and independent per-scene rendering/native ray capture."""

import json
import os
from math import cos, radians, sin
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

HERE=Path(__file__).resolve().parent
OLD=HERE.parents[1]/"m6_plugin_reference_contour_011"
sys.path.insert(0,str(OLD))
from fixture_native import camera_facts, capture_native, native_arrays, write_json
from fixture_render import render_front

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/scene").resolve()


def pulse(v):
    return np.maximum(1-v*v,0)**2


def smooth(value):
    t=np.clip(value,0.,1.)
    return t*t*(3-2*t)


def slot_geometry(source,ctrl):
    x,y,z=source.T
    a,b=ctrl["dents"]
    ay=a["y"]+a["side_slope"]*(z-a["z"])
    side=a["amplitude"]*pulse((z-a["z"])/a["half_z"])*pulse((y-ay)/a["half_y"])
    radial=((y-b["y"])/b["half_y"])**2+((z-b["z"])/b["half_z"])**2
    depth=b["amplitude"]*smooth((x-b["depth_start"])/(b["depth_saturated"]-b["depth_start"]))*np.maximum(1-radial,0)**2
    changed=source.copy()
    changed[:,1]-=side
    changed[:,0]-=depth
    return changed,dict(d1=side>0,d2=depth>0,signed_magnitude_d1=-side,signed_magnitude_d2=-depth)


def apply_coordinates(obj,local):
    obj.data.vertices.foreach_set("co",np.ascontiguousarray(local,dtype=np.float32).reshape(-1))
    obj.data.update()
    bpy.context.view_layer.update()


def neutralize_files():
    for i,image in enumerate(sorted((img for img in bpy.data.images if img.source=="FILE"),key=lambda im:im.name),1):
        if not image.packed_files:
            raise ValueError("017 isolated fixture requires only prepared packed textures")
        suffix=Path(image.filepath).suffix
        image.filepath=f"//textures/{i:02}{suffix or '.png'}"
        for packed in image.packed_files:
            packed.filepath=image.filepath


def build(study,output):
    scene=bpy.context.scene
    body,=[obj for obj in scene.objects if obj.type=="MESH" and not obj.hide_render and not obj.hide_get()]
    base=native_arrays(body)
    neutralize_files()
    if bpy.data.libraries or bpy.data.texts:
        raise ValueError("Unexpected linked library or historical script in prepared scene")
    views=study["camera"]
    for ob in list(scene.objects):
        if ob.type=="CAMERA":
            bpy.data.objects.remove(ob,do_unlink=True)
    for row in views:
        data=bpy.data.cameras.new(row["name"])
        ob=bpy.data.objects.new(row["name"],data)
        scene.collection.objects.link(ob)
        angle=radians(row["degrees"])
        orient=Vector((cos(angle),sin(angle),0.))
        ob.location=Vector(row["target"])+3*orient
        ob.rotation_euler=(-orient).to_track_quat("-Z","Y").to_euler()
        data.type="ORTHO"
        data.ortho_scale=row["scale"]
        data.clip_start=.01
        data.clip_end=10.
    scene.camera=scene.objects[views[0]["name"]]
    changed,domain=slot_geometry(base["world"],study)
    if (any(int(domain[key].sum())<24 for key in ("d1","d2"))
            or np.any(domain["d1"] & domain["d2"])):
        raise ValueError("Locked shape did not produce two disjoint native supports")
    iv=body.matrix_world.inverted()
    local=base["local"].copy()
    for i in np.flatnonzero(domain["d1"] | domain["d2"]):
        local[i]=iv@Vector(changed[i])
    representable=np.any(local!=base["local"],axis=1)
    for key in ("d1","d2"):
        domain[key]&=representable
    with (output/"DOMAIN.npz").open("xb") as stream:
        np.savez_compressed(stream,**domain,original_world=base["world"],expected_local=local)
    screen=None
    scene.render.filepath="//preview.png"
    bpy.context.preferences.filepaths.save_version=0
    for unit in study["slots"]:
        if unit["state"]=="covered":
            mask=study["blocking_surface"]
            bpy.ops.mesh.primitive_cube_add(size=1.,location=mask["center"])
            screen=bpy.context.object
            screen.name="Object 02"
            screen.data.name="Mesh 02"
            screen.dimensions=mask["dimensions"]
            mat=bpy.data.materials.new("Material 02")
            mat.diffuse_color=(.16,.20,.27,1.)
            screen.data.materials.append(mat)
        apply_coordinates(body,base["local"] if unit["state"]=="baseline" else local)
        bpy.ops.object.select_all(action="DESELECT")
        body.select_set(True)
        bpy.context.view_layer.objects.active=body
        path=ROOT/"public"/unit["id"]/"current.blend"
        path.parent.mkdir(exist_ok=False)
        bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True,relative_remap=False)
        if screen:
            bpy.data.objects.remove(screen,do_unlink=True)
            screen=None
    return dict(character=body.name,slots=[u["id"] for u in study["slots"]],
                changed=[int(domain[k].sum()) for k in ("d1","d2")])


def image_xy(scene,cam,p):
    result=world_to_camera_view(scene,cam,Vector(p))
    return float(result.x*scene.render.resolution_x),float((1-result.y)*scene.render.resolution_y)


def barycentric(p,triangle):
    a,b,c=triangle
    u,v,q=b-a,c-a,p-a
    uv, uu,vv=(float(u@v),float(u@u),float(v@v))
    den=uu*vv-uv*uv
    if den<=1.e-25:
        return None
    f=(vv*float(q@u)-uv*float(q@v))/den
    s=(uu*float(q@v)-uv*float(q@u))/den
    return [1-f-s,f,s]


def native_ray(scene,cam,grid,body,arrays):
    dg=bpy.context.evaluated_depsgraph_get()
    width,height=scene.render.resolution_x,scene.render.resolution_y
    projection=cam.calc_matrix_camera(dg,x=width,y=height)@cam.matrix_world.inverted()
    inverse=projection.inverted()
    direction=cam.matrix_world.to_3x3()@Vector((0,0,-1))
    xyz=arrays["world"]
    tris=arrays["triangles"]
    source=BVHTree.FromPolygons([Vector(v) for v in xyz],tris.tolist(),all_triangles=True)
    observations=[]
    for x,y in grid:
        h=inverse@Vector((2*(x+.5)/width-1,1-2*(y+.5)/height,-1,1))
        origin=h.xyz/h.w
        hit,point,normal,poly,obj,_=scene.ray_cast(dg,origin,direction)
        row=dict(pixel=[x,y],hit=obj.name if hit else None,
                 xyz=list(point) if hit else None,normal=list(normal) if hit else None,
                 polygon=int(poly) if hit else None)
        if hit and obj==body:
            contact,_,tri,_=source.ray_cast(origin,direction)
            if tri is not None and (contact-point).length<=2.e-5 and int(arrays["polygon_ids"][tri])==int(poly):
                bary=barycentric(np.asarray(contact),xyz[tris[tri]])
                if bary is not None:
                    row.update(source_triangle=int(tri),native_vertex_rows=tris[tri].tolist(),bary=bary)
        observations.append(row)
    return observations


def grid_from_original(scene,cam,points,step,margin):
    pixels=np.array([image_xy(scene,cam,x) for x in points])
    p0=np.floor(pixels.min(axis=0)-margin).astype(int)
    p1=np.ceil(pixels.max(axis=0)+margin).astype(int)
    p0=np.maximum(p0,[0,0])
    p1=np.minimum(p1,[scene.render.resolution_x,scene.render.resolution_y])
    return ([[int(x),int(y)] for y in range(p0[1],p1[1],step) for x in range(p0[0],p1[0],step)],
             [*p0.tolist(),*p1.tolist()])


def reopen(study,output):
    scene=bpy.context.scene
    body=scene.objects[study["character"]]
    capture_native(output/"native",body.name)
    arrays=native_arrays(body)
    registered=[]
    with np.load(ROOT/"private/build/DOMAIN.npz",allow_pickle=False) as source:
        before=source["original_world"]
        patch_cloud={k:before[source[k]] for k in ("d1","d2")}
    for index,views in enumerate(study["camera"]):
        cam=scene.objects[views["name"]]
        scene.camera=cam
        bpy.context.view_layer.update()
        picture=output/f"{index+1:02}.png"
        render_front(picture)
        if study.get("repeat") and index==0:
            render_front(output/"repeat.png")
        windows={}
        rays={}
        for name,points in patch_cloud.items():
            (grid,windows[name])=grid_from_original(scene,cam,points,step=5,margin=8)
            rays[name]=native_ray(scene,cam,grid,body,arrays)
        if index==0:
            [l,t,r,b]=study["fold_region"]["front"]
            grid=[[x,y] for y in range(t,b,5) for x in range(l,r,5)]
            rays["fold"]=native_ray(scene,cam,grid,body,arrays)
        registered.append(dict(camera=camera_facts(scene),image=picture.name,windows=windows,native_rays=rays))
    return dict(character=body.name,registered=registered,
                visible_meshes=[obj.name for obj in scene.objects if obj.type=="MESH" and not obj.hide_render and not obj.hide_get()])


if __name__=="__main__":
    stage,job,folder=sys.argv[sys.argv.index("--")+1:]
    folder=Path(folder).resolve()
    if not folder.is_relative_to(ROOT/"private"):
        raise ValueError("Fixture evidence must stay private")
    t0,cpu=perf_counter_ns(),process_time_ns()
    spec=json.loads(Path(job).read_bytes())
    loaded=str(Path(bpy.data.filepath).resolve())
    if loaded!=spec["input"]["path"]:
        raise ValueError("Independent Blender loaded a different source")
    facts=build(spec,folder) if stage=="build" else reopen(spec,folder)
    write_json(folder/"REPORT.json",dict(input=spec["input"],pid=os.getpid(),facts=facts,
          wall_ns=perf_counter_ns()-t0,cpu_ns=process_time_ns()-cpu))
