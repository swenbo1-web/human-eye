"""Recompute Wind front and oblique seam metrics from retained Blender and RGB originals."""
from argparse import ArgumentParser
from time import perf_counter_ns
import math

import numpy as np
from PIL import Image,ImageDraw

from run_wind072 import ROOT,PLAN,OBSERVED_PLAN,MATCHED_PLAN,MATCHED_FACTORS,MODES,pin,put,read


RGB_TO_LUMA=np.array([.2126,.7152,.0722])


def image(record):
    assert pin(record["path"])==record
    with Image.open(record["path"]) as frame:
        assert frame.size==(1440,1440)
        return np.asarray(frame.convert("RGB")).astype(np.int16)


def q(values):
    return [float(item) for item in np.quantile(values,[.5,.9,1.])] if len(values) else None


def slice_box(values,box):
    x0,y0,x1,y1=box
    return values[y0:y1,x0:x1]


def edge_pairs(polys,luma,regions,cutoff):
    """Count all sampled neighbouring pixel edges on the original native faces."""
    target,neighbours,inside,other = [],[],[],[]
    for a,b,la,lb in ((polys[:-1,:],polys[1:,:],luma[:-1,:],luma[1:,:]),
                     (polys[:,:-1],polys[:,1:],luma[:,:-1],luma[:,1:])):
        on_a,on_b=np.isin(a,regions),np.isin(b,regions)
        change=np.abs(lb-la)
        good = (a>=0)&(b>=0)
        target.extend(change[good&on_a&on_b&(a!=b)])
        neighbours.extend(change[good&(on_a^on_b)])
        inside.extend(change[good&on_a&on_b&(a==b)])
        other.extend(change[good&~on_a&~on_b])
    return {name:{"pairs":len(values),"dn_ge":int(sum(v>=cutoff for v in values)),"dn_median_p90_max":q(values)}
            for name,values in (("between_selected_faces",target),("selected_to_neighbors",neighbours),
                                ("within_selected_faces",inside),("other_locus_pixels",other))}


def raster_changes(base,img,box,cutoff):
    differences=np.max(np.abs(base-img),axis=2)
    local=slice_box(differences,box)
    return {"full_px_diff_at_least_1":int(np.count_nonzero(differences)),"full_px_at_least_threshold":int(np.count_nonzero(differences>=cutoff)),
            "window_px_diff_at_least_1":int(np.count_nonzero(local)),"window_px_at_least_threshold":int(np.count_nonzero(local>=cutoff)),
            "image_max_dn":int(differences.max()),"window_max_dn":int(local.max())}


def rgb_sample(img,xy):
    x,y=np.floor(xy).astype(int)
    if not 0<=x<img.shape[1] or not 0<=y<img.shape[0]:
        return None
    rgb=img[y,x]
    return {"pixel":[int(x),int(y)],"rgb":rgb.tolist(),"luma_dn":float(rgb@RGB_TO_LUMA)}


def describe_geometry(run,marker,stock,cam):
    now=marker["evaluated"]
    result={"native_uv_match_count":now.get("match_count"),"plane_relative_to_original":None,"shading_relative_to_original":None}
    if now.get("match_count")!=1:
        return result
    for key,field in (("plane_relative_to_original","piecewise_normal_world"),("shading_relative_to_original","corner_normal_world")):
        a,b=np.array(now[field]),np.array(stock["evaluated"][field])
        result[key]=float(np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b)),np.dot(a,b))))
    hit=now["locus"][cam]
    fixed=hit["fixed_screen_ray"]
    followed=hit["followed_uv_ray"]
    result.update({"same_uv_3d_shift_mm":now["shift_mm"],"projected_motion_px":hit["shift_px"],
                   "frontmost_native_id_at_fixed_position":fixed["first"]["native_polygon"] if fixed["first"] else None,
                   "second_native_id_at_fixed_position":fixed["second"]["native_polygon"] if fixed["second"] else None,
                   "gap_mm_fixed":fixed["gap_mm"],"same_material_point_visible_after_projection":hit["same_source_material_point"],
                   "frontmost_native_id_at_followed_material_position":followed["first"]["native_polygon"] if followed["first"] else None,
                   "rgb_fixed":rgb_sample(run,fixed["xy"]),"rgb_followed":rgb_sample(run,followed["xy"])})
    return result


def numeric_scene(path,mode):
    result=read(path/"ACTUAL.json")
    keeper=read(path/"CLOSED.json")
    assert keeper["exit_code"]==0 and keeper["asset_unchanged"] and keeper["private_copy_unchanged"]
    assert result["phase"]==mode and result["saved_blend_files"]==0 and result["native_restored"]
    return result,keeper


def sheets(path,boxes,frames):
    modes=list(frames)
    titles={"current":"Unchanged Wind","local_base_color":"Base Color only","explicit_original":"Original diagonal rebuilt",
            "donor_a":"Donor diagonal at first face","donor_b":"Donor diagonal at second face",
            "light_shift":"Key light only","no_custom_normal":"Custom normals disabled"}
    for view,box in boxes.items():
        size = ((box[2]-box[0])*4,(box[3]-box[1])*4)
        slot_h=size[1]+24
        panel=Image.new("RGB",(size[0]*2,math.ceil(len(modes)/2)*slot_h),(18,20,25))
        draw = ImageDraw.Draw(panel)
        for i,mode in enumerate(modes):
            x,y=(i%2)*size[0],(i//2)*slot_h
            tile=Image.fromarray(slice_box(frames[mode][view],box).astype(np.uint8))
            panel.paste(tile.resize(size,Image.Resampling.NEAREST),(x,y+24))
            draw.text((x+7,y+5),titles[mode],fill=(245,244,244))
        panel.save(path/(view+"_band_comparison.png"))


def do(plan_path,run_root,result_path):
    start=perf_counter_ns()
    plan=read(plan_path)
    result_path.mkdir(exist_ok=False)
    actual,custody = {},{}
    matched=plan.get("use_actual_scene_lighting",False)
    modes=MODES+MATCHED_FACTORS if matched else MODES
    for mode in modes:
        actual[mode],custody[mode]=numeric_scene(run_root/mode,mode)
    reference=actual["current"]
    assert all(row["cameras"]==reference["cameras"] and (key=="light_shift" or row["lamps"]==reference["lamps"])
               for key,row in actual.items())
    frames={mode:{cam:image(row["images"][cam]["png"]) for cam in ("front","oblique")} for mode,row in actual.items()}
    old={} if matched else {key:read(value["path"]) for key,value in plan["reuse_071_actual"].items()}
    for key,record in old.items():
        assert pin(plan["reuse_071_actual"][key]["path"])==plan["reuse_071_actual"][key]
        assert all(record["camera"][cam]==reference["cameras"][cam] for cam in ("front","oblique"))
        frames[key]={cam:image(record["images"][cam]["png"]) for cam in ("front","oblique")}
    boxes,maps,score={},{},{}
    for view in ("front","oblique"):
        for mode in modes:
            path=run_root/mode/(view+"_rays.npz")
            with np.load(path,allow_pickle=False) as rows:
                maps[(mode,view)]={k:rows[k] for k in ("polygon","material","point","gap_mm")}
                box=rows["box"].tolist()
                assert view not in boxes or boxes[view]==box
                boxes[view]=box
    cutoff=plan["fixed_thresholds"]["minimum_dn"]
    regions=plan["target_roles"]
    for mode,views in frames.items():
        score[mode]={}
        for view,img in views.items():
            box=boxes[view]
            stock=maps[("current",view)]
            movement=None
            if mode in actual:
                markers=[describe_geometry(img,m,b,view) for m,b in zip(actual[mode]["point_records"],reference["point_records"],strict=True)]
                native=maps[(mode,view)]
                equal=(stock["polygon"]==native["polygon"])&(stock["polygon"]>=0)
                fixed_screen_change=np.linalg.norm(stock["point"]-native["point"],axis=2)*1000
                movement={"first_polygon_switched_cells":int(np.count_nonzero(stock["polygon"]!=native["polygon"])),
                          "same_polygon_shift_mm_median_p90_max":q(fixed_screen_change[equal])}
                poly=native["polygon"]
            else:
                markers=[describe_geometry(img,m,m,view) for m in reference["point_records"]]
                poly=stock["polygon"]
            two=markers[:2]
            fixed=two[1]["rgb_fixed"]["luma_dn"]-two[0]["rgb_fixed"]["luma_dn"]
            traced=two[1]["rgb_followed"]["luma_dn"]-two[0]["rgb_followed"]["luma_dn"]
            score[mode][view]={"window":box,"fixed_primary_edge_step_luma_dn":fixed,"same_uv_projection_step_luma_dn":traced,
                             "rim_and_neighbour_edges":edge_pairs(poly,slice_box(img,box)@RGB_TO_LUMA,regions,cutoff),
                             "RGB_delta_versus_current":raster_changes(frames["current"][view],img,box,cutoff),
                             "geometry_vs_current":movement,"markers":markers}
    if matched:
        assert all(np.array_equal(frames["current"][cam],image(plan["direct_ordinary_images"][cam]))
                   for cam in ("front","oblique"))
        # The original controls are frozen by the ordinary client. Check that the new stock and control frames reproduce both edges.
        ordinary=read(plan["actual_ordinary_receipt"]["path"])["value"]["candidates"][0]["edge_delta_dn"]
        assert abs(score["current"]["front"]["fixed_primary_edge_step_luma_dn"]-ordinary["current"])<1e-7
        assert abs(score["no_custom_normal"]["front"]["fixed_primary_edge_step_luma_dn"]-ordinary["controlled"])<1e-7
    else:
        assert all(np.array_equal(frames["current"][cam],frames["baseline"][cam]) and
                   np.array_equal(frames["current"][cam],frames["repeat"][cam]) for cam in ("front","oblique"))
    sheets(result_path,boxes,{k:v for k,v in frames.items() if k not in {"baseline","repeat"}})
    report={"plan":pin(plan_path),"scope":reference["authorized_scope_audit"],"source_corners":reference["point_records"],
            "native_reconstructions":{key:value["triangulation_readback"] for key,value in actual.items()},
            "native_base_branch":actual["local_base_color"]["material_intervention"],"fixed_pose_and_lights_except_one_light_control":True,
            "before_repeat_RGB_exact_in_both_views":True,"score":score,"final_asset_and_both_physical_scenes_unwritten":True,
            "cost":{"orchestration_wall_s":sum(row["wall_ns"] for row in custody.values())/1e9,
                    "native_render_s":sum(p["render_ns"] for v in actual.values() for p in v["images"].values())/1e9,
                    "readback_and_plot_s":(perf_counter_ns()-start)/1e9,"individual_receipts":custody}}
    put(result_path/"WIND_DIAGNOSIS.json",report)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    rig = parser.add_mutually_exclusive_group()
    rig.add_argument("--observed",action="store_true")
    rig.add_argument("--matched",action="store_true")
    args=parser.parse_args()
    if args.matched:
        do(MATCHED_PLAN,ROOT/"matched_rig_factors_002",ROOT/"matched_rig_evidence_002")
    elif args.observed:
        do(OBSERVED_PLAN,ROOT/"factor_live_001",ROOT/"actual_edge_evidence_001")
    else:
        do(PLAN,ROOT/"factor_001",ROOT/"evidence_001")
