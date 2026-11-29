"""Compare retained original image and depth/source planes and independently check the changed eye."""
import json
from pathlib import Path
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PREV=ROOT.parent/"M4-NEAREST-FOCUS-SIDE-CHANNEL-001"
sys.path.insert(0,str(PREV/"review/admin"))
from prior_frames import prior_checks
import recast_side
from field_geometry import native_geometry
from frame_pixels import verify_frame
def read(path):return json.loads(path.read_bytes())
def run():
    out=prior_checks(ROOT)
    g=native_geometry()
    base=ROOT/"preflight/retained_positive_controls/side_channel"
    p=ROOT/"preflight/prior_controls/side_channel"
    cap=read(base/"CAPTURE.json")
    for label,prod in zip(("k3","SIDE_ARM"),read(p/"PRODUCERS.json"),strict=True):
        scope=g[label]; target=scope["target"]
        focus=prod["facts"]["focus"]
        pix=focus["sample"]["sampled_pixel"]
        rc=[pix["row"],pix["column"]]
        selected=prod["frames"][0]
        frames=[]
        for i,f in enumerate(prod["constructed_frames"],1):
            actual=verify_frame(p,cap,f,target,0,rc if f["frame_identity"]==selected["frame_identity"] else None)
            images_identical=Path(f["image_path"]).read_bytes()==(base/label/f"{i}.png").read_bytes()
            with np.load(f["arrays_path"],allow_pickle=False) as x, np.load(base/label/f"{i}.npz",allow_pickle=False) as y:
                same=all(x[k].dtype==y[k].dtype and x[k].shape==y[k].shape and x[k].tobytes()==y[k].tobytes() for k in ("depth","owners","triangle_ids","color"))
            assert images_identical==same==(label!="k3" or i==1)
            frames.append(dict(actual,identical_to_retained_original=same))
        physical=recast_side.pixel_crossings(scope,selected,rc)
        assert len(physical)==len(scope["sections"]) and frames[-1]["selected_pixels"]>=16
        out[label]={"frames":frames,"current_rims_crossed":len(physical),"prior_scene_request_current_region":focus["primary_source_triangle_index"]}
    with (HERE/"PRIOR_FRAME_BINDING.json").open("x",encoding="utf-8",newline="\n") as f:
        json.dump(out,f,indent=2,allow_nan=False);f.write("\n")
    print(len(out),out["k3"]["frames"][1]["selected_pixels"],out["SIDE_ARM"]["frames"][1]["selected_pixels"])
if __name__=="__main__":run()
