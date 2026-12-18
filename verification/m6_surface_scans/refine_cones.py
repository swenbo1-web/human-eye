"""Exact margins for a pointwise refinement of an existing field.

Raw target uncertainty is placed on the *original* chart. Each new
vertex can also have a rounding error of either sign up to one half
of the largest binary32 spacing needed on its interval.
"""
from itertools import combinations
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import mesh_grid as mg
import numpy as np
import trajectory as tr
from paths import need

S=2**60*15625
Q=S//mg.UNIT


def component(y):
    v=float(y)
    a,b=v.as_integer_ratio()
    need(S%b==0)
    return a*(S//b)


def half_step(q):
    # The upper bound on |height| is at least 0.5 micrometre.
    e=q.bit_length()-S.bit_length()
    if q*(1<<-e)<S:
        e-=1
    need(-22<=e<0 and S% (1<<(24-e))==0)
    need(S<=q*(1<<-e)<2*S)
    return S>>(24-e)


def orientation(n,m,x):
    a,b=tr.dot(n,x),tr.dot(m,x)
    if a>=0>b:
        return -1
    if b>=0>a:
        return 1
    delta=b*b*tr.dot(n,n)-a*a*tr.dot(m,m)
    return ((delta>0)-(delta<0))*(1 if b>=0 else -1)


def ordinals(x):
    return (x%4,x//4)


def turn(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def gradients(a,b,c):
    return ((c[1]-b[1],b[0]-c[0],0),(a[1]-c[1],c[0]-a[0],0),(b[1]-a[1],a[0]-b[0],0))


class Layout:
    def __init__(self,j,old,c,r):
        self.j=j
        T,parent,P=mg.build(j,old,'local2')
        self.T,self.parent,self.P=T,parent,P
        ex=mg.interpolate(j.xyz,P)
        ey=mg.interpolate(old,P)
        d=ey[:,2]-ex[:,2]
        base=mg.xyz(ex)
        placeholder=base.copy()
        placeholder[:,2]+=d
        key=mg.encode(base,d,placeholder,j.sign)
        dz=mg.state(base,key)
        need(np.array_equal(old,dz[:j.n]))
        need(np.all(np.abs(dz[:,2]-base[:,2])<=np.abs(d)))
        self.base,self.key,self.y=base,key,dz
        self.x0=[tuple(map(component,v))for v in base]
        self.x1=[tuple(map(component,v))for v in dz]
        z=[component(x)for x in c[:,2]]
        u=[S//(125000 if v==.008 else 2000000)for v in r]
        need(np.all(np.isin(r,[.008,.0005])))
        self.radius=u
        self.mean=[]
        self.pad=[]
        self.unusable=set()
        self.gain={}
        for i,t in enumerate(P.tolist()):
            mid=sum(z[p]for p in t)//4
            rng=sum(u[p]for p in t)//4
            pad=half_step(abs(mid)+rng)if i>=j.n else 0
            self.mean.append(mid)
            self.pad.append(pad)
            low=j.sign*(mid-self.x0[i][2])-rng-pad
            motion=max(abs(self.x0[i][2]-v) for v in (self.x1[i][2],component(key[i])))
            if motion>0 and motion>low:
                self.unusable.add(i)
        self.old=[[]for t in j.tri]
        self.star=[set()for p in P]
        for t,p in zip(T.tolist(),parent.tolist()):
            self.old[p].append(tuple(t))
            for i in t:
                self.star[i].add(p)

    def good(self,face):
        i,j,k=face
        order=(i,j,k)if i<j and i<k else ((j,k,i)if j<k else (k,i,j))
        prior=self.gain.get(order)
        if prior is not None:
            return prior
        n,m=tr.chord_vectors(self.x0,face),tr.chord_vectors(self.x1,face)
        if n[2]<=0:
            ok=False
        elif n==m:
            ok=True
        else:
            G=gradients(*(self.x0[i]for i in face))
            combined={}
            for i,g in zip(face,G):
                for v in self.P[i].tolist():
                    a,b=combined.get(v,(0,0))
                    combined[v]=a+g[0],b+g[1]
            # Worst joint height modes: only the incident root nodes
            # and the three new nodes contribute. Preserve shared signs.
            perturb={v:(-1 if orientation(n,m,(x,y,0))>0 else 1)*self.radius[v]
                     for v,(x,y)in combined.items()}
            worst=[]
            for i,g in zip(face,G):
                h=self.mean[i]+sum(perturb[v]for v in self.P[i].tolist())//4
                h+=(-1 if orientation(n,m,g)>0 else 1)*self.pad[i]
                worst.append((*self.x0[i][:2],h))
            t=tr.chord_vectors(worst,(0,1,2))
            ok=orientation(n,m,t)>=0
        self.gain[order]=ok
        return ok

    def considered(self):
        row=self.j
        return set(np.flatnonzero((self.base[:row.n,2]!=self.y[:row.n,2])[row.tri].any(1)).tolist())

    def initial(self):
        inside=self.considered()
        lost={p:[t for t in self.old[p]if not self.good(t)]for p in inside}
        return {p:q for p,q in lost.items()if q}
