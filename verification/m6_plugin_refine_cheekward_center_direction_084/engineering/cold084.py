"""Independently reopen the same draft and measure actual native surface and normal effects."""
from pathlib import Path
import sys

import numpy as np

VERIFY=Path(__file__).resolve().parents[2]
for folder in ("m6_plugin_model_guided_reference_077","m6_plugin_refine_local_profile_037"):
    sys.path.insert(0,str(VERIFY/folder))
from render077 import BLENDER, _modules, _run_blender, load, receipt, write


def signed_corner_angles(off,on):
    # atan2 retains sub-degree changes without treating identical float32
    # normals as changed by the rounding error of a unit-dot test.
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(off,on),axis=1),(off*on).sum(axis=1)))


def world_rays(bpy,cameras,scene,subject,points,expected,units):
    from mathutils import Vector

    graph=bpy.context.evaluated_depsgraph_get()
    result=[]
    for point,polygon in zip(points,expected,strict=True):
        views={}
        for role,raw in cameras.items():
            matrix=np.asarray(raw["world_camera"],dtype=float)
            offset=point-matrix[:3,3]
            right,up,back=matrix[:3,:3].T
            scale=raw["scale"]/raw["full_resolution"][0]
            half=raw["full_resolution"][0]/2
            xy=[float(half+(offset@right)/scale),float(half-(offset@up)/scale)]
            origin=matrix[:3,3]+(offset@right)*right+(offset@up)*up
            hit,point_hit,_,index,obj,_=scene.ray_cast(graph,Vector(origin),Vector(-back),distance=10000.)
            error=float(np.linalg.norm(np.asarray(point_hit)-point)*units) if hit else None
            actual=bool(hit and obj.original==subject and index==polygon and error<=.021)
            views[role]={"same_first_layer_and_polygon":actual,"pixel":xy,"actual_obj":obj.original.name if hit else None,
                         "actual_poly":index if hit else None,"reprojection_error_mm":error}
        result.append(views)
    return result


def snapshot(bpy,scene,obj,native,stations,cameras,units):
    bpy.context.view_layer.update()
    mesh=native.mesh_read(obj)
    evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    corners=native.coordinates(evaluated.corner_normals,"vector",3,np.float32).reshape(-1,3)
    loop_verts=native.coordinates(evaluated.loops,"vertex_index",1,np.int32)
    expected,points=[],[]
    for row in stations:
        idx=row["triangle"]
        assert np.array_equal(mesh.faces[idx],row["ordered_vertices"])
        expected.append(int(mesh.polygons[idx]))
        points.append(np.asarray(row["current_barycentric"])@mesh.world[mesh.faces[idx]])
    rays=world_rays(bpy,cameras,scene,obj,points,expected,units)
    return mesh,corners,loop_verts,rays


def execute(job_path,leaf):
    import bpy
    import os

    job=load(job_path)
    native,_,_=_modules()
    obj=bpy.context.scene.objects[job["object"]]
    scene=bpy.context.scene
    key=obj.data.shape_keys.key_blocks[job["editable_key"]]
    assert key.value==1. and key.relative_key==obj.data.shape_keys.key_blocks[0]
    stations=job["stations"]
    cameras=job["cameras"]
    units=scene.unit_settings.scale_length*1000.
    on,a,indices,on_rays=snapshot(bpy,scene,obj,native,stations,cameras,units)
    try:
        key.value=0.
        off,b,off_indices,off_rays=snapshot(bpy,scene,obj,native,stations,cameras,units)
    finally:
        key.value=1.
        again,d,back_indices,_=snapshot(bpy,scene,obj,native,stations,cameras,units)
    assert np.array_equal(on.world,again.world) and np.array_equal(a,d) and np.array_equal(indices,back_indices)
    assert np.array_equal(indices,off_indices) and np.array_equal(on.faces,off.faces)
    with np.load(job["ordinary_native_pair"]["path"],allow_pickle=False) as ordinary:
        assert np.array_equal(on.world*units,ordinary["world_mm"]) and np.array_equal(off.world*units,ordinary["zero_mm"])
    fixed=np.all(on.world==off.world,axis=1)
    exact_normals=np.all(a==b,axis=1)
    angles=signed_corner_angles(b.astype(float),a.astype(float))
    fixed_loop=fixed[indices]
    label="NO_NATIVE_POLYGON_OR_POSITION_PROMISE_WHERE_RAY_UNKNOWN"
    stats={"fixed_coordinates_changed_corner_vectors":int(np.count_nonzero(fixed_loop & ~exact_normals)),
           "fixed_coordinates_corner_count":int(np.count_nonzero(fixed_loop)),
           "max_angle_deg_fixed_coordinates":float(np.max(angles[fixed_loop])),
           "coordinates_protected_by_real_masks":{}}
    for name, vertices in job["protected"].items():
        mask=np.isin(indices,vertices)
        stats["coordinates_protected_by_real_masks"][name]={"verts":len(vertices),"changed_coordinate_vertices":int(np.count_nonzero(~fixed[vertices])),
                        "corner_vectors_changed":int(np.count_nonzero(mask & ~exact_normals)),
                        "max_angle_deg":float(np.max(angles[mask],initial=0))}
    evidence=leaf/"CORNERS.npz"
    with evidence.open("xb") as stream:
        np.savez_compressed(stream,on_corner_normals=a,off_corner_normals=b,loop_vertices=indices,fixed_native_vertices=fixed)
    assert receipt(job["source"]["path"])==job["source"]
    write(leaf/"NATIVE_CORNERS.json",{"pid":os.getpid(),"source":job["source"],"corner_data":receipt(evidence),
        "native_toggle_restored_exact":True,"ordinary_active_and_base_equal":True,
        "title":label,"native_direction_change":stats,
        "stations":[{"offset_mm":row["offset_mm"],"face":row["triangle"],"draft_rays":views,"zero_rays":zero}
                    for row,views,zero in zip(stations,on_rays,off_rays,strict=True)]})


def run():
    from check084 import GALLERY,ROOT
    from score078 import artec_data

    source=ROOT/"engineering/b04/B_save"
    result=load(source/"RESULT.json")["engineering"]
    assert result["delivery"]==receipt(result["delivery"]["path"])
    references=load(GALLERY)["cases"]["artec"]["sources"]
    prepared=load(source/"CORRECTED_FIXED_FAR.json")["value"]
    leaf=ROOT/"closed_saved_review"
    leaf.mkdir(exist_ok=False)
    _,_,_,_,_,allowed,_,hard,_=artec_data()
    protected={name:np.flatnonzero(mask).tolist() for name,mask in hard.items()}
    protected["outside_published_license"]=np.flatnonzero(~allowed).tolist()
    job={"source":result["delivery"],"object":references["current"]["object_name"],
         "editable_key":result["independent_native"]["keys"]["layer"],
         "stations":prepared["cheekward_center"]["station_pairs"],"protected":protected,
         "ordinary_native_pair":receipt(source/"ACTUAL_NATIVE_PAIR.npz"),
         "cameras":{role:references["current"]["views"][role] for role in ("front","oblique")}}
    return _run_blender(BLENDER,job,leaf,100,worker=Path(__file__),required_result="NATIVE_CORNERS.json")


if __name__=="__main__":
    if "--" in sys.argv:
        execute(*map(Path,sys.argv[sys.argv.index("--")+1:]))
    else:
        print(run(),flush=True)
