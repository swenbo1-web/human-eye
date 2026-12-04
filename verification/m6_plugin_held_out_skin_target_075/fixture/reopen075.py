"""Independently reopen a blinded current fixture and verify product-facing native storage."""
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inspect075 import column,pin,put,read


def source_array(obj):
    graph=bpy.context.evaluated_depsgraph_get()
    ev=obj.evaluated_get(graph)
    mesh=ev.data
    mesh.calc_loop_triangles()
    world=np.asarray(ev.matrix_world)
    co=column(mesh.vertices,"co",3,np.float32).astype(float)@world[:3,:3].T+world[:3,3]
    faces=column(mesh.loop_triangles,"vertices",3,np.int32)
    return co,faces


def main(job_path):
    start=perf_counter_ns()
    job=read(job_path)
    if pin(job["source"]["path"])!=job["source"] or pin(job["packet"]["path"])!=job["packet"]:
        raise ValueError("Raw fixture changed")
    bpy.ops.wm.open_mainfile(filepath=job["source"]["path"],load_ui=False,use_scripts=False)
    scene=bpy.context.scene
    packet=read(job["packet"]["path"])
    record=packet["real_arrays"]
    if pin(record["path"])!=record:
        raise ValueError("Current-only native packet changed")
    obj=bpy.context.scene.objects[packet["subject"]]
    world,faces=source_array(obj)
    raw=column(obj.data.vertices,"co",3,np.float32).astype(float)
    with np.load(record["path"],allow_pickle=False) as arrays:
        same_coords=np.array_equal(world,arrays["current_mesh_xyz"])
        same_native_points=np.array_equal(raw,arrays["current_mesh_xyz"])
        same_faces=np.array_equal(faces,arrays["current_faces"])
        valid=arrays["valid"]
        indices=arrays["source_ids"][valid]
        bary=arrays["barycentric"][valid]
        covered=world[faces[indices]]
        samples=np.einsum("ni,nij->nj",bary,covered)
        err=np.max(np.linalg.norm(samples-arrays["current_points"][valid]*packet["study"]["scene_units_per_U"],axis=1))
    meshes=[m for m in scene.objects if m.type=="MESH"]
    actual_lights=scene.display.shading.studio_light
    facts={"copy":pin(bpy.data.filepath),"object":obj.name,"mode":obj.mode,"mesh_users":obj.data.users,
           "modifiers":len(obj.modifiers),"shape_keys":bool(obj.data.shape_keys),"animations":bool(obj.animation_data),
           "geometry_equal_to_current_only_packet":bool(same_coords and same_native_points and same_faces),
           "mesh_points":len(world),"mesh_faces":len(faces),"other_native_layers":[x.name for x in meshes if x!=obj],
           "uv_layers_on_pure_mesh":len(obj.data.uv_layers),"shape_history_in_file":bool(obj.data.shape_keys),
           "corner_encoding_in_pure_mesh":obj.data.has_custom_normals,"visible_components":[m.name for m in meshes if not m.hide_get()],
           "render_look":actual_lights,"camera":scene.camera.name,"views":[x.name for x in scene.objects if x.type=="CAMERA"],
           "max_proof_reconstruction_error_u":float(err/packet["study"]["scene_units_per_U"]),
           "frame":[scene.frame_current,scene.frame_subframe],"wall_ns":perf_counter_ns()-start}
    if not facts["geometry_equal_to_current_only_packet"] or facts["shape_history_in_file"]:
        raise ValueError("Pure current geometry or no-history check did not pass")
    put(job_path.parent/"RESULT.json",facts)


if __name__=="__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
