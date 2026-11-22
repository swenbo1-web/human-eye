"""021 native inspection, isolated weight save, and fresh pose evaluation worker.

Run only in factory-background Blender with --disable-autoexec and --job.
No archive script is executed, no FBX is exported, and no GUI is used.
"""
import argparse
import math
from pathlib import Path
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix,Vector
from bpy_extras.object_utils import world_to_camera_view

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from blender_identity import (PRIVATE,artifact,check,owned,write,save,exact,digest,
    mesh_arrays,nonweight_identity,load_archives,archive_checks,requested_weights)

POSES={"neutral":[],
    "arms_up":[("clavicle_l",(0,1,0),-8),("clavicle_r",(0,1,0),8),
               ("upperarm_l",(0,1,0),-45),("upperarm_r",(0,1,0),45)],
    "reach_forward":[("upperarm_l",(1,0,0),-60),("upperarm_r",(1,0,0),-60)]}


def read(path):
    import json
    return json.loads(Path(path).read_bytes())


def snapshot(obj,arm,directory,name="native"):
    arrays,extra=mesh_arrays(obj,arm)
    identity=nonweight_identity(obj,arm,arrays,extra)
    ref=save(directory/(name+".npz"),**arrays)
    signature=write(directory/(name+"_identity.json"),identity)
    return arrays,extra,identity,dict(snapshot=ref,identity=signature)


def compare_baseline(job,arrays,identity):
    result={}
    if job.get("baseline_snapshot"):
        with np.load(check(job["baseline_snapshot"]),allow_pickle=False) as z:
            for key in arrays:
                if key in ("weights","weights_float32"): continue
                result[key]=key in z.files and exact(arrays[key],z[key])
        if not all(result.values()): raise ValueError("fresh_nonweight_arrays_differ_from_baseline_"+str([k for k,v in result.items() if not v]))
    if job.get("baseline_signature"):
        old=read(check(job["baseline_signature"]))
        result["complete_nonweight_signature"]=old["sha256"]==identity["sha256"]
        if not result["complete_nonweight_signature"]: raise ValueError("fresh_nonweight_scene_or_rig_settings_differ_from_baseline")
    return result


def weight_statistics(weights):
    return dict(maximum_weight_sum_error=float(np.abs(weights.sum(axis=1)-1).max()),
        minimum_sum=float(weights.sum(axis=1).min()),maximum_sum=float(weights.sum(axis=1).max()),
        maximum_influences=int((weights>0).sum(axis=1).max()),unweighted_rows=int(np.count_nonzero(weights.sum(axis=1)==0)),
        finite=bool(np.isfinite(weights).all()),negative_values=int(np.count_nonzero(weights<0)))


def inspect(job,obj,arm,archives,directory):
    arrays,extra,identity,refs=snapshot(obj,arm,directory)
    audit=archive_checks(arrays,archives)
    return dict(status="inspected",**refs,archive_mapping=audit,
        nonweight_sha256=identity["sha256"],weight_statistics=weight_statistics(arrays["weights"]),
        vertex_group_native_order=arrays["vertex_group_names"].tolist(),bone_order=arrays["names"].tolist(),
        invalid_nonbone_influence_count=len(arrays["invalid_group_influences"]),
        neutral_pose_basis_maximum_error=float(np.max(np.abs(arrays["bone_pose_basis"]-np.eye(4)))),
        asset_materials=[dict(name=m.name,uses_nodes=m.use_nodes) if m else None for m in obj.data.materials],
        image_assets=[dict(name=i.name,packed=bool(i.packed_file),filepath=i.filepath,
            resolved_filepath=bpy.path.abspath(i.filepath),size=list(i.size),source=i.source) for i in bpy.data.images],
        mesh_modifiers=[dict(name=m.name,type=m.type) for m in obj.modifiers],
        archive_coordinates="vertices/vertices_local in native mesh rest coordinates; vertices_world uses saved obj.matrix_world; archived skin matrices use armature local coordinates")


def write_weights(job,obj,arm,archives,directory):
    if not Path(job["current_blend"]["path"]).resolve().is_relative_to(PRIVATE.resolve()):
        raise ValueError("weight_write_requires_021_owned_input_copy")
    before,extra=mesh_arrays(obj,arm)
    identity=nonweight_identity(obj,arm,before,extra)
    audit=archive_checks(before,archives)
    if not audit["pass_all"]: raise ValueError("native_source_mapping_not_proven_before_weight_write")
    compare_baseline(job,before,identity)
    desired=requested_weights(job["weights"],before["names"].tolist())
    desired_native=desired.astype(np.float32)
    changed=np.any(before["weights_float32"].view(np.uint32)!=desired_native.view(np.uint32),axis=1)
    group_index={g.name:g.index for g in obj.vertex_groups}
    if any(name not in group_index for name in before["names"]): raise ValueError("named_bone_group_missing")
    actual_groups=[obj.vertex_groups[group_index[name]] for name in before["names"]]
    bone_group_indices={g.index for g in actual_groups}
    for vertex_id in np.flatnonzero(changed):
        vertex_id=int(vertex_id)
        for current in list(obj.data.vertices[vertex_id].groups):
            if current.group in bone_group_indices: obj.vertex_groups[current.group].remove([vertex_id])
        for bone_id in np.flatnonzero(desired_native[vertex_id]):
            actual_groups[int(bone_id)].add([vertex_id],float(desired_native[vertex_id,bone_id]),"REPLACE")
    obj.update_tag(); bpy.context.view_layer.update()
    after,after_extra=mesh_arrays(obj,arm)
    after_identity=nonweight_identity(obj,arm,after,after_extra)
    if identity["sha256"]!=after_identity["sha256"]: raise ValueError("nonweight_property_changed_during_write")
    if not exact(after["weights_float32"],desired_native): raise ValueError("native_weights_differ_from_requested_float32")
    output=owned(job["output_blend"],True)
    if output.suffix.lower()!=".blend": raise ValueError("native_output_must_be_blend")
    bpy.context.preferences.filepaths.save_version=0
    saved=bpy.ops.wm.save_as_mainfile(filepath=str(output),check_existing=False,relative_remap=False)
    if "FINISHED" not in saved or Path(bpy.data.filepath).resolve()!=output: raise RuntimeError("owned_weight_save_not_confirmed")
    ref=save(directory/"writer_native.npz",**after)
    signature=write(directory/"writer_identity.json",after_identity)
    differences=after["weights"]-desired
    return dict(status="weights_saved",output_blend=artifact(output),snapshot=ref,identity=signature,
        archive_mapping=audit,independent_reopen_required=True,nonweight_sha256=after_identity["sha256"],
        nonweight_unchanged=True,native_bone_group_order_preserved=True,invalid_nonbone_influences_preserved=True,
        changed_source_ids=np.flatnonzero(changed).tolist(),changed_row_count=int(changed.sum()),
        target_weights=job["weights"],native_float32_exact=True,
        maximum_quantization_difference=float(np.max(np.abs(differences))),
        quantization_RMS=float(np.sqrt(np.mean(differences*differences))),
        weight_statistics=weight_statistics(after["weights"]),
        native_weights_sha256=digest(after["weights_float32"]),
        mutation_scope="Only bone-named native vertex-group weights; no rest-coordinate, group-order, scene, rig, UV, normal, modifier, material or image edit")


def apply_pose(arm,spec):
    for bone in arm.pose.bones: bone.matrix_basis.identity()
    for name,axis,degrees in spec:
        bone=arm.pose.bones[name]
        bone.matrix_basis=Matrix.Rotation(math.radians(degrees),4,bone.bone.matrix_local.to_3x3().inverted()@Vector(axis))
    bpy.context.view_layer.update()


def evaluated_arrays(obj,arm,rest):
    evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh=evaluated.to_mesh(preserve_all_data_layers=True,depsgraph=bpy.context.evaluated_depsgraph_get())
    try:
        mesh.calc_loop_triangles()
        local=np.asarray([tuple(v.co) for v in mesh.vertices],dtype=np.float32)
        if len(local)!=len(rest["source_ids"]): raise ValueError("evaluated_modifier_changed_vertex_count")
        offset=[0]; loops=[]
        for polygon in mesh.polygons:
            loops.extend(polygon.vertices); offset.append(len(loops))
        offsets=np.asarray(offset,dtype=np.int64); poly_vertices=np.asarray(loops,dtype=np.int64)
        edges=np.asarray([tuple(edge.vertices) for edge in mesh.edges],dtype=np.int64)
        if not exact(offsets,rest["poly_offsets"]) or not exact(poly_vertices,rest["poly_vertices"]) or not exact(edges,rest["edges"]):
            raise ValueError("evaluated_original_index_topology_mapping_changed")
        matrix=np.asarray([tuple(row) for row in evaluated.matrix_world],dtype=np.float64)
        world=(np.column_stack((local.astype(np.float64),np.ones(len(local))))@matrix.T)[:,:3]
        ordered=[arm.pose.bones[name] for name in rest["names"]]
        skin=np.asarray([[tuple(row) for row in bone.matrix@bone.bone.matrix_local.inverted()] for bone in ordered],dtype=np.float32)
        mesh_from_arm=obj.matrix_world.inverted()@arm.matrix_world
        arm_from_mesh=arm.matrix_world.inverted()@obj.matrix_world
        skin_mesh=np.asarray([[tuple(row) for row in mesh_from_arm@bone.matrix@bone.bone.matrix_local.inverted()@arm_from_mesh] for bone in ordered],dtype=np.float32)
        return dict(vertices=local.astype(np.float64),vertices_local=local,vertices_world=world,
            source_ids=rest["source_ids"],faces=np.asarray([tuple(t.vertices) for t in mesh.loop_triangles],dtype=np.int64),
            triangle_polygon_ids=np.asarray([t.polygon_index for t in mesh.loop_triangles],dtype=np.int64),
            poly_offsets=offsets,poly_vertices=poly_vertices,edges=edges,matrix_world=matrix,
            armature_matrix_world=np.asarray([tuple(row) for row in arm.matrix_world],dtype=np.float64),
            names=rest["names"],skin_matrices_armature=skin,skin_matrices_mesh_local=skin_mesh,
            bone_pose_basis=np.asarray([[tuple(row) for row in bone.matrix_basis] for bone in ordered],dtype=np.float32),
            bone_pose_matrices=np.asarray([[tuple(row) for row in bone.matrix] for bone in ordered],dtype=np.float32),
            corner_normals=np.asarray([tuple(n.vector) for n in mesh.corner_normals],dtype=np.float32))
    finally: evaluated.to_mesh_clear()


def prepare_renderer(job):
    scene=bpy.context.scene; scene.render.engine="BLENDER_WORKBENCH"
    scene.render.threads_mode="FIXED"; scene.render.threads=1
    shade=scene.display.shading; shade.light="STUDIO"; shade.color_type="TEXTURE"
    shade.background_type="WORLD"; shade.show_shadows=True; shade.show_cavity=True
    if scene.world: scene.world.color=(.16,.16,.16)
    scene.render.image_settings.file_format="PNG"; scene.render.film_transparent=False
    scene.render.resolution_percentage=100; scene.render.pixel_aspect_x=scene.render.pixel_aspect_y=1
    camera=bpy.data.objects.new("021_RAM_camera",bpy.data.cameras.new("021_RAM_camera"))
    scene.collection.objects.link(camera); camera.data.type="ORTHO"; scene.camera=camera
    return scene,camera


def render_views(scene,camera,views,directory,label):
    rows=[]
    for view in views:
        back=Vector(view["back"]).normalized(); right=Vector(view["up"]).cross(back).normalized(); up=back.cross(right)
        camera.location=Vector(view["target"])+view.get("distance",10.)*back
        camera.rotation_euler=Matrix((right,up,back)).transposed().to_euler(); camera.data.ortho_scale=view["scale"]
        width,height=view["resolution"]; scene.render.resolution_x=width; scene.render.resolution_y=height
        bpy.context.view_layer.update()
        def project(point):
            p=world_to_camera_view(scene,camera,Vector(point)); return np.asarray((p.x*width,(1-p.y)*height))
        origin=project((0.,0.,0.)); affine=np.column_stack([project(axis)-origin for axis in np.eye(3)])
        output=owned(directory/(label+"_"+view["name"]+".png"),True)
        scene.render.filepath=str(output); started=time.perf_counter(); cpu=time.process_time()
        bpy.ops.render.render(write_still=True)
        rows.append(dict(pose=label,role=view["name"],image=artifact(output),
            camera=dict(specification=view,camera_matrix_world=[list(row) for row in camera.matrix_world],
                world_to_image_affine_2_by_3=affine.tolist(),world_to_image_offset=origin.tolist(),
                pixel_convention="continuous top-left pixel edges"),
            render_wall_s=time.perf_counter()-started,render_CPU_s=time.process_time()-cpu))
    return rows


def evaluate(job,obj,arm,archives,directory):
    started,cpu=time.perf_counter(),time.process_time()
    rest,extra,identity,refs=snapshot(obj,arm,directory,"fresh_native")
    audit=archive_checks(rest,archives)
    if not audit["pass_all"]: raise ValueError("independent_reopen_native_mapping_does_not_match_archives")
    baseline=compare_baseline(job,rest,identity)
    desired=requested_weights(job["expected_weights"],rest["names"].tolist())
    if not exact(rest["weights_float32"],desired.astype(np.float32)): raise ValueError("fresh_saved_weights_differ_from_expected_float32")
    views=job.get("views",[])
    if views and (len(views)!=2 or len({v["name"] for v in views})!=2): raise ValueError("exactly_two_fixed_camera_views_required")
    # Saved non-weight identity is verified before adding RAM-only camera or poses.
    scene,camera=prepare_renderer(job) if views else (None,None)
    poses=[]; images=[]; archived=archives["shoulder_baseline"]
    for label,spec in POSES.items():
        step,step_cpu=time.perf_counter(),time.process_time()
        apply_pose(arm,spec)
        values=evaluated_arrays(obj,arm,rest)
        old_index=archived["pose_names"].tolist().index(label)
        original=archived["poses"][old_index]
        skin=values["skin_matrices_armature"]
        maximum=float(np.max(np.abs(skin.astype(np.float64)-original.astype(np.float64))))
        pose_ref=save(directory/(label+".npz"),**values)
        evaluation_wall=time.perf_counter()-step; evaluation_CPU=time.process_time()-step_cpu
        frames=render_views(scene,camera,views,directory/"images",label) if views else []
        images.extend(frames)
        poses.append(dict(pose=label,specification=spec,arrays=pose_ref,
            evaluated_original_index_mapping_preserved=True,
            archived_skin_matrices_exact=exact(skin,original.astype(np.float32)),
            archived_skin_matrices_maximum_absolute_difference=maximum,
            archived_skin_matrices_within_1e_5=maximum<=1e-5,
            skin_matrix_coordinate_system="ordered bone pose.matrix @ bone.matrix_local.inverse in armature local space",
            posed_vertex_coordinate_system="vertices/vertices_local in mesh local native units; vertices_world in saved object world units",
            evaluation_wall_s=evaluation_wall,evaluation_CPU_s=evaluation_CPU,
            total_pose_wall_s=time.perf_counter()-step,total_pose_CPU_s=time.process_time()-step_cpu,
            frames=frames))
    apply_pose(arm,[])
    after,after_extra=mesh_arrays(obj,arm)
    stable={key:exact(value,after[key]) for key,value in rest.items() if key!="bone_pose_basis"}
    if not all(stable.values()): raise ValueError("underlying_rest_mesh_rig_or_weights_changed_in_pose_evaluation_"+str([k for k,v in stable.items() if not v]))
    return dict(status="evaluated",**refs,archive_mapping=audit,baseline_checks=baseline,
        fresh_native_weights_exact_to_requested_float32=True,weight_statistics=weight_statistics(rest["weights"]),
        nonweight_sha256=identity["sha256"],poses=poses,images=images,
        saved_nonweight_identity_verified_before_RAM_render=True,
        underlying_rest_native_arrays_unchanged=stable,
        final_neutral_basis_maximum_error=float(np.max(np.abs(after["bone_pose_basis"]-np.eye(4)))),
        no_save_performed=True,rendered_frames=len(images),
        pose_wall_s=time.perf_counter()-started,pose_CPU_s=time.process_time()-cpu,
        material_transparency_evaluation="Workbench TEXTURE with original packed image inputs; no ray-traced transparency claim")


def main():
    started,cpu=time.perf_counter(),time.process_time()
    parser=argparse.ArgumentParser(); parser.add_argument("--job",required=True)
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:]); job=read(args.job)
    initial=artifact(check(job["current_blend"]))
    if Path(bpy.data.filepath).resolve()!=Path(initial["path"]): raise ValueError("loaded_file_does_not_match_bound_job")
    obj=bpy.data.objects.get(job.get("object_name","SKM_Finch")); arm=bpy.data.objects.get(job.get("armature_name","root"))
    if obj is None or obj.type!="MESH" or arm is None or arm.type!="ARMATURE": raise ValueError("bound_mesh_or_armature_missing")
    if obj.name!="SKM_Finch" or arm.name!="root": raise ValueError("archive_native_object_identity_changed")
    if [b.name for b in arm.pose.bones]!=[b.name for b in arm.data.bones]: raise ValueError("pose_bone_native_order_differs_from_rest_bone_order")
    directory=owned(job["output_dir"]); directory.mkdir(parents=True,exist_ok=True)
    if Path(job["receipt_path"]).exists(): raise FileExistsError("completed_receipt_must_be_validated_not_repeated")
    archives=load_archives(job)
    operation=job["operation"]
    result={"inspect":inspect,"write_weights":write_weights,"evaluate":evaluate}[operation](job,obj,arm,archives,directory)
    if artifact(initial["path"])!=initial: raise ValueError("input_blend_changed_on_disk")
    for ref in job["archives"].values(): check(ref)
    result.update(operation=operation,input_blend=initial,object_name=obj.name,armature_name=arm.name,
        input_unchanged_on_disk=True,archives=job["archives"],Blender_version=bpy.app.version_string,
        worker=artifact(__file__),helper=artifact(HERE/"blender_identity.py"),job=artifact(args.job),
        process_id=__import__("os").getpid(),wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu)
    write(job["receipt_path"],result)
    import json
    print(json.dumps(dict(status=result["status"],operation=operation,receipt=job["receipt_path"])),flush=True)


if __name__=="__main__": main()
