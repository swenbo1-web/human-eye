"""Supplementary origin audit on closed observations. No producer import."""
from pathlib import Path
import sys
import json
import hashlib

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from stage import verified, pin, save, need


def first(mesh, view, clip, x, y):
    width,height = view["full_resolution"]
    need(width==height, "non-square")
    pose = np.asarray(view["world_camera"])
    start = (pose @ np.array([(x/width-.5)*view["scale"],(.5-y/height)*view["scale"],0.,1.]))[:3]
    ray = -pose[:3,2]
    tri = mesh["world"][mesh["triangles"]]
    v,e,f = tri[:,0,:],tri[:,1,:]-tri[:,0,:],tri[:,2,:]-tri[:,0,:]
    h=np.cross(ray,f)
    det=np.sum(e*h,axis=1)
    active=np.nonzero(det)[0]
    h=h[active]
    diff=start-v[active]
    cross=np.cross(diff,e[active])
    uvw=np.stack(((diff*h).sum(axis=1),(cross*ray).sum(axis=1),(cross*f[active]).sum(axis=1)),axis=1)
    u,v,t=(uvw/det[active,None]).T
    hits=np.flatnonzero((u>=0)&(v>=0)&(1-u-v>=0)&(t>=clip[0])&(t<=clip[1]))
    need(len(hits)>0,"no_hit")
    order=hits[np.argsort(t[hits])]
    n=order[0]
    need(len(order)==1 or t[order[1]]>t[n]+1.e-10,"no_unique_first")
    i=int(active[n])
    w=np.array([1-u[n]-v[n],u[n],v[n]])
    return dict(triangle_index=i,point=(start+t[n]*ray).tolist(),weights=w.tolist(),
                nearest_depth=float(t[n]),hit_count=len(hits),ray_xy=[x,y])


def audit(seal, requested):
    raw=json.loads(verified(seal["observation"]).read_bytes())
    req=raw["request"]["origin_xy_px"]
    anchor=raw["anchor"]
    need(req==requested==anchor["origin_xy_px"] and req==anchor["current_front_xy_px"],"wrong_coordinate")
    reg=json.loads(verified(seal["registration"]).read_bytes())
    info=json.loads(verified(reg["input"]).read_bytes())
    i=anchor["triangle_index"]
    output={}
    for k in ["current","historical"]:
        with np.load(verified(info["files"][k]["native"]),allow_pickle=False) as archive:
            mesh=dict(archive)
        face=mesh["triangles"][i]
        need(face.tolist()==anchor["vertex_indices"] and mesh["polygons"][i]==anchor["polygon_index"]
             and mesh["material_slots"][i]==anchor["material_slot"] and
             mesh["triangle_loops"][i].tolist()==anchor["loop_indices"],"wrong_face")
        p=np.asarray(anchor[k+"_world_m"])
        need(np.linalg.norm(np.array(anchor["barycentric"])@mesh["world"][face]-p)<1.e-14,"not_barycentric")
        cap=json.loads(verified(reg["capture"][k]).read_bytes())
        for v in ("front","oblique"):
            view=raw["sources"][k]["views"][v]
            cam,=[c for c in cap["cameras"] if c["world_camera"]==view["world_camera"]]
            if v=="oblique":
                x,y,z,_=np.linalg.solve(np.array(view["world_camera"]),np.r_[p,1])
                xy=[float((x/view["scale"]+.5)*view["full_resolution"][0]),
                    float((.5-y/view["scale"])*view["full_resolution"][1])]
            else:
                xy=req
            hit=first(mesh,view,cam["clip"],*xy)
            hit["world_error_m"]=float(np.linalg.norm(np.array(hit["point"])-p))
            hit["weight_error"]=float(np.max(abs(np.array(hit["weights"])-anchor["barycentric"])))
            need(hit["triangle_index"]==i and hit["world_error_m"]<1.e-13 and hit["weight_error"]<1.e-10,
                 "no_surface_reconfirmation")
            output[k+"."+v]=hit
    return dict(anchor=anchor,observation=seal["observation"],rays=output)


def main(root,out):
    plan=json.loads((root/"variable"/"PLAN.json").read_bytes())["origins"]
    xy=json.loads((root/"CONTRACT.json").read_bytes())["request"]["origin_xy_px"]
    found={}
    for k in ["nasal","g010","g011","micro","H1","H2",*plan]:
        s=root/"variable"/k/"SEAL.json" if k in plan else root/k/"SEAL.json"
        found[k]=audit(json.loads(s.read_bytes()),plan.get(k,xy))
    variable=["nasal",*plan]
    mismatches=[]
    for k in variable:
        for t in variable:
            if k!=t:
                request=plan.get(t,xy)
                receipt=found[k]["anchor"]
                need(receipt["origin_xy_px"] != request, "unseparated_receipt")
                mismatches.append(dict(returned=k,requested=t,
                   same_triangle=receipt["triangle_index"]==found[t]["anchor"]["triangle_index"],
                   min_world_gap_mm=float(np.linalg.norm(np.subtract(receipt["current_world_m"],
                                    found[t]["anchor"]["current_world_m"]))*1000)))
    summary=dict(paired=len(found),rays=sum(len(z["rays"]) for z in found.values()),
        maximum_world_error_m=max(h["world_error_m"] for d in found.values() for h in d["rays"].values()),
        coordinate_binding_controls=len(mismatches),cross_coordinate_cases=mismatches,results=found)
    print(json.dumps(save(out,summary)))


if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
