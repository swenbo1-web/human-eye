"""Reject false attribution, duplicates, cross-view aggregation and image evidence bound to a wrong scope."""
from copy import deepcopy
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from probe_review import read,write,geometry,inspect,source
from pixel_review import check_artifact

def changed_case(k,edit):
    data=source(k,HERE);cap=deepcopy(data["capture"])
    row=read(HERE/"TRUTH.json")[k].get("selected_source_index",0)
    p=read(HERE/"holdout_runs/B"/k/"PRODUCER.json")
    local=p["stages"]["focus_view_direction_selection"]["rectangular_channel"]["localized_probe"]
    entries=[entry for entry in local["candidates"].values() if entry["samples"]]
    assert entries
    records=entries[0]["samples"]
    _,tri,rims=geometry(data,cap,"Piece",row)
    edit(p,cap,local,entries,records)
    return lambda: inspect(p,cap,"Piece",row,tri,rims)

def fake_source(p,cap,loc,entries,rows):
    sample=next(x for r in entries for x in r["samples"] if not x["target_hit"])
    assert cap["meshes"][sample["owner_object_index"]]["name"]=="Piece"
    assert sample["owner_source_triangle_index"]!=0
    sample.update(owner_source_triangle_index=0,target_hit=True)

def copied_frame():
    a=HERE/"threshold/holdout_runs/CAL/s81"
    b=HERE/"threshold/holdout_runs/CAL/s82"
    frame=read(a/"FRAME.json");other=read(b/"FRAME.json")
    assert frame["image_sha256"]==other["image_sha256"] and frame["arrays_sha256"]!=other["arrays_sha256"]
    frame.update(arrays_path=other["arrays_path"],arrays_sha256=other["arrays_sha256"])
    # Both are inside the same suite root; scope or the current geometry must catch the substitution.
    cap=source("s81",HERE/"threshold")["capture"]
    return lambda: check_artifact(HERE/"threshold",cap,frame,"Piece",0)

def aggregated(p,cap,loc,entries,rows):
    name=next(name for name,obj in loc["candidates"].items() if obj["samples"])
    assert loc["selected_candidate"] is None
    loc["selected_candidate"]=name
    p["stages"]["focus_view_direction_selection"]["chosen_candidate"]=name

def hidden_as_visible(p,cap,loc,entries,rows):
    obj=next(x for x in cap["display_snapshot"]["objects"] if x["host_id"]=="D")
    assert not obj["visible_get"]
    obj["visible_get"]=True

def reject(label,fn):
    try:fn()
    except (AssertionError,ValueError) as err:
        return {"case":label,"exception":type(err).__name__}
    raise RuntimeError("Invalid control accepted: "+label)

def main():
    checks=[
       ("duplicated_pixel","q62",lambda p,c,l,e,r:r.__setitem__(1,r[0].copy())),
       ("wrong_depth","q62",lambda p,c,l,e,r:r[0].update(depth_m=r[0]["depth_m"]+.125)),
       ("eligible_area_inflated","q62",lambda p,c,l,e,r:e[0].update(eligible_pixel_centres=e[0]["eligible_pixel_centres"]+1000)),
       ("outside_support","q62",lambda p,c,l,e,r:r[0].update(row=0,column=0)),
       ("changed_uniform_vote","q62",lambda p,c,l,e,r:l["uniform_votes"].update({next(iter(l["uniform_votes"])):1})),
       ("incorrect_total_work","q62",lambda p,c,l,e,r:p["work"].update(focus_total_probe_samples=p["work"]["focus_total_probe_samples"]+16)),
       ("above_shared_budget","q68",lambda p,c,l,e,r:l.update(samples_checked=65)),
       ("same_object_other_source","q70",fake_source),
       ("multiple_directions_claimed_as_one","q68",aggregated),
       ("display_revision_substituted","q69",hidden_as_visible)]
    outcome=[reject(label,changed_case(k,edit)) for label,k,edit in checks]
    outcome.append(reject("same_png_different_npz_and_capture",copied_frame()))
    write(HERE/"NEGATIVE_CONTROLS.json",outcome)
    print(outcome)
def mixed_true_camera_hits():
    from traceback import extract_tb
    from live_verification import ROOT,native
    scene=native()["CENTER_STRIP"]; first=read(ROOT/"slots/B/initial_capture.json")
    p=read(ROOT/"slots/B/cases/CENTER_STRIP/PRODUCER.json");st=p["stages"]["focus_view_direction_selection"]
    local=st["rectangular_channel"]["localized_probe"];rows=list(local["candidates"].items())
    assert [v["hits"] for _,v in rows]==[14,15,16] and local["selected_candidate"]==rows[2][0]
    assert all(len(v["samples"])==16 for _,v in rows)
    target=scene["target"];_,tri,rims=geometry(scene["input"],first,target,0,scene["translation"])
    # The first two batches really did hit pixels on the source. Only the combined
    # selection claim changes; the full third batch is removed from this counterfactual.
    rows[2][1].update(samples=[],hits=0,state="ready")
    local.update(selected_candidate=rows[0][0],samples_checked=32)
    st["chosen_candidate"]=rows[0][0]
    p["work"].update(focus_localized_probe_hits=29,focus_localized_probe_samples=32,
                     focus_total_probe_samples=p["work"]["focus_view_probe_samples"]+32)
    try:inspect(p,first,target,0,tri,rims)
    except AssertionError as error:
        src=extract_tb(error.__traceback__)[-1]
        assert src.name=="inspect" and "assert success==" in src.line
        write(HERE/"CROSS_CAMERA_CONTROL.json",{"legitimate_distinct_per_camera":[14,15],"samples":[16,16],
              "forged_combined_hits":29,"required_per_camera":16,"rejected_at":src.line,
              "original_third_camera_hits":16,"original_not_modified":True})
        print("29 genuine source hits across two cameras rejected at the single-camera threshold.")
        return
    raise AssertionError("Wrong multi-camera result accepted.")

if __name__=="__main__":
    if sys.argv[1:]==["--cross-camera"]:mixed_true_camera_hits()
    else:main()
