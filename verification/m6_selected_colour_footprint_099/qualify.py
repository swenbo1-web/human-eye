"""Intersect full nearest-sample texel footprints with the actual 094 model selection and render two controls."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parent/"m6_skin_appearance_layer_094_review"))
from review import BLENDER, PUB, RUN, checked, coverage, formal_rpc, projected, read, rgb


def clip_cell(uv, x, y):
    """Clip in UV using rational arithmetic, carrying exact triangle barycentric weights."""
    poly=[(*[Fraction(float(z)) for z in row],*[Fraction(int(i==j)) for j in range(3)]) for i,row in enumerate(uv)]
    for dim,bound,sense in ((0,x,1),(0,x+1,-1),(1,y,1),(1,y+1,-1)):
        out=[]
        for a,b in zip(poly[-1:]+poly[:-1],poly):
            da,db=sense*(a[dim]-bound),sense*(b[dim]-bound)
            if (da<0)!=(db<0):
                k=da/(da-db)
                out.append(tuple(u+k*(v-u) for u,v in zip(a,b)))
            if db>=0:
                out.append(b)
        poly=out
    return np.array([[float(k) for k in row[2:]] for row in poly])


def membership(data, spec, damaged, box, shape):
    h,w=shape
    owner_list=coverage(data["uv"],damaged,w,h)
    assert all(len(rows) for rows in owner_list)
    tex=data["uv"].astype(float)*[w,h]
    tex[:,:,1]=h-tex[:,:,1]
    allowed=set(spec["writable_faces"])-set(spec["protected_faces"])
    camera=spec["views"]["front"]
    pixels=projected(data["world"][data["tri"]],camera)
    min_xy=np.array([box["x1"],box["y1"]])
    max_xy=np.array([box["x2"],box["y2"]])
    owner_ids=set(int(row) for rows in owner_list for row in rows)
    complete=[i for i in owner_ids if np.all(pixels[i]>min_xy) and np.all(pixels[i]<max_xy)]
    footprints=[]
    for (y,x),owners in zip(damaged,owner_list):
        pieces=[]
        for face in owners:
            weights=clip_cell(tex[face],int(x),int(y))
            assert len(weights) and np.max(np.abs(weights.sum(1)-1))<1.e-12
            pieces.append(weights @ pixels[face])
        points=np.vstack(pieces)
        assert np.isfinite(points).all()
        margin=float(min(np.min(points-min_xy),np.min(max_xy-points)))
        outside=bool(np.any(points.max(0)<min_xy) or np.any(points.min(0)>max_xy))
        footprints.append(dict(y=int(y),x=int(x),eligible=bool(set(owners)<=allowed),
                               margin=margin,obviously_disjoint=outside,faces=sorted(map(int,owners))))
    return footprints,sorted(owner_ids),complete


def blender(work,mode,job):
    (work/"job.json").write_text(json.dumps(job),encoding="utf-8")
    done=subprocess.run([BLENDER,"-b","--factory-startup","--disable-autoexec","-t","3","--python-exit-code","13",
                         "-P",str(HERE/"scene.py"),"--",mode,str(work)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                        timeout=160,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    assert done.returncode==0,done.stdout.decode(errors="replace")[-2500:]
    return read(work/"scene.json")


def differences(a,b,mask):
    d=np.abs(a.astype(np.int16)-b.astype(np.int16)).max(axis=2)[mask]
    return dict(changed=int(np.count_nonzero(d)),at_least_four=int(np.count_nonzero(d>=4)),max_dn=int(d.max(initial=0)))


def run():
    cases=read(PUB)["cases"]
    spec=cases["texture"]
    raw,wire=formal_rpc("s01")
    box=raw["selection"]["box"]
    assert raw["selection"]["photo_sha256"]==spec["views"]["front"]["file"]["sha256"]
    before=rgb(checked(spec["colour_source"]["current"]["image"]))
    ref=rgb(checked(spec["colour_source"]["reference"]["image"]))
    changed=np.argwhere(np.any(before!=ref,axis=2))
    control=read(HERE.parent/"m6_skin_appearance_layer_094_review"/"DELIVERIES.json")["cases"]
    with TemporaryDirectory(prefix="m6-099-colour-scope-") as folder:
        work=Path(folder)
        native=blender(work,"extract",dict(blend=str(checked(spec["blend"])),object=spec["object_name"],
                                           camera=spec["views"]["front"],archive=str(checked(spec["native"]))))
        with np.load(work/"surface.npz",allow_pickle=False) as data:
            rows,old_owners,whole=membership(data,spec,changed,box,before.shape[:2])
        eligibility={str(guard):sum(r["eligible"] and r["margin"]>guard for r in rows) for guard in (0,1,2)}
        # Two source pixels of inset for this planning render. The implementation must qualify its actual sampler.
        select=[r for r in rows if r["eligible"] and r["margin"]>2.]
        assert len(select)>0 and not whole
        new_owners=sorted({i for r in select for i in r["faces"]})
        assert old_owners==control["texture"]["ownership"]["surface_owners_actual"]
        after=before.copy()
        for r in select:
            y,x=r["y"],r["x"]
            after[y,x]=ref[y,x]
        Image.fromarray(after).save(work/"partial.png")
        comparisons={}
        for label in ("texture","shared"):
            c=control[label]
            assert sha256(Path(c["path"]).read_bytes()).hexdigest()==c["sha256"]
            job=dict(blend=c["path"],object=spec["object_name"],slot=spec["material_slot"],
                     old_owners=old_owners,new_owners=new_owners)
            actual=blender(work,"render",job)
            photos={}
            for role in ("front","oblique"):
                prev=rgb(work/f"original_{role}.png")
                now=rgb(work/f"partial_{role}.png")
                expected=rgb(checked(cases[label]["views"][role]["file"]))
                assert np.array_equal(prev,expected)
                all_pixels=np.ones(prev.shape[:2],dtype=bool)
                row=dict(whole=differences(prev,now,all_pixels))
                if role=="front":
                    inbox=np.zeros_like(all_pixels)
                    inbox[box["y1"]:box["y2"],box["x1"]:box["x2"]]=True
                    row["outside_original_box"]=differences(prev,now,~inbox)
                    row["inside_original_box"]=differences(prev,now,inbox)
                if label=="texture":
                    healthy=rgb(checked(cases["healthy"]["views"][role]["file"]))
                    row["source_vs_healthy"]=differences(prev,healthy,all_pixels)
                    row["result_vs_healthy"]=differences(now,healthy,all_pixels)
                    row["moved_previously_equal_pixels"]=differences(prev,now,np.all(prev==healthy,axis=2))
                else:
                    xy=projected(np.array(c["cold"]["shared_world"]),cases[label]["views"][role])
                    center=xy.mean(0)
                    xy=xy[np.argsort(np.arctan2(xy[:,1]-center[1],xy[:,0]-center[0]))]
                    yy,xx=np.ogrid[:prev.shape[0],:prev.shape[1]]
                    mask=all_pixels.copy()
                    for a,b in zip(xy,np.roll(xy,-1,axis=0)):
                        dx,dy=b-a
                        mask&=dx*(yy+.5-a[1])-dy*(xx+.5-a[0])>np.hypot(dx,dy)
                    row["other_object_interior_pixels"]=int(mask.sum())
                    row["other_object_changes"]=differences(prev,now,mask)
                photos[role]=row
            comparisons[label]=dict(actual=actual,photos=photos)
        return dict(ordinary_094=wire,selection=box,old_measured=raw["layers"]["base_colour"],
                    source_faces=native["face_count"],source_render=native["render_engine"],filter_size_px=native["filter_size_px"],
                    total_changed=len(changed),all_owners=len(old_owners),owners_wholly_in_box=len(whole),
                    eligible_texels_by_screen_inset_px=eligibility,used_inset_px=2,changed_texels=len(select),
                    corrected_owner_faces=len(new_owners),remaining_texels=len(changed)-len(select),comparisons=comparisons,
                    scope="Private counterfactual using real input, packed research materials and actual matched renders. No new ordinary product result.")


if __name__=="__main__":
    result=run()
    (HERE/"QUALIFICATION.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
