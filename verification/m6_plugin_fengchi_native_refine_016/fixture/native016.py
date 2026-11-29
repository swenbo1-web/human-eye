"""Factory Blender survey, isolated preparation and registered review frames."""

from hashlib import sha256
import argparse
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector
import numpy as np

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016").resolve()


def file_pin(path):
    path=Path(path).resolve(strict=True)
    digest=sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            digest.update(block)
    return dict(path=str(path),sha256=digest.hexdigest(),bytes=path.stat().st_size)


def save(path,record):
    with Path(path).open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(record,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write("\n")
    return file_pin(path)


def float_rows(rows,count):
    return np.asarray([tuple(row) for row in rows],dtype=np.float32).reshape(-1,count)


def selected_mesh(job):
    if job.get("object"):
        chosen=bpy.context.scene.objects.get(job["object"])
        if chosen and chosen.type=="MESH":
            return chosen
    if not job.get("object"):
        meshes=[i for i in bpy.context.scene.objects if i.type=="MESH" and len(i.data.vertices)==28318]
        if len(meshes)==1:
            return meshes[0]
        if job.get("allow_changed_topology"):
            meshes=[i for i in bpy.context.scene.objects if i.type=="MESH" and not i.hide_render]
            if len(meshes)==1:
                return meshes[0]
    raise ValueError("frozen_character_mesh_not_found_by_native_identity")


def material_images(materials):
    visited=set()
    active={}

    def walk(tree,mat):
        if tree is None or (tree.name,mat) in visited:
            return
        visited.add((tree.name,mat))
        for node in tree.nodes:
            image=getattr(node,"image",None)
            if image:
                active.setdefault(image.name,set()).add((mat,tree.name,node.name))
            if node.type=="GROUP":
                walk(node.node_tree,mat)

    for material in materials:
        if material:
            walk(material.node_tree,material.name)
    return {name:sorted(rows) for name,rows in active.items()}


def texture_nodes(materials):
    report=[]
    for material in materials:
        tree=material.node_tree if material else None
        if tree is None:
            continue
        reachable=set()
        pending=[node for node in tree.nodes if node.type=="OUTPUT_MATERIAL" and node.is_active_output]
        while pending:
            node=pending.pop()
            if node.name in reachable:
                continue
            reachable.add(node.name)
            pending.extend(link.from_node for socket in node.inputs for link in socket.links)
        for node in tree.nodes:
            image=getattr(node,"image",None)
            if image:
                report.append(dict(material=material.name,node=node.name,image=image.name,
                     shader_reachable=node.name in reachable,texture_display_active=node==tree.nodes.active))
    return report


def image_receipts():
    return [dict(name=i.name,file=i.filepath,source=i.source,size=list(i.size),users=i.users,
                 fake_user=i.use_fake_user,packed=[dict(bytes=p.packed_file.size,
                     sha256=sha256(p.packed_file.data).hexdigest()) for p in i.packed_files],
                 packed_file_hints=[p.filepath for p in i.packed_files],
                 space=i.colorspace_settings.name,alpha_mode=i.alpha_mode)
            for i in sorted(bpy.data.images,key=lambda x:x.name)]


def survey(job,output):
    target=selected_mesh(job)
    mesh=target.data
    mesh.calc_loop_triangles()
    matrix=np.asarray(target.matrix_world,dtype=np.float64)
    local=float_rows((v.co for v in mesh.vertices),3)
    poly_offsets=np.array([p.loop_start for p in mesh.polygons]+[len(mesh.loops)],dtype=np.int32)
    uv={f"uv_{i}": float_rows((v.vector for v in layer.uv),2) for i,layer in enumerate(mesh.uv_layers)}
    arrays=dict(vertices_local=local,vertices_world=local @ matrix[:3,:3].T+matrix[:3,3],matrix_world=matrix,
          source_ids=np.arange(len(local),dtype=np.int64),
          triangles=np.array([tuple(tri.vertices) for tri in mesh.loop_triangles],dtype=np.int32),
          triangle_polygon_ids=np.array([tri.polygon_index for tri in mesh.loop_triangles],dtype=np.int32),
          loop_vertex_indices=np.array([loop.vertex_index for loop in mesh.loops],dtype=np.int32),
          polygon_materials=np.array([p.material_index for p in mesh.polygons],dtype=np.int16),
          polygon_smooth=np.array([p.use_smooth for p in mesh.polygons]),
          poly_offsets=poly_offsets,edges=np.array([tuple(e.vertices) for e in mesh.edges],dtype=np.int32),
          corner_normals=float_rows((n.vector for n in mesh.corner_normals),3),**uv)
    normals=mesh.attributes.get("custom_normal")
    if normals is not None and len(normals.data):
        arrays["packed_corner_normals"]=np.asarray([tuple(n.value) for n in normals.data],dtype=np.int16)
    with (output/"NATIVE.npz").open("xb") as stream:
        np.savez_compressed(stream,**arrays)
    scene=bpy.context.scene
    materials=[m.name if m else None for m in mesh.materials]
    rows=[dict(name=o.name,type=o.type,matrix_world=[list(r) for r in o.matrix_world],
               hide_render=o.hide_render,hide_viewport=o.hide_viewport,
               properties=sorted(o.keys()),data_name=o.data.name if o.data else None) for o in scene.objects]
    return dict(native=file_pin(output/"NATIVE.npz"),object=target.name,mesh=mesh.name,
         vertices=len(local),triangles=len(mesh.loop_triangles),faces=len(mesh.polygons),
         normals=dict(custom=mesh.has_custom_normals,corner_count=len(mesh.corner_normals)),
         uv_layers=[layer.name for layer in mesh.uv_layers],uv_active=mesh.uv_layers.active_index,
         scene=scene.name,active_camera=scene.camera.name if scene.camera else None,
         scene_objects=rows,materials=materials,material_images=material_images(mesh.materials),
         texture_nodes=texture_nodes(mesh.materials),animation_drivers=[
             dict(name=data.name,driver_count=len(data.animation_data.drivers)) for data in (
                 *scene.objects,mesh,*bpy.data.materials,*[m.node_tree for m in bpy.data.materials if m.node_tree]
             ) if data.animation_data is not None and data.animation_data.drivers],
         images=image_receipts(),modifiers=[(m.name,m.type) for m in target.modifiers],
         libraries=[i.filepath for i in bpy.data.libraries],texts=[dict(name=t.name,
             sha256=sha256(t.as_string().encode()).hexdigest()) for t in bpy.data.texts],
         scene_custom_properties=sorted(scene.keys()),mesh_custom_properties=sorted(mesh.keys()))


def prepare(job,output):
    scene=bpy.context.scene
    target=selected_mesh(job)
    active={image for image in material_images(target.data.materials)}
    image_roots={i.name for i in bpy.data.images if i.users>int(i.use_fake_user)}
    preserve=active|image_roots
    packed=[]
    for image in bpy.data.images:
        if image.name not in preserve or image.source!="FILE" or image.packed_files:
            continue
        input_path=Path(bpy.path.abspath(image.filepath,library=image.library)).resolve(strict=True)
        source_root=Path(job["approved_texture_root"]).resolve(strict=True)
        if not input_path.is_relative_to(source_root):
            raise ValueError("needed_external_texture_escaped_original_project")
        evidence=file_pin(input_path)
        image.pack()
        if not image.packed_files or sha256(image.packed_files[0].packed_file.data).hexdigest()!=evidence["sha256"]:
            raise ValueError("needed_texture_did_not_pack_source_exactly")
        packed.append(evidence)
    if bpy.data.libraries:
        raise ValueError("linked_library_abstention")
    removed=[]
    if any(obj.animation_data and obj.animation_data.drivers for obj in scene.objects):
        raise ValueError("custom_property_animation_requires_separate_dependency_audit")
    for obj in scene.objects:
        for key in tuple(obj.keys()):
            removed.append(("object_annotation",obj.name,key))
            del obj[key]
    for text in list(bpy.data.texts):
        removed.append(("text",text.name))
        bpy.data.texts.remove(text)
    for index,image in enumerate(sorted(bpy.data.images,key=lambda i:i.name),1):
        if image.name not in preserve and image.source=="FILE":
            removed.append(("unused_file_image",image.name))
            bpy.data.images.remove(image)
        elif image.source=="FILE" and image.packed_files:
            old=image.filepath
            suffix=Path(old).suffix.lower()
            image.filepath="//textures/"+f"{index:02}"+suffix
            for packed_item in image.packed_files:
                if packed_item.filepath!=image.filepath:
                    packed_item.filepath=image.filepath
            removed.append(("external_hint_from_already_packed_image",image.name))
    before=survey(job,output)
    result=Path(job["destination"]).resolve()
    if result.parent not in (ROOT/"fixtures/input",ROOT/"fixtures/input_002") or result.exists():
        raise ValueError("fixture_write_not_owned_or_exists")
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(result),compress=True,relative_remap=False)
    return dict(prepared=file_pin(result),taken_out_of_model_input=removed,packed_texture_sources=packed,mesh=before)


def render(job,output):
    scene=bpy.context.scene
    sc=scene.render
    style=job["style"]
    sc.engine="BLENDER_WORKBENCH"
    sc.threads_mode="FIXED"
    sc.threads=1
    shade=scene.display.shading
    shade.light="STUDIO"
    shade.studio_light=style["studio_light"]
    shade.color_type=style["color_type"]
    if shade.color_type=="SINGLE":
        shade.single_color=style["single_color"]
    shade.background_type="WORLD"
    shade.show_shadows=True
    shade.show_cavity=True
    if scene.world is None:
        scene.world=bpy.data.worlds.new("Inspection world")
    scene.world.color=style["world_color"]
    sc.image_settings.file_format="PNG"
    sc.image_settings.color_mode="RGB"
    sc.film_transparent=False
    sc.resolution_percentage=100
    sc.pixel_aspect_x=1
    sc.pixel_aspect_y=1
    camera=bpy.data.objects.new("Inspection camera",bpy.data.cameras.new("Inspection camera"))
    scene.collection.objects.link(camera)
    scene.camera=camera
    camera.data.type="ORTHO"
    result={}
    for view in job["views"]:
        back=Vector(view["back"]).normalized()
        right=Vector(view["up"]).cross(back).normalized()
        up=back.cross(right)
        camera.location=Vector(view["target"])+view["distance"]*back
        camera.rotation_euler=Matrix((right,up,back)).transposed().to_euler()
        camera.data.ortho_scale=view["scale"]
        w,h=view["resolution"]
        sc.resolution_x,sc.resolution_y=w,h
        bpy.context.view_layer.update()

        def xy(point):
            coord=world_to_camera_view(scene,camera,Vector(point))
            return np.asarray((coord.x*w,(1-coord.y)*h))

        origin=xy((0.,0.,0.))
        projection=np.column_stack([xy(v)-origin for v in np.eye(3)])
        dest=output/(view["name"]+".png")
        sc.filepath=str(dest)
        began=perf_counter_ns()
        bpy.ops.render.render(write_still=True)
        result[view["name"]]=dict(image=file_pin(dest),world_to_image_affine_2_by_3=projection.tolist(),
             world_to_image_offset=origin.tolist(),matrix_world=[list(r) for r in camera.matrix_world],
             elapsed_ns=perf_counter_ns()-began)
    return result


def studio_render(job,output):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from render_common import render_view, studio, crop_window

    objects=[o for o in bpy.context.scene.objects if o.type=="MESH" and not o.hide_render]
    frames={}
    with studio() as (scene,camera):
        for obj in objects:
            scene.collection.objects.link(obj)
        for role in job["studio_roles"]:
            path=output/(role+".png")
            frame=render_view(scene,camera,role,"material",path)
            frames[role]=dict(**frame,image=file_pin(path),crops={
                 name:crop_window(center) for name,center in frame["eyes"].items()})
    return frames


def anonymous_save(job):
    target=Path(job["destination"]).resolve()
    if not target.is_relative_to(ROOT/"presentation/review") or target.exists():
        raise ValueError("blind_derivative_outside_owned_review_or_already_saved")
    view_rotation=Matrix(((0,1,0),(0,0,1),(1,0,0))).transposed().to_quaternion()
    changed=0
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type!="VIEW_3D" or not space.region_3d:
                    continue
                region=space.region_3d
                region.view_rotation=view_rotation
                region.view_perspective="ORTHO"
                region.view_location=(-.51,1.422,1.505)
                region.view_distance=.245
                space.overlay.show_overlays=False
                space.shading.type="SOLID"
                space.shading.light="STUDIO"
                space.shading.color_type="TEXTURE"
                space.shading.show_cavity=False
                changed+=1
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(target),compress=True,relative_remap=False)
    return dict(anonymous=file_pin(target),registered_opening_native_viewports=changed)


def main():
    began,cpu=perf_counter_ns(),process_time_ns()
    ap=argparse.ArgumentParser()
    ap.add_argument("--job",required=True,type=Path)
    args=ap.parse_args(sys.argv[sys.argv.index("--")+1:])
    job=json.loads(args.job.read_bytes())
    inp=job["input"]
    actual=file_pin(bpy.data.filepath)
    if actual!=inp:
        raise ValueError("loaded_blender_file_is_not_the_requested_owned_input")
    output=args.job.resolve().parent
    if not output.is_relative_to(ROOT):
        raise ValueError("receipt_output_outside_owned_directory")
    receipt={"input":actual,"pid":os.getpid(),"blender_version":bpy.app.version_string}
    if job["operation"]=="prepare":
        receipt.update(prepare(job,output))
    elif job["operation"]=="neutral_display_names":
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        from labels016 import neutralize
        destination=Path(job["destination"]).resolve()
        if destination.parent!=ROOT/"fixtures/input_003":
            raise ValueError("off-contract neutralized fixture destination")
        receipt.update(neutralize(selected_mesh(job),job,file_pin))
    elif job["operation"]=="anonymous_save":
        receipt.update(anonymous_save(job))
    else:
        receipt["survey"]=survey(job,output)
        if job.get("metadata_audit"):
            sys.path.insert(0,str(Path(__file__).resolve().parent))
            from labels016 import functional_state, ordinary
            target=selected_mesh(job)
            receipt["graph_and_uv_selectors"]=functional_state(target)
            receipt["ordinary_offline_handlers"]=ordinary(job,target,file_pin)
        if job.get("views"):
            receipt["frames"]=render(job,output)
        if job.get("studio_roles"):
            receipt["studio_frames"]=studio_render(job,output)
    if file_pin(inp["path"])!=inp:
        raise ValueError("read_only_source_changed")
    receipt.update(wall_ns=perf_counter_ns()-began,cpu_ns=process_time_ns()-cpu)
    save(output/"RECEIPT.json",receipt)


if __name__=="__main__":
    main()
