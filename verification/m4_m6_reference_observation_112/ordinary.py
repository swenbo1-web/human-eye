"""Probe the unchanged installed host route on read-only copies, no model."""
from pathlib import Path
import sys
import json
import runpy
import time
import os

sys.dont_write_bytecode = True
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage import pin, verified, need, save, SIDES

input_path, install, result_path = map(Path, sys.argv[sys.argv.index("--") + 1:])
reg = json.loads(input_path.read_bytes())
host_py = install / "human_eye_plugin" / "blender_host.py"
host_class = runpy.run_path(str(host_py))["BlenderSceneHost"]
out = {"pid": os.getpid(), "host": pin(host_py), "entry": "BlenderSceneHost.render_native_appearance",
       "pose_history": True, "sides": {}, "writes": 0}
bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
for side in SIDES:
    copied = reg["files"][side]
    blend = verified(copied["source"])
    need("FINISHED" in bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False,
                                               use_scripts=False), "open")
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    obj = scene.objects[reg["sources"][side]["object_name"]]
    h = host_class(bpy, identity_metadata=True)
    mod = h._native_appearance_module()
    deadline = time.perf_counter_ns() + 15_000_000_000
    info = dict(path=str(blend), frame=[scene.frame_current, scene.frame_subframe],
                unit=[scene.unit_settings.system, scene.unit_settings.scale_length],
                engine=scene.render.engine, render=[scene.render.resolution_x, scene.render.resolution_y,
                                                  scene.render.resolution_percentage],
                camera=scene.camera.name if scene.camera else None,
                mesh_matrix=[list(r) for r in obj.matrix_world],
                modifiers=[x.type for x in obj.modifiers],
                materials=[dict(name=m.name, rgba=list(m.diffuse_color), nodes=m.use_nodes,
                                cull=m.use_backface_culling) for m in obj.data.materials],
                scene=[(x.name,x.type,x.hide_render) for x in scene.objects],
                pose_key=mod._pose_key(h, graph, obj, deadline))
    try:
        h.render_native_appearance(deadline, pose_history=True)
    except ValueError as exc:
        info.update(rejected=str(exc), returned_appearance=False)
    else:
        info.update(returned_appearance=True)
    drawn = obj.evaluated_get(graph)
    mesh = drawn.data
    expected = np.load(verified(copied["native"]), allow_pickle=False)
    co = np.array([v.co[:] for v in mesh.vertices])
    affine = np.array(drawn.matrix_world)
    co = co @ affine[:3,:3].T + affine[:3,3]
    info.update(world_equal=np.array_equal(co, expected["world"]),
                max_err=float(abs(co-expected["world"]).max()),
                native_render_unchanged=verified(copied["source"]) == blend)
    out["sides"][side] = info
save(result_path, out)
