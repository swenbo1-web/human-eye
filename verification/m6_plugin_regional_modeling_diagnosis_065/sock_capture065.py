"""Read an owned v7 copy without saving, at registered poses or in inventory mode."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
import numpy as np


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def triples(items, name, dtype=np.float32):
    a=np.empty((len(items),3),dtype=dtype)
    items.foreach_get(name,a.ravel())
    return a


def array(items, name, dtype):
    a=np.empty(len(items),dtype=dtype)
    items.foreach_get(name,a)
    return a


def matrices(mesh):
    return np.asarray(mesh.matrix_world,dtype=np.float64)


def mesh_inventory(obj):
    return {"name":obj.name,"mesh":obj.data.name,"vertex_count":len(obj.data.vertices),
            "polygon_count":len(obj.data.polygons),"material_names":[s.material.name if s.material else None for s in obj.material_slots],
            "modifiers":[{"name":m.name,"type":m.type,"enabled_viewport":m.show_viewport,
                          "target":m.object.name if m.type=="ARMATURE" and m.object else None} for m in obj.modifiers],
            "shape_keys":[] if obj.data.shape_keys is None else [k.name for k in obj.data.shape_keys.key_blocks],
            "visible":obj.visible_get(),"rendered":not obj.hide_render,"bbox_world":[list(obj.matrix_world@v.co)
                 for v in obj.data.vertices] if len(obj.data.vertices)<=8 else None,
            "bbox_corners_object":list(map(list,obj.bound_box)),"matrix_world":matrices(obj).tolist()}


def armature_inventory(obj):
    action=obj.animation_data.action if obj.animation_data else None
    return {"name":obj.name,"action":action.name if action else None,
            "action_frame_range":list(action.frame_range) if action else None,
            "bones":[{"name":b.name,"parent":b.parent.name if b.parent else None,
                      "rest_head_world":list(obj.matrix_world@b.head_local),"rest_tail_world":list(obj.matrix_world@b.tail_local)}
                     for b in obj.data.bones]}


def native_record(obj, active):
    native=obj.data
    evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    result=evaluated.data
    native.calc_loop_triangles()
    result.calc_loop_triangles()
    faces=np.asarray([tuple(row.vertices) for row in native.loop_triangles],dtype=np.int32)
    loops=np.asarray([tuple(row.loops) for row in native.loop_triangles],dtype=np.int32)
    eval_faces=np.asarray([tuple(row.vertices) for row in result.loop_triangles],dtype=np.int32)
    eval_loops=np.asarray([tuple(row.loops) for row in result.loop_triangles],dtype=np.int32)
    if not (len(native.vertices)==len(result.vertices) and np.array_equal(faces,eval_faces) and np.array_equal(loops,eval_loops)):
        raise ValueError("Evaluated edit cage and original control/corner table do not correspond")
    matrix=matrices(evaluated)
    raw=triples(native.vertices,"co")
    posed=(triples(result.vertices,"co").astype(np.float64)@matrix[:3,:3].T)+matrix[:3,3]
    if active is not None:
        return {"posed_world":posed,"evaluated_matrix":matrix}
    offsets=[0]
    group_ids=[]
    group_weights=[]
    for vertex in native.vertices:
        for group in vertex.groups:
            group_ids.append(group.group)
            group_weights.append(group.weight)
        offsets.append(len(group_ids))
    return {"local":raw,"posed_world":posed,"evaluated_matrix":matrix,"triangles":faces,"triangle_loops":loops,
            "triangle_polygons":np.asarray([p.polygon_index for p in native.loop_triangles],dtype=np.int32),
            "triangle_materials":np.asarray([p.material_index for p in native.loop_triangles],dtype=np.int32),
            "loop_vertices":array(native.loops,"vertex_index",np.int32),
            "polygon_loop_start":array(native.polygons,"loop_start",np.int32),
            "polygon_loop_count":array(native.polygons,"loop_total",np.int32),
            "polygon_material":array(native.polygons,"material_index",np.int32),
            "polygon_smooth":array(native.polygons,"use_smooth",bool),
            "corner_normals":triples(native.corner_normals,"vector"),
            "weights_offset":np.asarray(offsets,dtype=np.int32),"weights_id":np.asarray(group_ids,dtype=np.int32),
            "weights_value":np.asarray(group_weights,dtype=np.float32),
            **{f"uv_{i}":np.asarray([tuple(uv.vector) for uv in layer.uv],dtype=np.float32)
               for i,layer in enumerate(native.uv_layers)}}


def knee_angles(armature, frame_range):
    pose=armature.pose.bones
    # FBX display tails are arbitrary. Measure actual posed hip, knee and ankle heads.
    legs={side:tuple(pose[name+"_"+side] for name in ("thigh","calf","foot")) for side in ("l","r")}
    if not frame_range:
        return []
    scene=bpy.context.scene
    lo,hi=map(int,frame_range)
    if hi-lo>450:
        raise ValueError("Action exceeds the bounded original pose sweep")
    output=[]
    for frame in range(lo,hi+1):
        scene.frame_set(frame)
        output.append({"frame":frame,"knee_bend_radians_from_straight":{
            side:float((knee.head-hip.head).angle(ankle.head-knee.head)) for side,(hip,knee,ankle) in legs.items()}})
    return output


def run(output, expected_sha, selected, frame_pair):
    begin=perf_counter_ns()
    source=Path(bpy.data.filepath).resolve(strict=True)
    if digest(source)!=expected_sha:
        raise ValueError("Actual Blender input is not the approved v7 copy")
    scene=bpy.context.scene
    before=(scene.frame_current,scene.frame_subframe)
    objects=[mesh_inventory(obj) for obj in scene.objects if obj.type=="MESH"]
    rigs=[armature_inventory(obj) for obj in scene.objects if obj.type=="ARMATURE"]
    receipt={"status":"actual_v7_read_only","source_file":str(source),"source_sha256":expected_sha,
             "scene":scene.name,"units_m":scene.unit_settings.scale_length,"frame_original":before,
             "frame_range":[scene.frame_start,scene.frame_end],"objects":objects,"armatures":rigs}
    if selected:
        obj=scene.objects[selected]
        riglist=[m.object for m in obj.modifiers if m.type=="ARMATURE" and m.object is not None and m.show_viewport]
        if len(riglist)!=1:
            raise ValueError("One real evaluated armature is required")
        rig,=riglist
        if frame_pair:
            standing,flexed=frame_pair
            scene.frame_set(standing)
            native=native_record(obj,None)
            scene.frame_set(flexed)
            posed=native_record(obj,True)
            with (output/"NATIVE.npz").open("xb") as stream:
                np.savez_compressed(stream,**native,**{f"flex_{key}":v for key,v in posed.items()})
            receipt.update(object=obj.name,group_names=[g.name for g in obj.vertex_groups],
                           uv_layer_names=[u.name for u in obj.data.uv_layers],pose_frames=frame_pair,
                           native_arrays_sha256=digest(output/"NATIVE.npz"))
        else:
            action=rig.animation_data.action if rig.animation_data else None
            receipt["selected_knee_angles"]=knee_angles(rig,action.frame_range if action else None)
    scene.frame_set(before[0],subframe=before[1])
    if digest(source)!=expected_sha:
        raise ValueError("Original private v7 file changed during a read")
    receipt.update(actual_runtime=bpy.app.version_string,source_unchanged=True,elapsed_ns=perf_counter_ns()-begin)
    with (output/"NATIVE.json").open("x",encoding="utf8") as stream:
        json.dump(receipt,stream,indent=2,ensure_ascii=False,allow_nan=False)


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("output",type=Path)
    args.add_argument("expected_sha")
    args.add_argument("--object")
    args.add_argument("--frames",nargs=2,type=int)
    opts=args.parse_args(sys.argv[sys.argv.index("--")+1:])
    run(opts.output,opts.expected_sha,opts.object,opts.frames)
