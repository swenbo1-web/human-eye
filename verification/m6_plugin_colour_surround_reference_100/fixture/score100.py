"""Independently compute 100 channel-level signed evidence from actual PNGs."""
from pathlib import Path
import json
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from freeze100 import pin,exact,read,rgb,save

ROLE_NAMES={"front":"front","oblique":"target_angle"}
KINDS=("closer","farther","mixed","equal")


def region(x,y,ref,mask):
    a,b,r=[np.asarray(q,dtype=np.int16) for q in (x,y,ref)]
    d=np.abs(a-b)
    old,new=np.abs(a-r),np.abs(b-r)
    signed=old-new
    changed=np.any(d!=0,axis=2)&mask
    any_near=np.any(signed>0,axis=2)
    any_far=np.any(signed<0,axis=2)
    eligible={k:v&changed for k,v in {
        "closer":any_near&~any_far,"farther":any_far&~any_near,"mixed":any_near&any_far,
        "equal":~any_near&~any_far}.items()}
    assert int(changed.sum())==sum(int(q.sum()) for q in eligible.values())
    metrics={"region_pixels":int(mask.sum()),"changed_pixels":int(changed.sum()),
       "closer_only":int(eligible["closer"].sum()),"farther_only":int(eligible["farther"].sum()),
       "mixed_channels":int(eligible["mixed"].sum()),"equal_distance":int(eligible["equal"].sum()),
       "max_channel_delta_8bit":int(np.max(d[mask],initial=0)),
       "remaining_off_reference":int(np.count_nonzero(np.any(new!=0,axis=2)&mask)),
       "previously_equal_now_different":int(np.count_nonzero((~np.any(old!=0,axis=2))&changed)),
       "max_error_increase_dn":int(np.max((-signed)[mask],initial=0)),
       "max_remaining_error_dn":int(np.max(new[mask],initial=0))}
    witnesses={}
    for label,subset in eligible.items():
        if not np.any(subset):
            continue
        coords=np.argwhere(subset)
        magnitude=d[subset].max(1)
        y0,x0=coords[int(np.argmax(magnitude))]
        witnesses[label]={"pixel_xy_top_left":[int(x0),int(y0)],"before_RGB":a[y0,x0].tolist(),
             "candidate_RGB":b[y0,x0].tolist(),"reference_RGB":r[y0,x0].tolist(),
             "absolute_error_delta_RGB":(-signed[y0,x0]).tolist(),
             "signed_conclusion":label}
        if label in ("mixed","farther") and len(coords)<20:
            witnesses[label]["precise_all_alternative_pixel_coordinates"]=[
                {"xy":[int(col),int(row)],"signed_absolute_error_delta_RGB":(-signed[row,col]).tolist()}
                      for row,col in coords]
    return metrics,witnesses


def masks(shape,box,role):
    entire=np.ones(shape,dtype=bool)
    result={"whole":entire}
    if role=="front":
        region_mask=np.zeros_like(entire)
        region_mask[box["y1"]:box["y2"],box["x1"]:box["x2"]]=True
        result["inside_box"]=region_mask
        result["outside_box"]=~region_mask
    return result


def classify_sample(row):
    a,b,r=[np.asarray(row[k],dtype=np.uint8)[None,None] for k in ("before","proposal","reference")]
    measure,_=region(a,b,r,np.array([[True]],dtype=bool))
    lookup={"closer":"closer_only","farther":"farther_only","mixed":"mixed_channels","equal":"equal_distance"}
    if row["expected"]=="unchanged":
        assert not measure["changed_pixels"]
    else:
        assert measure[lookup[row["expected"]]]==1 and measure["changed_pixels"]==1
    assert bool(measure["previously_equal_now_different"])==row.get("previously_correct",False)
    return {**row,"independent_signed_result":measure}


def case_delta(job,qualification,label):
    firm=read(qualification/"FROZEN.json")["material_trial_source_cases"][label]
    private=read(qualification/"PRIVATE_SCORE_PLAN.json")
    candidate_case=private["reversed_cases"][label]
    assert private["frozen_inputs"]==pin(qualification/"FROZEN.json")
    ordinary=read(exact(firm["prior_ordinary_result"]))
    links={entry["role"]:entry for entry in ordinary["review_originals"]}
    optics=read(job/"OUTPUT/RAW_NATIVE.json")
    assert optics["source_preserved"] and not optics["healthy_photo_access_in_render_process"]
    views={}
    for role,folder_role in ROLE_NAMES.items():
        assets={name:row["views"][role]["file"] for name,row in optics["renders"].items()}
        photos={name:rgb(exact(stamp)) for name,stamp in assets.items()}
        before=photos["before"]
        eligible=photos["eligible_prediction"]
        trusted=photos["registered_same_studio_reference"]
        reversed_col=photos["adverse"]
        assert np.array_equal(before,photos["before_repeat"])
        qualified_source=firm["source_pose_native"]["photos"][role]
        independently_healthy=candidate_case["held_out_score_only_healthy_actual_photos"][role]
        assert np.array_equal(before,rgb(exact(qualified_source)))
        assert np.array_equal(trusted,rgb(exact(independently_healthy)))
        def ordinary_view(state):
            r=links[f"{folder_role}_{state}"]
            actual={name:r[name] for name in ("path","bytes","sha256")}
            return rgb(exact(actual))
        assert np.array_equal(before,ordinary_view("before"))
        assert np.array_equal(eligible,ordinary_view("preview"))
        wrong_light=rgb(exact(private["true_wrong_light_actual_photographs_for_null_comparison"][role]))
        assert not np.array_equal(wrong_light,trusted)
        domain=masks(before.shape[:2],firm["registered_selected_front_box"],role)
        pe={}
        for name,mask in domain.items():
            rows={test:region(before,after,ref,mask) for test,after,ref in (
              ("actual_eligible_with_valid_reference",eligible,trusted),
              ("adverse_with_valid_reference",reversed_col,trusted),
              ("actual_eligible_with_misaligned_wrong_light_reference",eligible,wrong_light))}
            pe[name]={key:{"numbers":val[0],"examples":val[1]} for key,val in rows.items()}
        views[role]={"region_scores":pe,"before_verify_exact":True,"actual_recorded_099_preview_render_exact":True,
                     "held_out_scoring_healthy_image_independently_exact":True,"time_rendered_native":assets}
    return {"phase":label,"independent_native":pin(job/"OUTPUT/RAW_NATIVE.json"),
            "private_photos_supplied_to_product_or_render":False,"ordinary_099_projection_evidence":firm,
            "phase_cost":pin(job/"PROCESS.json"),"views":views}


def suite(qualification, output, chapters):
    private=read(qualification/"PRIVATE_SCORE_PLAN.json")
    assert len(chapters)==3
    facts={label:case_delta(Path(path),qualification,label) for label,path in zip(("full","half","holdout"),chapters,strict=True)}
    save(output,{"tabs":facts,"channel_fixture":[classify_sample(x) for x in private["frozen_rgb_cases_as_8bit_observed_channels"]],
                "scope":"Independent physical light/material/original scope qualification before ordinary candidate.", "native_score_methods":"Exact integer RGB absolute channel changes against matched studio reference."})


if __name__=="__main__":
    q,o,*chapters=sys.argv[1:]
    suite(Path(q).resolve(),Path(o).resolve(),chapters)
