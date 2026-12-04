"""Recreate the archived native loops/UVs in a research-only scene, and read the V21 chart."""
from collections import defaultdict
from pathlib import Path
import os
import sys
from time import perf_counter_ns

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_refine_local_profile_037"))
from native037 import _mesh_data, _rows, load, receipt, write


def uv_layer(layer):
    return _rows(layer.uv,"vector",2,np.float32)


def polygons(mesh):
    return [list(face.vertices) for face in mesh.polygons]


def alternate_quad_triangles(geometry, faces):
    result=geometry["triangles"].copy()
    changed=[]
    native=defaultdict(list)
    for index,face in enumerate(geometry["polygons"]):
        native[int(face)].append(index)
    for face,corners in enumerate(faces):
        if len(corners)!=4:
            continue
        pair=native[face]
        p,q,r,s=corners
        shared=set(result[pair[0]]) & set(result[pair[1]])
        alternate=[[p,q,s],[q,r,s]] if shared=={p,r} else [[p,q,r],[p,r,s]]
        old=geometry["local"][result[pair]].astype(float)
        other=geometry["local"][alternate].astype(float)
        direction=lambda points:np.cross(points[:,1]-points[:,0],points[:,2]-points[:,0])
        if (direction(other)@direction(old).sum(0)>0).all():
            result[pair]=alternate
            changed.append(face)
    return result,changed


def capture(job_path,leaf):
    import bpy
    from mathutils import Matrix

    start=perf_counter_ns()
    job=load(job_path)
    for key in ("source","historical","lineage","registration","camera"):
        if receipt(job[key]["path"])!=job[key]:
            raise ValueError("Source evidence bytes changed")
    if receipt(bpy.data.filepath)!=job["source"]:
        raise ValueError("Opened scene is not the frozen V21 before draft")
    old=load(job["historical"]["path"])
    map_v18=load(job["lineage"]["path"])
    proof=load(job["registration"]["path"])["registration"]
    if len(old["vertices"])!=27560 or len(old["polygons"])!=28442 or len(old["loops"])!=len(old["uv"]):
        raise ValueError("Unexpected exact author archive size")
    if any([old["loops"][i] for i in rows]!=face for face,rows in zip(old["polygons"],old["polyloops"],strict=True)):
        raise ValueError("Author native directed face loops disagree")
    scene=bpy.context.scene
    if [scene.frame_current,scene.frame_subframe]!=proof["frame"] or scene.unit_settings.scale_length!=proof["units_m"]:
        raise ValueError("Live geometry uses a different frame or length unit")
    target=scene.objects[proof["object_name"]]
    if target.name!=old["name"]:
        raise ValueError("Current and historical object IDs differ")
    graph=bpy.context.evaluated_depsgraph_get()
    live=target.evaluated_get(graph)
    current=_mesh_data(live.data,np.asarray(live.matrix_world,dtype=np.float64))
    native_current_faces=polygons(live.data)
    for key,q in enumerate(live.data.uv_layers):
        current[f"uv_{key}"]=uv_layer(q)
    current_uv_names=list(live.data.uv_layers.keys())
    change_uv=np.asarray(old["uv"],dtype=np.float32)
    out=leaf/"CURRENT_NATIVE.npz"
    np.savez_compressed(out,**current, loop_vertices=_rows(live.data.loops,"vertex_index",1,np.int32),
         loop_start=_rows(live.data.polygons,"loop_start",1,np.int32),loop_total=_rows(live.data.polygons,"loop_total",1,np.int32))
    shared={int(o):i for i,o in enumerate(map_v18["kept_original_faces"]) if o<len(old["polygons"])
            and native_current_faces[i]==old["polygons"][o]}
    if len(shared)!=28071:
        raise ValueError("Archive directed retained-face correspondence changed")
    old_local=np.asarray(old["vertices"],dtype=np.float32)
    unchanged=(old_local==current["local"][:len(old_local)]).all(axis=1)
    uv_master_names={}
    for key,name in enumerate(current_uv_names):
        same=[]
        for older,newer in shared.items():
            start_loop=int(live.data.polygons[newer].loop_start)
            indices=np.asarray(old["polyloops"][older],dtype=int)
            if np.array_equal(change_uv[indices],current[f"uv_{key}"][start_loop:start_loop+len(indices)]):
                same.append(older)
        uv_master_names[name]=len(same)
    material_names=[material.name if material else None for material in live.data.materials]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    mesh=bpy.data.meshes.new("Archive directed polygons · old geometry")
    mesh.from_pydata(old["vertices"],[],old["polygons"])
    mesh.update()
    mesh.calc_loop_triangles()
    layer=mesh.uv_layers.new(name="Author original UV")
    layer.uv.foreach_set("vector",change_uv.ravel())
    if not np.array_equal(change_uv,uv_layer(layer)) or polygons(mesh)!=old["polygons"]:
        raise ValueError("Research reconstruction changed original loop order or UVs")
    obj=bpy.data.objects.new(old["name"],mesh)
    scene.collection.objects.link(obj)
    obj.matrix_world=Matrix(current["matrix"].tolist())
    bpy.context.view_layer.objects.active=obj
    scene.unit_settings.system="METRIC"
    scene.unit_settings.scale_length=proof["units_m"]
    scene.frame_set(proof["frame"][0],subframe=proof["frame"][1])
    bpy.context.view_layer.update()
    geometry=_mesh_data(mesh,np.asarray(obj.matrix_world,dtype=np.float64))
    if not np.array_equal(geometry["local"],old_local) or len(geometry["triangles"])!=50225:
        raise ValueError("Historical Blender mesh does not match narrow audited archive")
    alternate,eligible=alternate_quad_triangles(geometry,old["polygons"])
    native=leaf/"ARCHIVE_NATIVE.npz"
    np.savez_compressed(native,**geometry,uv=change_uv,alt_triangles=alternate,alt_valid_polygons=np.array(eligible))
    saved=leaf/"RECONSTRUCTED_ARCHIVE.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(saved),compress=True)
    if receipt(job["source"]["path"])!=job["source"]:
        raise ValueError("V21 was changed during reconstruction")
    write(leaf/"SOURCES.json",{"pid":os.getpid(),"source":job["source"],"historical_origin":job["historical"],
        "historical_reconstruction":receipt(saved),"native_current":receipt(out),"native_archive":receipt(native),
        "current_object":old["name"],"old_scene_unit_m":proof["units_m"],"point_count":len(old_local),"polygon_count":len(old["polygons"]),
        "triangle_count":len(geometry["triangles"]),"actual_native_archive_has_face_material_ids":False,
        "same_current_directed_face_index":shared,"current_uv_matches_on_shared_directed_faces":uv_master_names,
        "current_material_names_for_proven_retained_facets":material_names,
        "unchanged_original_vertices":int(unchanged.sum()),"alternate_quad_eligible_polygon_count":len(eligible),
        "world_matrix":geometry["matrix"].tolist(),"native_schedule_wall_ns":perf_counter_ns()-start})


if __name__=="__main__":
    capture(*map(Path,sys.argv[sys.argv.index("--")+1:]))
