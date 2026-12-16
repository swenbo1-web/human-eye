"""Post-hoc distance breakdown only. Never alter selection, calibration or denominators."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paired_diagnostics import load, stats, check


def inspect(base, reveal):
    results = load(base/"scores_001/POINTS.json",
                   "53e11eac580820a1086a0781d380aeb155b3ada768791ca6b868ac2f8b617cdf")
    labels = load(reveal,"60226ece71af09b161cd84a22a96737bbeb3503067685372fa652048b5391a82")["cases"]
    groups = {}
    for group in "ABC":
        parts = {"lt8":[], "ge8":[]}
        for k,r in results.items():
            if group != r["group"] or r["direction"] == 0:
                continue
            ref = labels[r["id"]]
            check(k == r["id"]+"-"+group and ref["depth_sign"]==r["direction"])
            dx,dy = ref["center_xy_mm"]
            parts["lt8" if abs(dy)<8 else "ge8"].append(r)
        check(sum(len(s) for s in parts.values())==64)
        groups[group]={k:dict(total=len(s), issued=sum(q["status"]!="not_issued" for q in s),
                              complete=sum(q["status"]=="confirmed" for q in s),**stats(s))
                       for k,s in parts.items()}
    return dict(boundary_mm=8,axis="absolute_y",groups=groups,
                interpret_as="descriptive_after_reveal_only",new_measurements=0,edits=0)


if __name__=="__main__":
    data=inspect(Path(sys.argv[1]),Path(sys.argv[2]))
    with Path(sys.argv[3]).open("x",encoding="ascii") as out:
        json.dump(data,out,indent=2,allow_nan=False)
    print(json.dumps(data["groups"]))
