"""Whole-scene exclusion for arbitrary simultaneous axial motions in a vertex box.

No index acceleration beyond compared, inclusive XY boxes. The triangle on
the left needs nonzero, positively oriented XY area. The right-hand triangle
is parameterized in its own barycentric simplex, so vertical faces are allowed.
"""
from math import gcd
from pathlib import Path
import sys
import time
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import integer_vertices,dot


def area(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def clip(tri,line):
    if not tri:
        return []
    prev = tri[-1]
    a = dot(line,prev)
    result = []
    for point in tri:
        b = dot(line,point)
        if a*b<0:
            cut = tuple(abs(a)*q+abs(b)*p for p,q in zip(prev,point))
            g = gcd(*cut)
            need(g>0)
            result.append(tuple(q//g for q in cut))
        if b>=0:
            result.append(point)
        a = b
        prev = point
    return result


def gap(start,bounds,left,right):
    """Return whether each non-shared material pair is strictly ordered in Z."""
    x,y,z = (start[k] for k in left)
    det = area(x,y,z)
    need(det>0)
    poly = [(1,0,0),(0,1,0),(0,0,1)]
    planes = []
    for a,b in ((y,z),(z,x),(x,y)):
        row = [area(a,b,start[k]) for k in right]
        poly = clip(poly,row)
        if not poly:
            return True,0,0,None
        planes.append(row)
    shared = 0
    exposed = 0
    for mu in poly:
        coeff = {i:dot(c,mu) for i,c in zip(left,planes)}
        need(min(coeff.values())>=0 and sum(coeff.values())==det*sum(mu))
        for i,v in zip(right,mu):
            coeff[i] = coeff.get(i,0)-det*v
        if not any(coeff.values()):
            shared += 1
            continue
        exposed += 1
        lower = sum(v*bounds[i][int(v<0)] for i,v in coeff.items())
        if lower<=0:
            return False,shared,exposed,dict(left=left,right=right,barycentric_numerators=mu)
    return True,shared,exposed,None


def whole(xyz,triangles,free,goal):
    start = time.perf_counter()
    free = set(map(int,free))
    need(xyz.shape==goal.shape and np.array_equal(xyz[:,:2],goal[:,:2]))
    _,now,other = integer_vertices(xyz,goal[:,2],range(len(xyz)))
    guard = {i:tuple(sorted((row[2],other[i][2] if i in free else row[2]))) for i,row in now.items()}
    tri = triangles.tolist()
    active = {j for j,t in enumerate(tri) if free.intersection(t)}
    pts = xyz[triangles,:2]
    a,b = pts.min(axis=1),pts.max(axis=1)
    pairs = tested = shared = strict = 0
    for i in sorted(active):
        candidates = np.flatnonzero((a[:,0]<=b[i,0]) & (b[:,0]>=a[i,0]) &
                                     (a[:,1]<=b[i,1]) & (b[:,1]>=a[i,1]))
        for j in candidates.tolist():
            if j in active and j<=i:
                continue
            pairs += 1
            good,t,v,fault = gap(now,guard,tri[i],tri[j])
            if not good:
                return dict(ok=False,at=fault,faces=[i,j],reason="nonpositive_depth_in_motion_box",
                            elapsed_s=time.perf_counter()-start)
            tested += int(bool(t+v))
            shared += t
            strict += v
    return dict(ok=True,mobile_triangles=len(active),all_triangles=len(tri),aabb_checked=pairs,
                nonempty_intersections=tested,shared_vertices_in_clips=shared,
                strict_vertices_in_clips=strict,elapsed_s=time.perf_counter()-start)


def check(job):
    return whole(job.xyz,job.tri,job.free,job.target)


def control():
    # A moving sheet, one triangle of interest and no mesh bookkeeping dependencies.
    t = np.array([[0,1,2],[3,4,5]],dtype=int)
    main = [[0,0,0],[3,0,0],[0,3,0]]
    test_cases = [
        ("behind",[[1,1,-3],[2,1,-2],[1,2,-1]],True),
        ("touch_at_goal",[[1,1,-.125],[2,1,-2],[1,2,-1]],False),
        ("between",[[1,1,-.0625],[2,1,-2],[1,2,-1]],False),
        ("vertical",[[1,1,-1],[1,2,-1],[1,2,-.04]],False),
        ("vertical_behind",[[1,1,-1],[1,2,-1],[1,2,-.25]],True),
        ("vertical_over_xy_only_at_one_point",[[3,0,-.001],[4,0,-1],[4,0,-2]],False),
        ("irrelevant",[[10,10,1],[12,10,1],[10,12,1]],True),
        ("interior_only",[[-1,1,-.04],[4,1,-.04],[3,1.5,-.04]],False),
        ("duplicate_coordinate",[[3,0,0],[4,0,-1],[4,-1,-2]],False)]
    for name,other,want in test_cases:
        a = np.array(main+other,dtype=float)
        b = a.copy()
        b[:3,2] = -.125
        need(whole(a,t,[0,1,2],b)["ok"]==want,name)
    # Actual shared edge is allowed, including motion on both sides.
    a = np.array(main+[[3.,3.,0.]])
    b = a.copy()
    b[1,2] = .25
    need(whole(a,np.array([[0,1,2],[2,1,3]]),[1],b)["ok"])
    print("10 contact controls passed",flush=True)


if __name__=="__main__":
    control()
