"""Actual neutral layer rendering using RAM-only native-triangle display meshes."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import bpy
from mathutils import Matrix,Vector
from bpy_extras.object_utils import world_to_camera_view
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_local_reference_016"))
import blender_common as core
core.HERE=HERE


def read(path): return json.loads(Path(path).read_bytes())


def check(ref):
    if core.file_identity(ref["path"])!=ref: raise ValueError("input_identity_changed")
    return Path(ref["path"])


def exact(a,b): return a.dtype==b.dtype and a.shape==b.shape and a.tobytes()==b.tobytes()


def source_arrays(target):
    arrays=core.mesh_arrays(target)
    mesh=target.data
    arrays["corner_normals"]=np.asarray([tuple(item.vector) for item in mesh.corner_normals],dtype=np.float32)
    arrays["polygon_materials"]=np.asarray([poly.material_index for poly in mesh.polygons],dtype=np.int32)
    return arrays


def main():
    started,cpu=time.perf_counter(),time.process_time()
    parser=argparse.ArgumentParser(); parser.add_argument("--job",required=True)
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:]); job=read(args.job)
    root=Path(job["output_root"]).resolve(); allowed=(HERE/"private/render").resolve()
    if root!=allowed: raise ValueError("render_output_not_020_owned")
    if Path(bpy.data.filepath).resolve()!=check(job["current_blend"]).resolve(): raise ValueError("wrong_loaded_blend")
    check(job["packet"])
    target=bpy.data.objects.get(job["object_name"])
    if target is None or target.type!="MESH": raise ValueError("bound_mesh_not_found")
    before=source_arrays(target); before_metadata=core.mesh_metadata(target,include_coordinates=True)
    with np.load(job["packet"]["path"],allow_pickle=False) as packet:
        for key in ("vertices_local","vertices_world","faces","source_ids","matrix_world","poly_offsets","poly_vertices","triangle_polygon_ids","polygon_materials"):
            if not exact(before[key],packet[key]): raise ValueError("loaded_native_array_differs_from_bound_"+key)
    target.data.calc_loop_triangles()
    original_loops=np.asarray([tuple(tri.loops) for tri in target.data.loop_triangles],dtype=np.int64)
    originals=list(bpy.context.scene.objects)
    for obj in originals: obj.hide_render=True
    meshes=[]; mappings=[]
    for item in job["layers"]:
        check(item["mapping"])
        with np.load(item["mapping"]["path"],allow_pickle=False) as mapping:
            data={key:mapping[key] for key in mapping.files}
        rows=data["display_triangle_original_rows"]; vertex_rows=data["display_vertex_native_rows"]
        if not exact(data["display_vertices_local"],before["vertices_local"][vertex_rows]): raise ValueError("display_coordinates_changed")
        if not exact(data["display_triangle_source_vertex_ids"],before["source_ids"][before["faces"][rows]]): raise ValueError("triangle_source_mapping_changed")
        if not exact(data["display_triangle_native_polygon_ids"],before["triangle_polygon_ids"][rows]): raise ValueError("native_polygon_mapping_changed")
        mesh=bpy.data.meshes.new("020_RAM_"+item["layer"])
        mesh.from_pydata(data["display_vertices_local"].tolist(),[],data["display_triangle_vertex_indices"].tolist()); mesh.update()
        display=bpy.data.objects.new("020_RAM_"+item["layer"],mesh); bpy.context.scene.collection.objects.link(display)
        display.matrix_world=target.matrix_world.copy(); display.hide_render=True
        for polygon,original_polygon in zip(mesh.polygons,data["display_triangle_native_polygon_ids"],strict=True):
            polygon.use_smooth=target.data.polygons[int(original_polygon)].use_smooth
        display_loop_original_indices=original_loops[rows].reshape(-1)
        normals=before["corner_normals"][display_loop_original_indices]
        mesh.normals_split_custom_set(normals.tolist()); mesh.update()
        actual=core.mesh_arrays(display)
        if not exact(actual["vertices_local"],data["display_vertices_local"]): raise ValueError("RAM_vertex_positions_changed")
        if not np.array_equal(actual["faces"],data["display_triangle_vertex_indices"]): raise ValueError("RAM_triangle_order_changed")
        # Display polygon/triangle rows are explicitly mapped to both original
        # loop-triangle rows and original native polygon IDs, never relabeled.
        data["display_loop_original_loop_indices"]=display_loop_original_indices
        data["display_corner_normals_input"]=normals
        output=root/"meshes"/(item["layer"]+"_native_mapping.npz"); output.parent.mkdir(parents=True,exist_ok=True)
        if output.exists() and job.get("recover_existing_frames"):
            with np.load(output,allow_pickle=False) as stored:
                if set(stored.files)!=set(data) or any(not exact(stored[key],data[key]) for key in data):
                    raise ValueError("existing_mapping_does_not_match_same_native_source")
        else:
            with output.open("xb") as stream: np.savez_compressed(stream,**data)
        mappings.append(dict(layer=item["layer"],mapping=core.file_identity(output),
            display_vertices=len(mesh.vertices),display_triangles=len(mesh.polygons),
            original_native_polygons=len(data["native_polygon_ids"]),
            native_vertex_coordinates_exact=True,native_source_triangle_correspondence_exact=True,
            original_custom_corner_normals_supplied=True,geometry_only_triangulated_display=True))
        meshes.append((item["layer"],display))
    scene=bpy.context.scene; scene.render.engine="BLENDER_WORKBENCH"
    scene.render.threads_mode="FIXED"; scene.render.threads=1
    shading=scene.display.shading; shading.light="STUDIO"; shading.color_type="SINGLE"
    shading.single_color=job["style"]["single_color"]; shading.background_type="WORLD"
    shading.show_shadows=True; shading.show_cavity=True; scene.world.color=job["style"]["world_color"]
    scene.render.image_settings.file_format="PNG"; scene.render.film_transparent=False
    scene.render.resolution_percentage=100; scene.render.pixel_aspect_x=scene.render.pixel_aspect_y=1
    camera=bpy.data.objects.new("020_RAM_camera",bpy.data.cameras.new("020_RAM_camera"))
    scene.collection.objects.link(camera); scene.camera=camera; camera.data.type="ORTHO"
    delivered=[]
    for layer,display in meshes:
        display.hide_render=False
        for expected in job["views"]:
            view=expected["camera"]["specification"]
            back=Vector(view["back"]).normalized(); right=Vector(view["up"]).cross(back).normalized(); up=back.cross(right)
            camera.location=Vector(view["target"])+view.get("distance",10.)*back
            camera.rotation_euler=Matrix((right,up,back)).transposed().to_euler(); camera.data.ortho_scale=view["scale"]
            width,height=view["resolution"]; scene.render.resolution_x=width; scene.render.resolution_y=height
            bpy.context.view_layer.update()
            def project(point):
                value=world_to_camera_view(scene,camera,Vector(point)); return np.asarray((value.x*width,(1-value.y)*height))
            offset=project((0.,0.,0.)); affine=np.column_stack([project(axis)-offset for axis in np.eye(3)])
            camera_record=dict(specification=view,camera_matrix_world=[list(row) for row in camera.matrix_world],
                world_to_image_affine_2_by_3=affine.tolist(),world_to_image_offset=offset.tolist(),
                pixel_convention="continuous top-left pixel edges")
            if camera_record!=expected["camera"]: raise ValueError("fixed_camera_bytes_changed_"+view["name"])
            output=root/"raw"/layer/(view["name"]+".png"); output.parent.mkdir(parents=True,exist_ok=True)
            recovery=bool(job.get("recover_existing_frames"))
            if output.exists() and not recovery: raise FileExistsError("existing_render_retained")
            if recovery:
                if not output.is_file(): raise ValueError("recovery_requires_all_existing_frames")
                elapsed=None
            else:
                scene.render.filepath=str(output); step=time.perf_counter(); bpy.ops.render.render(write_still=True)
                elapsed=time.perf_counter()-step
            delivered.append(dict(layer=layer,role=view["name"],image=core.file_identity(output),camera=camera_record,
                render_wall_s=elapsed,camera_exact=True,recovered_existing_frame=recovery))
        display.hide_render=True
    after=source_arrays(target)
    for key in before:
        if not exact(before[key],after[key]): raise ValueError("original_mesh_changed_in_RAM_"+key)
    if before_metadata!=core.mesh_metadata(target,include_coordinates=True): raise ValueError("original_UV_material_or_mesh_metadata_changed")
    check(job["current_blend"]); check(job["packet"])
    receipt=dict(status="rendered_native_layers",images=delivered,mappings=mappings,
        input_blend=job["current_blend"],packet=job["packet"],original_mesh_arrays_unchanged=True,
        original_mesh_UV_material_metadata_unchanged=True,no_blend_save_performed=True,
        all_scene_display_changes_RAM_only=True,original_material_transparency_not_evaluated=True,
        original_corner_normals_hash=core.array_hash(before["corner_normals"]),
        Blender_version=bpy.app.version_string,rendered_frames=0 if job.get("recover_existing_frames") else len(delivered),
        verified_existing_frames=len(delivered) if job.get("recover_existing_frames") else 0,
        wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu)
    core.write_json(job["receipt_path"],receipt)
    print(json.dumps(dict(status=receipt["status"],frames=len(delivered))),flush=True)


if __name__=="__main__": main()
