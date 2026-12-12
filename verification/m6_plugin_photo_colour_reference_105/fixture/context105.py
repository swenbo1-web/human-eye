"""File-pinned, bounded verification only. No imports from the product."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import numpy as np

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
FIX=ROOT/"fixture"
PREV=ROOT.with_name("M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")
SUBJECTS={"artec":"cases","lee":"lee","holdout":"lee"}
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


def locked(version,case,expected):
    assert case in SUBJECTS and version in ("v1public","v2public")
    area=ROOT/"estimates"/version
    path=area/("HOLDOUT.json" if case=="holdout" else "DEVELOPMENT.json")
    receipt=pin(path)
    assert receipt["sha256"]==expected
    file=(area/(case+".npz")).resolve(strict=True)
    document=read(path)
    registry=ROOT/"source"/("HOLDOUT.json" if case=="holdout" else "PUBLIC_002.json")
    available=read(registry)
    allow={registry}
    for name in (("holdout",) if case=="holdout" else ("artec","lee")):
        material=available[SUBJECTS[name]]["texture"]
        scope=material["colour_source"]
        allow.update((Path(material["native"]["path"]),Path(scope["current"]["image"]["path"])))
        for role in VIEW:
            allow.update((Path(material["views"][role]["file"]["path"]),
                          Path(scope["reference"]["photos"][role]["file"]["path"])))
    assert set(map(exact,document["sources"]))==allow
    assert all(p.resolve(strict=True).is_relative_to(ROOT/"source") and "development_001" not in p.parts for p in allow)
    announced=[v for v in document["outputs"] if Path(v["path"])==file]
    assert len(announced)==1 and exact(announced[0])==file
    with np.load(file,allow_pickle=False) as data:
        assert set(BRANCHES)<=set(data.files)
        values={k:data[k] for k in BRANCHES}
    result={"lock":receipt,"prediction":pin(file),"methods":{},"restricted_to_registered_public_inputs":True}
    for method,rows in values.items():
        assert rows.ndim==2 and rows.shape[1]==5 and rows.dtype==np.int32
        assert len(set(map(tuple,rows[:,:2])))==len(rows)
        result["methods"][method]={"candidate_count":len(rows),
                                  "sha256_le_int32":sha256(rows.astype("<i4",copy=False).tobytes()).hexdigest()}
        assert announced[0]["steps"][method]=={"n":len(rows),"sha256":result["methods"][method]["sha256_le_int32"]}
    return result,values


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


def public(case):
    registry=ROOT/"source"/("HOLDOUT.json" if case=="holdout" else "PUBLIC_002.json")
    spec=read(registry)[SUBJECTS[case]]["texture"]
    assert spec["texel_interpolation"]=="Linear"
    box=dict(zip(("x1","y1","x2","y2"),BOX[SUBJECTS[case]] if SUBJECTS[case] in BOX else BOX[case]))
    return registry,spec,box
