"""Research-only graph motions on one authenticated target in a self-built test scene.

World inputs are IEEE binary32 values read back in binary64. Optimisation
variables are unsigned axial distances in scene mm. XY and connectivity never vary.
"""
from collections import defaultdict
from pathlib import Path
from dataclasses import dataclass
import math
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,verify,read,loaded,hashed

THETA = 8.
PROTECTED_X = -2.75


def area(world,tri):
    a,b,c = world[tri].transpose(1,0,2)
    return np.linalg.norm(np.cross(b-a,c-a),axis=1)*.5


def normals(p,t):
    a,b,c = p[t].transpose(1,0,2)
    n = np.cross(b-a,c-a)
    lengths = np.linalg.norm(n,axis=1)
    need((lengths>0.).all(),"degenerate face")
    return n/lengths[:,None]


def angle(u,v):
    return np.rad2deg(np.arctan2(np.linalg.norm(np.cross(u,v),axis=1),(u*v).sum(axis=1)))


def area_bases(points,xyz,tri):
    """Weights of historical mass and projected swept volume."""
    areas = area(xyz,tri)
    currents = points.copy()
    currents[:,2]=0.
    projected = area(currents,tri)
    need((areas>0).all() and (projected>0).all())
    return areas,projected


def mass_error(f,tri,area):
    values = f[tri]
    integral = np.dot(area,values.sum(axis=1)**2+(values*values).sum(axis=1))
    return math.sqrt(float(integral/(12*area.sum())))


def press(v0,faces,mask):
    """Strict normal retention at a fixed protected vertex fixes all incident nonvertical faces."""
    v = np.zeros(len(v0),dtype=bool)
    v[faces[mask[faces].any(axis=1)].ravel()] = True
    return v | mask


def evaluate(base,key,weight=1.0):
    start = np.asarray(base,dtype=np.float32)
    delta = np.asarray(key,dtype=np.float32)-start
    return (start+np.float32(weight)*delta).astype(np.float64)


def rank(z):
    b = np.asarray(z,dtype="<f4").view("<u4").astype(np.int64)
    return np.where(b>=2**31, 2**32-1-b, b+2**31)


def unrank(k):
    return np.where(k>=2**31, k-2**31, 2**32-1-k).astype("<u4").view("<f4")


def restrict(u,dst,y,sign):
    """Farthest interior value up to y in the ordered binary32 encoding."""
    accept = lambda p: np.maximum((p.astype(float)-dst)*sign,(evaluate(u,p)-dst)*sign)<=0
    good = accept(y)
    if good.all():
        return y
    # Near a zero crossing a single *displacement* ULP can span many key ULPs.
    lo = rank(np.where(good,y,u))
    hi = rank(y)
    while np.max(abs(hi-lo),initial=0)>1:
        mid = lo+(abs(hi-lo)//2)*sign
        ok = accept(unrank(mid))
        lo[ok],hi[~ok] = mid[ok],mid[~ok]
    out = unrank(lo)
    need(accept(out).all(),"encoding overrun")
    return out


def encode(job,x,floor=None):
    """Keep key and relative endpoint inside the same monotone interval. No clipping by a model."""
    demand = np.asarray(x,dtype=np.float64)
    need(np.isfinite(demand).all() and demand.shape==job.hi.shape)
    q = np.maximum(0.,np.minimum(demand,job.hi))
    u = job.xyz[job.free,2]
    dst = job.target[job.free,2]
    # Use the native target bits at an unconstrained upper endpoint.
    proposed = np.where(q==job.hi,dst,u+job.sign*q/1000.)
    y = proposed.astype(np.float32)
    y = restrict(u,dst,y,job.sign)
    key = job.xyz[:,2].astype(np.float32)
    if floor is not None:
        prior = floor[job.free]
        y = np.where((evaluate(u,y)-evaluate(u,prior))*job.sign < 0, prior, y)
    key[job.free] = y
    return key


class Problem:
    def __init__(self,source,target,tri,changed,footprint,sign,extra_mask=None):
        self.xyz,self.target,self.tri = source,target,tri
        need(source.shape==target.shape and np.array_equal(source[:,:2],target[:,:2]))
        for a in (source,target):
            need(np.isfinite(a).all() and a.dtype==np.float64 and np.array_equal(a,a.astype(np.float32)))
        self.n = n = len(source)
        self.mm = source*1000.
        self.goal = target*1000.
        self.sign = int(sign)
        need(self.sign in (-1,1))
        self.demand = self.sign*(target[:,2]-source[:,2])*1000.
        self.support = np.asarray(sorted(footprint),dtype=np.int32)
        self.patch = tri[self.support]
        active = np.zeros(n,dtype=bool)
        active[changed] = True
        need(np.all(self.demand[active]>.021) and len(self.support)<=512)
        need(np.all(self.demand[self.patch]>=0.),"not one signed field")
        need(np.array_equal(self.support,np.flatnonzero(active[tri].any(axis=1))))
        self.moving = active
        self.protected = ~active | (self.mm[:,0]<=PROTECTED_X)
        if extra_mask is not None:
            self.protected |= extra_mask
        self.locked = press(self.mm,tri,self.protected)
        self.free = np.flatnonzero(~self.locked)
        self.index = np.full(n,-1,dtype=np.int32)
        self.index[self.free] = np.arange(len(self.free))
        self.hi = self.demand[self.free]
        self.actual_faces = np.flatnonzero((~self.locked)[tri].any(axis=1))
        self.risk = np.flatnonzero(self.protected[tri].any(axis=1))
        self.areas,self.projected = area_bases(self.mm,self.goal,self.patch)
        self.volume_weights = np.bincount(self.patch.ravel(),weights=np.repeat(self.projected/3,3),minlength=n)
        self.all_normal = normals(self.mm,tri)
        need((self.all_normal[self.support,2]>.15).all(),"grazing support")
        self.edges = self.links()
        self.old_bend = self.bends(self.all_normal)
        self.initial = mass_error(self.demand,self.patch,self.areas)
        self.anchor = None

    def links(self):
        around = defaultdict(list)
        needed = set(map(int,self.actual_faces))
        for i,(a,b,c) in enumerate(self.tri.tolist()):
            for u,v in ((a,b),(b,c),(c,a)):
                around[min(u,v),max(u,v)].append(i)
        edges = []
        available = set(self.support)
        for (u,v),fs in sorted(around.items()):
            if not needed.intersection(fs):
                continue
            need(len(fs)==2 and set(fs)<=available,"incomplete moving neighbourhood")
            i,j = fs
            a, = set(self.tri[i].tolist())-{u,v}
            b, = set(self.tri[j].tolist())-{u,v}
            need(a!=b)
            edges.append((i,j,u,v,a,b))
        return np.array(edges,dtype=int).reshape((-1,6))

    def bends(self,norms):
        return angle(norms[self.edges[:,0]],norms[self.edges[:,1]])

    def motion(self,key):
        return self.sign*(evaluate(self.xyz[:,2],key)-self.xyz[:,2])*1000.

    def statistics(self,key):
        final = self.mm.copy()
        final[:,2] = 1000.*evaluate(self.xyz[:,2],key)
        x = self.motion(key)
        normals1 = normals(final,self.tri)
        bend = self.bends(normals1)-self.old_bend
        rot = angle(self.all_normal[self.risk],normals1[self.risk])
        normals0 = self.all_normal[self.actual_faces]
        cosines = (normals0*normals1[self.actual_faces]).sum(axis=1)
        dot = angle(normals1[self.support],normals(self.goal,self.patch))
        errors = self.demand-x
        trace = None
        if self.anchor is not None:
            i,w = self.anchor
            trace = dict(face=i,remaining_mm=float(np.dot(errors[self.tri[i]],w)),
                         applied_mm=float(np.dot(x[self.tri[i]],w)))
        after = mass_error(errors,self.patch,self.areas)
        f = self.support
        return dict(rms_mm=after,improved_mm=self.initial-after,peak_mm=float(x.max(initial=0.)),
               total_mm=float(x.sum()),swept_mm3=float(self.volume_weights@x),
               max_added_deg=float(bend.max(initial=0.)),closest_orientation_cos=float(cosines.min(initial=1.)),
               worst_edge=self.edges[bend.argmax(),2:4].tolist() if len(bend) else None,
               protected_vertices_moved=int(np.count_nonzero(x[self.protected])),
               protected_incident_faces_tilted=int(np.count_nonzero(rot>1e-8)),
               protected_max_angle_deg=float(rot.max(initial=0.)),station=trace,
               mean_angle_to_target_deg=float(np.average(dot,weights=self.areas)),
               changed_vertices=int(np.count_nonzero(x)),key_changed=int(np.count_nonzero(key!=self.xyz[:,2])),
               fixed_and_support_ok=bool(np.array_equal(final[self.locked],self.mm[self.locked]) and
                       np.array_equal(key[self.locked],self.xyz[self.locked,2])),
               no_reversal_or_overshoot=bool(np.all(x>=0.) and np.all(x[self.free]<=self.hi)),
               residual_peak_mm=float(max(errors[self.patch].max(),0.)))

    def quadratic(self):
        """1/2 x' H x + c' x plus the initial constant, scaled for the solver."""
        n = len(self.free)
        M = np.zeros((n,n))
        slope = np.zeros(n)
        for face,area in zip(self.patch,self.areas):
            sub = self.index[face]
            q = self.demand[face]
            a = area/(6.*self.areas.sum())
            for i,v in enumerate(sub):
                if v>=0:
                    slope[v] -= a*(q[i]+q.sum())
                    for j,w in enumerate(sub):
                        if w>=0:
                            M[v,w] += a*(1.+(i==j))
        return M,slope


def original(row,metadata):
    """Use only original full owner passes and the separately specified target. No trial handle."""
    need(row["status"]=="bounded_estimate" and row["read_only"] and not row["trial_authorized"]
         and not row["geometry_edit_authorized"] and row["writes"]==0)
    need(row["source_scope_sha256"]==metadata["scope_sha256"])
    need(set(row["report"]["proof"])=={"current","historical","estimated"})
    raw = loaded(loaded(metadata["registration"])["input"])
    records = [raw["sources"][k] for k in ("current","historical")]
    scope = metadata["scope"]
    need(scope["total_mm"]==16. and scope["radius_mm"]==15. and scope["peak_mm"]==.6 and scope["repeat_mm"]==.021)
    data = []
    for i,entry in enumerate(records):
        need(entry["source"]["sha256"]==scope[("current","historical")[i]+"_sha256"])
        with np.load(verify(entry["native"]),allow_pickle=False) as m:
            data.append({k:m[k] for k in m.files})
    need(all(np.array_equal(data[0][k],data[1][k]) for k in data[0] if k!="world"))
    r = row["report"]
    need(set(r["vertices"])<=set(scope["licensed"]) and not set(r["vertices"]).intersection(scope["held"]))
    sign = int(np.sign(r["stations"][r["anchor"]]["current_minus_old_mm"]))
    return Problem(data[0]["world"],data[1]["world"],data[0]["triangles"],r["vertices"],r["affected_faces"],sign)


def admissible(stats):
    return (stats["max_added_deg"]<=8. and stats["peak_mm"]<=.6 and stats["total_mm"]<=16.
            and stats["closest_orientation_cos"]>0 and stats["fixed_and_support_ok"] and
            stats["protected_vertices_moved"]==stats["protected_incident_faces_tilted"]==0
            and stats["no_reversal_or_overshoot"])
