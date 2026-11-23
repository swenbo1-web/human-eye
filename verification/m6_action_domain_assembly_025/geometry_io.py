"""Read the full owned Blender scene or make one explicit QA-only saved translation."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import bpy


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def raw_matrix(matrix):
    return [[float(x) for x in row] for row in matrix]


def point_world(vertices,matrix,scale):
    return [[(sum(matrix[axis][j]*point[j] for j in range(3))+matrix[axis][3])*scale
        for axis in range(3)] for point in vertices]


def geometry(mesh,matrix,scale):
    mesh.calc_loop_triangles()
    points=[[float(x) for x in vertex.co] for vertex in mesh.vertices]
    return dict(vertices=points,vertices_world_m=point_world(points,matrix,scale),
        polygons=[[int(i) for i in poly.vertices] for poly in mesh.polygons],
        polygon_count=len(mesh.polygons),triangles=[[int(i) for i in tri.vertices] for tri in mesh.loop_triangles],
        triangle_polygons=[int(tri.polygon_index) for tri in mesh.loop_triangles])


def scene_packet():
    started=time.perf_counter()
    scene=bpy.context.scene
    graph=bpy.context.evaluated_depsgraph_get()
    scale=float(scene.unit_settings.scale_length)
    source=Path(bpy.data.filepath)
    rows=[]
    for obj in scene.objects:
        if obj.type!="MESH":
            continue
        lib=str(getattr(getattr(obj,"library",None),"filepath",""))
        key=json.dumps([lib,str(obj.name_full)],sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf8")
        evaluated=obj.evaluated_get(graph)
        actual=evaluated.to_mesh()
        if not evaluated.is_evaluated or actual is None:
            raise RuntimeError("owned evaluated mesh unavailable for "+obj.name)
        try:
            emat=raw_matrix(evaluated.matrix_world)
            nmat=raw_matrix(obj.matrix_world)
            rows.append(dict(name=obj.name,object_id="blender:"+hashlib.sha256(key).hexdigest(),
                mesh_name=obj.data.name,parent=None if obj.parent is None else obj.parent.name,
                modifiers=[dict(name=m.name,type=m.type) for m in obj.modifiers],
                matrix_world=emat,native_matrix_world=nmat,native=geometry(obj.data,nmat,scale),
                evaluated=geometry(actual,emat,scale),rotation_mode=str(obj.rotation_mode),
                rotation_euler=list(obj.rotation_euler),rotation_quaternion=list(obj.rotation_quaternion),
                rotation_axis_angle=list(obj.rotation_axis_angle),scale=list(obj.scale),location=list(obj.location),
                constraints=[dict(name=c.name,type=c.type) for c in obj.constraints],
                animation_present=bool(obj.animation_data),shape_keys_present=bool(obj.data.shape_keys),
                delta_location=list(obj.delta_location),delta_scale=list(obj.delta_scale),
                delta_rotation_euler=list(obj.delta_rotation_euler),
                delta_rotation_quaternion=list(obj.delta_rotation_quaternion),
                visible_get=bool(obj.visible_get()),display=dict(
                    collections=sorted(c.name for c in obj.users_collection),display_type=obj.display_type,
                    hide_get=bool(obj.hide_get()),hide_render=bool(obj.hide_render),hide_viewport=bool(obj.hide_viewport),
                    show_in_front=bool(obj.show_in_front))))
        finally:
            evaluated.to_mesh_clear()
    protected_nonmesh=[]
    for obj in scene.objects:
        if obj.type!="MESH":
            properties=dict(name=obj.name,type=obj.type,matrix_world=raw_matrix(obj.matrix_world))
            if obj.type=="CAMERA":
                cam=obj.data
                properties.update(data_name=cam.name,camera_type=cam.type,lens=float(cam.lens),
                    clip_start=float(cam.clip_start),clip_end=float(cam.clip_end),ortho_scale=float(cam.ortho_scale),
                    shift_x=float(cam.shift_x),shift_y=float(cam.shift_y),active=obj==scene.camera)
            protected_nonmesh.append(properties)
    return dict(schema="m6-action-assembly-025-live-source-v1",objects=rows,protected_nonmesh=protected_nonmesh,
        source=dict(kind="actual_owned_Blender_evaluated_mesh",asset_copy=str(source),asset_sha256=sha(source),
            scene=scene.name,frame=int(scene.frame_current),subframe=float(scene.frame_subframe),
            scale_length=scale,unit_settings=dict(scale_length=scale,system=scene.unit_settings.system,
                length_unit=scene.unit_settings.length_unit),view_layer=bpy.context.view_layer.name,
            pid=os.getpid(),Blender=bpy.app.version_string,
            source_index_domain="zero_based_object_local_current_evaluated_capture_triangle_rows",
            capture_wall_s=time.perf_counter()-started))


def save_json(path,value):
    with Path(path).open("x",encoding="utf8",newline="\n") as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write("\n")


def qa_write(config):
    t=time.perf_counter()
    expected_source=config["expected_input_sha256"]
    if sha(bpy.data.filepath)!=expected_source:
        raise RuntimeError("QA input bytes changed")
    obj=bpy.context.scene.objects.get("N20")
    if obj is None or obj.parent is not None or len(obj.modifiers) or len(obj.constraints) or obj.animation_data:
        raise RuntimeError("the approved QA rigid source was not recovered")
    if list(obj.location)!=config["expected_location"]:
        raise RuntimeError("QA original position did not match the frozen source")
    if sum(o.type=="MESH" for o in bpy.context.scene.objects)!=28 or len(config["location_xy"])!=2:
        raise RuntimeError("QA source scope or location differs from the registered task")
    goal=Path(config["output"]).resolve()
    if goal.exists() or goal.suffix!=".blend":
        raise RuntimeError("QA save must create one new private blend")
    cpu=time.process_time()
    start_capture=time.perf_counter()
    before=scene_packet()
    save_json(config["writer_before_packet"],before)
    mark=time.perf_counter()
    bpy.context.preferences.filepaths.save_version=0
    obj.location.x,obj.location.y=map(float,config["location_xy"])
    bpy.context.view_layer.update()
    changed=time.perf_counter()
    if list(obj.location)[:2]!=config["location_xy"] or float(obj.location.z)!=config["expected_location"][2]:
        raise RuntimeError("Blender translation does not match the selected representable transform")
    result=bpy.ops.wm.save_as_mainfile(filepath=str(goal),check_existing=False)
    saved=time.perf_counter()
    if result!={"FINISHED"} or not goal.is_file():
        raise RuntimeError("Blender save did not complete")
    packet=scene_packet()
    save_json(config["writer_packet"],packet)
    save_json(config["writer_receipt"],dict(qa_only=True,formal_action_sent=False,writer_pid=os.getpid(),
        source_sha256=expected_source,output=str(goal),output_sha256=sha(goal),location=list(obj.location),
        source_capture_and_file_wall_s=mark-start_capture,
        transform_and_update_wall_s=changed-mark,save_wall_s=saved-changed,
        capture_after_save_wall_s=time.perf_counter()-saved,worker_CPU_s=time.process_time()-cpu,
        worker_wall_s=time.perf_counter()-t))


def main():
    operation,path=sys.argv[sys.argv.index("--")+1:]
    if operation=="read":
        save_json(path,scene_packet())
    elif operation=="qa-write":
        qa_write(json.loads(Path(path).read_bytes()))
    else:
        raise ValueError("unknown owned Blender operation")


if __name__=="__main__" and "--" in sys.argv and sys.argv[sys.argv.index("--")+1:][:1] in (["read"],["qa-write"]):
    main()
