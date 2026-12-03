"""Read native topology and UV/shading data without opening a write scope."""
from __future__ import annotations
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
import json
import os
import sys

import bpy
import numpy as np


def rows(seq, prop, width, dtype):
    result = np.empty(len(seq)*width, dtype=dtype)
    seq.foreach_get(prop, result)
    return result.reshape((len(seq),width)) if width>1 else result


def uv(mesh):
    layer = mesh.uv_layers.active
    if layer is None:
        raise ValueError("A matching original active UV layer is unavailable")
    if hasattr(layer, "uv"):
        return layer.name, rows(layer.uv,"vector",2,np.float32)
    return layer.name, rows(layer.data,"uv",2,np.float32)


def capture(stage, name, native_source, phase):
    start=perf_counter_ns()
    scene = bpy.context.scene
    obj = scene.objects[name]
    source = obj.data
    live = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = live.data
    source.calc_loop_triangles()
    mesh.calc_loop_triangles()
    stage=Path(stage)
    if not stage.is_dir():
        stage.mkdir(exist_ok=False)
    own_name, original_uv = uv(source)
    live_name, visible_uv = uv(mesh)
    co = rows(mesh.vertices, "co", 3, np.float32)
    matrix = np.asarray(live.matrix_world, dtype=np.float64)
    loops = rows(source.loops, "vertex_index", 1, np.int32)
    eval_loops = rows(mesh.loops, "vertex_index", 1, np.int32)
    corner = rows(mesh.corner_normals, "vector", 3, np.float32)
    tris = rows(mesh.loop_triangles, "vertices", 3, np.int32)
    tri_loops = rows(mesh.loop_triangles, "loops", 3, np.int32)
    parents = rows(mesh.loop_triangles,"polygon_index",1,np.int32)
    source_mats = rows(source.polygons,"material_index",1,np.int32)
    actual_mats = rows(mesh.polygons,"material_index",1,np.int32)[parents]
    original = rows(source.vertices, "co", 3, np.float32)
    key_state = {} if source.shape_keys is None else {key.name: {"value":key.value, "relative":key.relative_key.name,
        "masked_group":key.vertex_group, "mute":key.mute} for key in source.shape_keys.key_blocks}
    arrays = {"world":co.astype(np.float64)@matrix[:3,:3].T+matrix[:3,3], "local":co, "base_local":original,
              "edges":rows(source.edges,"vertices",2,np.int32),
              "triangles":tris, "triangle_loops":tri_loops, "polygons":parents, "material_slots":actual_mats,
              "matrix":matrix, "loop_vertices":loops, "loop_uvs":original_uv, "evaluated_uvs":visible_uv,
              "polygon_loop_start":rows(source.polygons,"loop_start",1,np.int32),
              "polygon_loop_count":rows(source.polygons,"loop_total",1,np.int32),
              "polygon_material":source_mats, "corner_normals":corner}
    if source.shape_keys:
        for idx, key in enumerate(source.shape_keys.key_blocks):
            arrays["shape_key_"+str(idx)] = rows(key.data, "co", 3, np.float32)
    if (not np.array_equal(loops,eval_loops) or not np.array_equal(loops[tri_loops],tris)
            or not np.array_equal(source_mats[parents],actual_mats)):
        raise ValueError("Current evaluated topology, native loops or material identity is unknown")
    authored = source.attributes.get("custom_normal")
    if authored is not None:
        arrays["authored_normals"] = np.asarray([tuple(row.value) for row in authored.data],dtype=np.int16)
    source_faces = rows(source.loop_triangles,"vertices",3,np.int32)
    source_tri_loops = rows(source.loop_triangles,"loops",3,np.int32)
    arrays["source_triangles"] = source_faces
    arrays["source_triangle_loops"] = source_tri_loops
    arrays_path = stage/"NATIVE.npz"
    with arrays_path.open("xb") as out:
        np.savez_compressed(out,**arrays)
    result={"status":"captured", "source_sha256":native_source, "actual_input":bpy.data.filepath,
            "phase":phase, "role_source":name,"pid":os.getpid(), "scene":scene.name,
            "view_layer":bpy.context.view_layer.name,"frame":[scene.frame_current,scene.frame_subframe],
            "unit_scale_m":scene.unit_settings.scale_length,"UV_layer":own_name,"evaluated_UV_layer":live_name,
            "original_and_evaluated_UV_exact":own_name==live_name and np.array_equal(original_uv,visible_uv),
            "key_manifest":key_state,"custom_normals_present":authored is not None,
            "source_evaluated_triangles_exact":np.array_equal(source_faces,tris) and np.array_equal(source_tri_loops,tri_loops),
            "material_slots":[slot.name for slot in obj.material_slots],
            "arrays":{"path":str(arrays_path),"sha256":sha256(arrays_path.read_bytes()).hexdigest(),
                      "bytes":arrays_path.stat().st_size},
            "wall_ns":perf_counter_ns()-start}
    with (stage/"NATIVE.json").open("x",encoding="utf8") as out:
        json.dump(result,out,indent=2)
    return result


def main():
    job=Path(sys.argv[sys.argv.index("--")+1])
    req=json.loads(job.read_bytes())
    src=Path(bpy.data.filepath).resolve(strict=True)
    if src != Path(req["input"]).resolve(strict=True) or sha256(src.read_bytes()).hexdigest()!=req["source_sha256"]:
        raise ValueError("Wrong actual input in fresh process")
    bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
    capture(job.parent,req["name"],req["source_sha256"],req["phase"])


if __name__=="__main__":
    main()

