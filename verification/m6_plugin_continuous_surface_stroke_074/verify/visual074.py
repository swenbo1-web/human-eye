"""Match an actual preview to its footprint and independently reopened originals."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from PIL import Image

from score074 import APPROVED, BASE, GEOMETRY, HERE, PREVIOUS, ROOT, TRUTH, evaluate, need, pin, put, read
from fixture073 import owned
from preview_audit073 import box, rgb


def validate_png(cold, ordinary):
    old=rgb(cold["png"])
    new=rgb(ordinary["file"])
    return {"independently_rerendered":cold["png"],"ordinary_tool_original":ordinary["file"],
            "max_rgb_difference_dn":int(np.max(np.abs(old-new))),"same_declared_camera":cold["camera"]==ordinary["camera"]}


def comparison(out,label,before,trial,bounds):
    x,y,r,d=bounds
    pair=Image.new("RGB",(2*(r-x)+8,d-y),(38,38,38))
    pair.paste(Image.fromarray(before[y:d,x:r].astype(np.uint8)),(0,0))
    pair.paste(Image.fromarray(trial[y:d,x:r].astype(np.uint8)),(r-x+8,0))
    path=out/(label+"_before_left_trial_right.png")
    pair.save(path)
    return pin(path)


def visual_audit(ordinary,out,*,layer=None):
    start=perf_counter_ns()
    result=read(ordinary)
    evidence=result["pictures"]
    captured=result["actual_native"]
    need(pin(captured["path"])==captured,"Exact evaluated proposal file changed after owner readback")
    gate={"geometry":evaluate(Path(captured["path"]),out/"SCORE.json")}
    with np.load(captured["path"],allow_pickle=False) as actual,np.load(BASE,allow_pickle=False) as baseline:
        coords, prior = actual["world_mm"],baseline["world_mm"]
        moved=np.linalg.norm(coords-prior,axis=1)>0
        changed_before=prior[np.unique(actual["faces"][moved[actual["faces"]].any(axis=1)])]
    need(len(changed_before)>0,"This audit needs a physically realized trial")
    view_trial,lifecycle=owned(out/"independent_first_layer",read(APPROVED)["asset"]["path"],PREVIOUS/"footprint073.py",
        {"approved":pin(APPROVED),"truth":pin(TRUTH),"actual_preview_coords":captured})
    after_map=read(view_trial["path"])["pixel_maps"]
    baseline_map=read(GEOMETRY/"footprint_001/RESULT.json")["pixel_maps"]
    baseline_pictures=read(GEOMETRY/"fixture_001/RESULT.json")
    views={}
    for role,label in (("front","front"),("target_angle","oblique"),("portrait","portrait"),("closeup","closeup")):
        a,b=(evidence[role+suffix] for suffix in ("_before","_preview"))
        need(a["camera"]==b["camera"],"Ordinary before/preview photo camera changed")
        before,rendered=rgb(a["file"]),rgb(b["file"])
        difference=np.max(abs(before-rendered),axis=2)
        change_box=box(a["camera"],changed_before)
        row={"before":a,"trial":b,"whole_frame_changed_over_2_dn":int((difference>2).sum()),
             "whole_frame_max_dn":int(difference.max()),"comparison_crop_px":change_box.tolist()}
        if label!="portrait":
            row["visual_comparison"]=comparison(out,label,before,rendered,change_box)
        if label in ("front","oblique"):
            prior_map=baseline_map[label]
            fresh_map=after_map[label]
            need(prior_map["bounds"]==fresh_map["bounds"],"Independent footprint reused different image bounds")
            with np.load(prior_map["map"]["path"],allow_pickle=False) as first,np.load(fresh_map["map"]["path"],allow_pickle=False) as last:
                old,new=first["source_rows"],last["source_rows"]
                before_see,after_see=old>=0,new>=0
                both=before_see&after_see
            x,y,r,d=prior_map["bounds"]
            healthy=rgb(baseline_pictures["private_healthy_render"][role]["png"])[y:d,x:r]
            first=np.max(abs(before[y:d,x:r]-healthy),axis=2)
            last=np.max(abs(rendered[y:d,x:r]-healthy),axis=2)
            row.update(before_matches_independent_scene=bool(np.array_equal(before,rgb(baseline_pictures["current_render"][role]["png"]))),
                       source_footprint_before=int(before_see.sum()),source_footprint_after=int(after_see.sum()),
                       lost_truth_first_layer=int((before_see&~after_see).sum()),
                       gained_truth_first_layer=int((~before_see&after_see).sum()),
                       changed_native_source_within_footprint=int((both&(old!=new)).sum()),
                       healthier_same_native_surface_over_2_dn=int((both&(old==new)&(first-last>2)).sum()),
                       worse_same_native_surface_over_2_dn=int((both&(old==new)&(last-first>2)).sum()),
                       all_both_surface_closer_over_2_dn=int((both&(first-last>2)).sum()),
                       all_both_surface_worse_over_2_dn=int((both&(last-first>2)).sum()))
        views[label]=row
    gate.update(ordinary=pin(ordinary),actual_native=captured,photos=views,first_layer=view_trial,layer_lifecycle=lifecycle)
    if layer:
        source=result["delivery"]
        need(pin(source["path"])==source,"Published layer bytes differ from save receipt")
        cold,process=owned(out/"cold",source["path"],HERE/"cold074.py",{"approved":pin(APPROVED),"verify_layer":layer})
        replay=read(cold["path"])
        profiles={}
        for role in ("front","target_angle"):
            profiles[role+"_before"]=validate_png(replay["controls"]["disabled_frame"][role],evidence[role+"_before"])
            profiles[role+"_preview"]=validate_png(replay["controls"]["selected_frame"][role],evidence[role+"_preview"])
        with np.load(replay["native"]["path"],allow_pickle=False) as reopened:
            published_exact=bool(np.array_equal(reopened["world_mm"],coords))
        gate["cold"]={"result":cold,"process":process,"on_content_equals_actual_preview":published_exact,
                      "original_pixels_same_as_app_artifacts":profiles,
                      "all_saved_gates_pass":bool(replay["all_native_and_toggle_checks_pass"] and published_exact and
                                              all(row["max_rgb_difference_dn"]==0 for row in profiles.values()))}
    gate["wall_ns"]=perf_counter_ns()-start
    return put(out/"RESULT.json",gate)


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("name")
    cli.add_argument("ordinary",type=Path)
    cli.add_argument("--layer")
    args=cli.parse_args()
    out=ROOT/args.name
    out.mkdir(parents=True,exist_ok=False)
    print(visual_audit(args.ordinary,out,layer=args.layer))
