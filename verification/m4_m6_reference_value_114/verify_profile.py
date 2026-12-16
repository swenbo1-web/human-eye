"""Independent complete-scene geometry for the observed front segments and five points."""
from math import dist
import numpy as np


def check(ok, why):
    if not ok:
        raise ValueError(why)


def trace_front(arrays, camera, view, section):
    """Partition the projected segment by triangle boundaries. No selector imports."""
    points=arrays["world"]
    matrix=np.array(camera["world_camera"])
    cam=(points-matrix[:3,3])@np.linalg.inv(matrix[:3,:3]).T
    n=np.array(view["full_resolution"])
    px=(n*.5 + cam[:,:2]*(n/camera["scale"])*[1,-1])[arrays["triangles"]]
    z=(-cam[:,2])[arrays["triangles"]]
    ab=np.array([section["stations"][i]["pixel"] for i in (0,4)])
    keep=np.flatnonzero(((px.min(1)<=ab.max(0)) & (px.max(1)>=ab.min(0))).all(1))
    p=px[keep]
    lhs=(p[:,1:]-p[:,0:1]).transpose(0,2,1)
    invertible=np.abs(np.linalg.det(lhs))>1e-14
    idx=keep[invertible]
    check(len(idx)>0,"empty chord")
    uv=np.linalg.solve(lhs[invertible],(ab[None]-px[idx,0:1]).transpose(0,2,1))
    w=np.concatenate((1-uv.sum(axis=1,keepdims=True),uv),axis=1)
    steps=w[:,:,1]-w[:,:,0]
    # Clip affine barycentric half-spaces. All tested surfaces are inside
    # the registered clipping volume. Reject a clipped interval explicitly.
    with np.errstate(divide="ignore",invalid="ignore"):
        t=-w[:,:,0]/steps
    a=np.maximum(0,np.where(steps>0,t,-np.inf).max(axis=1))
    b=np.minimum(1,np.where(steps<0,t,np.inf).min(axis=1))
    active=(a+1e-12<b) & np.all((steps!=0)|(w[:,:,0]>=0),axis=1)
    a,b,idx,w=a[active],b[active],idx[active],w[active]
    d=(z[idx,:,None]*w).sum(1)
    boundaries=np.sort(np.unique(np.r_[0.,a,b,1.]))
    path=[]
    for l,r in zip(boundaries,boundaries[1:]):
        if r-l<=1e-11:
            continue
        mid=(l+r)/2
        inside=np.flatnonzero((a<=mid)&(b>=mid))
        check(len(inside)>0,"gap in segment")
        ends=d[inside]@np.array([[1-l,1-mid,1-r],[l,mid,r]])
        check(ends.min()>camera["clip"][0] and ends.max()<camera["clip"][1],"clip")
        winner=np.argmin(ends[:,1])
        check(np.all(ends[winner]<=ends.min(axis=0)+1e-10),"interior occlusion")
        face=int(idx[inside[winner]])
        if not path or path[-1]!=face:
            if path:
                prev=arrays["triangles"][path[-1]].tolist()
                now=arrays["triangles"][face].tolist()
                links=set(zip(prev,prev[1:]+prev[:1])) & set(zip(now[1:]+now[:1],now))
                check(len(links)==1,"no oriented shared edge")
            path.append(face)
    check(section["front_path"]==path and set(arrays["material_slots"][path])=={0},"different front path")
    return len(path)


def station(rays, arrays, p, *, receiver):
    face=p["triangle"]
    check(p["ordered_vertices"]==arrays["triangles"][face].tolist() and
          p["material_slot"]==int(arrays["material_slots"][face]) and
          p["loop_indices"]==arrays["triangle_loops"][face].tolist() and
          p["polygon"]==int(arrays["polygons"][face]) and p["front"]["pixel"]==p["pixel"],"face binding")
    err=[]
    for role, ray in rays.items():
        hit=ray.hit(p[role]["pixel"])
        check(hit is not None and hit["face"]==face==p[role]["triangle"] and
              dist(hit["w"],p["barycentric"])<=1e-7 and
              dist(hit["w"],p[role]["barycentric"])<=1e-7 and
              abs(hit["depth"]-p[role]["depth_m"])<=1e-8, "different first layer")
        err.append(1000*dist(hit["world"],p["world_m"]))
        if receiver:
            check(0.<=p[role]["native_hit_error_mm"]<=.008, "native ray mismatch")
    check(max(err)<=.008, "world projection")
    return max(err)
