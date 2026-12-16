"""Independent check of a horizontal/vertical line through an axis-aligned front view.

Intersect the world mesh with a plane, then test the depth envelope over
every segment of the reported path. No grid size or image tolerance turns
a narrow triangle into a missing face.
"""
from fractions import Fraction as F
import math
import numpy as np


def require(condition, label):
    if not condition:
        raise ValueError(label)


def intersect(vertices, fixed, along, constant):
    """Return an actual line segment in (distance along the line, z)."""
    p = []
    for v in vertices:
        a = tuple(map(F,v))
        p.append((a[fixed]-constant,(-1)**along*a[along],a[2]))
    require(not all(q[0]==0 for q in p),"coplanar_face")
    crossings = {(s,z) for u,s,z in p if u==0}
    for (u,s,z),(v,t,h) in zip(p,p[1:]+p[:1]):
        if u*v<0:
            crossings.add(((v*s-u*t)/(v-u),(v*z-u*h)/(v-u)))
    if not crossings:
        return None
    (x,y),(w,h) = min(crossings),max(crossings)
    if w==x:
        require(y==h,"edge_on_ray")
        return (x,x,F(0),y)
    return x,w,(h-y)/(w-x),(w*y-x*h)/(w-x)


def verify(arrays, view, profile, slot, clip):
    m = np.asarray(view["world_camera"])
    nx,ny=view["full_resolution"]
    require(nx==ny and view["crop"] is None and np.array_equal(m[:3,:3],np.eye(3)), "unsupported_projection")
    pitch=F(view["scale"])/nx
    axis="xy".index(profile["image_axis"])
    cross=1-axis
    def xy(pixel):
        out=[]
        for i,v in enumerate(pixel):
            u=F(v).limit_denominator(26)
            require(float(u)==v,"not_original_13_grid")
            out.append(F(m[i,3]) + (u-nx//2)*pitch*(-1)**i)
        return out
    stations=[xy(q["pixel"]) for q in profile["stations"]]
    constant=stations[0][cross]
    ts=[q[axis]*(-1)**axis for q in stations]
    require(len(stations)==5 and ts==sorted(set(ts)) and all(q[cross]==constant for q in stations),
            "not_axis_stations")
    lo,hi=ts[0],ts[-1]
    tri=arrays["triangles"]
    points=arrays["world"][tri]
    # Conservative floating-point pruning only. No face on the slicing plane is skipped.
    zcam=F(m[2,3])
    left=points[:,:,cross].min(axis=1)
    right=points[:,:,cross].max(axis=1)
    d=points[:,:,axis]*(-1)**axis
    ids=np.flatnonzero((left<=float(constant)+1e-12) & (right>=float(constant)-1e-12)
                       & (d.min(axis=1)<=float(hi)+1e-12) & (d.max(axis=1)>=float(lo)-1e-12))
    lines={}
    for i in ids.tolist():
        item=intersect(points[i],cross,axis,constant)
        if item is None:
            continue
        a,b,c,e=item
        a,b=max(lo,a),min(hi,b)
        if a>b:
            continue
        near,far=sorted((zcam-(a*c+e),zcam-(b*c+e)))
        if far<clip[0] or near>clip[1]:
            continue
        require(clip[0]<near<=far<clip[1],"partial_clip")
        lines[i]=(a,b,c,e)
    path=profile["front_path"]
    require(path and len(set(path))==len(path),"non_simple")
    missing=[]
    uncovered=[]
    prev=None
    zlast=None
    last=lo
    tiny=hi-lo
    midpoints=[]
    endpoints=0
    for i in path:
        require(i in lines and arrays["material_slots"][i]==slot,"uncovered_material")
        a,b,c,e=lines[i]
        require(a==last and b>a and (zlast is None or zlast==a*c+e),"gap")
        if prev is not None:
            ia=tri[i].tolist()
            ib=tri[prev].tolist()
            require(len(set(zip(ia,ia[1:]+ia[:1])) & set(zip(ib[1:]+ib[:1],ib)))==1,
                    "nonadjacent_path")
        for j,(s,t,k,g) in lines.items():
            if j==i or max(s,a)>min(t,b):
                continue
            u,v=max(a,s),min(b,t)
            margins=[(c-k)*x+e-g for x in (u,v)]
            endpoints+=2
            require(min(margins)>=0,"occluded_subsegment")
            require(u==v or max(margins)>0,"overlapping_surfaces")
            if min(margins)==0:
                require(len(set(tri[i]) & set(tri[j]))>0,"unrelated_tie")
        tiny=min(tiny,b-a)
        p=stations[0].copy()
        p[axis]=(-1)**axis*(a+b)/2
        px=[float((p[k]-F(m[k,3]))*(-1)**k/pitch+nx//2) for k in range(2)]
        midpoints.append(px)
        first_tick=(a-lo)*512/(hi-lo)
        last_tick=(b-lo)*512/(hi-lo)
        if math.floor(first_tick)+1 >= last_tick:
            missing.append(i)
        if math.ceil(first_tick)>last_tick:
            uncovered.append(i)
        prev=i
        last=b
        zlast=b*c+e
    require(last==hi,"incomplete_coverage")
    return dict(faces=len(path),minimum_width_px=float(tiny/pitch),
                uniform_step_px=float((hi-lo)/(512*pitch)), no_interior_uniform_sample=missing,
                missed_even_with_endpoints=uncovered, midpoint_pixels=midpoints, competitor_endpoints=endpoints)
