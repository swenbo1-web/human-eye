"""Freeze estimates only. No access to old texture data or to scoring."""
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
SRC = ROOT/"source"
sys.path.insert(0, str(HERE.parents[1]/"human_eye_plugin"))
import local_refine_photo_estimate as method


def pin(path):
    with path.open("rb") as file:
        return dict(path=str(path), sha256=hashlib.file_digest(file, "sha256").hexdigest(), bytes=path.stat().st_size)


def freeze(family, folder):
    started=perf_counter_ns()
    name="PUBLIC_002" if family=="development" else "HOLDOUT"
    manifest=SRC/(name+".json")
    data=json.loads(manifest.read_bytes())
    sources=[pin(manifest)]
    outputs=[]
    def path(p):
        f=Path(p["path"]).resolve(strict=True)
        assert f.is_relative_to(SRC)
        rec=pin(f)
        assert rec["sha256"]==p["sha256"]
        sources.append(rec)
        return f

    def rgb(stamp):
        with Image.open(path(stamp)) as im:
            assert im.size==(1440,1440)
            return np.asarray(im.convert("RGB"))

    for role in (("artec","lee") if family=="development" else ("holdout",)):
        src=data["cases" if role=="artec" else "lee"]["texture"]
        current=src["colour_source"]["current"]
        ref=src["colour_source"]["reference"]
        assert "texture" not in ref
        with Image.open(path(current["image"])) as atlas:
            size=atlas.size
        with np.load(path(src["native"]),allow_pickle=False) as rows:
            mesh={k:rows[k] for k in ("points","world","uv","faces")}
            assert rows["texel_interpolation"].item()=="Linear"
        mesh["world_points"]=mesh["points"].astype(float)@mesh["world"][:3,:3].T+mesh["world"][:3,3]
        mesh["loops"]=np.arange(len(mesh["uv"])).reshape(-1,3)
        assert mesh["loops"].shape==mesh["faces"].shape
        photos={v:(rgb(src["views"][v]["file"]),rgb(ref["photos"][v]["file"])) for v in method.VIEWS}
        cameras={v:ref["photos"][v]["camera"] for v in method.VIEWS}
        assert all(all(src["views"][v][k]==a for k,a in cam.items()) for v,cam in cameras.items())
        allowed=set(src["writable_faces"])-set(src["protected_faces"])
        box=data["box" if role=="artec" else "lee_box"]
        keys,_,_,loc=method.correspond(mesh,size,allowed,cameras,"front",box,lambda:None)
        residuals=method.signals(loc,photos,lambda:None)
        choices={}
        for key,signal in zip(("front","paired","interior"),(residuals[:,:1,:1],residuals[:,:,:1],residuals),strict=True):
            delta=method.step(signal)
            choices[key]=np.column_stack((keys,delta))[delta.any(1)].astype("<i4")
        out=folder/(role+".npz")
        with out.open("xb") as handle:
            np.savez(handle,**choices)
        receipt={**pin(out),"centres":len(keys),"box":box,
                 "steps":{k:{"n":len(a),"sha256":hashlib.sha256(a.tobytes()).hexdigest()} for k,a in choices.items()}}
        outputs.append(receipt)
        print(role,len(keys),[len(a) for a in choices.values()])
    record=dict(code=[pin(HERE/"estimates105.py"),pin(Path(method.__file__))],sources=sources,outputs=outputs,
                basis="x y from bottom left of native atlas then bounded RGB increments before gamut clipping",
                elapsed_ns=perf_counter_ns()-started)
    f=folder/(family.upper()+".json")
    with f.open("xb") as out:
        out.write(json.dumps(record,sort_keys=True,indent=2).encode())
    print(pin(f))


if __name__=="__main__":
    _, mode, gen=sys.argv
    assert mode in ("development","holdout") and gen.isalnum()
    dst=ROOT/"estimates"/gen
    dst.mkdir(exist_ok=True,parents=True)
    if mode=="holdout":
        doc=json.loads((dst/"DEVELOPMENT.json").read_bytes())
        assert doc["code"][1]==pin(Path(method.__file__))
    freeze(mode,dst)
