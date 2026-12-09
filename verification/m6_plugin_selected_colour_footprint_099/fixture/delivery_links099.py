"""Verify linked real 099 ordinary full-size photos against independent cold opens."""
from hashlib import file_digest
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099")
LABELS = {
    "front_before": ("front","off"), "target_angle_before": ("oblique","off"),
    "front_preview": ("front","on"), "target_angle_preview": ("oblique","on"),
}


def pin(path):
    with path.open("rb") as stream:
        return {"path":str(path),"bytes":path.stat().st_size,"sha256":file_digest(stream,"sha256").hexdigest()}


def verify_one(slot, native):
    result=json.loads(slot.read_bytes())
    cold=json.loads(native.read_bytes())
    actual={x["role"]:x for x in result["review_originals"]}
    assert set(actual)==set(LABELS)
    compiled={}
    for role,(pose,state) in LABELS.items():
        current=actual[role]
        file=Path(current["path"]).resolve()
        rel=file.relative_to(ROOT.resolve())
        assert "delivery" in rel.parts and file.suffix==".png"
        inspection=cold["original_photographs"][state][pose]["file"]
        counterpart=Path(inspection["path"])
        assert all(pin(file)[item]==current[item] for item in ("bytes","sha256"))
        assert pin(counterpart)==inspection
        with Image.open(file) as first, Image.open(counterpart) as second:
            a,b=[np.asarray(q.convert("RGB")) for q in (first,second)]
            assert a.shape==b.shape==(1440,1440,3)
        mismatch=int(np.count_nonzero(np.any(a!=b,axis=2)))
        assert mismatch==0
        compiled[role]={"exact_actual_delivery":pin(file),"independent_cold_image":inspection,
                        "decoded_max_difference_dn":0,"width_height":[1440,1440]}
    return {"actual_terminal_slot":pin(slot),"cold_geometry_binding":pin(native),"verified":compiled}


def main(files):
    output=Path(files[0])
    remaining=[Path(f) for f in files[1:]]
    assert len(remaining)%2==0
    results=[verify_one(a,b) for a,b in zip(remaining[::2],remaining[1::2],strict=True)]
    with output.open("x",encoding="utf8",newline="\n") as stream:
        json.dump({"cases":results,"independent_model_evidence":False,
                   "scope":"Actual archived ordinary original links, compared to decoded pixels from separate Blender reopening."},
                  stream,ensure_ascii=False,indent=2)
        stream.write("\n")


if __name__=="__main__":
    main(sys.argv[1:])
