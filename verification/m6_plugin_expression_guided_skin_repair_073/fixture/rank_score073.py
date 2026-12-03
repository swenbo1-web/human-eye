"""Score frozen coarse scene nominations independently of the product and fit."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from fixture073 import ROOT,need,read,put,pin
from score073 import area


def audit(receipt):
    fixture=ROOT/"fixture_001"
    registry=read(fixture/"public/CURRENT.json")
    ordinary=read(receipt)
    need(ordinary["asset"]==registry["asset"],"Coarse receipt came from a different actual held expression")
    frozen=fixture/"private_score/SCORE_ONLY.npz"
    with np.load(frozen,allow_pickle=False) as truth:
        tri=truth["faces"]
        expected=(truth["nominal_inward_mm"]>0)[tri].any(axis=1)
        weights=area(truth["healthy_world"]*1000.,tri)
    pixel=read(ROOT/"footprint_001/RESULT.json")["pixel_maps"]
    candidates=ordinary["diagnosis"]["candidates"]
    seen=set()
    report=[]
    for rank,row in enumerate(candidates,1):
        cells=set(row["patch_faces"])
        seen.update(cells)
        true=expected[list(cells)]
        report.append({"rank":rank,"seed":row["source_triangle"],"screen_side":row["side"],
                       "first_hit_px":row["first_hit_px"],"verified_native_truth_seed":bool(expected[row["source_triangle"]]),
                       "true_covered_native_faces":int(true.sum()),"candidate_claims":row["evidence"]})
    views={}
    for name,entry in pixel.items():
        with np.load(entry["map"]["path"],allow_pickle=False) as raw:
            ids=raw["source_rows"]
            views[name]={"all_true_visible_px":int((ids>=0).sum()),"selected_true_visible_px":int(np.isin(ids,list(seen)).sum())}
    unique=np.array(sorted(seen),dtype=np.int32)
    return {"ordinary_receipt":pin(receipt),"truth":pin(frozen),"candidates":report,
            "true_area_total_mm2":float(weights[expected].sum()),"selected_true_area_mm2":float(weights[unique[expected[unique]]].sum()),
            "view_truth":views,"ordinary_full_wall_ns":ordinary["wall_ns"]}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("receipt",type=Path)
    args=cli.parse_args()
    print(put(ROOT/"LEGACY_COARSE_SCORE.json",audit(args.receipt)))
