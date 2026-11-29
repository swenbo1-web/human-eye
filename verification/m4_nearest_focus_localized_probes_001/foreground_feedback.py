"""Offline fixed-camera study of using observed small foreground objects to choose the remaining sample locations."""
from bisect import bisect_right
from fractions import Fraction as F
from math import ceil, floor
from pathlib import Path
from time import perf_counter_ns
import argparse
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from probe_review import first_depth,project_meshes,geometry
from pixel_review import full_mask
from holdout_experiment import source,read,write
from point_probe import mul,signed
MAX_FACE_VISITS=48
MAX_SAMPLES=64

def project(pose,points):
    w,h=pose["size_px"];out=[]
    for p in points:
        cam=mul(pose["view_matrix"],(*map(F,p),F(1)))
        norm=mul(pose["projection_matrix"],cam)
        assert norm[3]==1
        out.append(((1+norm[0])*(w-1)/2,(1-norm[1])*(h-1)/2,norm[2],-cam[2]))
    return out

def row_limits(poly,y):
    if y<=min(p[1] for p in poly) or y>=max(p[1] for p in poly):return None
    xx=[]
    for a,b in zip(poly,poly[1:]+poly[:1]):
        if a[1]!=b[1] and min(a[1],b[1])<=y<=max(a[1],b[1]):
            xx.append(a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]))
    if len(xx)<2:return None
    return (min(xx),max(xx))

def patch_rows(pose,poly):
    w,h=pose["size_px"];res={}
    lo=max(0,1+floor(max(min(q[1] for q in ring) for ring in poly)-F(1,2)))
    hi=min(h-1,ceil(min(max(q[1] for q in ring) for ring in poly)-F(1,2))-1)
    for r in range(lo,hi+1):
        ranges=[row_limits(p,F(2*r+1,2)) for p in poly]
        if None in ranges:continue
        left=max(0,floor(max(a for a,b in ranges)-F(1,2))+1)
        right=min(w-1,ceil(min(b for a,b in ranges)-F(1,2))-1)
        if left<=right:res[r]=[(left,right)]
    return res

def remove(intervals,lo,hi):
    if lo>hi:return intervals
    out=[]
    for l,r in intervals:
        if lo>r or hi<l:out.append((l,r));continue
        if l<lo:out.append((l,lo-1))
        if hi<r:out.append((hi+1,r))
    return out

def quantiles(rows,limit):
    spans=[(r,a,b) for r,parts in rows.items() for a,b in parts]
    ends=[];n=0
    for _,a,b in spans:
        n+=b-a+1;ends.append(n)
    take=min(limit,n);out=[]
    for i in range(take):
        j=(2*i+1)*n//(2*take)
        k=bisect_right(ends,j)
        r,a,_=spans[k]
        out.append((r,a+j-(ends[k-1] if k else 0)))
    assert len(out)==len(set(out))
    return out

def front_triangles(pose,cap,objects,target,row):
    selected=cap["meshes"][target]
    tri=project(pose,[selected["vertices"][v] for v in selected["faces"][row]])
    a,b,c=tri
    area=signed(a,b,c)
    if not area:return [],0
    # For an orthographic camera, both planar depths are affine over each projected face.
    # Positivity at every blocker vertex gives a strict depth certificate on the whole face.
    def source_z(v):
        weights=(signed(b,c,v)/area,signed(c,a,v)/area,signed(a,b,v)/area)
        return sum(t[3]*w for t,w in zip(tri,weights))
    blockers=[];checked=0
    for j in sorted(objects):
        m=cap["meshes"][j]
        if len(m["faces"])>MAX_FACE_VISITS-checked:continue
        pts=project(pose,m["vertices"])
        for face,ids in enumerate(m["faces"]):
            checked+=1
            if (j,face)==(target,row):continue
            block=[pts[i] for i in ids]
            if signed(*block)==0 or any(not -1<=v[2]<=1 or v[3]<=0 for v in block):continue
            if all(v[3]<source_z(v)-F(1,1000000000) for v in block):blockers.append(block)
    return blockers,checked

def analyze(cap,who,row,tri,rims,pose):
    owner,=[i for i,m in enumerate(cap["meshes"]) if m["name"]==who]
    t0=perf_counter_ns()
    source_poly=[project(pose,q) for q in [tri,*rims]]
    allowed=patch_rows(pose,source_poly)
    w,h=pose["size_px"]
    for r in ((2*i+1)*h//16 for i in range(8)):
        if r in allowed:
            for c in ((2*i+1)*w//16 for i in range(8)):allowed[r]=remove(allowed[r],c,c)
    rays=project_meshes(cap,pose)
    t1=perf_counter_ns()
    def hit(rc):
        d,near=first_depth(rays,*rc)
        is_target=near=={(owner,row)}
        return is_target,({o for o,f in near if (o,f)!=(owner,row)} if d is not None else set())
    def probe_many(positions):
        return [(r,c,*hit((r,c))) for r,c in positions]
    rows={r:list(segs) for r,segs in allowed.items()}
    first=probe_many(quantiles(rows,8))
    for r,c,_,_ in first:rows[r]=remove(rows[r],c,c)
    observed={o for _,_,_,os in first for o in os}
    t2=perf_counter_ns()
    blocks,faces=front_triangles(pose,cap,observed,owner,row)
    for r,segs in rows.items():
        y=F(2*r+1,2)
        for poly in blocks:
            span=row_limits(poly,y)
            if span:
                lo,hi=span
                segs=remove(segs,floor(lo-F(1,2))+1,ceil(hi-F(1,2))-1)
        rows[r]=segs
    t3=perf_counter_ns()
    rest=probe_many(quantiles(rows,MAX_SAMPLES-len(first)))
    t4=perf_counter_ns()
    original=probe_many(quantiles(allowed,MAX_SAMPLES))
    adaptive=first+rest
    assert len({(r,c) for r,c,_,_ in adaptive})==len(adaptive)<=MAX_SAMPLES
    def view(p):
        n=0;first16=None
        for i,(_,_,ok,_) in enumerate(p,1):
            n+=int(ok)
            if n==16 and first16 is None:first16=i
        return dict(points=[[r,c,ok] for r,c,ok,_ in p],count=len(p),hits=n,threshold_at=first16)
    count=lambda rows:sum(b-a+1 for parts in rows.values() for a,b in parts)
    return dict(candidate_cells=count(allowed),first_sample_owners=sorted(observed),foreground_faces_visited=faces,
                certified_foreground_triangles=len(blocks),cells_after_first_eight_and_subtraction=count(rows),
                evenly_spread=view(original),foreground_feedback=view(adaptive),
                reference_timing_ms=dict(project_and_support=(t1-t0)/1e6,initial_rays=(t2-t1)/1e6,
                         certify_and_subtract=(t3-t2)/1e6,finish_rays=(t4-t3)/1e6))

def run(mode):
    out={}
    for where,keys in ((HERE,("q61","q62","q65","q67","q68","q69","q70","q71","q72")),
                       (HERE/"threshold",("s81","s82","s83","s84"))):
        for k in keys:
            data=source(k,where);cap=data["capture"]
            row=read(where/"TRUTH.json")[k].get("selected_source_index",0)
            owner,tri,rims=geometry(data,cap,"Piece",row)
            if mode=="calibrated":
                frame=read(where/"holdout_runs/CAL"/k/"FRAME.json")
                pose=frame["pose"]
            else:
                producer=read(where/"holdout_runs/B"/k/"PRODUCER.json")
                local=producer["stages"]["focus_view_direction_selection"]["rectangular_channel"]["localized_probe"]
                candidates=local["candidates"]
                if not candidates:continue
                name=next(iter(candidates));pose=candidates[name]["pose"];frame=None
            result=analyze(cap,"Piece",row,tri,rims,pose)
            if frame:
                # Open saved image arrays only after both selectors completed.
                with np.load(frame["arrays_path"],allow_pickle=False) as arr:
                    mask=(arr["owners"]==owner)&(arr["triangle_ids"]==arr["face_patch_offsets"][owner]+row)
                    for method in ("evenly_spread","foreground_feedback"):
                        for r,c,hit in result[method]["points"]:assert bool(mask[r,c])==hit
                    result["true_pixels"]=int(mask.sum())
            else:
                # This check comes after sampling. It never informs either policy's choices.
                mask=full_mask(cap,pose,"Piece",row)[0]
                result["candidate_camera"]=name
                result["true_pixels"]=int(mask.sum())
                result["current_product_points_at_camera"]=len(candidates[name]["samples"])
                result["current_product_hits_at_camera"]=candidates[name]["hits"]
                for method in ("evenly_spread","foreground_feedback"):
                    for r,c,hit in result[method]["points"]:assert bool(mask[r,c])==hit
            out[k]=result
    write(HERE/("FEEDBACK_"+mode.upper()+".json"),out)
    print([(k,v["evenly_spread"]["hits"],v["foreground_feedback"]["hits"],v["foreground_feedback"]["threshold_at"]) for k,v in out.items()])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("mode",choices=("calibrated","candidate"));run(p.parse_args().mode)
