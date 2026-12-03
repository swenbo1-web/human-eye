"""Audit same-camera images and first visible layer of the rejected ordinary draft."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from PIL import Image

from fixture073 import ROOT,HERE,owned,need,pin,put,read


def rgb(record):
    need(pin(record["path"])==record,"Ordinary PNG no longer matches the tool receipt")
    with Image.open(record["path"]) as img:
        need(img.size==(1440,1440) and img.format=="PNG","Expected original 1440-square Blender PNG")
        return np.asarray(img.convert("RGB"),dtype=np.int16)


def box(camera,xyz):
    n=camera["full_resolution"][0]
    m=np.asarray(camera["world_camera"])
    plane=(xyz/1000.-m[:3,3])@m[:3,:3]
    pix=plane[:,:2]*[n/camera["scale"],-n/camera["scale"]]+n/2
    lo=np.maximum(0,np.floor(pix.min(axis=0)).astype(int)-45)
    hi=np.minimum(n,np.ceil(pix.max(axis=0)).astype(int)+45)
    return np.r_[lo,hi]


def display(out,name,before,preview,bounds):
    x,y,r,d=bounds
    rgb1=Image.fromarray(before[y:d,x:r].astype(np.uint8)); rgb2=Image.fromarray(preview[y:d,x:r].astype(np.uint8))
    combined=Image.new("RGB",(2*(r-x)+8,d-y),(38,38,38))
    combined.paste(rgb1,(0,0)); combined.paste(rgb2,(r-x+8,0))
    path=out/(name+"_before_left_rejected_right.png")
    combined.save(path)
    return pin(path)


def visual_audit(ordinary,out):
    start=perf_counter_ns()
    frozen=read(ordinary)
    source=ROOT/"fixture_001"
    config=source/"public/CURRENT.json"
    prior=read(ROOT/"footprint_001/RESULT.json")
    view_truth=read(source/"RESULT.json")
    native_preview=Path(frozen["actual_native"]["path"])
    restored=read(ordinary.parent/"NATIVE_RESTORED.json")
    initial=read(ordinary.parent/"NATIVE_BEFORE.json")
    # The proof may be the full native payload or an already normalized body, depending on the owner transport.
    need(frozen["baseline_held"] is True and restored and initial,"A read-only preview audit requires a real withdrawn state")
    later,lifecycle=owned(out/"first_layer_preview",read(config)["asset"]["path"],HERE/"footprint073.py",
                          {"approved":pin(config),"truth":pin(source/"private_score/SCORE_ONLY.npz"),
                           "actual_preview_coords":pin(native_preview)})
    after=read(later["path"])
    with np.load(native_preview,allow_pickle=False) as issued,np.load(ROOT/"current_native_001/NATIVE.npz",allow_pickle=False) as baseline:
        coords=issued["world_mm"]
        moved=np.linalg.norm(coords-baseline["world_mm"],axis=1)>.003
        influence=issued["faces"][moved[issued["faces"]].any(axis=1)]
        moved_xyz=baseline["world_mm"][np.unique(influence)]
    result={}
    for role,name in (("front","front"),("target_angle","oblique"),("closeup","closeup")):
        a,b=(frozen["pictures"][role+suffix] for suffix in ("_before","_preview"))
        need(a["camera"]==b["camera"],"Actual before/preview camera shifted")
        before,preview=rgb(a["file"]),rgb(b["file"])
        delta=np.max(abs(before-preview),axis=2)
        scope=box(a["camera"],moved_xyz)
        per={"before":a,"actual_preview":b,"camera_match":True,"whole_photo_over_2dn":int((delta>2).sum()),
             "whole_photo_max_dn":int(delta.max()),"comparison":display(out,name,before,preview,scope),
             "comparison_crop_px":scope.tolist()}
        if name in ("front","oblique"):
            old=view_truth["current_render"][role]["png"]
            need(np.array_equal(rgb(old),before),"Ordinary current image differed from independently repeated same-state PNG")
            healthy=rgb(view_truth["private_healthy_render"][role]["png"])
            spec=prior["pixel_maps"][name]
            other=after["pixel_maps"][name]
            need(spec["bounds"]==other["bounds"],"Same fixed view has different footprint bounds")
            x,y,r,d=spec["bounds"]
            with np.load(spec["map"]["path"],allow_pickle=False) as original,np.load(other["map"]["path"],allow_pickle=False) as preview_layers:
                raw=original["source_rows"]; fresh=preview_layers["source_rows"]
                original_seen=raw>=0; currently_seen=fresh>=0; both=original_seen&currently_seen
            e0=np.max(abs(before[y:d,x:r]-healthy[y:d,x:r]),axis=2)
            e1=np.max(abs(preview[y:d,x:r]-healthy[y:d,x:r]),axis=2)
            per.update(independent_before_rgb_exact=True,same_material_row_pixels=int(np.sum(both&(raw==fresh))),
                       projected_truth_original=int(original_seen.sum()),projected_truth_preview=int(currently_seen.sum()),
                       lost_truth_first_layer=int(np.count_nonzero(original_seen&~currently_seen)),
                       gained_truth_first_layer=int(np.count_nonzero(currently_seen&~original_seen)),
                       different_truth_first_face_among_same_region=int(np.sum(both&(raw!=fresh))),
                       truth_pixels_closer_over_2dn=int(np.count_nonzero(both&(e0-e1>2))),
                       truth_pixels_worse_over_2dn=int(np.count_nonzero(both&(e1-e0>2))),
                       same_old_truth_pixels_over_2dn_before=int(np.count_nonzero(original_seen&(e0>2))),
                       same_old_truth_pixels_over_2dn_preview=int(np.count_nonzero(original_seen&(e1>2))))
        result[name]=per
    return {"ordinary":pin(ordinary),"per_view":result,"separate_preview_first_layer":later,
            "layer_read_lifecycle":lifecycle,"safety_decision":"ordinary preview rejected and withdrawn",
            "wall_ns":perf_counter_ns()-start}


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("ordinary",type=Path)
    args=parser.parse_args()
    out=ROOT/"ACTUAL_PREVIEW_IMAGE_AUDIT"
    out.mkdir(exist_ok=False)
    print(put(out/"RESULT.json",visual_audit(args.ordinary,out)))
