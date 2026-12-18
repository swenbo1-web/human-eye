"""Find signed-ray tests for the continuous material-light restriction.

This is separation only. A found light and a compatible height realization
are usable in an upper bound. Failure to find one never certifies shading.
"""
import numpy as np
from itertools import product
from paths import need
import lamp_search as light
import stroke
import lighting_sources as ls
import proof_io as io

DEN=1<<23


def line_hits(n):
    clouds=[]
    for d in (0,1):
        i=1-d
        for sign in (-3.,3.):
            u=np.ones_like(n)
            live=np.abs(n[:,i])>1.e-12
            u[:,d]=sign
            u[live,i]=-(n[live,2]+n[live,d]*sign)/n[live,i]
            clouds.append(u[live&(np.abs(u[:,i])<=3.)])
    return np.vstack(clouds)[:,:2]


def grid(k):
    return np.array(list(product(np.linspace(-3.,3.,k),repeat=2)))


def code(xy):
    a=np.clip(np.rint(xy*DEN),-3*DEN,3*DEN).astype(np.int64)
    return np.unique(a,axis=0)


def evaluate(field,coords,n=5):
    r=np.column_stack((coords,np.full(len(coords),DEN)))
    scores=[]
    for i in range(0,len(r),260):
        scores.extend(field.estimate(r[i:i+260],n)[0].tolist())
    return np.asarray(scores)


def distinct(s,z,cap,spacing):
    chosen=[]
    for i in s.argsort():
        if not chosen or min(np.max(np.abs(v-z[i]))for v in chosen)>spacing*DEN:
            chosen.append(z[i])
            if len(chosen)==cap:
                break
    return np.asarray(chosen)


def separate(field,extra=(),max_count=12):
    # On an edge of a light square a clamp changes sign at an easily
    # reconstructed coordinate. Include all such events from both surfaces,
    # then follow distinct angular basins, including along interior creases.
    seeds=[]
    for t in [field.n,field.w,field.v]:
        p=t[3*np.abs(t[:,:2]).sum(axis=1)>=t[:,2]]
        if len(p):
            seeds.append(line_hits(p))
    if extra:
        a=np.asarray(extra)
        seeds.append(a[:,:2]/a[:,2,None])
    z=code(np.vstack([grid(19),*seeds]))
    order=evaluate(field,z,3)
    best=distinct(order,z,max_count,.055)
    for n in (5,8,11,14,17,20):
        delta=grid(9)*(2**(-n+1))
        rows=(best[:,None,:]/DEN+delta).reshape(-1,2)
        z=code(rows)
        s=evaluate(field,z,4)
        best=distinct(s,z,max_count,max(.00015,.8*2**(-n)))
    pts=np.column_stack((best,np.full(len(best),DEN)))
    val,h=field.estimate(pts,7)
    return [(float(val[i]),dict(point=pts[i].tolist(),
         samples=[[int(t),int(s)]for t,s in zip(field.nodes,h[i])if s]))for i in val.argsort()]


def rays(j,ans,key):
    center,r=ls.interval(j,ans)
    on=j.xyz.copy()
    on[:,2]=io.endpoint(j,key)
    return light.Trial(j.xyz,on,center,j.patch,r)
