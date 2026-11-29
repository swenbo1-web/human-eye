"""Replay the prior real Blender capture with the original and reverse wall face order."""
from pathlib import Path
from hashlib import sha256
import json
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PRIOR=ROOT.parent/"M4-NEAREST-FOCUS-WALL-ORDER-001"
sys.path.insert(0,str(HERE))
from independent_replay import prior_run
from compare_frames import common_arrays,read

def main():
    site=(ROOT/"install/candidate-site").resolve(strict=True)
    sys.path.insert(0,str(site))
    import human_eye_plugin.observation_focus as prod
    assert Path(prod.__file__).resolve().is_relative_to(site)
    slot=PRIOR/"slots/B"
    cap=read(slot/"initial_capture.json")
    req={r["label"]:r["arguments"] for r in read(PRIOR/"preflight/fixture/REQUESTS.json")}
    out={}
    for case in ("s3","s3_REVERSED"):
        dest=HERE/"wall_order_regression"/case
        dest.mkdir(parents=True,exist_ok=False)
        before=read(slot/"cases"/case/"PRODUCER.json")
        prior_run.runner.service_run({"id":case,"capture":cap,"arguments":req[case]},dest)
        after=read(dest/"PRODUCER.json")
        original=before["constructed_frames"];new=after["constructed_frames"]
        assert len(original)==len(new)==2
        out[case]=[]
        for i,(a,b) in enumerate(zip(original,new)):
            assert a["image_sha256"]==b["image_sha256"]
            assert a["pose"]["target_to_eye_unit"]==b["pose"]["target_to_eye_unit"]
            assert all(common_arrays(a,b).values())
            sample=after["facts"]["focus"]["sample"]["sampled_pixel"] if i==1 else None
            target=req[case]["query"]["objects"][0]["name"]
            rc=[sample["row"],sample["column"]] if sample else None
            image=prior_run.checks.verify_frame(dest,cap,b,target,0,rc)
            assert image["selected_pixels"]==[0,43046][i]
            out[case].append(image)
    prior_run.runner.write(HERE/"WALL_ORDER_REGRESSION.json",out)
    print([(k,[(r["selected_pixels"],r["public_pixel"]) for r in s]) for k,s in out.items()])

if __name__=="__main__":
    main()
