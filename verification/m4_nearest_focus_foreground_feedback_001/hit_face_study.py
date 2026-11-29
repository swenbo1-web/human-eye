"""Study bounded, repeated feedback from actual foreground source triangles on a fixed product-proposed camera."""
from fractions import Fraction as F
from hashlib import sha256
from math import ceil,floor
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from blind_foreground import OLD,read,source,write
from foreground_feedback import project,patch_rows,remove,quantiles,row_limits
from probe_review import geometry,project_meshes,first_depth,signed
from pixel_review import full_mask

def clip(poly,field):
    if not poly:return []
    out=[];a=poly[-1];da=field(a)
    for b in poly:
        db=field(b)
        if (da>0)!=(db>0):
            t=da/(da-db)
            out.append(tuple(x+t*(y-x) for x,y in zip(a,b)))
        if db>0:out.append(b)
        a,da=b,db
    return list(dict.fromkeys(out))

def certified_polygon(projected_target,face):
    # Intersect the actually hit triangle with the camera near/far and strict depth halfspaces.
    a,b,c=projected_target;area=signed(a,b,c)
    if not area:return []
    def delta(p):
        z=sum(t*depth for t,depth in zip((signed(b,c,p)/area,signed(c,a,p)/area,signed(a,b,p)/area),(a[3],b[3],c[3])))
        return z-p[3]-F(1,10**9)
    poly=list(face)
    for field in (lambda p:p[2]+1,lambda p:1-p[2],lambda p:p[3],delta):
        poly=clip(poly,field)
    if len(poly)<3:return []
    assert all(delta(p)>=0 for p in poly)
    return poly

def subtract_poly(rows,poly):
    for r,segs in rows.items():
        span=row_limits(poly,F(2*r+1,2))
        if span:rows[r]=remove(segs,floor(span[0]-F(1,2))+1,ceil(span[1]-F(1,2))-1)

def address_set(rows):
    return {(r,c) for r,segs in rows.items() for a,b in segs for c in range(a,b+1)}

def study(data,pose,face_index,iterative):
    cap=data['capture'];owner,target,rims=geometry(data,cap,"Piece",face_index)
    trgt=project(pose,target)
    rows=patch_rows(pose,[trgt,*[project(pose,p) for p in rims]])
    w,h=pose['size_px']
    for r in ((2*i+1)*h//16 for i in range(8)):
        if r in rows:
            for c in ((2*j+1)*w//16 for j in range(8)):rows[r]=remove(rows[r],c,c)
    tris=project_meshes(cap,pose)  # Reference implementation of the actual all-visible first-depth sampler.
    projections={(o,f):[a,b,c] for _,a,b,c,_,o,f,_ in tris}
    total=0;used=set();points=[];certs=[];per_batch=[];initial=address_set(rows)
    work_ns=0;ever_removed=set();first16=None
    while len(points)<64 and total<16:
        size=min(8 if iterative or not per_batch else 56,64-len(points))
        picks=quantiles(rows,size)
        if not picks:break
        found=[]
        for r,c in picks:
            assert (r,c) in initial and (r,c) not in ever_removed
            d,near=first_depth(tris,r,c)
            winner=min(near) if near else None
            hit=winner==(owner,face_index)
            if winner and not hit and winner not in used and winner not in found:found.append(winner)
            points.append((r,c,hit))
            if hit:
                total+=1
                if total==16:first16=len(points)
            rows[r]=remove(rows[r],c,c)
        before=address_set(rows)
        if iterative or not per_batch:
            for key in found:
                if len(used)>=48:break
                used.add(key);tic=perf_counter_ns()
                poly=certified_polygon(trgt,projections[key])
                if poly:
                    subtract_poly(rows,poly)
                    certs.append(key)
                work_ns+=perf_counter_ns()-tic
        after=address_set(rows);assert after<=before
        ever_removed|=before-after
        per_batch.append(dict(points=len(picks),total_points=len(points),total_hits=total,certified_away=len(before-after),
                              remaining=len(after),observed_faces=len(used)))
    assert len(points)==len({(r,c) for r,c,_ in points})<=64 and len(used)<=48
    # The exhaustive mask is computed only after the feedback policy has finished.
    mask=full_mask(cap,pose,"Piece",face_index)[0]
    for r,c,hit in points:assert hit==bool(mask[r,c]),(r,c,hit)
    assert all(not mask[r,c] for r,c in ever_removed)
    return dict(candidate_centres=len(initial),true_pixels=int(mask.sum()),hits=total,threshold_at=first16,probes=len(points),
                face_visits=len(used),face_certificates=len(certs),discarded=len(ever_removed),
                fractions_and_row_subtraction_ms=work_ns/1e6,batches=per_batch,
                independent_mask_sha256=sha256(np.packbits(mask,bitorder="little").tobytes()).hexdigest())

def run(pick):
    result={}
    for k,t in read(HERE/"TRUTH.json").items():
        data=source(k,HERE)
        if pick=="calibrated":pose=read(HERE/"holdout_runs/CAL"/k/"FRAME.json")["pose"]
        else:
            raw=read(HERE/"holdout_runs/A"/k/"PRODUCER.json")
            local=raw["stages"]["focus_view_direction_selection"]["rectangular_channel"].get("localized_probe",{})
            if not local.get("candidates"):continue
            pose=next(iter(local["candidates"].values()))["pose"]
        result[k]={mode:study(data,pose,t["selected_source_index"],iteration) for mode,iteration in (("one_update",False),("iterative",True))}
    write(HERE/("HIT_FACE_STUDY_"+pick.upper()+".json"),result)
    print([(k,d["one_update"]["threshold_at"],d["iterative"]["threshold_at"],d["iterative"]["hits"]) for k,d in result.items()])
if __name__=="__main__":run(sys.argv[1])
