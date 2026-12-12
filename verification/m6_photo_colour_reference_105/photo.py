"""Numerical planning test. The estimator sees current mesh and four registered pictures only."""
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")
VIEWS = ("front","oblique")
FLOOR_DN = 8
RULES = ("front", "paired", "interior")


def pin(item):
    p = Path(item["path"])
    with p.open("rb") as stream:
        assert p.stat().st_size==item["bytes"] and hashlib.file_digest(stream,"sha256").hexdigest()==item["sha256"]
    return p


def picture(stamp):
    with Image.open(pin(stamp)) as image:
        assert image.size==(1440,1440)
        return np.array(image.convert("RGB"),dtype=np.int16)


def centres(uv, allowed):
    # Continuous texel-centre to triangle inverse. Only unambiguous interiors.
    for idx in sorted(allowed):
        tri=uv[idx]
        basis=tri[1:]-tri[0]
        if abs(np.linalg.det(basis)) < 1e-8:
            continue
        x0,y0=np.floor(tri.min(axis=0)).astype(int)
        x1,y1=np.ceil(tri.max(axis=0)).astype(int)
        y,x=np.mgrid[y0:y1,x0:x1].reshape(2,-1)
        q=(np.column_stack((x,y))+.5-tri[0])@np.linalg.inv(basis)
        bary=np.column_stack((1-q.sum(axis=1),q))
        valid=bary.min(axis=1)>1.e-7
        if valid.any():
            yield idx, np.column_stack((y[valid],x[valid])),bary[valid]


def fit(mesh, size, allowed, cameras, current, reference, box):
    # No historical model, old texture, known stain mask, centre coordinates or face labels.
    w,h=size
    assert mesh["texel_interpolation"].item()=="Linear"
    uv=mesh["uv"].astype(float).reshape(-1,3,2)*[w,-h]+[0,h]
    matrix=mesh["world"]
    xyz=mesh["points"].astype(float)@matrix[:3,:3].T+matrix[:3,3]
    hits=[]
    for face, yx, bary in centres(uv,allowed):
        hits.extend(zip(yx,bary@xyz[mesh["faces"][face]]))
    keys,xyz=map(np.array,zip(*hits))
    _,inv,count=np.unique(keys,axis=0,return_counts=True,return_inverse=True)
    valid=(count[inv.ravel()]==1)
    signals=[]
    grid=np.array([[0,0]]+[[u,v] for u in (-1,0,1) for v in (-1,0,1) if (u,v)!=(0,0)])
    for view in VIEWS:
        camera=cameras[view]
        pose=np.array(camera["world_camera"])
        local=(xyz-pose[:3,3])@pose[:3,:3]
        size_px=np.array(camera["full_resolution"])
        xy=np.floor(size_px*.5+local[:,:2]*[1,-1]*(size_px[0]/camera["scale"])).astype(int)
        valid &= ((xy>=1)&(xy<size_px-1)).all(axis=1) & (local[:,2]<0)
        if view=="front":
            valid &= ((xy>=[box["x1"],box["y1"]])&(xy<[box["x2"],box["y2"]])).all(axis=1)
        yx=xy[:,None,:]+grid
        x,y=np.clip(yx,0,size_px-1).transpose(2,0,1)
        signals.append(reference[view][y,x]-current[view][y,x])
    samples=np.stack(signals,axis=1)[valid]
    keys=keys[valid]
    output={}
    for name, support in zip(RULES,[samples[:,:1,:1],samples[:,:,:1],samples]):
        high=support.max(axis=(1,2))
        low=support.min(axis=(1,2))
        # Half the smallest consistent photo difference, rounded toward zero.
        step=np.where(low>=FLOOR_DN,low//2,np.where(high<=-FLOOR_DN,-((-high)//2),0))
        rows=(step!=0).any(axis=1)
        output[name]=np.column_stack([keys[rows],step[rows]]).tolist()
    return dict(centres_in_box=len(keys),estimates=output)


def measure(subject):
    item=subject["texture"]
    photo={v:picture(item["views"][v]["file"]) for v in VIEWS}
    ref={v:picture(subject["healthy"]["views"][v]["file"]) for v in VIEWS}
    cameras={v:{k:item["views"][v][k] for k in ("world_camera","full_resolution","scale")} for v in VIEWS}
    for v in VIEWS:
        assert all(subject["healthy"]["views"][v][k]==val for k,val in cameras[v].items())
    with Image.open(pin(item["colour_source"]["current"]["image"])) as picture_header:
        shape=picture_header.size
    allowed=set(item["writable_faces"])-set(item["protected_faces"])
    with np.load(pin(item["native"]),allow_pickle=False) as mesh:
        def solve(refs):
            return fit(mesh,shape,allowed,cameras,photo,refs,subject["box"])
        result=solve(ref)
        result["same_picture"]={k:len(v) for k,v in solve(photo)["estimates"].items()}
        one=solve(dict(front=ref["front"],oblique=photo["oblique"]))
        result["one_view_only"]={k:len(v) for k,v in one["estimates"].items()}
    result["box"]=subject["box"]
    return result


def estimate():
    public=json.loads((ROOT/"source/PUBLIC.json").read_bytes())
    return {name:measure(dict(public[k],box=public[box])) for name,k,box in
            (("Artec","cases","box"),("Lee","lee","lee_box"))}


def score(dataset, proposals):
    def read_layer(which):
        with Image.open(pin(dataset["texture"]["colour_source"][which]["image"])) as im:
            return np.array(im.convert("RGB"),dtype=np.int16)
    current=read_layer("current")
    oracle=read_layer("reference")
    truth=oracle-current
    base=np.abs(truth).sum()
    result={k:v for k,v in proposals.items() if k!="estimates"}
    result["different_texels"]=int((truth!=0).any(axis=2).sum())
    result["input_total_abs_dn"]=int(base)
    result["scores"]={}
    for key, rows in proposals["estimates"].items():
        data=np.array(rows,dtype=np.int32).reshape(-1,5)
        y,x=data[:,0],data[:,1]
        target=truth[y,x]
        correction=data[:,2:]
        assert len(set(zip(y,x)))==len(rows)
        actual=np.clip(current[y,x]+correction,0,255)-current[y,x]
        change=np.abs(target)-np.abs(target-actual)
        result["scores"][key]=dict(proposed=len(rows), true_support=int((target!=0).any(axis=1).sum()),
            normal_texels_proposed=int((target==0).all(axis=1).sum()),
            texels_with_worse_channel=int((change<0).any(axis=1).sum()),
            improved_channels=int((change>0).sum()),worse_channels=int((change<0).sum()),
            recovered_exactly=int(((target!=0).any(axis=1)&(actual==target).all(axis=1)).sum()),
            reduction_fraction=float(change.sum()/base))
    return result


if __name__=="__main__":
    predicted=estimate()
    key=hashlib.sha256(json.dumps(predicted,sort_keys=True).encode()).hexdigest()
    print("Estimates fixed before scoring",key,flush=True)
    dataset=json.loads((ROOT/"source/PUBLIC.json").read_bytes())
    result=dict(scope="Known 104 development inputs only. No occlusion or edit qualification.",
                frozen_estimate_sha256=key,threshold_dn=FLOOR_DN,
                cases={name:score(dataset[k],predicted[name]) for name,k in (("Artec","cases"),("Lee","lee"))})
    (HERE/"PHOTO.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(result["cases"])
