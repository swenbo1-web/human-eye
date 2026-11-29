"""Reproduce the two U-channel diagnostics from the frozen mesh JSONs using NumPy and rational arithmetic."""


import argparse
from collections import Counter, defaultdict
from fractions import Fraction as Q
import json
from pathlib import Path

import numpy as np


def pairs(items):
    return zip(items,items[1:]+items[:1])


def turn(p,q,r):
    return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])


def ccw(poly):
    area2=sum(p[0]*q[1]-p[1]*q[0] for p,q in pairs(poly))
    assert area2
    return poly if area2>0 else poly[::-1]


def clip(poly,hull):
    for a,b in pairs(ccw(hull)):
        if not poly: break
        nxt=[]
        for p,q in pairs(poly):
            vp,vq=turn(a,b,p),turn(a,b,q)
            if vp>=0:nxt.append(p)
            if (vp>0 and vq<0) or (vp<0 and vq>0):
                t=vp/(vp-vq)
                nxt.append(tuple(x+t*(y-x) for x,y in zip(p,q)))
        poly=nxt
    return poly


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])


def hit(ray, direction, tri):
    a, b, c = tri
    ab, ac = sub(b, a), sub(c, a)
    h = cross(direction, ac)
    determinant = dot(ab, h)
    if determinant == 0:
        return None
    rel = sub(ray, a)
    u = dot(rel, h) / determinant
    q = cross(rel, ab)
    v = dot(direction, q) / determinant
    depth = dot(ac, q) / determinant
    return depth if u >= 0 and v >= 0 and u + v <= 1 and depth > 0 else None


def faces(mesh):
    v=[tuple(map(Q,p)) for p in mesh["vertices"]]
    return [tuple(v[k] for k in face) for face in mesh["faces"]]


def lattice(tri):
    starts=[]
    for i in range(5):
        for j in range(5-i):
            w=(Q(i,4),Q(j,4),Q(4-i-j,4))
            starts.append(tuple(sum(a*v[k] for a,v in zip(w,tri)) for k in range(3)))
    return starts


def ray_truth(meshes,d):
    target,_,shell=meshes
    won,back=faces(target)
    others=faces(shell)+[back]
    starts=lattice(won)
    centre=tuple(sum(v[k] for v in won)/3 for k in range(3))
    ray=tuple(map(Q,d))
    test=lambda p:all(hit(p,ray,tri) is None for tri in others)
    return {"clear_of_15":sum(test(p) for p in starts),"centroid_clear":test(centre),"tested_obstacles":len(others)}


def topology(shell):
    dirs=defaultdict(list)
    for n,f in enumerate(shell["faces"]):
        for a,b in pairs(f):
            dirs[tuple(sorted((a,b)))].append((n,1 if a<b else -1))
    assert all(len(edge)==2 and edge[0][1]+edge[1][1]==0 for edge in dirs.values())
    adj=defaultdict(list)
    for (a,_),(b,_) in dirs.values():
        adj[a].append(b); adj[b].append(a)
    seen={0}; pending=[0]
    while pending:
        for n in adj[pending.pop()]:
            if n not in seen:seen.add(n);pending.append(n)
    assert len(seen)==len(shell["faces"])
    return set(dirs)


def local_rings(data):
    meshes=data["capture"]["meshes"]
    sh=meshes[2]
    edges=topology(sh)
    rot=np.asarray(data["rotation"],dtype=int); org=np.asarray(data["origin"])
    np.testing.assert_array_equal(rot.T@rot,np.eye(3,dtype=int))
    actual=(np.asarray(sh["vertices"])-org)@rot
    rings=[]
    for rec in data["sections"]:
        ids=[]
        for point in rec["local_ring_xyz"]:
            matches=np.flatnonzero(np.linalg.norm(actual-point,axis=1)<1.e-12)
            assert len(matches)==1;ids.append(int(matches[0]))
        assert all(tuple(sorted(e)) in edges for e in pairs(ids))
        pts=actual[ids];z,kx,ky=rec["plane"]
        assert np.max(np.abs(pts[:,2]-z-kx*pts[:,0]-ky*pts[:,1]))<1.e-12
        rings.append([tuple(map(Q,v)) for v in pts])
    tri=(np.asarray(meshes[0]["vertices"])[meshes[0]["faces"][0]]-org)@rot
    assert np.all(tri[:,2]==0.)
    return rings,[tuple(map(Q,p)) for p in tri],len(edges)


def to_uv(ring,source):
    assert all(v[2]>source[2] for v in ring)
    return ccw([tuple((p[i]-source[i])/(p[2]-source[2]) for i in (0,1)) for p in ring])


def area2(poly):
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in pairs(poly))) if len(poly)>=3 else Q(0)


def half_plane(poly,a,b,sign):
    points=[]
    for p,q in pairs(poly):
        dp,dq=sign*turn(a,b,p),sign*turn(a,b,q)
        if dp>=0:points.append(p)
        if dp*dq<0:
            t=dp/(dp-dq)
            points.append(tuple(p[i]+t*(q[i]-p[i]) for i in (0,1)))
    return points if area2(points)>0 else []


def subtract(poly,tri):
    before=area2(poly)
    common=area2(clip(poly,tri))
    if common==0:return [poly]
    if common==before:return []
    outside=[]
    remainder=poly
    for a,b in pairs(tri):
        piece=half_plane(remainder,a,b,-1)
        if piece:outside.append(piece)
        remainder=half_plane(remainder,a,b,1)
        if not remainder:break
    assert sum(area2(p) for p in outside)+common==before
    return outside


def center(poly):return tuple(sum(p[k] for p in poly)/len(poly) for k in range(2))


def radius2(poly):
    c=center(poly)
    return min(turn(p,q,c)**2/sum((x-y)**2 for x,y in zip(p,q)) for p,q in pairs(poly) if p!=q)


def proof(data):
    rings,tri,_=local_rings(data)
    world=data["capture"]["meshes"][2]
    rot=np.asarray(data["rotation"],int);org=np.asarray(data["origin"])
    local=[tuple(map(Q,v)) for v in ((np.asarray(world["vertices"])-org)@rot)]
    ids={v:i for i,v in enumerate(local)}
    vertices={ids[v] for poly in rings for v in poly}
    rows=[f for f in world["faces"] if all(i in vertices for i in f)]
    edges=Counter(tuple(sorted(e)) for f in rows for e in pairs(f))
    boundary={tuple(sorted((ids[a],ids[b]))) for loop in (rings[0],rings[-1]) for a,b in pairs(loop)}
    assert set(n for n,c in edges.items() if c==1)==boundary and max(edges.values())==2
    t=tuple(sum(p[k] for p in tri)/3 for k in range(3))
    mouths=[to_uv(p,t) for p in (rings[0],rings[-1])]
    for mouth in mouths:
        assert all(turn(a,b,p)>=0 for a,b in pairs(mouth) for p in mouth)
    first=clip(*mouths)
    cells=[first] if area2(first)>0 else []
    peak=len(cells);tested=0;edge_on=0
    for row in rows:
        pts=[local[i] for i in row];assert all(p[2]>t[2] for p in pts)
        uv=[tuple((p[i]-t[i])/(p[2]-t[2]) for i in (0,1)) for p in pts]
        if not area2(uv):edge_on+=1;continue
        triangle=ccw(uv);next_cells=[]
        for cell in cells:
            tested+=1
            next_cells.extend(subtract(cell,triangle))
        cells=next_cells;peak=max(peak,len(cells))
    report={"tested_wall_triangles":len(rows),"wall_connected_strip_boundary_edges":len(boundary),
            "two_mouth_angular_area":float(area2(first)/2),"remaining_positive_area":float(sum(area2(c) for c in cells)/2),
            "edge_on_triangles":edge_on,"final_convex_cells":len(cells),"peak_cells":peak,"cell_triangle_checks":tested,
            "arithmetic":"exact rational evaluation of current binary64 source","new_product_runs":0,"new_rasters":0}
    if cells:
        cell=max(cells,key=radius2);candidate=(*center(cell),Q(1))
        d=[sum(k*Q(int(a)) for k,a in zip(candidate,row)) for row in rot]
        report.update(chosen_world=[float(v) for v in d],exact_direction=[str(v) for v in d],
                      first_direction_exact_check=ray_truth(data["capture"]["meshes"],d),
                      first_direction_binary64_check=ray_truth(data["capture"]["meshes"],list(map(float,d))))
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("fixtures", type=Path)
    folder = cli.parse_args().fixtures
    report = {name: proof(json.loads((folder / (name + ".json")).read_bytes())) for name in ("k3", "k5")}
    print(json.dumps(report, indent=2, allow_nan=False))
