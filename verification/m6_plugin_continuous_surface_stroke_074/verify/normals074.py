"""Describe actual evaluated corner-normal changes from preserved independent reopens."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from score074 import ROOT, distribution, need, pin, put, read


def measure(directory):
    cold=read(directory/"cold/RESULT.json")
    native=Path(cold["native"]["path"])
    reversibility=Path(cold["controls"]["reversibility"]["path"])
    need(pin(native)==cold["native"] and pin(reversibility)==cold["controls"]["reversibility"],
         "Cold evaluated arrays changed from independently verified source")
    with np.load(native,allow_pickle=False) as mesh,np.load(reversibility,allow_pickle=False) as states:
        faces=mesh["faces"]
        need(np.array_equal(faces.reshape(-1),mesh["corner_vertices"]),
             "Cannot associate every Blender corner with its checked native triangle")
        moved=(states["disabled"]!=states["enabled"]).any(axis=1)
        before,after=(np.asarray(states[name],dtype=np.float64) for name in ("disabled_normal","enabled_normal"))
        changed=(before!=after).any(axis=1)
        angle=np.rad2deg(np.arctan2(np.linalg.norm(np.cross(before,after),axis=1),np.sum(before*after,axis=1)))
        incident=np.repeat(moved[faces].any(axis=1),3)
        categories={"all_corners":np.ones(len(angle),dtype=bool),"corners_on_moved_face":incident,
                    "corners_on_fully_stationary_face":~incident,
                    "corners_at_fixed_vertex":~moved[mesh["corner_vertices"]]}
        return {"original":cold["source"],"native":pin(native),"reversibility":pin(reversibility),
                "native_face_total":len(faces),"categories":{
                    name:{"total":int(np.count_nonzero(mask)),"changed_bitwise":int(np.count_nonzero(mask & changed)),
                          "over_0_1_degree":int(np.count_nonzero(mask & (angle>.1))),
                          "changed_rotation_deg":distribution(angle[mask & changed])}
                    for name,mask in categories.items()}}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("directory",type=Path,nargs="+",help="Independent visual audit generation folders")
    args=cli.parse_args()
    print(put(ROOT/"NATIVE_ANGLE_COMPARISON.json",{str(directory):measure(directory) for directory in args.directory}))
