"""Make and independently read the fixed Yunhex conditions with ordinary Blender."""

from hashlib import sha256
import json
from math import cos, radians, sin
import os
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "m6_plugin_eye_cause_018/fixtures/yanyite")]
from survey_yunhex import RAW, SOURCE_SHA, pin, points, write
from native_yanyite import audited_arrays, install_cameras_and_lights, raw_custom, tilt_custom_normals

TARGET = (.032, .0165, .9123)
RADII = (.0138,.0082)
DISPLACEMENT = .0038
NORMAL_ANGLE = 62.
WIDTH = 648
STUDIO = {"center": (.035,.003,.915), "width": WIDTH, "scale":.181,
          "views": [{"name":"Camera 01","degrees":0.,"role":"front"},
                    {"name":"Camera 02","degrees":-19.,"role":"oblique"}],
          "lights":[{"location":(.207,-.071,1.048),"size":.15,"energy":5.3},
                    {"location":(.166,.098,.896),"size":.14,"energy":2.0}]}
SPOT = {"position":(.179,.0015,.9243),"cone":.29,"power":2.4,"light_variant_power":.09}
PLATE_X = .096
PLATE_Y = (-.019,.056)
PLATE_Z = (.884,.949)
PIXEL_OFFSETS = ((-13,-8),(0,-8),(13,-8),(-13,0),(0,0),(13,0),(-13,8),(0,8),(13,8))


def body():
    return bpy.context.scene.objects["Subject"]


def authored_basis(obj):
    result = audited_arrays(obj)
    # Local points, original triangle/corner identities, and any authored normals/UVs.
    return {k:v for k,v in result.items() if k not in {"world_shading_corner","matrix_world","world"}}


def save_here(dest):
    dest = Path(dest).resolve()
    if not dest.is_relative_to(RAW) or dest.exists():
        raise ValueError("Owned, new Yunhex scene required")
    dest.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=True, relative_remap=False)
    return pin(dest)


def clean_neutral_names(obj):
    obj.name, obj.data.name = "Subject", "Surface"
    for block in (obj, obj.data, bpy.context.scene):
        for key in list(block.keys()):
            del block[key]
    bpy.context.scene.name = "Scene"
    for index, mat in enumerate(obj.data.materials,1):
        if not mat:
            continue
        mat.name = f"Material {index:02}"
        for key in list(mat.keys()):
            del mat[key]
        if mat.node_tree:
            for n,node in enumerate(mat.node_tree.nodes,1):
                node.name,node.label = f"Node {n:02}", ""
    index = 0
    for img in list(bpy.data.images):
        if img.source != "FILE":
            continue
        if img.users == 0:
            bpy.data.images.remove(img)
            continue
        if not img.packed_files:
            raise ValueError("Unpacked scene input would prevent neutral isolation")
        index += 1
        ext = Path(img.filepath).suffix.lower() or ".png"
        img.name,img.filepath = f"Image {index:02}",f"//textures/{index:02}{ext}"
        for hint in img.packed_files:
            hint.filepath = img.filepath


def add_spot():
    rig=bpy.data.lights.new("Light 03","SPOT")
    lamp=bpy.data.objects.new(rig.name,rig)
    bpy.context.scene.collection.objects.link(lamp)
    lamp.location=SPOT["position"]
    lamp.rotation_euler=(Vector(TARGET)-lamp.location).to_track_quat("-Z","Y").to_euler()
    rig.spot_size,rig.spot_blend,rig.energy=SPOT["cone"],.84,SPOT["power"]
    rig.shadow_soft_size=.004
    rig.use_shadow=False


def seed(job):
    scene=bpy.context.scene
    if job["input"]["sha256"] != SOURCE_SHA or bpy.data.texts or bpy.data.libraries:
        raise ValueError("Invalid Yunhex original or unsupported linked source")
    character=[o for o in scene.objects if o.type=="MESH" and len(o.data.vertices)==26819 and len(o.data.polygons)==29156]
    if len(character)!=1:
        raise ValueError("Unexpected original Yunhex native character identity")
    src=character[0]
    graph=bpy.context.evaluated_depsgraph_get()
    ev=src.evaluated_get(graph)
    # Reuse the original mesh/topology/materials and bake only the actually active shape.
    expected=np.array([tuple(v.co) for v in ev.data.vertices],dtype=np.float32)
    expected_tri=[tuple(p.vertices) for p in ev.data.polygons]
    expected_shading=np.array([tuple(c.vector) for c in ev.data.corner_normals],dtype=np.float32)
    expected_encoded=raw_custom(ev.data)
    evaluated=bpy.data.meshes.new_from_object(ev,preserve_all_data_layers=True,depsgraph=graph)
    mat=src.matrix_world.copy()
    removed=list(scene.objects)
    obj=bpy.data.objects.new("Subject",evaluated)
    scene.collection.objects.link(obj)
    obj.matrix_world=mat
    for old in removed:
        bpy.data.objects.remove(old,do_unlink=True)
    for mesh in list(bpy.data.meshes):
        if mesh != evaluated and mesh.users==0:
            bpy.data.meshes.remove(mesh)
    bpy.context.view_layer.update()
    actual=np.array([tuple(v.co) for v in evaluated.vertices],dtype=np.float32)
    actual_tri=[tuple(p.vertices) for p in evaluated.polygons]
    actual_shading=np.array([tuple(c.vector) for c in evaluated.corner_normals],dtype=np.float32)
    checks={"native_coordinates":np.array_equal(expected,actual),"source_polygons":all(a==b for a,b in zip(expected_tri,actual_tri)),
            "authored_corner_encoding":np.array_equal(expected_encoded,raw_custom(evaluated)),
            "evaluated_shading_normals":np.array_equal(expected_shading,actual_shading)}
    if not all(checks.values()) or not np.array_equal(np.asarray(mat),np.asarray(obj.matrix_world)) or evaluated.shape_keys:
        raise ValueError(f"Neutral baking did not preserve the actual currently active original shape: {checks}")
    clean_neutral_names(obj)
    install_cameras_and_lights(STUDIO)
    for light in [o for o in scene.objects if o.type=="LIGHT"]:
        light.data.use_shadow=False
    add_spot()
    scene.eevee.taa_render_samples=12
    bpy.context.view_layer.objects.active=obj
    obj.select_set(True)
    version=save_here(job["destination"])
    return {"saved":version,"evaluated_original_equals_neutral":checks,"coordinates":len(actual),
            "polygons":len(actual_tri),"prior_shape_key_labels_retained":False}


def field(world, shrink=1.):
    u=(world[:,1:]-TARGET[1:])/(np.asarray(RADII)*shrink)
    return (world[:,0]>=.020)*np.maximum(0.,1.-np.sum(u*u,axis=1))**3


def depth(obj, weights):
    matrix=np.array(obj.matrix_world,dtype=np.float64)
    local=np.array([tuple(v.co) for v in obj.data.vertices],dtype=np.float64)
    local -= weights[:,None]*DISPLACEMENT*np.linalg.inv(matrix[:3,:3])[:,0]
    obj.data.vertices.foreach_set("co",local.astype(np.float32).ravel())
    obj.data.update()
    bpy.context.view_layer.update()


def retained(world, polygons):
    covered=np.ones(len(world),dtype=bool)
    for view in STUDIO["views"]:
        theta=radians(view["degrees"])
        cross=world[:,1]+(PLATE_X-world[:,0])*sin(theta)/cos(theta)
        covered &= ((world[:,0]<PLATE_X-.003)&(cross>=PLATE_Y[0]+.005)&(cross<=PLATE_Y[1]-.005)
                    &(world[:,2]>=PLATE_Z[0]+.004)&(world[:,2]<=PLATE_Z[1]-.004))
    faces=[i for i,ids in enumerate(polygons) if not all(covered[ids])]
    ids=sorted({v for i in faces for v in polygons[i]})
    return faces,np.asarray(ids,dtype=np.int32)


def redact(obj, faces, kept):
    old=obj.data
    lookup={int(v):index for index,v in enumerate(kept)}
    polygons=[old.polygons[i] for i in faces]
    old_loops=np.array([i for p in polygons for i in p.loop_indices],dtype=np.int32)
    mesh=bpy.data.meshes.new("Visible Surface")
    mesh.from_pydata([tuple(old.vertices[i].co) for i in kept],[],
                     [[lookup[int(row)] for row in p.vertices] for p in polygons])
    for material in old.materials:
        mesh.materials.append(material)
    for source,dest in zip(polygons,mesh.polygons):
        dest.material_index,dest.use_smooth=source.material_index,source.use_smooth
    for layer in old.uv_layers:
        dst=mesh.uv_layers.new(name=layer.name)
        uv=np.array([tuple(pixel.vector) for pixel in layer.uv],dtype=np.float32)
        dst.uv.foreach_set("vector",uv[old_loops].ravel())
        if old.uv_layers.active == layer:
            mesh.uv_layers.active=dst
        dst.active_render=layer.active_render
    mesh.update()
    custom=raw_custom(old)
    corner=[tuple(old.corner_normals[i].vector) for i in old_loops]
    mesh.normals_split_custom_set(corner)
    attr=mesh.attributes.get("custom_normal")
    if len(custom) and attr:
        for row,value in zip(attr.data,custom[old_loops]):
            row.value=tuple(int(v) for v in value)
    obj.data=mesh
    bpy.data.meshes.remove(old)
    mesh.name="Surface"
    bpy.context.view_layer.update()


def front_layer():
    lo,hi=PLATE_Y
    bottom,top=PLATE_Z
    v=[(PLATE_X,lo,bottom),(PLATE_X,hi,bottom),(PLATE_X,hi,top),(PLATE_X,lo,top)]
    mesh=bpy.data.meshes.new("Layer Surface")
    mesh.from_pydata(v,[],[(0,1,2,3)])
    mesh.update()
    item=bpy.data.objects.new("Layer",mesh)
    bpy.context.scene.collection.objects.link(item)
    surf=bpy.data.materials.new("Material 08")
    surf.diffuse_color=(.22,.24,.27,1.)
    surf.use_nodes=True
    surf.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value=(.22,.24,.27,1.)
    mesh.materials.append(surf)


def condition(job):
    obj=body()
    world=points(obj)
    weights=field(world,.47 if job["hidden_counterfactual"] else 1.)
    if job["normal_on"]:
        tilt_custom_normals(obj,weights,NORMAL_ANGLE)
    if job["geometry_on"]:
        depth(obj,weights)
    lamp=bpy.data.objects["Light 03"]
    lamp.rotation_euler=(Vector(TARGET)-lamp.location).to_track_quat("-Z","Y").to_euler()
    lamp.data.energy=SPOT["light_variant_power"] if job["light_on"] else SPOT["power"]
    hidden=0
    if job["occluded"]:
        polygons=[list(p.vertices) for p in obj.data.polygons]
        faces,kept=retained(world,polygons)
        hidden=len(world)-len(kept)
        if job["hidden_counterfactual"] and np.any(weights[kept]>0):
            raise ValueError("Private hidden change is not excluded from the visible asset")
        if job["prune_hidden"]:
            redact(obj,faces,kept)
        front_layer()
    return {"saved":save_here(job["destination"]),"local_field_vertices":int(np.count_nonzero(weights)),
            "public_hidden_vertices_removed":hidden if job["prune_hidden"] else 0}


def camera_receipt(camera):
    return {"matrix_world":[list(r) for r in camera.matrix_world],"ortho_scale":camera.data.ortho_scale,
            "resolution":[WIDTH,WIDTH]}


def native_hits(camera, pixels, arrays):
    scene=bpy.context.scene
    dg=bpy.context.evaluated_depsgraph_get()
    inverse=(camera.calc_matrix_camera(dg,x=WIDTH,y=WIDTH)@camera.matrix_world.inverted()).inverted()
    forward=camera.matrix_world.to_3x3()@Vector((0,0,-1))
    vertex=arrays["world"]
    faces=arrays["triangles"]
    spatial=BVHTree.FromPolygons([Vector(row) for row in vertex],faces.tolist(),all_triangles=True)
    result=[]
    for x,y in pixels:
        h=inverse@Vector((2*(x+.5)/WIDTH-1,1-2*(y+.5)/WIDTH,-1,1))
        origin=h.xyz/h.w
        ok,where,_,poly,obj,_=scene.ray_cast(dg,origin,forward)
        point,_,tri,distance=spatial.ray_cast(origin,forward)
        row={"pixel":[x,y],"first_object":obj.name if ok else None}
        if ok and obj==body() and point is not None and int(arrays["polygon_ids"][tri])==int(poly) and (point-where).length<1e-5:
            row.update(triangle=int(tri), depth=float(distance),polygon=int(poly),vertices=faces[tri].tolist(),
                       corners=arrays["triangle_loops"][tri].tolist())
        result.append(row)
    return result


def render(scene, path):
    tick=perf_counter_ns()
    scene.render.filepath=str(path)
    bpy.ops.render.render(write_still=True)
    return {"image":pin(path),"wall_ns":perf_counter_ns()-tick}


def readback(job, folder):
    obj=body()
    scene=bpy.context.scene
    if len(bpy.data.texts) or len(bpy.data.libraries) or obj.data.shape_keys or obj.keys():
        raise ValueError("Public scene contains old names, scripts or prior written shape keys")
    receipt=audited_arrays(obj)
    npz=folder/"NATIVE.npz"
    with npz.open("xb") as stream:
        np.savez_compressed(stream,**receipt)
    lights={o.name:{"energy":o.data.energy,"type":o.data.type,"world":[list(x) for x in o.matrix_world]}
            for o in scene.objects if o.type=="LIGHT"}
    images=[{"image":i.name,"relative":i.filepath, "sha256":[sha256(p.packed_file.data).hexdigest() for p in i.packed_files]}
            for i in bpy.data.images if i.source=="FILE" and i.users]
    if any(not i["relative"].replace("\\","/").startswith("//textures/") for i in images):
        raise ValueError("Historical path survived into the public scene")
    roles={}
    for view in STUDIO["views"]:
        tag=view["role"]
        camera=scene.camera=scene.objects[view["name"]]
        bpy.context.view_layer.update()
        center=world_to_camera_view(scene,camera,Vector(TARGET))
        xy=(round(center.x*WIDTH),round((1-center.y)*WIDTH))
        pix=[[xy[0]+x,xy[1]+y] for x,y in PIXEL_OFFSETS]
        roles[tag]={"camera":camera_receipt(camera),"hits":native_hits(camera,pix,receipt),"pixels":pix,"center":xy,
                    **render(scene,folder/(tag+".png"))}
        if job.get("swap_light"):
            lamp=bpy.data.objects["Light 03"].data
            original=lamp.energy
            lamp.energy=SPOT["power"] if original < .5 else SPOT["light_variant_power"]
            roles[tag]["other_lighting"]=render(scene,folder/(tag+"_alternate.png"))
            lamp.energy=original
    return {"reopened":pin(bpy.data.filepath),"native":pin(npz),"views":roles,"lights":lights,"textures":images,
            "object_names":sorted(scene.objects.keys()),"material_names":list(obj.data.materials.keys())}


if __name__=="__main__":
    now,cpu=perf_counter_ns(),process_time_ns()
    manifest=Path(sys.argv[sys.argv.index("--")+1]).resolve(strict=True)
    if not manifest.is_relative_to(RAW):
        raise ValueError("Native job does not own its evidence paths")
    job=json.loads(manifest.read_bytes())
    if pin(bpy.data.filepath)!=job["input"]:
        raise ValueError("Loaded input differs from the pinned native job")
    proof={"seed":seed,"condition":condition,"readback":lambda x:readback(x,manifest.parent)}[job["action"]](job)
    write(manifest.parent/"RESULT.json",{"pid":os.getpid(),"native_blender":bpy.app.version_string,
                 "source":job["input"],"facts":proof,"wall_ns":perf_counter_ns()-now,"cpu_ns":process_time_ns()-cpu})
