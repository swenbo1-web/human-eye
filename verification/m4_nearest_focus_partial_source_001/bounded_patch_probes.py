"""Bound a next-view diagnostic by the number of distinct confirmed target pixels, using no image for selection."""
from fractions import Fraction as F
from pathlib import Path
from time import perf_counter_ns
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from point_probe import mul,signed
from subpatch_diagnostics import read,write,local_polygon,project_pixel

def project_meshes(capture,pose):
    w,h=pose["size_px"]
    visible={obj["host_id"]:obj["visible_get"] for obj in capture["display_snapshot"]["objects"]}
    tris=[]
    offset=0
    for owner,mesh in enumerate(capture["meshes"]):
        if visible[mesh["object_id"]]:
            points=[]
            for vertex in mesh["vertices"]:
                v=mul(pose["view_matrix"],(*map(F,vertex),F(1)))
                q=mul(pose["projection_matrix"],v)
                assert q[3]==1
                points.append(((q[0]+1)*(w-1)/2,(1-q[1])*(h-1)/2,q[2],-v[2]))
            for i,face in enumerate(mesh["faces"]):
                a,b,c=(points[j] for j in face)
                denom=signed(a,b,c)
                if not denom:continue
                bbox=(min(a[0],b[0],c[0]),max(a[0],b[0],c[0]),min(a[1],b[1],c[1]),max(a[1],b[1],c[1]))
                tris.append((bbox,a,b,c,denom,owner,i,offset+i))
        offset+=len(mesh["faces"])
    return tris

def first_hit(tris,row,col):
    px,py=p=(F(2*col+1,2),F(2*row+1,2))
    matches=[]
    for (xmin,xmax,ymin,ymax),a,b,c,d,owner,face,code in tris:
        if px<xmin or px>xmax or py<ymin or py>ymax:continue
        b0,b1,b2=(signed(b,c,p)/d,signed(c,a,p)/d,signed(a,b,p)/d)
        if min(b0,b1,b2)<0:continue
        z=b0*a[2]+b1*b[2]+b2*c[2]
        if -1<=z<=1:
            matches.append((b0*a[3]+b1*b[3]+b2*c[3],owner,face,code))
    matches.sort()
    if len(matches)>1 and matches[0][0]==matches[1][0] and matches[0][1:]!=matches[1][1:]:
        return None
    return matches[0][1:] if matches else None

def confirm(data,truth,pose,point_budget=64,threshold=16):
    t0=perf_counter_ns()
    slope=[F(p) for p in truth["interior_direction_local"]]
    _,world=local_polygon(data,[p/slope[2] for p in slope[:2]],extra_anchors=True)
    anchors=[project_pixel(pose,p) for p in world]
    triangles=project_meshes(data["capture"],pose)
    t1=perf_counter_ns()
    observed={};hits=0;width,height=pose["size_px"]
    for radius in range(0,max(width,height)):
        offsets=[(r,c) for r in range(-radius,radius+1) for c in range(-radius,radius+1)
                 if max(abs(r),abs(c))==radius]
        for dr,dc in offsets:
            for r0,c0 in anchors:
                r,c=r0+dr,c0+dc
                if not (0<=r<height and 0<=c<width) or (r,c) in observed:continue
                collision=first_hit(triangles,r,c)
                observed[r,c]=collision
                if collision is not None and collision[:2]==(0,0):
                    hits+=1
                if hits>=threshold or len(observed)>=point_budget:
                    return dict(hits=hits,checks=len(observed),lower_bound_achieved=hits>=threshold,
                                prepare_reference_ms=(t1-t0)/1e6,query_reference_ms=(perf_counter_ns()-t1)/1e6),observed
    raise ValueError("Viewport too small")

def main():
    truth=read(HERE/"EXACT_WINDOWS.json");results={}
    for folder in sorted([*(HERE/"calibration").iterdir(),*(HERE/"single_ray_controls").iterdir()]):
        extra=folder.parent.name=="single_ray_controls";key="p34" if extra else folder.name
        data=read(folder/"INPUT.json" if extra else HERE/"holdout_inputs"/(key+".json"))
        frame=read(folder/"FRAME.json")
        rec,observed=confirm(data,truth[key],frame["pose"])
        # Only the adjudicator opens the result arrays, after all query positions were selected.
        with np.load(frame["arrays_path"],allow_pickle=False) as arrays:
            target=(arrays["owners"]==0)&(arrays["triangle_ids"]==arrays["face_patch_offsets"][0])
            rec["image_source_pixels"]=int(target.sum())
            for pos,first in observed.items():
                if first is not None:
                    assert first[0]==int(arrays["owners"][pos]) and first[2]==int(arrays["triangle_ids"][pos])
            assert rec["hits"]<=rec["image_source_pixels"]
        rec["observed_distinct_pixels"]=[list(rc)+[list(o) if o is not None else None] for rc,o in observed.items()]
        results[folder.name]=rec
    write(HERE/"BOUNDED_PATCH_PROBES.json",results)
    print([(k,v["image_source_pixels"],v["hits"],v["checks"],v["lower_bound_achieved"]) for k,v in results.items()])
if __name__=="__main__":main()
