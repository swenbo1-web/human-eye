"""Retrospective public-input outline probe. Numeric values only, no texture writes."""
from collections import Counter
from pathlib import Path
import sys
import numpy as np
import json

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_photo_colour_reference_105"))
from photo import centres
from seed import NAMES, ROOT, read, rgb, checked, lock_hash, NEIGHBOURS, digest

OUT=HERE/"RIM.json"


def sample(im,xy):
    base=np.floor(xy-.5).astype(int)
    u,v=(xy-.5-base).T
    x,y=base.T
    assert (base>=0).all() and (base+1<im.shape[:2][::-1]).all()
    return sum(im[y+j,x+i]*((u if i else 1-u)*(v if j else 1-v))[:,None]
               for i in (0,1) for j in (0,1))


def estimate(name,rows,*,audit=False):
    data=read("source/HOLDOUT.json" if name=="holdout" else "source/PUBLIC_002.json")
    item=data["cases" if name=="artec" else "lee"]["texture"]
    box=data["box" if name=="artec" else "lee_box"]
    active=set(item["writable_faces"])-set(item["protected_faces"])
    image=rgb(checked(item["colour_source"]["current"]["image"]["path"]))
    h,w=image.shape[:2]
    with np.load(checked(item["native"]["path"])) as m:
        uv=m["uv"].astype(float).reshape(-1,3,2)*[w,-h]+[0,h]
        mat=m["world"]
        points=m["points"].astype(float)@mat[:3,:3].T+mat[:3,3]
        faces=m["faces"]
    keys,xyz=map(np.asarray,zip(*[(tuple(reversed(p)),loc) for i,yx,bary in centres(uv,active)
                                  for p,loc in zip(yx,bary@points[faces[i]])]))
    repeated=Counter(map(tuple,keys))
    keep=np.array([repeated[tuple(k)]==1 for k in keys])
    diffs=[]
    for v in ("front","oblique"):
        cam=item["views"][v]
        ref=item["colour_source"]["reference"]["photos"][v]
        assert all(cam[k]==ref["camera"][k] for k in ("world_camera","full_resolution","scale"))
        matrix=np.array(cam["world_camera"])
        pos=(xyz-matrix[:3,3])@matrix[:3,:3]
        res=np.array(cam["full_resolution"])
        xy=pos[:,:2]*[1,-1]*(res[0]/cam["scale"])+.5*res
        keep &= ((xy>=1)&(xy<res-1)).all(1)&(pos[:,2]<0)
        if v=="front":
            keep &= ((xy>=[box["x1"],box["y1"]])&(xy<[box["x2"],box["y2"]])).all(1)
        signals=[sample(rgb(checked(f["file"]["path"])),np.clip(xy,1,res-1)) for f in (ref,cam)]
        diffs.append(signals[0]-signals[1])
    keys=keys[keep]
    cells=[tuple(map(int,p)) for p in keys]
    seed={tuple(r[:2]) for r in rows}
    assert seed<=set(cells)
    vector=np.trunc(np.median([r[3] for r in rows],axis=0)).astype(int)
    assert vector@vector>0
    score={}
    for d in diffs:
        vals=d[keep]@vector
        baseline=np.median([v for p,v in zip(cells,vals) if p in seed])
        assert baseline>0
        for p,v in zip(cells,vals):
            score[p]=min(score.get(p,np.inf),v/baseline)

    # Only test a two-step neighbourhood of publicly nominated interior texels.
    out={}
    for mode,minimum in (("dual_half",.5),("dual_quarter_local_edge",.25)):
        support=set(seed)
        for _ in range(2):
            new=set()
            for x,y in support:
                for dx,dy in NEIGHBOURS:
                    q=(x+dx,y+dy)
                    if score.get(q,0)<minimum:
                        continue
                    if mode.endswith("edge"):
                        border=(image[q[1],q[0]].astype(int)-image[y,x])@vector
                        if abs(border)>vector@vector:
                            continue
                    new.add(q)
            support |= new
        out[mode]=[list(k) for k in sorted(support)]
    if audit:
        # No new visibility claims. Reimpose explicit material and margin refusals
        # observed in 105. Recheck both photo signs on each nonzero channel.
        by_cell=dict(zip(cells,np.stack([d[keep] for d in diffs],axis=1)))
        entry=read("TEST_LOCK.json" if name=="holdout" else "B_LOCK.json")["outputs"][name]
        forecast=read(entry.get("final",entry)["forecast"])
        blocks={tuple(r["texel_top_left"]) for r in forecast["value"]["footprint"]["retained"]
                if r["reason"]!="photo_regression_support"}
        def eligible(p):
            return all(v==0 or (by_cell[p][:,i]*np.sign(v)>0).all() for i,v in enumerate(vector))
        usable={tuple(p) for p in out["dual_quarter_local_edge"]}-blocks
        out["no_known_native_reject"]=[list(p) for p in sorted(usable)]
        out["signed_per_active_channel"]=[list(p) for p in sorted(usable) if eligible(p)]
    return dict(centres=len(cells),seed=len(seed),median=vector.tolist(),supports=out)


def evaluate(name,q):
    vault=json.loads((ROOT/"vault/SCORE.json").read_bytes())[name]
    for k in ("current","clean"):
        assert digest(Path(vault[k]["path"]))==vault[k]["sha256"]
    a,b=[rgb(Path(vault[k]["path"])) for k in ("current","clean")]
    yx=np.argwhere((a!=b).any(2))
    step=np.array(q["median"])
    out={}
    for label,values in q["supports"].items():
        syx=np.array(values)[:,::-1]
        both=np.vstack([syx,yx])
        (y,x),(h,w)=both.min(0)-1,both.max(0)+2
        orig=a[y:h,x:w].astype(int)-b[y:h,x:w]
        residual=orig.copy()
        j,i=syx.T
        residual[j-y,i-x]=np.clip(a[j,i]+step,0,255)-b[j,i]
        bad=np.abs(residual)>np.abs(orig)
        out[label]=dict(members=len(values),normal=int((orig[j-y,i-x]==0).all(1).sum()),
                        worse_channels=int(bad.sum()),untouched_damaged=int(((orig!=0).any(2)&(orig==residual).all(2)).sum()),
                        rgb_l1=[int(np.abs(f).sum()) for f in (orig,residual)],
                        gradient_l1=[sum(int(np.abs(np.diff(f,axis=k)).sum()) for k in (0,1)) for f in (orig,residual)])
    return out


if __name__=="__main__":
    audit="--audit" in sys.argv
    if audit:
        OUT=HERE/"ADMISSIBLE.json"
        sys.argv.remove("--audit")
    frozen=json.loads((HERE/"SEED.json").read_bytes())["frozen"]["inputs"]
    proposals={k:estimate(k,frozen[k]["rows"],audit=audit) for k in NAMES}
    pin=lock_hash(proposals)
    result={"sha256":pin,"frozen":proposals}
    if OUT.exists():
        prior=json.loads(OUT.read_bytes())
        assert pin==prior["sha256"]==lock_hash(prior["frozen"])
    else:
        assert sys.argv[1:]==["--freeze"]
        OUT.write_bytes((json.dumps(result)+"\n").encode())
    print(pin)
    if sys.argv[1:]==["--score"]:
        result["scores"]={k:evaluate(k,proposals[k]) for k in NAMES}
        print(result["scores"])
        OUT.write_bytes((json.dumps(result)+"\n").encode())
