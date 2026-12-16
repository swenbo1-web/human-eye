"""Geometric transition diagnostics on fixed development plans, after proposal lock.

No new solver, directions or execution. Compare a signed dihedral on each
oriented edge with that edge in the designated historical mesh. In the front
chart the gradient of residual depth must have identical tangential derivative
on both sides of each shared edge. Its cross-edge jump need not vanish.
"""
from collections import defaultdict
from io import BytesIO
from pathlib import Path
import json
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from matched_budget import matched
from verify_scope import close, face_data, geom, load, read

check = geom.check


def norms(x):
    return np.sqrt(np.sum(x*x, axis=1))


def edges_of(tri, faces, boundary):
    adjacent = defaultdict(list)
    for index, (a,b,c) in enumerate(tri.tolist()):
        for u,v in ((a,b),(b,c),(c,a)):
            adjacent[min(u,v),max(u,v)].append((index,u,v))
    incident = set(faces)
    pairs = []
    for vertices, records in adjacent.items():
        sides = [r for r in records if r[0] in incident]
        if not sides:
            continue
        inside,u,v = sides[0]
        check(len(records)==2 and records[0][1:]==records[1][1:][::-1],"unpaired_edge")
        other = next(k for k,_,_ in records if k!=inside)
        pairs.append([u,v,inside,other,int(len(sides)==1)])
    perimeter = {tuple(sorted((int(a),int(b)))) for a,b,_,_,s in pairs if s}
    wanted = {tuple(sorted(e)) for e in zip(boundary,boundary[1:]+boundary[:1])}
    check(perimeter==wanted and len(wanted)==len(boundary),"wrong_boundary")
    return np.asarray(pairs, dtype=int)


def signed_angles(xyz,tri,pairs):
    a,b,i,j,_ = pairs.T
    n,_ = face_data(xyz,tri)
    axis = xyz[b]-xyz[a]
    length = norms(axis)
    check(min(length)>0,"degenerate")
    sin = np.sum(axis*np.cross(n[i],n[j]),axis=1)/length
    cos = np.sum(n[i]*n[j],axis=1)
    check(max(abs(sin**2+cos**2-1))<1.e-10,"axis")
    return np.arctan2(sin,cos)


def compare(world,old,tri,pairs):
    require_same_xy = np.array_equal(world[:,:2],old[:,:2])
    check(require_same_xy,"chart_changed")
    i0,i1,f,g,_ = pairs.T
    diff = signed_angles(world,tri,pairs)-signed_angles(old,tri,pairs)
    angle = np.degrees(np.arctan2(np.sin(diff), np.cos(diff)))
    ids = np.unique(np.concatenate([f,g]))
    ds = (world[:,2]-old[:,2])*1000
    vertices = tri[ids]
    xy = world[vertices,:2]*1000
    z = ds[vertices]
    matrix = xy[:,1:]-xy[:,0:1]
    rhs = z[:,1:]-z[:,0:1]
    grad = np.linalg.solve(matrix,rhs[...,None])[...,0]
    check(np.all(np.isfinite(grad)),"invalid_slope")
    length = norms(old[i1]-old[i0])*1000
    axis = world[i1,:2]-world[i0,:2]
    tangent = axis/norms(axis)[:,None]
    normal = np.column_stack([-tangent[:,1],tangent[:,0]])
    left = grad[np.searchsorted(ids,f)]
    right = grad[np.searchsorted(ids,g)]
    # Direct elevation formula using the opposite vertex of each triangle.
    def directly(faces):
        others = np.array([next(v for v in tri[h] if v!=a and v!=b)
                           for h,a,b in zip(faces,i0,i1)])
        vector = world[others,:2]-world[i0,:2]
        t = np.sum(vector*axis,axis=1)/np.sum(axis*axis,axis=1)
        rise = ds[others]-(ds[i0]+t*(ds[i1]-ds[i0]))
        return rise/(1000*np.sum(vector*normal,axis=1))
    jump = np.sum((left-right)*normal,axis=1)
    check(np.allclose(jump,directly(f)-directly(g),atol=1.e-10,rtol=0),"slope_identity")
    along = np.sum((left-right)*tangent,axis=1)
    check(max(abs(along))<1.e-10,"discontinuity")
    return angle,jump,length,max(abs(along))


def report(world,old,tri,pairs,prior):
    angle,slope,weight,along = compare(world,old,tri,pairs)
    out = {}
    for key,indices in (("ring",pairs[:,4]==1), ("inside",pairs[:,4]==0)):
        def stats(values,current):
            d = values[indices]
            w = weight[indices]
            e = abs(d)-abs(current[indices])
            # Only for numerically identical values. This is not a visual threshold.
            i = np.argmax(abs(d))
            return dict(length_weighted_rms=float(np.sqrt(np.average(d*d,weights=w))),
                        maximum=float(abs(d[i])), max_edge=pairs[indices][i,:2].tolist(),
                        improved=int(sum(e < -1.e-8)), worse=int(sum(e > 1.e-8)),
                        max_worsening=max(0.,float(max(e))))
        out[key] = dict(edges=int(sum(indices)), angle_error_deg=stats(angle,prior[0]),
                        slope_jump_error=stats(slope,prior[1]))
    out["tangential_error"] = float(along)
    return out


def evaluate(parent, label, saved=None):
    spec = geom.doc(read(parent/"PLAN_LOCK.json")["plans"][label])
    reg = geom.doc(spec["reference"]["registration"])
    source = geom.doc(reg["input"])["sources"]
    def native(which):
        with np.load(BytesIO(geom.read(source[which]["native"])),allow_pickle=False) as z:
            return z["world"],z["triangles"]
    cur,tri = native("current")
    target,faces = native("historical")
    check(np.array_equal(tri,faces),"topology")
    s = read(parent/label/"workspace/STUDY.json")
    check(not s["trial_authorized"] and s["candidate"]["geometry"]=="analytical_estimate_only","scope")
    ids,affected,ring = [s["report"][k] for k in ("vertices","affected_faces","fixed_boundary")]
    pairs = edges_of(tri,affected,ring)
    out = cur.copy()
    out[ids] += s["candidate"]["fraction"]*(target-cur)[ids]
    worlds = dict(current=cur,estimate=out)
    if saved:
        ref = load(saved,"e2308e8b9fc44a9e549e6fea77a58e64d4739b0ec961ffe138e23695a4d524e4")
        with np.load(BytesIO(ref),allow_pickle=False) as z:
            check(np.array_equal(z["off"],cur) and np.array_equal(z["faces"],tri),"different_source")
            actual = z["xyz"]
        worlds["saved112"] = actual
        movement = norms(actual-cur)*1000
        matches = matched(cur,target,tri,affected,ids,float(sum(movement)),float(max(movement)))
        worlds.update({k:v[0] for k,v in matches.items()})
    baseline = compare(cur,target,tri,pairs)
    a,b = pairs[pairs[:,4]==1,:2].T
    # The boundary report measures the current perimeter. Independently keep
    # the historical length for a common weight across all comparisons.
    close(sum(norms(cur[b]-cur[a]))*1000,s["report"]["boundary_mm"])
    versions = {}
    for name,x in worlds.items():
        check(np.array_equal(cur[ring],x[ring]),"moving_boundary")
        check(set(np.flatnonzero(norms(cur-x)))<=set(ids),"changed_support")
        versions[name] = report(x,target,tri,pairs,baseline)
    return dict(ring=ring,faces=len(affected),versions=versions)


if __name__=="__main__":
    base = Path(sys.argv[1]).resolve(strict=True)
    sets = {"lee":evaluate(base/"release_001","profile",Path(sys.argv[2]))}
    for batch,items in [("release_001",("deeper","higher")),("joint_001",("toward","away"))]:
        for key in items:
            sets[key] = evaluate(base/batch,key)
    results = dict(metric="geometric_not_shading",new_proposals=0,writes=0,
                   post_hoc=True,length_weight="historical_edge",cases=sets)
    with Path(sys.argv[3]).open("x",encoding="ascii") as stream:
        json.dump(results,stream,indent=2,allow_nan=False)
    print(json.dumps({k:{j:round(v["ring"]["angle_error_deg"]["length_weighted_rms"],6)
                        for j,v in s["versions"].items()} for k,s in sets.items()}))
