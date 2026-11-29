"""Independent current-triangle distance, mask, and observable RGB-edge checks."""
from collections import deque
from fractions import Fraction as F
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from independent_inputs import read,write,source,ROOT
from pixel_review import full_mask,check_artifact

def minus(a,b):return tuple(x-y for x,y in zip(a,b))
def plus(a,v,s):return tuple(x+s*y for x,y in zip(a,v))
def dot(a,b):return sum((x*y for x,y in zip(a,b)),F(0))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def sq(a,b):
    v=minus(a,b);return dot(v,v)
def edges(t):return zip(t,t[1:]+t[:1])
def tri_xyz(m,row):return tuple(tuple(map(F,m["vertices"][i])) for i in m["faces"][row])

def point_segment(p,a,b):
    d=minus(b,a);n=dot(d,d)
    t=max(0,min(1,dot(d,minus(p,a))/n)) if n else 0
    q=plus(a,d,t)
    return sq(p,q)

def inside(q,tri,n):
    return all(dot(cross(minus(b,a),minus(q,a)),n)>=0 for a,b in edges(tri))

def point_face(p,tri):
    a,b,c=tri
    n=cross(minus(b,a),minus(c,a));norm=dot(n,n)
    if norm:
        height=dot(n,minus(p,a))
        q=plus(p,n,-height/norm)
        if inside(q,tri,n):return height*height/norm
    return min(point_segment(p,*edge) for edge in edges(tri))

def pierces(a,b,tri):
    root,v,w=tri;n=cross(minus(v,root),minus(w,root));d=minus(b,a)
    det=dot(d,n)
    if not det:return False
    s=dot(minus(root,a),n)/det
    return 0<=s<=1 and inside(plus(a,d,s),tri,n)

def tri_distance2(aa,bb):
    if any(pierces(*e,bb) for e in edges(aa)) or any(pierces(*e,aa) for e in edges(bb)):return F(0)
    ds=[point_face(v,bb) for v in aa]+[point_face(v,aa) for v in bb]
    for p,q in edges(aa):
        for a,b in edges(bb):
            u,v,z=minus(q,p),minus(b,a),minus(p,a);uu,vv,uv=dot(u,u),dot(v,v),dot(u,v)
            denom=uu*vv-uv*uv
            if denom:
                uz,vz=dot(u,z),dot(v,z)
                s=(uv*vz-vv*uz)/denom;t=(uu*vz-uv*uz)/denom
                if 0<=s<=1 and 0<=t<=1:ds.append(sq(plus(p,u,s),plus(a,v,t)))
    return min(ds)

def nearest(cap,target,reference):
    a,=[m for m in cap["meshes"] if m["name"]==target]
    b,=[m for m in cap["meshes"] if m["name"]==reference]
    ds={(i,j):tri_distance2(tri_xyz(a,i),tri_xyz(b,j)) for i in range(len(a["faces"])) for j in range(len(b["faces"]))}
    best=min(ds.values())
    return best,[(i,j) for (i,j),v in ds.items() if v==best]

def witness(current,cap,names,truth):
    expected,pairs=truth
    a,b=names
    facts=current["nearest_surface"];raw=facts["witness"];distance=sqrt(expected)
    assert abs(facts["distance_m"]-distance)<=1e-12
    endpoints=[];labels=[]
    for side,who in (("a",a),("b",b)):
        x=raw[side];m,=[m for m in cap["meshes"] if m["name"]==who]
        row=x["source_triangle_index"];point=tuple(map(F,x["point_m"]));face=tri_xyz(m,row)
        assert x["host_id"]==m["object_id"] and x["instance_id"]==cap["host_identity"]["object_instances"][m["object_id"]]
        assert point_face(point,face)<F(1,10**23)
        endpoints.append(point);labels.append(row)
    assert tuple(labels) in pairs and labels[0]==current["primary_source_triangle_index"]
    assert abs(sqrt(sq(*endpoints))-distance)<=2e-12
    return dict(distance_m=distance,exact_squared_m2=str(expected),nearest_source_pair=labels,
                valid_source_pairs=pairs,actual_points_m=[list(map(float,z)) for z in endpoints])

def components(mask):
    pending=set(map(tuple,np.argwhere(mask)));sizes=[]
    while pending:
        pixels=deque([pending.pop()]);size=0
        while pixels:
            r,c=pixels.popleft();size+=1
            for rc in ((r-1,c),(r,c-1),(r+1,c),(r,c+1)):
                if rc in pending:pending.remove(rc);pixels.append(rc)
        sizes.append(size)
    return sorted(sizes,reverse=True)

def contrast(cap,name,face,frame):
    owner,=[i for i,m in enumerate(cap["meshes"]) if m["name"]==name]
    path=Path(frame["image_path"])
    assert sha256(path.read_bytes()).hexdigest()==frame["image_sha256"]
    with Image.open(path) as png:rgb=np.asarray(png.convert("RGB"),dtype=np.int16)
    with np.load(frame["arrays_path"],allow_pickle=False) as maps:
        assert np.array_equal(maps["color"][...,:3],rgb)
        mask=(maps["owners"]==owner)&(maps["triangle_ids"]==maps["face_patch_offsets"][owner]+face)
        pos=np.argwhere(mask)
        depth=maps["depth"]
        counts=changed=threshold=0;scores=[]
        for lo,hi in ((np.s_[1:,:],np.s_[:-1,:]),(np.s_[:,1:],np.s_[:,:-1])):
            e=mask[lo]^mask[hi]
            ds=np.max(np.abs(rgb[lo][e]-rgb[hi][e]),axis=1) if e.any() else np.array([],dtype=int)
            counts+=len(ds);changed+=np.count_nonzero((depth[lo]!=depth[hi])&e);threshold+=np.count_nonzero(ds>=8)
            scores.extend(ds.tolist())
    return dict(selected=len(pos),four_connected_components=components(mask),boundary_edges=counts,
                differing_RGB=sum(v>0 for v in scores),RGB_step_at_least_8=int(threshold),
                differing_depth=int(changed),max_RGB_step=max(scores,default=None),
                median_RGB_step=float(np.median(scores)) if scores else None,
                bounds_rc=[pos.min(axis=0).tolist(),pos.max(axis=0).tolist()] if len(pos) else None,
                image_sha256=frame["image_sha256"],mask_sha256=sha256(np.packbits(mask,bitorder="little").tobytes()).hexdigest())

def adjusted_calibration(site):
    # In the pinned t08 mesh the slanted intruding face belongs to Piece and changes its actual nearest face.
    # Retain the original planned row-1 calibration as a separate, off-task control.
    sys.path.insert(0,str(site.resolve(strict=True)))
    from human_eye_plugin.source_region import prepare_region,display_state,_region_image_store,_capture_region_frame
    case=source("t08",HERE);cap=case["capture"];distance,pairs=nearest(cap,"Piece","Reference")
    assert pairs==[(18,0)] and sqrt(distance)<.25
    loc=HERE/"calibration_reconciliation"/"t08";loc.mkdir(parents=True,exist_ok=False)
    display=display_state(cap)
    p=prepare_region(cap,{"region":{"object":{"name":"Piece"},"source_triangle_indices":[18]}},
                     _camera_directions=[("CALIBRATION",case["clear_direction_world"])])
    p.images=_region_image_store(p,loc,display)
    work={n:0 for n in ("raster_attempts","raster_completed","PNG_bytes","NPZ_bytes","array_payload_bytes",
                        "local_verified_images","temporary_encoded_archive_bytes","frame_array_decodes","fresh_payload_reuses")}
    frame,sample=_capture_region_frame(p,"CALIBRATION",None,display,work,{},None,lambda _:None,
                                      sampled_pixel=True,primary_source_triangle_index=18)
    write(loc/"FRAME.json",frame);write(loc/"SAMPLE.json",sample)
    checked=check_artifact(loc,cap,frame,"Piece",18)
    stats=contrast(cap,"Piece",18,frame)
    assert checked["selected_pixels"]==stats["selected"]==sample["selected_surface_pixels"] and work["raster_completed"]==1
    write(loc/"RECONCILIATION.json",dict(exact_nearest_squared_m2=str(distance),winning_source_pairs=pairs,
             calibrated_direction=case["clear_direction_world"],engineering_input_unchanged=True,original_design_row=1,
             original_calibration=read(HERE/"holdout_runs/CAL/t08/SAMPLE.json"),revised=stats,frame=checked,work=work))
    print(pairs,sqrt(distance),stats["selected"])

if __name__=="__main__":adjusted_calibration(Path(sys.argv[1]))
