"""Check actual final studio image errors against genuine registered healthy images."""
from hashlib import file_digest
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image


def pin(path):
    with path.open("rb") as handle:
        return {"path":str(path),"sha256":file_digest(handle,"sha256").hexdigest(),"bytes":path.stat().st_size}


def pixels(ref):
    path=Path(ref["path"])
    actual=pin(path)
    assert all(actual[f]==ref[f] for f in ("sha256","bytes"))
    with Image.open(path) as photo:
        result=np.asarray(photo.convert("RGB"))
        assert result.shape==(1440,1440,3)
    return result


def record_pose(before,result,healthy,box):
    a,b,h=[pixels(source) for source in (before,result,healthy)]
    r0=np.max(np.abs(a.astype(np.int16)-h),axis=2)
    r1=np.max(np.abs(b.astype(np.int16)-h),axis=2)
    worsening=[]
    for y,x in np.argwhere(r1>r0):
        row={"position_in_actual_full_resolution_top_left_xy":[int(x),int(y)],
             "ordinary_before_rgb":a[y,x].tolist(),"ordinary_trial_rgb":b[y,x].tolist(),
             "independent_registered_healthy_rgb":h[y,x].tolist(),
             "original_largest_channel_error":int(r0[y,x]),"trial_largest_channel_error":int(r1[y,x]),
             "origin_matched_healthy":bool(r0[y,x]==0)}
        if box:
            row["outside_actual_selected_box"]=bool(not (box["x1"]<=x<box["x2"] and box["y1"]<=y<box["y2"]))
        worsening.append(row)
    return {"original":pin(Path(before["path"])),"real_trial":pin(Path(result["path"])),
            "independent_healthy":pin(Path(healthy["path"])),
            "initial_neq_healthy_pixels":int(np.count_nonzero(r0)),
            "trial_neq_healthy_pixels":int(np.count_nonzero(r1)),
            "improved_pixels":int(np.count_nonzero(r0>r1)),
            "raised_error_pixels":worsening,"raised_error_count":len(worsening),
            "previously_healthy_now_different":sum(r["origin_matched_healthy"] for r in worsening)}


def examine(ordinary, public, case):
    record=json.loads(ordinary.read_bytes())
    views=json.loads(public.read_bytes())["cases"][case]["colour_source"]["reference"]["views"]
    found={r["role"]:r for r in record["review_originals"]}
    return {"actual_source":pin(ordinary),
            "source_pose_bound_healthy_photograph":{view:record_pose(found[f"{role}_before"],found[f"{role}_preview"],
                   views[view]["file"],record["actual_box"] if view=="front" else None)
                  for view,role in (("front","front"),("oblique","target_angle"))}}


if __name__=="__main__":
    output,*rows = sys.argv[1:]
    facts=[examine(Path(rows[i]),Path(rows[i+1]),rows[i+2]) for i in range(0,len(rows),3)]
    with Path(output).open("x",encoding="utf8",newline="\n") as stream:
        json.dump({"actual_registered_studio_ordinary_image_residuals":facts,
                   "scope":"Every increased-error pixel inside or outside the authorized box is recorded. Authored texture restoration and physical radiance are different measurements."},
                  stream,indent=2,ensure_ascii=False)
        stream.write("\n")
