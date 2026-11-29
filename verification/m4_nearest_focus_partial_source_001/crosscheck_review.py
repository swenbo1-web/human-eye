"""Verify the same formal film poses and pixels across arms, and reject independently corrupted certificates."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from source_support_review import certificate
from subpatch_diagnostics import PRIOR,read,write
from live_recheck import verify_sample

def comparisons():
    q=read(ROOT/"preflight/fixture/REQUESTS.json")
    summary={}
    for req in q:
        label=req["label"]
        paths=[ROOT/"slots"/arm/"cases"/label/"FRAMES.json" for arm in ("A","B")]
        af,bf=map(read,paths);assert len(af)==len(bf)
        rows=[]
        for a,b in zip(af,bf):
            a,b=a["frame"],b["frame"]
            aa,bb=(np.load(f["arrays_path"],allow_pickle=False) for f in (a,b))
            try:
                results={k:aa[k].dtype==bb[k].dtype and aa[k].shape==bb[k].shape and aa[k].tobytes()==bb[k].tobytes()
                         for k in ("color","depth","owners","triangle_ids","face_patch_offsets")}
            finally:
                aa.close();bb.close()
            expected_png=a["image_sha256"]==b["image_sha256"]
            actual_png=Path(a["image_path"]).read_bytes()==Path(b["image_path"]).read_bytes()
            assert expected_png==actual_png
            row=dict(identical_arrays=results,identical_png=actual_png,
                     identical_camera=all(a["pose"][k]==b["pose"][k] for k in ("view_matrix","projection_matrix")))
            rows.append(row)
        summary[label]=rows
    return summary

def corruptions():
    w=ROOT/"slots/B";fdir=w/"cases/r17"
    pr=read(fdir/"PRODUCER.json");cap=read(w/"initial_capture.json")
    truth=read(PRIOR/"EXACT_RAY_WINDOWS.json")["r17"]
    def evaluate(raw):return certificate(raw,cap,"Piece","Shell",truth)
    assert len(evaluate(pr)["passes"])==1
    names=[]
    def rejection(key,fn):
        altered=deepcopy(pr)
        sel=altered["stages"]["focus_view_direction_selection"];r=sel["rectangular_channel"]
        c=next(iter(r["candidates"]));i=r["candidates"][c]["path_index"]
        fn(sel,c,r["paths"][i])
        try:evaluate(altered)
        except AssertionError:names.append(key)
        else:raise ValueError("unexpected acceptance "+key)
    rejection("fraction_changed",lambda s,c,p:p["partial_source"].update(feasible_source_area_fraction_exact="1"))
    rejection("anchor_on_wrong_source_point",lambda s,c,p:p["partial_source"].update(anchor_barycentric_exact=["1","0","0"]))
    rejection("ray_reversed",lambda s,c,p:s["directions_world"].update({c:[-x for x in s["directions_world"][c]]}))
    rejection("missing_wall_row",lambda s,c,p:p["wall_source_triangle_indices"].pop())
    rejection("station_depth_changed",lambda s,c,p:p["stations"][0].update(depth_exact=str(1+Fraction(p["stations"][0]["depth_exact"]))))
    frame=pr["frames"][0];sample=deepcopy(pr["facts"]["focus"]["sample"]);anchor=sample["sampled_pixel"]
    with np.load(frame["arrays_path"],allow_pickle=False) as maps:
        row,col=map(int,np.argwhere(maps["owners"]==2)[0])
    anchor.update(row=row,column=col)
    try:verify_sample(w,cap,"Piece",frame,sample)
    except AssertionError:names.append("pixel_on_wall_instead_of_target")
    else:raise ValueError("accepted a non-source pixel")
    return names

if __name__=="__main__":
    cross=comparisons();bad=corruptions()
    out={"physical_frame_pairs":sum(map(len,cross.values())),"comparison":cross,"rejected_changes_to_copies":bad}
    write(HERE/"FIELD_CROSSCHECKS.json",out)
    print(out["physical_frame_pairs"],[(n,i+1) for n,rows in cross.items() for i,r in enumerate(rows) if not r["identical_png"]],bad)
