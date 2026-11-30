"""Native fixture creation and independent file readback for the 019 Richie source."""

from collections import defaultdict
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
VERIFY = HERE.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(VERIFY / "m6_plugin_reference_contour_011"))
sys.path.insert(0, str(VERIFY / "m6_plugin_eye_cause_018" / "fixtures" / "yanyite"))
from fixture_render import render_front
from native_yanyite import audited_arrays, pin, raw_custom, shade


def json_save(path, body):
    with Path(path).open("x", encoding="utf-8", newline="\n") as out:
        json.dump(body, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")


def read(path):
    return json.loads(Path(path).read_bytes())


def clip_mask(points, spec):
    xmin, xmax, zmin, zmax, ymin = spec["plate"]
    keep = points[:, 1] > ymin + .004
    for degrees in spec["views"]:
        angle = radians(degrees)
        px = points[:, 0] + (points[:, 1] - ymin) * sin(angle) / cos(angle)
        z = points[:, 2]
        keep &= (px >= xmin + .006) & (px <= xmax - .006) & (z >= zmin + .004) & (z <= zmax - .004)
    return keep


def compact_hidden(mesh, matrix, spec):
    points = np.asarray([tuple(matrix @ v.co) for v in mesh.vertices], dtype=np.float64)
    polygons = list(mesh.polygons)
    assert all(x.loop_total == 3 for x in polygons)
    original = np.asarray([tuple(p.vertices) for p in polygons], dtype=np.int32)
    keep_face = ~clip_mask(points, spec)[original].all(axis=1)
    kept, inverse = np.unique(original[keep_face], return_inverse=True)
    filtered = bpy.data.meshes.new("Mesh")
    filtered.from_pydata([tuple(mesh.vertices[int(i)].co) for i in kept], [], inverse.reshape(-1, 3).tolist())
    for material in mesh.materials:
        filtered.materials.append(material)
    used_loop = np.asarray([j for i in np.flatnonzero(keep_face) for j in polygons[i].loop_indices])
    for src in mesh.uv_layers:
        uv = filtered.uv_layers.new(name=src.name)
        values = np.asarray([tuple(x.vector) for x in src.uv], dtype=np.float32)[used_loop]
        uv.uv.foreach_set("vector", values.ravel())
    for f, i in zip(filtered.polygons, np.flatnonzero(keep_face), strict=True):
        f.use_smooth = polygons[i].use_smooth
        f.material_index = polygons[i].material_index
    filtered.normals_split_custom_set(shade(mesh)[used_loop].tolist())
    filtered.update()
    assert not np.any(field(points, spec, hidden=True)[kept] > 0.)
    return filtered, dict(public_kept_vertices=kept.tolist(), public_removed_vertices=int(len(points)-len(kept)),
                          published_retained_faces=int(keep_face.sum()), source_face_rows=np.flatnonzero(keep_face).tolist())


def field(points, spec, hidden=False):
    rr = np.asarray(spec["patch_xz_radii"]) * (.55 if hidden else 1.)
    uv = (points[:, [0, 2]] - np.asarray(spec["patch_xz"])) / rr
    return np.maximum(1.-np.sum(uv**2, axis=1), 0.)**2 * (points[:, 1] < spec["skin_y_upper"])


def apply_geometry(subject, size, weights):
    a = np.asarray([tuple(v.co) for v in subject.data.vertices], dtype=np.float32)
    local_push = np.asarray(subject.matrix_world.inverted().to_3x3() @ Vector((0., size, 0.)))
    out = (a + weights[:, None] * local_push).astype(np.float32)
    subject.data.vertices.foreach_set("co", out.ravel())
    subject.data.update()
    bpy.context.view_layer.update()


def apply_shading(subject, amount, weights):
    mesh = subject.data
    vertex = np.asarray([loop.vertex_index for loop in mesh.loops])
    past = raw_custom(mesh)
    old = shade(mesh)
    matrix = np.asarray(subject.matrix_world.to_3x3(), dtype=np.float64)
    world = old @ np.linalg.inv(matrix)
    world /= np.linalg.norm(world, axis=1)[:, None]
    angle = np.deg2rad(weights[vertex] * amount)
    c, s = np.cos(angle), np.sin(angle)
    x, y, z = world.T
    world = np.column_stack((x, c*y-s*z, s*y+c*z))
    new = world @ matrix
    new /= np.linalg.norm(new, axis=1)[:, None]
    if not len(past):
        raise ValueError("Original frozen posed Richie mesh lost its authored corner normals")
    outside = np.flatnonzero(weights[vertex] == 0.)
    new[outside] = old[outside]
    mesh.normals_split_custom_set(new.tolist())
    encoded = mesh.attributes["custom_normal"]
    for i in outside:
        desired = tuple(map(int, past[i]))
        if tuple(encoded.data[int(i)].value) != desired:
            encoded.data[int(i)].value = desired
    mesh.update()
    bpy.context.view_layer.update()


def plate(scene, spec):
    x0, x1, z0, z1, y = spec["plate"]
    v = [(x,z_to_y,z) for z_to_y in (y, y+.002) for x,z in ((x0,z0),(x1,z0),(x1,z1),(x0,z1))]
    mesh = bpy.data.meshes.new("Layer Surface")
    mesh.from_pydata(v, [], [(0,1,2,3),(7,6,5,4),(4,5,1,0),(5,6,2,1),(6,7,3,2),(7,4,0,3)])
    mats = bpy.data.materials.new("Material Layer")
    mats.use_nodes = True
    shader = mats.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (.13,.145,.16,1.)
    shader.inputs["Roughness"].default_value = .90
    mesh.materials.append(mats)
    obj = bpy.data.objects.new("Layer", mesh)
    scene.collection.objects.link(obj)


def neutral_mesh_assets(mesh):
    active_materials = [m for m in mesh.materials if m]
    active_images = set()
    for index, material in enumerate(active_materials, 1):
        material.name = f"Material {index:02}"
        for key in list(material.keys()):
            del material[key]
        graph = material.node_tree
        if graph is None:
            continue
        assert not graph.animation_data
        for i,node in enumerate(graph.nodes,1):
            node.name = f"Node {i:02}"
            node.label = ""
            if getattr(node, "image", None):
                active_images.add(node.image)
    for i,img in enumerate(sorted(active_images,key=lambda x:x.name),1):
        assert img.packed_files, img.name
        ext = Path(img.filepath).suffix.lower()
        img.name = f"Texture {i:02}"
        img.filepath = f"//textures/{i:02}{ext}"
        for packed in img.packed_files:
            packed.filepath = img.filepath
    return active_materials, active_images


def assemble(spec, destination):
    scene_old = bpy.context.scene
    archived = scene_old.objects["SKM_Richie"]
    deps = bpy.context.evaluated_depsgraph_get()
    eval_obj = archived.evaluated_get(deps)
    mesh = bpy.data.meshes.new_from_object(eval_obj, preserve_all_data_layers=True, depsgraph=deps)
    transform = eval_obj.matrix_world.copy()
    facts = dict(archived_vertices=len(archived.data.vertices), archived_polygons=len(archived.data.polygons),
                 evaluated_vertices=len(mesh.vertices), evaluated_polygons=len(mesh.polygons),
                 custom_normals=mesh.has_custom_normals,
                 source_transform=[list(row) for row in transform])
    assert facts["archived_vertices"]==facts["evaluated_vertices"]==25768
    assert facts["archived_polygons"]==facts["evaluated_polygons"]==49785
    assert mesh.has_custom_normals
    materials, images = neutral_mesh_assets(mesh)
    used_role = spec["job_role"]
    facts["native_authoring"] = {}
    if used_role=="masked":
        mesh, facts["native_authoring"] = compact_hidden(mesh, transform, spec)
    scene = bpy.data.scenes.new("Scene")
    bpy.context.window.scene = scene
    for old in list(bpy.data.scenes):
        if old!=scene:
            bpy.data.scenes.remove(old)
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for old in list(bpy.data.meshes):
        if old!=mesh:
            bpy.data.meshes.remove(old)
    for material in list(bpy.data.materials):
        if material not in materials:
            bpy.data.materials.remove(material)
    for image in list(bpy.data.images):
        if image.source=="FILE" and image not in images:
            bpy.data.images.remove(image)
    for text in list(bpy.data.texts):
        bpy.data.texts.remove(text)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    bpy.data.orphans_purge(do_local_ids=True,do_linked_ids=False,do_recursive=True) if False else None
    mesh.name = "Mesh"
    obj = bpy.data.objects.new("Subject", mesh)
    scene.collection.objects.link(obj)
    obj.matrix_world = transform
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.context.view_layer.update()
    if used_role in ("geometry", "normals", "mixed", "hidden_variant"):
        points = np.asarray([tuple(transform @ v.co) for v in mesh.vertices], dtype=np.float64)
        weights = field(points, spec, hidden=used_role=="hidden_variant")
        facts["native_authoring"]["original_support_vertices"] = np.flatnonzero(weights>0).tolist()
        if used_role in ("geometry", "mixed", "hidden_variant"):
            apply_geometry(obj, spec["geometry_m"], weights)
        if used_role in ("normals", "mixed"):
            apply_shading(obj, spec["shading_degrees"], weights)
    if used_role in ("masked","hidden_base","hidden_variant"):
        plate(scene,spec)
    setup_scene(scene,spec,used_role=="light")
    bpy.context.preferences.filepaths.save_version = 0
    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    assert not output.exists()
    # Orphan rig, archival source and pose metadata must not be serialized in the public copy.
    bpy.data.orphans_purge(do_local_ids=True,do_linked_ids=False,do_recursive=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True, relative_remap=False)
    return dict(saved=pin(output), facts=facts)


def setup_scene(scene, spec, alternate):
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.
    world = bpy.data.worlds.new("Environment")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (.20,.21,.24,1.)
    bg.inputs["Strength"].default_value = .22
    width=spec["resolution"]
    r = scene.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x = r.resolution_y = width
    r.resolution_percentage = 100
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.use_compositing=False
    r.use_sequencer=False
    r.filepath="//review.png"
    scene.eevee.taa_render_samples = 16
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = spec["exposure"]
    spec_pos = Vector(spec["camera_target"])
    for i,degrees in enumerate(spec["views"],1):
        angle=radians(degrees)
        back=Vector((sin(angle),-cos(angle),0.))
        data=bpy.data.cameras.new(f"View {i:02}")
        cam=bpy.data.objects.new(data.name,data)
        scene.collection.objects.link(cam)
        cam.location=spec_pos+back*.68
        cam.rotation_euler=(-back).to_track_quat("-Z","Y").to_euler()
        data.type="ORTHO"
        data.ortho_scale=spec["camera_scale"]
        data.clip_start=.002
        data.clip_end=4.
    scene.camera=scene.objects["View 01"]
    for i,(kind,point,target,energy,spread) in enumerate(spec["lights"],1):
        data=bpy.data.lights.new(f"Light {i:02}",kind)
        lamp=bpy.data.objects.new(data.name,data)
        scene.collection.objects.link(lamp)
        lamp.location=Vector(point)
        lamp.rotation_euler=(Vector(target)-lamp.location).to_track_quat("-Z","Y").to_euler()
        data.energy=spec["alternate_spot_w"] if alternate and i==3 else energy
        data.use_shadow=False
        if kind=="AREA":
            data.shape="DISK"
            data.size=spread
        else:
            data.spot_size=spread
            data.spot_blend=.83
            data.shadow_soft_size=.008
    bpy.context.view_layer.update()


def rays(scene, camera, xy, arrays):
    subject=scene.objects["Subject"]
    dg=bpy.context.evaluated_depsgraph_get()
    width=scene.render.resolution_x
    matrix=(camera.calc_matrix_camera(dg,x=width,y=width)@camera.matrix_world.inverted()).inverted()
    toward=camera.matrix_world.to_3x3() @ Vector((0,0,-1))
    tree=BVHTree.FromPolygons(arrays["world"].tolist(), arrays["triangles"].tolist(), all_triangles=True)
    results=[]
    for px in xy:
        x,y=px
        w=matrix @ Vector((2*(x+.5)/width-1,1-2*(y+.5)/width,-1,1))
        o=w.xyz/w.w
        ok,point,_,face,obj,_=scene.ray_cast(dg,o,toward)
        subject_point,_,tri,depth=tree.ray_cast(o,toward)
        common=dict(pixel=px, first_object=obj.name if ok else None)
        if (not ok or obj!=subject or subject_point is None or int(arrays["polygon_ids"][tri])!=face or
                (point-subject_point).length>=2.e-5):
            results.append(dict(common, status="unknown_primary"))
            continue
        verts=arrays["triangles"][tri]
        loop=arrays["triangle_loops"][tri]
        a,b,c=arrays["world"][verts]
        u,v=np.linalg.lstsq(np.column_stack((b-a,c-a)),np.asarray(point)-a,rcond=None)[0]
        bary=np.array([1-u-v,u,v])
        if bary.min() < -1e-4:
            results.append(dict(common,status="unknown_primary"))
            continue
        normal=arrays["world_triangle_normals"][tri]
        optical=bary @ arrays["world_shading_corner"][loop]
        optical/=np.linalg.norm(optical)
        results.append(dict(common,status="first_visible_subject",source_triangle=int(tri), source_polygon=int(face),
                            source_vertices=verts.tolist(),source_corner_loops=loop.tolist(),point_world=list(point),
                            depth=depth,barycentric=bary.tolist(),
                            normal=normal.tolist(),shade=optical.tolist(), normal_facing=abs(float(normal@toward))))
    return results


def connected_triangles(triangles, start):
    neighbors=defaultdict(list)
    for i,row in enumerate(triangles):
        for v in row:
            neighbors[v].append(i)
    seen={start}
    queue=[start]
    for i in queue:
        for v in triangles[i]:
            for j in neighbors[v]:
                if j not in seen:
                    seen.add(j)
                    queue.append(j)
    return len(seen)


def reopen(spec, folder):
    scene=bpy.context.scene
    subject=scene.objects["Subject"]
    arr=audited_arrays(subject)
    with (folder/"NATIVE.npz").open("xb") as fp:
        np.savez_compressed(fp,**arr)
    obs={}
    p=spec["patch_xz"]
    core_center=Vector((p[0],spec["plane_y"],p[1]))
    shots=[("front","View 01"),("oblique","View 02")]
    for key,name in shots:
        scene.camera=scene.objects[name]
        bpy.context.view_layer.update()
        cam=scene.camera
        width=scene.render.resolution_x
        here=world_to_camera_view(scene,cam,core_center)
        x0,y0=round(here.x*width),round((1.-here.y)*width)
        pix=[[x0+x,y0+y] for y in spec["grid_offsets"] for x in spec["grid_offsets"]]
        witness=rays(scene,cam,pix,arr)
        around=[]
        for x,y in ([x0+a,y0+b] for a,b in spec["anchor_offsets"]):
            around.append([x,y])
        anchors=rays(scene,cam,around,arr)
        eligible=next((row for row in anchors if row["status"]=="first_visible_subject"
                       and min(row["barycentric"])>=.06 and row["normal_facing"]>=.68), None)
        chosen=None
        if eligible:
            chosen=dict(pixel=eligible["pixel"],reference={k:eligible[k] for k in ("source_triangle",
                       "source_polygon","source_vertices","source_corner_loops","point_world","barycentric")},
                       component_connected_triangles=connected_triangles(arr["triangles"],eligible["source_triangle"]))
        png=folder/f"{key}.png"
        render_front(png)
        obs[key]=dict(camera=dict(name=name,matrix_world=[list(x) for x in cam.matrix_world],
                     ortho_scale=cam.data.ortho_scale,resolution=[width,width]),pixels=pix,center=[x0,y0],
                     anchor=chosen,rays=witness,png=pin(png))
    art=dict(scenes=[o.name for o in bpy.data.scenes], inputs=[o.name for o in bpy.data.objects],
        mats={m.name:[[n.name,n.label,n.bl_idname] for n in m.node_tree.nodes] for m in subject.data.materials
              if m and m.node_tree},
        images={img.name:dict(path=img.filepath,packed=[sha256(f.packed_file.data).hexdigest() for f in img.packed_files])
                for img in bpy.data.images if img.source=="FILE"}, libraries=[o.name for o in bpy.data.libraries],
        scripts=[o.name for o in bpy.data.texts], mesh_data=[m.name for m in bpy.data.meshes])
    return dict(subject=subject.name, views=obs,native=pin(folder/"NATIVE.npz"),author_labels=art,
        lights=[dict(name=o.name,type=o.data.type,energy=o.data.energy) for o in scene.objects if o.type=="LIGHT"])


if __name__=="__main__":
    scanned=Path(sys.argv[sys.argv.index("--")+1]).resolve(strict=True)
    row=read(scanned)
    assert pin(bpy.data.filepath)==row["input"]
    start,cpu=perf_counter_ns(),process_time_ns()
    output=assemble(row,row["target"]) if row["action"]=="write" else reopen(row,scanned.parent)
    assert pin(row["input"]["path"])==row["input"]
    json_save(scanned.parent/"RESULT.json",dict(result=output,pid=os.getpid(),source=row["input"],
                 wall_ns=perf_counter_ns()-start,process_cpu_ns=process_time_ns()-cpu))
