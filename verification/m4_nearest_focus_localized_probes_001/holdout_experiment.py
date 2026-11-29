"""Generate sealed independent active-observation cases and call the installed service."""
import argparse
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT.parent / "M4-NEAREST-FOCUS-PARTIAL-SOURCE-001" / "review/admin"
sys.path.insert(0, str(OLD))
import partial_holdouts as geom
from point_probe import screen
from subpatch_diagnostics import read, write
from partial_holdouts import g, prior

# Case ids select independent row and vertex permutations, never public orientation hints.
SPECS = {
    "q61": (16, prior.IDENT, g.around_y, (-1, F(7,8)), (1, F(-5,8))),
    "q62": (15, prior.IDENT, g.UP, None, (1, F(9,8))),
    "q63": (18, prior.IDENT, g.SIDE, (1, F(7,8)), (1, F(-1,4))),
    "q64": (14, prior.IDENT, g.UP, (1, F(1)), (1, F(1,8))),
    "q65": (17, prior.IDENT, g.around_y, (1, F(1)), (1, F(-3,32))),
    "q66": (16, prior.ROT, g.SIDE, None, (1, F(3,4))),
}
PANELS = {
    "q67": ("q62","visible_narrow_strip",False),
    "q68": ("q62","visible_screen",False),
    "q69": ("q62","hidden_screen",False),
    "q70": ("q62","visible_screen",True),
    "q71": ("q62","visible_narrow_strip",True),
}

def rebind(data):
    cap=data["capture"]
    sig=sha256(g.canonical(cap["meshes"])).hexdigest()
    cap["revision"]="offline:"+sig
    cap["host_identity"]["document_epoch"]=sig
    cap["capture_state"]["instance_id"]="capt-"+sig[:16]
    display=cap["display_snapshot"]
    display.pop("sha256",None)
    display["sha256"]=sha256(g.canonical(display)).hexdigest()

def cases():
    out={}
    for k,v in SPECS.items():
        geom.CASES[k]=v
        data,truth=geom.geometry(k)
        out[k]=(data,truth)
    for k,(base,kind,same_owner) in PANELS.items():
        data,truth=out[base]
        data=screen(data,truth,kind)
        cap=data["capture"]
        if same_owner:
            shutter=cap["meshes"].pop()
            target=cap["meshes"][0]
            start=len(target["vertices"])
            target["vertices"].extend(shutter["vertices"])
            target["faces"].extend([[i+start for i in face] for face in shutter["faces"]])
            del cap["host_identity"]["object_instances"][shutter["object_id"]]
            display=cap["display_snapshot"]["objects"]
            display[:]=[o for o in display if o["host_id"]!=shutter["object_id"]]
        data["id"]=k
        rebind(data)
        out[k]=(data,dict(truth,panel=kind,belongs_to_target=same_owner))
    # Same physical scene with target row moved and housing preceding the task object.
    data,truth=deepcopy(out["q62"])
    data["id"]="q72"
    cap=data["capture"]
    target=cap["meshes"][0]
    target["faces"].reverse()
    cap["meshes"][:]=[cap["meshes"][i] for i in (2,1,0)]
    cap["display_snapshot"]["objects"].reverse()
    rebind(data)
    out["q72"]=(data,dict(truth,selected_source_index=1))
    return out

def pin(dst):
    folder=dst/"holdout_inputs"
    folder.mkdir(parents=True,exist_ok=False)
    index={};truth={}
    for k,(data,known) in cases().items():
        raw=g.canonical(data)
        (folder/(k+".json")).write_bytes(raw)
        index[k]=dict(sha256=sha256(raw).hexdigest(),section_count=len(data["sections"]),shape=data["shape"],
                      open=data["clear_direction_world"] is not None)
        truth[k]=known
    (folder/"INDEX.json").write_bytes(g.canonical(index));(dst/"TRUTH.json").write_bytes(g.canonical(truth))
    print(sha256((folder/"INDEX.json").read_bytes()).hexdigest())

def source(k,where):
    raw=(where/"holdout_inputs"/(k+".json")).read_bytes()
    assert sha256(raw).hexdigest()==read(where/"holdout_inputs/INDEX.json")[k]["sha256"]
    return json.loads(raw)

def run(where,arm,site):
    sys.path.insert(0,str(site.resolve(strict=True)))
    import human_eye_plugin.observation_focus as product
    from human_eye_plugin.source_region import prepare_region,display_state,_region_image_store,_capture_region_frame
    assert Path(product.__file__).resolve().is_relative_to(site.resolve())
    harness=prior.prev.harness(where)
    truth=read(where/"TRUTH.json")
    for k in read(where/"holdout_inputs/INDEX.json"):
        data=source(k,where)
        if arm=="CAL" and not data["clear_direction_world"]:continue
        dest=where/"holdout_runs"/arm/k
        dest.mkdir(parents=True,exist_ok=False)
        if arm!="CAL":
            harness.runner.service_run(data,dest)
            continue
        row=truth[k].get("selected_source_index",0)
        p=prepare_region(data["capture"],{"region":{"object":{"name":"Piece"},"source_triangle_indices":[row]}},
                         _camera_directions=[("CALIBRATION",data["clear_direction_world"])])
        display=display_state(data["capture"])
        p.images=_region_image_store(p,dest,display)
        work={n:0 for n in ("raster_attempts","raster_completed","PNG_bytes","NPZ_bytes","array_payload_bytes",
                            "local_verified_images","temporary_encoded_archive_bytes","frame_array_decodes","fresh_payload_reuses")}
        frame,sample=_capture_region_frame(p,"CALIBRATION",None,display,work,{},None,lambda _:None,
                                           sampled_pixel=True,primary_source_triangle_index=row)
        write(dest/"FRAME.json",frame);write(dest/"SAMPLE.json",sample)
        assert work["raster_completed"]==1
        print(k,sample["selected_surface_pixels"],flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("pin","CAL","A","B"));parser.add_argument("where",type=Path)
    parser.add_argument("site",type=Path,nargs="?")
    a=parser.parse_args()
    if a.action=="pin":pin(a.where)
    else:run(a.where,a.action,a.site)
