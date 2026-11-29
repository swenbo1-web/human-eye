"""Independent Blender job for native readback, registered renders or a neutral opening view."""

import argparse
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/"m6_plugin_fengchi_native_refine_016/fixture"
sys.path.insert(0,str(OLD))
import native016 as native

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1").resolve()
native.ROOT=ROOT


def hide_internal_paths():
    """Set relative presentation paths while keeping packed data bytes unchanged."""
    paths=[]
    for scene in bpy.data.scenes:
        scene.render.filepath="//review.png"
    for number,image in enumerate((i for i in bpy.data.images if i.source=="FILE" and i.packed_files),1):
        suffix=Path(image.filepath).suffix.lower()
        if not suffix or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789." for c in suffix):
            suffix=".png" if image.file_format=="PNG" else ".jpg"
        new=f"//textures/{number:02}{suffix}"
        paths.append(dict(name=image.name,old=image.filepath,blind_relative=new))
        image.filepath=new
        for packed in image.packed_files:
            packed.filepath=new
    return paths


def saved_deformation(target,output):
    """Read actual saved Shape Key blocks and effective geometry without baking them."""
    keys=target.data.shape_keys
    if not keys and not target.modifiers:
        return None
    result={}
    if keys:
        native_blocks=list(keys.key_blocks)
        coords=[native.float_rows((v.co for v in block.data),3) for block in native_blocks]
        index_by_name={v.name:i for i,v in enumerate(native_blocks)}
        rows=[]
        for i,(block,absolute) in enumerate(zip(native_blocks,coords,strict=True)):
            relative=block.relative_key
            reference=coords[index_by_name[relative.name]] if relative else coords[0]
            delta=np.linalg.norm(absolute.astype(np.float64)-reference,axis=1)
            rows.append(dict(row=i,name=block.name,relative_key=relative.name if relative else None,
                 value=block.value,mute=block.mute,vertex_group=block.vertex_group,
                 interpolation=block.interpolation,frame=block.frame,active=(i==target.active_shape_key_index),
                 different_vertices_from_relative=int(np.count_nonzero(delta)),
                 max_local_units_from_relative=float(np.max(delta)) if len(delta) else None,coords_key=f"key_{i:03}"))
        path=output/"SHAPE_KEYS.npz"
        with path.open("xb") as stream:
            np.savez_compressed(stream,**{f"key_{i:03}":v for i,v in enumerate(coords)})
        result["keys"]=dict(mode="relative" if keys.use_relative else "absolute",eval_time=keys.eval_time,
                            blocks=rows,coordinates=native.file_pin(path))
    deps=bpy.context.evaluated_depsgraph_get()
    evaluated=target.evaluated_get(deps)
    mesh=evaluated.to_mesh(preserve_all_data_layers=True,depsgraph=deps)
    try:
        mesh.calc_loop_triangles()
        matrix=np.asarray(evaluated.matrix_world,dtype=np.float64)
        local=native.float_rows((v.co for v in mesh.vertices),3)
        data=dict(vertices_local=local,vertices_world=local@matrix[:3,:3].T+matrix[:3,3],
            matrix_world=matrix,source_ids=np.arange(len(local),dtype=np.int64),
            triangles=np.array([tuple(t.vertices) for t in mesh.loop_triangles],dtype=np.int32),
            triangle_polygon_ids=np.array([t.polygon_index for t in mesh.loop_triangles],dtype=np.int32),
            loop_vertex_indices=np.array([v.vertex_index for v in mesh.loops],dtype=np.int32),
            polygon_materials=np.array([p.material_index for p in mesh.polygons],dtype=np.int16),
            polygon_smooth=np.array([p.use_smooth for p in mesh.polygons]),
            poly_offsets=np.array([p.loop_start for p in mesh.polygons]+[len(mesh.loops)],dtype=np.int32),
            edges=np.array([tuple(e.vertices) for e in mesh.edges],dtype=np.int32),
            corner_normals=native.float_rows((n.vector for n in mesh.corner_normals),3))
        for i,layer in enumerate(mesh.uv_layers):
            data[f"uv_{i}"]=native.float_rows((v.vector for v in layer.uv),2)
        normals=mesh.attributes.get("custom_normal")
        if normals is not None and len(normals.data):
            data["packed_corner_normals"]=np.asarray([tuple(n.value) for n in normals.data],dtype=np.int16)
        path=output/"EVALUATED.npz"
        with path.open("xb") as stream:
            np.savez_compressed(stream,**data)
        result["evaluated"]=dict(native=native.file_pin(path),coordinates=len(local),corners=len(mesh.corner_normals),
                                 available_in_current_scene_frame=bpy.context.scene.frame_current)
    finally:
        evaluated.to_mesh_clear()
    return result


def registered_render(output,roles):
    sys.path.insert(0,str(OLD.parent))
    from render_common import render_view, studio, crop_window

    source=bpy.context.scene
    visible=[obj for obj in source.objects if obj.type=="MESH" and not obj.hide_render]
    frames={}
    with studio() as (scene,camera):
        for obj in visible:
            scene.collection.objects.link(obj)
        scene.frame_set(source.frame_current,subframe=source.frame_subframe)
        for role in roles:
            path=output/(role+".png")
            frame=render_view(scene,camera,role,"material",path)
            frames[role]=dict(**frame,image=native.file_pin(path),crops={
                 label:crop_window(center) for label,center in frame["eyes"].items()})
    return frames


def main():
    began=perf_counter_ns()
    cpu=process_time_ns()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job",type=Path,required=True)
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    output=args.job.resolve().parent
    if not output.is_relative_to(ROOT):
        raise ValueError("Independent job escaped the owned R1 root")
    job=json.loads(args.job.read_bytes())
    source=native.file_pin(bpy.data.filepath)
    if source!=job["input"] or not Path(source["path"]).is_relative_to(ROOT):
        raise ValueError("Independent Blender loaded a different file")
    info=dict(pid=os.getpid(),input=source,blender_version=bpy.app.version_string)
    if job["operation"]=="anonymous_save":
        destination=Path(job["destination"]).resolve()
        owner=destination.parent.parent.parent
        allowed={ROOT/name/"private/anonymous_assets" for name in ("presentation","presentation_002")}
        if owner not in allowed or destination.parent!=owner/"presentation/review":
            raise ValueError("Opening-view derivative escaped the private staging directory")
        native.ROOT=owner
        info["private_path_neutralizations"]=hide_internal_paths()
        info.update(native.anonymous_save(job))
    else:
        try:
            info["survey"]=native.survey(job,output)
            if with_deformation:=saved_deformation(native.selected_mesh(job),output):
                info["saved_deformation"]=with_deformation
        except ValueError as error:
            if not job.get("allow_unaligned_scene") or str(error)!="frozen_character_mesh_not_found_by_native_identity":
                raise
            info["open_without_aligned_character"]=dict(reason=str(error),
                  scene_objects=[(o.name,o.type) for o in bpy.context.scene.objects],
                  images=native.image_receipts(),libraries=[x.filepath for x in bpy.data.libraries])
        info["current_render_file_hint"]=bpy.context.scene.render.filepath
        if job.get("studio_roles"):
            current_scene=bpy.context.scene
            info["registered_source_frame"]=[current_scene.frame_current,current_scene.frame_subframe]
            info["studio_frames"]=registered_render(output,job["studio_roles"])
    if native.file_pin(source["path"])!=source:
        raise ValueError("This job mutated its source file")
    info.update(native_wall_ns=perf_counter_ns()-began,cpu_ns=process_time_ns()-cpu)
    native.save(output/"RECEIPT.json",info)


if __name__=="__main__":
    main()
