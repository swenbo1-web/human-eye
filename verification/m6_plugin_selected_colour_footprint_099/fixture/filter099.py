"""Explain the true half-preview's one zero-bounce/albedo pixel outside the box."""
from pathlib import Path
import json
import math
import os
import sys
import time

import bpy
from mathutils import Matrix, Vector
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from optics099 import (base_colour_link, read_rgb, full_surface_membership, picture,
                       same_render, set_albedo, evaluated_material_row, compare_images, pin, save)


def delta_out(ao,bo,mask):
    delta=np.abs(ao.astype(np.int16)-bo.astype(np.int16)).max(axis=2)
    return [{"x_y_top_left":[int(x),int(y)],"old_rgb":ao[y,x].tolist(),"new_rgb":bo[y,x].tolist(),
             "abs_channel_max_dn":int(delta[y,x])} for y,x in np.argwhere((delta>0)&mask)]


def ray_at(scene,skin,camera,world,tris,uv,xy):
    m=Matrix(camera["world_camera"])
    x,y=xy
    n=camera["full_resolution"][0]
    s=camera["scale"]/n
    source=m@Vector(((x-n*.5)*s,(n*.5-y)*s,0.))
    forward=m.to_3x3()@Vector((0,0,-1))
    yes,point,_,face,obj,_=scene.ray_cast(bpy.context.evaluated_depsgraph_get(),source,forward,distance=1.)
    if not yes or obj.original!=skin:
        return {"image_xy":list(xy),"first_object":obj.original.name if yes else None}
    rec=world[tris[face]]
    b=np.linalg.lstsq((rec[:2]-rec[2]).T,np.array(point)-rec[2],rcond=None)[0]
    weight=np.r_[b,1-sum(b)]
    spot=weight@uv[face]
    return {"image_xy":list(xy),"first_face":face,"camera_reconstruction":spot.tolist(),
            "sampled_bottom_origin_texel":np.floor(spot).astype(int).tolist()}


def counterexample(public, current, out):
    started=time.perf_counter()
    fixture=json.loads(public.read_bytes())["cases"]["texture"]
    evidence=json.loads(current.read_bytes())
    state=evidence["owned_ordinary_file"]
    asset=Path(state["path"])
    assert pin(asset)==state
    assert bpy.ops.wm.open_mainfile(filepath=str(asset),load_ui=False)=={"FINISHED"}
    scene=bpy.context.scene
    skin=scene.objects[fixture["object_name"]]
    ar,world,tris,uv=evaluated_material_row(skin,fixture)
    box=evidence["actual_native_data_and_texture"]["preserved_original_box"]
    n=fixture["views"]["front"]["full_resolution"][0]
    region=np.ones((n,n),dtype=bool)
    region[box["y1"]:box["y2"],box["x1"]:box["x2"]]=False
    active,set_ids=[],set()
    a=read_rgb(base_colour_link(skin.data.materials[fixture["material_slot"]]).image)
    ref=read_rgb(bpy.data.images.load(fixture["colour_source"]["reference"]["image"]["path"],check_existing=False))
    pieces=full_surface_membership(fixture,a,ref,world,tris,uv,box)
    for row in evidence["actual_native_data_and_texture"]["per_slot_actual_delivery"]:
        active.append(base_colour_link(skin.data.materials[row["material_slot"]]))
        set_ids.update(map(tuple,row["actual_atlas_texels"]))
    corrected=[row for row in pieces if tuple(row["uv_xy_bottom"]) in set_ids]
    assert all(row["projection_margin_px"]>0 for row in corrected)
    measures={}
    for mode in ("zero_bounces","albedo"):
        p=evidence["original_photographs"]
        off=picture(Path(p[f"{mode}_off"]["front"]["file"]["path"]))
        on=picture(Path(p[f"{mode}_on"]["front"]["file"]["path"]))
        measures[mode]=delta_out(off,on,region)
    assert len(measures["albedo"])==len(measures["zero_bounces"])==1
    pixel=measures["albedo"][0]["x_y_top_left"]
    assert pixel==measures["zero_bounces"][0]["x_y_top_left"]
    x,y=pixel
    left=box["x1"]
    assert x+1==left
    observations=[]
    for xx in (x+.08,x+.5,x+.95,left+.05,left+.2,left+.5,left+.9):
        for yy in (y+.05,y+.25,y+.5,y+.75,y+.95):
            pick=ray_at(scene,skin,fixture["views"]["front"],world,tris,uv,(xx,yy))
            observed=pick.get("sampled_bottom_origin_texel")
            pick["sampled_was_actually_corrected"]=tuple(observed) in set_ids if observed else False
            observations.append(pick)
    assert not any(r["sampled_was_actually_corrected"] and r["image_xy"][0]<left for r in observations)
    geometry_near=[]
    for r in corrected:
        coords=np.array(r["viewport_full_footprint"])
        if coords[:,1].max() >= y and coords[:,1].min() <= y+1 and coords[:,0].min() <= left+1.:
            geometry_near.append({"native_owner_faces":r["owners"],"corrected_texel_bottom_xy":r["uv_xy_bottom"],
                                  "nearest_original_box_boundary_x":float(coords[:,0].min()),
                                  "signed_inward_offset_x_px":float(coords[:,0].min()-left),
                                  "first_correctable_y_range_px":[float(coords[:,1].min()),float(coords[:,1].max())]})
    scene.camera=scene.objects["front"]
    recorded={"cycles_pixel_filter_type":scene.cycles.pixel_filter_type,
              "cycles_filter_width":scene.cycles.filter_width,
              "render_filter_size":scene.render.filter_size,"size":n}
    set_albedo(skin)
    scene.cycles.pixel_filter_type="BOX"
    scene.cycles.filter_width=1.0
    out.mkdir()
    controls={}
    for label,w in (("off",0.),("on",1.)):
        for layer in active:
            layer.inputs[0].default_value=w
        bpy.context.view_layer.update()
        controls[label]=same_render(scene,fixture,out,f"diagnostic_box1_{label}",("front",))
    fall=picture(Path(controls["off"]["front"]["file"]["path"]))
    rise=picture(Path(controls["on"]["front"]["file"]["path"]))
    still=delta_out(fall,rise,region)
    assert pin(asset)==state
    save(out/"SAMPLE_FILTER_099.json",{"b2_active_qa_snapshot":state,
         "same_true_half_body":pin(current),"selection_left_x":left,"actual_registered_render_settings":recorded,
         "actual_licensed_texel_min_margin_px":float(min(row["projection_margin_px"] for row in corrected)),
         "actual_non_indirect_outside_pixels":measures,"projected_corrected_footprint_near_pixel":geometry_near,
         "tested_actual_centre_and_offsets":observations,
         "changed_outside_with_albedo_and_box_1px_comparison":still,"diagnostic_albedo_before_after_paths":controls,
         "precise_scope":"Only diagnostic process uses box reconstruction. Real ordinary strict outside remains violated.",
         "pid":os.getpid(),"wall_s":time.perf_counter()-started})

if __name__=="__main__":
    counterexample(*[Path(x).resolve() for x in sys.argv[sys.argv.index("--")+1:]])
