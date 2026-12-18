"""Adaptive supporting-plane generation for a bound on local preference variation."""
from pathlib import Path
import sys
import numpy as np
from fractions import Fraction as F
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import agreement as ag
import face_progress as fp
import cones
import stroke
from coherence import DEN


class Cuts:
    def __init__(self,atlas,ids,sides,reserve):
        self.m=atlas
        self.ids=ids
        j=atlas.jobs[0]
        u,J,_,faces=fp.slopes(j,ids,ag.zero(j))
        ids_by_triangle={tuple(f):i for i,f in enumerate(faces.tolist())}
        row_ids={f:ids_by_triangle[tuple(tri)] for f,(tri,_,_)in atlas.rows.items()
                 if tuple(tri)in ids_by_triangle}
        self.slots=[(f,k)for f,k in atlas.slots if f in row_ids]
        loc=[row_ids[f] for f,k in self.slots]
        self.J=J[loc]
        self.u=u[loc]
        t=np.array([atlas.slots[slot] for slot in self.slots],float)
        t=t/np.linalg.norm(t,axis=1)[:,None]
        self.t=t
        pu=np.sum(self.u*t,axis=1)
        need(np.min(pu)>0,"obtuse_start")
        w=self.u-t*pu[:,None]
        h=np.linalg.norm(w,axis=1)
        self.h=h
        p=w/np.maximum(h,1.e-13)[:,None]
        flat=h<1.e-13
        if flat.any():
            v=np.cross(np.eye(3)[np.argmin(abs(t[flat]),axis=1)],t[flat])
            p[flat]=v/np.linalg.norm(v,axis=1)[:,None]
        self.p,self.q=p,np.cross(t,p)
        self.sides=sides
        self.dphi=2*np.pi/sides
        self.shift=.5 if reserve is not None else 0.
        self.factor=np.cos(self.dphi*self.shift)
        self.coefficient=self.factor*h/pu
        self.reserve=np.array([0. if reserve is None else reserve.get(k,0.) for k in self.slots])
        self.rows=[]
        self.known=set()
        seq=np.arange(len(loc),dtype=int)
        self.add(seq,np.zeros(len(loc),dtype=int))
        if self.shift:
            self.add(seq,np.full(len(loc),sides-1,dtype=int))

    def compute(self,indices,angles):
        theta=self.dphi*(angles+self.shift)
        dirs=np.cos(theta)[:,None]*self.p[indices]+np.sin(theta)[:,None]*self.q[indices]
        W=dirs-self.coefficient[indices,None]*self.t[indices]
        a=np.einsum("ij,ijk->ik",W,self.J[indices])
        rhs=np.maximum(0.,(self.factor-np.cos(theta))*self.h[indices])
        rhs-=np.minimum(self.reserve[indices],self.h[indices]*.001)
        return a,rhs,dirs

    def add(self,indices,angles):
        new=[i for i,k in enumerate(zip(indices,angles)) if k not in self.known]
        if not new:
            return 0
        ix,k=indices[new],angles[new]
        self.known.update(zip(ix,k))
        a,rhs,dirs=self.compute(ix,k)
        scale=np.max(abs(a),axis=1)
        mask=scale>1.e-13
        need(np.min(rhs[~mask],initial=0.)>=-1.e-10)
        if not mask.any():
            return 0
        self.rows.append((a[mask]/scale[mask,None],rhs[mask]/scale[mask],
                          dirs[mask],scale[mask],ix[mask]))
        return int(np.count_nonzero(mask))

    def separate(self,x):
        normal=self.u+self.J@x
        px=np.einsum('ij,ij->i',normal,self.p)
        py=np.einsum('ij,ij->i',normal,self.q)
        angles=np.rint(np.arctan2(py,px)/self.dphi-self.shift).astype(int)%self.sides
        indices=np.arange(len(angles),dtype=int)
        a,rhs,_=self.compute(indices,angles)
        bad=a@x-rhs>5.e-11
        return self.add(indices[bad],angles[bad])

    def problem(self):
        a=np.vstack([r[0]for r in self.rows])
        b=np.concatenate([r[1]for r in self.rows])
        top=np.minimum.reduce([j.demand[self.ids]for j in self.m.jobs])
        if self.shift:
            j=self.m.jobs[0]
            x=np.zeros(len(j.free))
            lhs,limits,_=cones.cone(j,x,margin=.003)
            lhs=lhs[:,j.index[self.ids]]
            norms=np.max(abs(lhs),axis=1)
            use=norms>0.
            need(min(limits[~use],default=0.)>=-1.e-10)
            budget=16.-2.5e-7*len(self.ids)
            a=np.vstack([a,lhs[use]/norms[use,None],np.ones((1,len(self.ids)))])
            b=np.r_[b,limits[use]/norms[use],budget]
            top=np.minimum(top,.6-2.5e-7)
        return a,b,top

    def prices(self,probes,dual,obj):
        need(self.shift==0 and obj.sum()>.5)
        energy=[dict(side=int(i%2),weight=float(x),
                     probe=ag.compress(probes[i//2],self.ids))for i,x in enumerate(obj) if x>1.e-11]
        face=[]
        pos=0
        for a,b,w,scale,ix in self.rows:
            for row in np.flatnonzero(dual[pos:pos+len(b)]>1.e-10):
                f,k=self.slots[ix[row]]
                face.append(dict(face=f,code=k,w=w[row].tolist(),weight=float(dual[pos+row]/scale[row])))
            pos+=len(b)
        need(pos==len(dual))
        return dict(objective=energy,face=face)


def inner_key(jobs,ids,x):
    a,b=jobs
    y=ag.from_vector(a,ids,x)
    z=a.xyz[ids,2]
    goals=np.where(a.demand[ids]<=b.demand[ids],a.target[ids,2],b.target[ids,2])
    y[ids]=stroke.restrict(z,goals,y[ids],a.sign)
    return y


def constrained(jobs,ids,base,points,P,upper):
    """Enforce exact co-translations while optimising. Dual prices are for the original rows."""
    lhs,rhs,top=base
    reduced=lhs@P
    scales=np.max(np.abs(reduced),axis=1)
    use=scales>1.e-12
    need(np.min(rhs[~use],initial=0.)>=-1.e-9,"inconsistent_reserve")
    a=reduced[use]/scales[use,None]
    b=rhs[use]/scales[use]
    goals=[]
    for x in points:
        for j in jobs:
            g,r=ag.scoring(j,ids,x)
            goals.append((-g@P,r))
    n=len(upper)
    mat=np.zeros((len(b)+len(goals),n+1))
    mat[:len(b),:n]=a
    mat[len(b):,:n]=np.stack([x for x,w in goals])
    mat[len(b):,n]=1.
    bound=np.r_[b,[w for x,w in goals]]
    answer,dual=cones.optimize(mat,bound,np.r_[np.zeros(n),-1.],np.r_[upper,1.],np.r_[np.zeros(n),-1.])
    full=np.zeros(len(lhs))
    full[use]=dual[:len(b)]/scales[use]
    return P@answer[:-1],answer[-1],full,dual[len(b):]


def optimize(atlas,ids,sides,reserve,layout=None):
    cuts=Cuts(atlas,ids,sides,reserve)
    if layout is not None:
        P,top=layout.columns(ids,reserve is not None)
    points=[np.zeros(len(ids))]
    stats=[]
    for it in range(42):
        base=cuts.problem()
        if layout is not None:
            cap=top if reserve is None else np.minimum(top,.6-2.5e-7)
            x,value,duals,prices=constrained(atlas.jobs,ids,base,points,P,cap)
        else:
            x,value,duals,prices=ag.optimize(atlas.jobs,ids,base,points)
        truth=min(g@x+b for j in atlas.jobs for g,b in [ag.scoring(j,ids,x)])
        stats.append(dict(rows=len(duals),upper=float(value),response=float(truth)))
        if it==41 or reserve is None and value<=.021-1.e-9:
            break
        if not cuts.separate(x)and truth>=value-1.e-8:
            break
        points.append(x)
    if reserve is None:
        return cuts.prices(points,duals,prices),stats
    key=inner_key(atlas.jobs,ids,x)
    return (key if layout is None else layout.encoded(ids,key)),stats


def outer(atlas,n=512,layout=None):
    guard=atlas.closure()
    ids=np.array(guard['remaining'] if layout is None else sorted(layout.eligible),dtype=int)
    if not len(ids):
        price,process={'face':[],'objective':[]},[]
    else:
        price,process=optimize(atlas,ids,n,None,layout)
    return dict(guard=guard,price=price,runs=process,upper=atlas.bounds(price,layout))


def inner(atlas,guard,sides=128,layout=None):
    allowed=set(guard['remaining'])
    steps=[]
    margins={}
    for _ in range(6):
        if layout is not None:
            allowed=layout.allowed(allowed)
        if not allowed:
            break
        ids=np.array(sorted(allowed),dtype=int)
        note=dict(free=len(ids),reserve=len(margins))
        steps.append(note)
        try:
            y,report=optimize(atlas,ids,sides,margins,layout)
        except (ValueError,ArithmeticError) as exc:
            note.update(reason=str(exc))
            if not margins:
                break
            for f,k in margins:
                allowed.difference_update(atlas.rows[f][0])
            margins={}
            continue
        bad=atlas.violations(y)
        details=ag.state(atlas.jobs,y)
        note.update(history=report,violations=bad,endpoint_ok=details['verified'])
        if not bad:
            if details['verified']:
                return dict(steps=steps,state=details),y
            break
        pending={}
        for f,k in bad:
            # Use one reserve per distinct target normal at the offending face.
            t=atlas.rows[f][2][k][0]
            first=next(q for q in range(len(atlas.choices)) if atlas.rows[f][2][q][0]==t)
            if (f,first)in margins:
                allowed.difference_update(atlas.rows[f][0])
            pending[f,first]=2.e-7
        margins.update(pending)
    return dict(steps=steps),None
