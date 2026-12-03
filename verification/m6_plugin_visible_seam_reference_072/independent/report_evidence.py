"""Audit independent footprint denominators, reopened PNGs and show the real crop."""
from hashlib import file_digest
import json
from pathlib import Path

import numpy as np
from PIL import Image


BATCH=Path("D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072")
ROOT=BATCH/"independent"


def read(path):
    return json.loads(Path(path).read_bytes())


def image(path):
    with Image.open(path) as png:
        return np.asarray(png.convert("RGB"),dtype=np.int16)


def pin(path):
    with Path(path).open("rb") as stream:
        return {"path":str(path),"sha256":file_digest(stream,"sha256").hexdigest(),"bytes":Path(path).stat().st_size}


def max_delta(a,b):
    return int(np.abs(a-b).max())


def count_legacy(legacy,truth):
    source=read(legacy)["result"]
    all_regions=source["candidates"]
    face_set={int(i) for region in all_regions for i in region["patch_faces"]}
    area={int(key):value for key,value in truth["all_truth_face_areas_mm2"].items()}
    faces=[]
    for region in all_regions:
        subset=set(region["patch_faces"])
        faces.append({"anchor":region["source_triangle"],"side":region["side"],"region_true_faces":len(subset & area.keys()),
                      "anchor_on_true_face":region["source_triangle"] in area})
    projection={}
    for name in ("front","oblique"):
        grid=np.load(truth["views"][name]["mask"]["path"],allow_pickle=False)["pixels"]
        accepted=(grid>=0)&np.isin(grid,list(face_set))
        projection[name]={"covered":int(accepted.sum()),"missed":int((grid>=0).sum()-accepted.sum())}
    return {"candidates":faces,"native_truth_area_found_mm2":sum(area[i] for i in face_set & area.keys()),
            "native_truth_area_missed_mm2":sum(area[i] for i in area.keys() - face_set),
            "projection":projection,"same_budget_visible_selection":source["area_budget"]}


def same_preview(trial, output):
    source=ROOT/"fixture_001/private/healthy"
    checked=ROOT/"reopen_001"
    trial_pictures=trial["pictures"]
    output.mkdir()
    report={}
    for side,role in (("front","front"),("oblique","target_angle")):
        previous_path=trial_pictures[role+"_before"]["file"]["path"]
        delivered_path=trial_pictures[role+"_preview"]["file"]["path"]
        preview=image(delivered_path); prior=image(previous_path)
        exact=read(ROOT/"truth_001/MASKS.json")["views"][side]["raster_box"]
        margin=24
        crop=(exact[0]-margin,exact[1]-margin,exact[2]+margin,exact[3]+margin)
        before_slice=Image.fromarray(prior.astype(np.uint8)).crop(crop)
        after_slice=Image.fromarray(preview.astype(np.uint8)).crop(crop)
        combined=Image.new("RGB",(2*before_slice.width+4,before_slice.height),(20,20,20))
        combined.paste(before_slice,(0,0)); combined.paste(after_slice,(before_slice.width+4,0))
        board=output/(side+"_before_left_trial_right.png")
        combined.save(board)
        digest={"off_matches_delivered_before_max_rgb_dn":max_delta(image(checked/"disabled"/(side+".png")),prior),
                "on_matches_delivered_preview_max_rgb_dn":max_delta(image(checked/"enabled"/(side+".png")),preview),
                "on_matches_hidden_healthy_max_rgb_dn":max_delta(image(source/(side+".png")),preview),
                "native_crop_box_px":list(crop),"paired_view":pin(board),"before_full":pin(previous_path),
                "trial_full":pin(delivered_path)}
        report[side]=digest
    return report


if __name__=="__main__":
    pred = BATCH/"image/face_001"
    truth=read(ROOT/"truth_001/MASKS.json")
    case=ROOT/"ordinary/physical_001/face_independent"
    official=read(case/"RESULT.json")
    passed=read(ROOT/"reopen_001/READBACK.json")
    footprint=count_legacy(pred/"legacy/COMMON_BUDGET_PREDICTIONS.json",truth)
    photos=same_preview(official,ROOT/"presentation_001")
    result={"left_and_right_truth":truth["views"]["front"]["rough_band_truth_pixels"],
            "true_full_mm2":truth["whole_true_damage_mm2"],"old_071":footprint,
            "optical_raw_pred":pin(pred/"PREDICTIONS.json"),"reopened_pngs":photos,
            "native_toggle_and_readback_pass":passed["all_gates_passed"]}
    with (ROOT/"INDEPENDENT_AUDIT.json").open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write("\n")
