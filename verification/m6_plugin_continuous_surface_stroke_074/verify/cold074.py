"""Read the actual saved layer, toggle in memory, and render using the fixed cameras."""
import hashlib
import os
import sys
from pathlib import Path

import bpy
import numpy as np


HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]/"m6_plugin_expression_guided_skin_repair_073"/"fixture")]
from readback073 import column, get_mesh, optics, pin, put, read, render


def keys(obj):
    container = obj.data.shape_keys
    if container is None:
        return {}
    return {key.name:{"coordinates_sha256":hashlib.sha256(column(key.data,"co",3,np.float32).tobytes()).hexdigest(),
                      "relative":key.relative_key.name,"value":key.value,"mute":key.mute,
                      "vertex_group":key.vertex_group,"interpolation":key.interpolation}
            for key in container.key_blocks}


def actual(obj):
    graph=bpy.context.evaluated_depsgraph_get()
    evaluated=obj.evaluated_get(graph)
    mesh=evaluated.to_mesh()
    try:
        matrix=np.asarray(evaluated.matrix_world,dtype=float)
        xyz=column(mesh.vertices,"co",3,np.float32)
        return {"world":(xyz @ matrix[:3,:3].T + matrix[:3,3])*1000,
                "normal":column(mesh.corner_normals,"vector",3,np.float32),
                "corner_vertices":column(mesh.loops,"vertex_index",1,np.int32)}
    finally:
        evaluated.to_mesh_clear()


def align(original,trial):
    return set(original)==set(trial) and all(np.array_equal(first,trial[key]) for key,first in original.items())


def capture(job,leaf):
    source=pin(bpy.data.filepath)
    if source!=job["source"]:
        raise ValueError("Wrong selected .blend in independent Blender")
    current=read(job["approved"]["path"])
    obj=bpy.context.scene.objects[current["object_name"]]
    chosen=job["verify_layer"]
    name=chosen.removeprefix("shape_key:")
    initial_keys=keys(obj)
    layer=obj.data.shape_keys.key_blocks[name]
    if layer.value<=0 or layer.mute:
        raise ValueError("The delivered repair layer is inactive on cold open")
    first=actual(obj)
    unchanged_base=get_mesh(obj)
    selected_proof=render(leaf/"selected",obj,optics(current))
    original_value=layer.value
    layer.value=0.
    bpy.context.view_layer.update()
    disabled=actual(obj)
    disabled_proof=render(leaf/"disabled",obj,optics(current))
    layer.value=original_value
    bpy.context.view_layer.update()
    restored=actual(obj)
    keys_returned=keys(obj)==initial_keys
    native=leaf/"NATIVE.npz"
    np.savez_compressed(native,world_mm=first["world"],faces=unchanged_base["triangles"],
                        evaluated_corner_normals=first["normal"],corner_vertices=first["corner_vertices"])
    toggles=leaf/"REVERSIBILITY.npz"
    np.savez_compressed(toggles,enabled=first["world"],disabled=disabled["world"],restored=restored["world"],
                        enabled_normal=first["normal"],disabled_normal=disabled["normal"],restored_normal=restored["normal"])
    baseline=Path(current["asset"]["path"])
    if pin(baseline)!=current["asset"]:
        raise ValueError("Original registered damaged source changed")
    bpy.ops.wm.open_mainfile(filepath=str(baseline),load_ui=False,use_scripts=False)
    original=bpy.context.scene.objects[current["object_name"]]
    original_state=actual(original)
    original_keys=keys(original)
    original_base=get_mesh(original)
    absent_new_layer=name not in original_keys
    existing_keys=all(initial_keys.get(k)==state for k,state in original_keys.items())
    exact_selected_restore=align(first,restored)
    toggle_restores_original=align(original_state,disabled)
    base_exact=align(original_base,unchanged_base)
    if pin(source["path"])!=source or pin(baseline)!=current["asset"]:
        raise ValueError("Checking altered published or original file bytes")
    return {"source":source,"source_registration":job["approved"],"pid":os.getpid(),"selected_layer":name,
            "selected_enabled_value":original_value,"all_existing_keys_exact":existing_keys,
            "only_added_key_names":sorted(set(initial_keys)-set(original_keys)),"saved_base_attributes_exact":base_exact,
            "disabled_equals_original_native_and_normals":toggle_restores_original,
            "restored_equals_selected_native_and_normals":exact_selected_restore,"original_key_state_after_restore":keys_returned,
            "native":pin(native),"controls":{"reversibility":pin(toggles),"selected_frame":selected_proof,
                                                  "disabled_frame":disabled_proof},
            "all_native_and_toggle_checks_pass":all((absent_new_layer,existing_keys,base_exact,
                                                      exact_selected_restore,toggle_restores_original,keys_returned))}


if __name__=="__main__":
    job=Path(sys.argv[sys.argv.index("--")+1])
    put(job.parent/"RESULT.json",capture(read(job),job.parent))
