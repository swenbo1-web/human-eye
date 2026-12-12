"""File-pinned, bounded verification only. No imports from the product."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import numpy as np

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107")
FIX=ROOT/"fixture"
PREV=ROOT.with_name("M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")
BASE=ROOT.with_name("M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
PRIOR=ROOT.with_name("M6-PLUGIN-COHERENT-PHOTO-COLOUR-106")
SUBJECTS={"artec":"cases","lee":"lee","holdout":"lee","new":None,"fresh":None}
BRANCHES=("front","paired","interior")
VIEW=("front","oblique")
BOX={"artec":[930,500,1080,660],"lee":[965,570,1065,645]}


def pin(path):
    path=Path(path)
    return {"path":str(path),"bytes":path.stat().st_size,"sha256":sha256(path.read_bytes()).hexdigest()}


def exact(row):
    p=Path(row["path"]).resolve(strict=True)
    inspected=pin(p)
    assert inspected["sha256"]==row["sha256"] and inspected["bytes"]==row["bytes"]
    return p


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path,value):
    path=Path(path)
    assert path.resolve().is_relative_to(FIX)
    with path.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(value,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write("\n")


def folder(name):
    output=(FIX/name).resolve()
    assert output.parent==FIX
    output.mkdir(parents=True)
    return output


def delta(current,rows):
    # current is a top-left RGB array. The ordinary solver uses Blender bottom-left addresses.
    h,w,c=current.shape
    assert c==3 and current.dtype==np.uint8
    x,y=rows[:,0],h-1-rows[:,1]
    assert np.all((x>=0)&(x<w)&(y>=0)&(y<h))
    proposed=current[y,x].astype(np.int64)+rows[:,2:].astype(np.int64)
    bounded=np.clip(proposed,0,255)
    out=current.copy()
    out[y,x]=bounded
    return out,int(np.count_nonzero(bounded!=proposed))


def rgb(path):
    from PIL import Image
    with Image.open(path) as image:
        assert image.mode in ("RGB","RGBA")
        if image.mode=="RGBA":
            assert image.getextrema()[3]==(255,255)
        return np.asarray(image.convert("RGB"))


FIXED_BASE="dcba9c1f087585df5c54806f0739b0f0f3052d0e"
OLD_PRODUCT="99a6eac3de58e32eda8897adfa9a5ee0b6ef3341"
SCORING_CONTRACT="d865ed0784bc6a0b3eb3afbd03a09f91bd627a90"
ORIGINAL_VIEWS={"lee":[[829,243],[725,450],[1017,455]],"holdout":[[729,234]]}
POSES={"artec":"PUBLIC_002.json","lee":"PUBLIC_002.json","holdout":"HOLDOUT.json","new":"NEW.json","fresh":"NEW.json"}


def public(case,control=None,custom=None):
    assert case in SUBJECTS
    stub={'new':PRIOR,'fresh':ROOT}.get(case,BASE)
    path=stub/"source"/POSES[case]
    label='texture'
    if control or custom:
        assert custom
        path=(ROOT/custom).resolve(strict=True)
        assert path.is_relative_to(ROOT/'source') or path.is_relative_to(BASE/'source') or path.is_relative_to(PRIOR/'source')
        if control:
            label=control
    document=read(path)
    family=SUBJECTS[case]
    if family is None:
        family,=[k for k in ('cases','lee') if label in document.get(k,{})]
    entry=document[family][label]
    assert entry["texel_interpolation"]=="Linear"
    box=dict(zip(("x1","y1","x2","y2"),BOX["artec" if family=="cases" else "lee"]))
    return path,entry,box


