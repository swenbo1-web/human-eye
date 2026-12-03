"""Score the exact native true damage and both fixed rankings after they are sealed."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from archive_rank072 import ROOT, checked, pin, read, write


def score(leaf, truth_path):
    fixed = pin(leaf/"PREDICTIONS.json")
    capped = pin(leaf/"legacy/COMMON_BUDGET_PREDICTIONS.json")
    uncapped = pin(leaf/"legacy/RULE_BEFORE_TRUTH.json")
    truth = read(truth_path)
    forecast = read(checked(fixed))
    if truth["surface_source"] != forecast["pinned_source"]:
        raise ValueError("Independent truth applies to a different source")
    with np.load(checked(truth["views"]["front"]["mask"]),allow_pickle=False) as mask:
        pixels = mask["pixels"]
        a,b,c,d = mask["box"]
        rows = mask["truth_triangles"]
    if (pixels.shape != (d-b,c-a)
            or set(map(str,rows)) != set(truth["all_truth_face_areas_mm2"])):
        raise ValueError("Whole truth and visible first-hit masks do not align")
    damaged = np.isin(pixels,rows)
    if int(damaged.sum()) != truth["views"]["front"]["exact_visible_first_hit_pixels"]:
        raise ValueError("Truth visible pixel denominator changed")
    x,y = np.meshgrid(np.arange(a,c),np.arange(b,d))
    optical = forecast["trials"]["combined"]
    eye_masks = {}
    for side, coverage in optical["coverage"].items():
        left,top,right,bottom = coverage["image_box"]
        eye_masks[side] = damaged & (x>=left) & (y>=top) & (x<right) & (y<bottom)
    earlier_uncapped = read(checked(uncapped))
    earlier = read(checked(capped))["result"]

    def measures(candidates,key):
        covered = np.zeros(damaged.shape,dtype=bool)
        true_faces = set()
        regions = []
        for row in candidates:
            if key == "image":
                left,top,right,bottom = row["image_box"]
                matches = damaged & (x>=left) & (y>=top) & (x<right) & (y<bottom)
            else:
                matches = damaged & np.isin(pixels,row["patch_faces"])
                true_faces.update(f for f in row["patch_faces"] if str(f) in truth["all_truth_face_areas_mm2"])
            covered |= matches
            regions.append({"first_hit_true_px":int(matches.sum()),"source_anchor_row":row.get("source_triangle"),
                            "source_anchor_is_truth":row.get("source_triangle") in rows})
        return {"regions":regions,"whole_true_area_of_selected_original_faces_mm2":
                sum(truth["all_truth_face_areas_mm2"][str(f)] for f in true_faces) if key != "image" else None,
                "visible_truth_hit_px":int(covered.sum()),"visible_truth_missed_px":int((damaged&~covered).sum()),
                "rough_box_misses_by_eye":{side:int((field&~covered).sum()) for side,field in eye_masks.items()}}

    return {"inputs":{"optical":fixed,"native_capped":capped,"native_uncapped":uncapped,"revealed_truth":pin(truth_path)},
            "whole_damage_mm2":truth["whole_true_damage_mm2"],"true_native_triangles":rows.tolist(),
            "visible_front_truth_px":int(damaged.sum()),"visible_oblique_truth_px":truth["views"]["oblique"]["exact_visible_first_hit_pixels"],
            "whole_box_misses_not_visible":int((damaged&~(eye_masks["screen_left"]|eye_masks["screen_right"])).sum()),
            "optical_automatic":measures(optical["candidates"],"image"),
            "native_071_original":measures(earlier_uncapped["candidates"],"native"),
            "native_071_at_shared_cap":measures(earlier["candidates"],"native")}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case")
    parser.add_argument("truth",type=Path)
    args = parser.parse_args()
    output = ROOT/args.case
    print(write(output/"INDEPENDENT_RANK_SCORE.json",score(output,args.truth)))
