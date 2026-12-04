"""Reopen current or historical Face Cap in a separate Blender and audit stripped state."""
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
import numpy as np

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from intake076 import column,pin,put,read


def run(job_path):
    start=perf_counter_ns()
    job=read(job_path)
    on_disk=pin(job["source"]["path"])
    if on_disk!=job["source"] or pin(job["native"]["path"])!=job["native"]:
        raise ValueError("Pinned current source changed.")
    bpy.ops.wm.open_mainfile(filepath=on_disk["path"],load_ui=False,use_scripts=False)
    scene=bpy.context.scene
    obj=scene.objects["Registered surface"]
    mesh=obj.data
    mesh.calc_loop_triangles()
    obj_eval=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    world_matrix=np.asarray(obj_eval.matrix_world)
    co=column(obj_eval.data.vertices,"co",3,np.float32).astype(float)
    world=(co@world_matrix[:3,:3].T+world_matrix[:3,3])*1000.
    faces=column(mesh.loop_triangles,"vertices",3,np.int32)
    with np.load(job["native"]["path"],allow_pickle=False) as data:
        matches=np.array_equal(world,data["world_mm"]) and np.array_equal(faces,data["faces"])
    residual={"shape_key_datablocks":len(bpy.data.shape_keys),"actions":len(bpy.data.actions),
              "modifiers":len(obj.modifiers),"active_shape":bool(mesh.shape_keys),
              "UV_layers":len(mesh.uv_layers),"custom_normals":mesh.has_custom_normals,
              "images":[x.name for x in bpy.data.images if x.name not in {"Render Result","Viewer Node"}],
              "nonhead_meshes":[o.name for o in bpy.data.objects if o.type=="MESH" and o!=obj],
              "all_mesh_datablocks":[m.name for m in bpy.data.meshes]}
    safe=all(not residual[k] for k in ("shape_key_datablocks","actions","modifiers","active_shape","UV_layers","custom_normals","images"))
    result={"input_file":on_disk,"world_coordinates_and_faces_exact":matches,"stripped":safe,"details":residual,
            "source_points":len(world),"faces":len(faces),"studio_light":scene.display.shading.studio_light,
            "frame":[scene.frame_current,scene.frame_subframe],"wall_ns":perf_counter_ns()-start}
    put(job_path.parent/"RESULT.json",result)
    if not matches or not safe:
        raise ValueError("Reopened source has unexpected history or changed coordinates.")


if __name__=="__main__":
    run(Path(sys.argv[sys.argv.index("--")+1]))
