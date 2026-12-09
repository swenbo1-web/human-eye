"""Confirm held-out full UV-footprint projected location and finite dual-view visibility."""
from pathlib import Path
import json
import os
import sys
import time

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from holdout_stage099 import pin,save,projection,visible,material_texture,read_rgb
from optics099 import evaluated_material_row,contains

def inspect(public, private, output):
    start=time.perf_counter()
    bundle=json.loads(public.read_bytes())
    entry=bundle["cases"]["holdout"]
    expectation=json.loads(private.read_bytes())
    assert expectation["native_positive"]==entry["blend"]
    path=Path(entry["blend"]["path"])
    assert pin(path)==entry["blend"]
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False)
    scene=bpy.context.scene
    obj=scene.objects[entry["object_name"]]
    _,world,faces,_=evaluated_material_row(obj,entry)
    actual=read_rgb(material_texture(obj).image)
    rows=[]
    for dot in expectation["score_points"]:
        x,y=dot["x_bottom"],dot["y_bottom"]
        assert actual[y,x].tolist()==dot["observed_affected_RGB"]
        footprint=[]
        for piece in dot["native_complete_owner_pieces"]:
            owner=piece["face"]
            points=np.asarray(piece["barycentric"])@world[faces[owner]]
            centre=points.mean(0)
            inward=.98*points+.02*centre
            test=np.vstack((centre,inward,(inward+np.roll(inward,1,axis=0))*.5))
            views={}
            for role,row in entry["views"].items():
                px=projection(row,points)
                views[role]={"registered_pixels_inside":bool(contains(px,expectation["ordinary_before_photo_bounds"][role],2.)),
                             "tested_actual_same_layer":sum(visible(scene,obj,q,owner,row) for q in test),
                             "tests":len(test)}
            footprint.append({"native_owner_face":owner,"native_writable":owner in entry["writable_faces"],
                              "native_protected":owner in entry["protected_faces"],"two_views":views})
        rows.append({"authored_uv_xy_bottom":[x,y],"distinct_affected_layers":footprint})
    all_proven={role:sum(row["two_views"][role]["tested_actual_same_layer"]
                      for d in rows for row in d["distinct_affected_layers"]) for role in entry["views"]}
    total_tests={role:sum(row["two_views"][role]["tests"]
                      for d in rows for row in d["distinct_affected_layers"]) for role in entry["views"]}
    save(output,{"current":entry["blend"],"private_score":pin(private),"native_actual_view_ray_checks":all_proven,
                 "native_actual_view_ray_total":total_tests,"separate_scoring_only":True,
                 "whole_polygon_corner_projection_under_registered_inset":[{
                        "coord":row["authored_uv_xy_bottom"],"all_piece_bounds_proven":all(
                             p["two_views"][r]["registered_pixels_inside"] for p in row["distinct_affected_layers"]
                             for r in entry["views"])} for row in rows],
                 "report_outcomes":rows,"elapsed_s":time.perf_counter()-start,"pid":os.getpid()})

if __name__=="__main__":
    inspect(*[Path(v).resolve() for v in sys.argv[sys.argv.index("--")+1:]])
