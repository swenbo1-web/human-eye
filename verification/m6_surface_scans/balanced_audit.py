"""Whole active support, both orthographic views. No query to a live tool.

In each projection the source chart has positive determinants. The
deformed chart changes only interior vertices, keeps all determinants
positive throughout, and has the very same boundary. Counts on regular
rays are therefore unchanged by boundary degree. Contacts with static
third faces are excluded independently, in world coordinates.
"""
from fractions import Fraction as F
from math import isqrt
from types import SimpleNamespace
import numpy as np
import contact
import trajectory as tr
import mesh_account as ma
import mesh_grid as mg
from sensor_projection import VIEW,SCALE
from paths import need
import stroke

U=mg.UNIT


def sheet(job,v,tag):
    # Full scene, not just the triangles with selected material.
    A,B,X,Z=[int(F(t)*(1<<28))for t in VIEW[tag]]
    D=1<<28
    need((A/D,B/D,X/D,Z/D)==VIEW[tag])
    p=ma.units(v).tolist()
    chart=[(A*x+B*z,y,z) for x,y,z in p]
    heights=[(z,z) for x,y,z in p]
    tested=shared=behind=0
    mesh=job.tri.tolist()
    lo=[[],[]]
    hi=[[],[]]
    for t in mesh:
        for i in range(2):
            q=[chart[v][i]for v in t]
            lo[i].append(min(q))
            hi[i].append(max(q))
    points=[np.array(seq)for seq in lo+hi]
    # Broad phase: monotone float casting cannot remove an inclusive overlap.
    a,b,c,d=[np.asarray(x,dtype=float)for x in points]
    for i in job.support.tolist():
        left=mesh[i]
        need(contact.area(*(chart[z]for z in left))>0,('behind',tag,i))
        for x in left:
            h,y,z=chart[x]
            need(2*abs(h-(A*X+B*Z)*(U//D))<int(SCALE*D*U)
                 and 2*abs(y)<int(SCALE*U))
        candidates=np.flatnonzero((a<=c[i])&(b<=d[i])&(c>=a[i])&(d>=b[i]))
        for k in candidates.tolist():
            if k==i:
                continue
            ok,u,t,failed=contact.gap(chart,heights,left,mesh[k])
            need(ok,('view',tag,i,k,failed))
            tested+=1
            shared+=u
            behind+=t
    return [tested,shared,behind]


def continuous(job,key):
    # For *arbitrary* simultaneous positive motion along Z within
    # each vertex's closed interval. Includes both product roundings.
    end=job.xyz.copy()
    s=end[:,2]
    e=stroke.evaluate(s,key)
    delta=np.maximum(np.abs(key.astype(float)-s),np.abs(e-s))
    moving=np.flatnonzero(delta!=0.)
    guard=end.copy()
    guard[:,2]+=job.sign*delta
    need(np.array_equal(guard[:,2],np.where((key.astype('d')-e)*job.sign>=0,key,e)))
    base=ma.units(end).tolist()
    goal=ma.units(guard).tolist()
    for view in VIEW:
        a,b,c,d=[int(F(t)*(1<<28))for t in VIEW[view]]
        for x,y,z in job.patch.tolist():
            corners=[]
            for i in (x,y,z):
                p,q=[a*ws[i][0]+b*ws[i][2] for ws in (base,goal)]
                corners.append((min(p,q),max(p,q)))
            i,j,k=(base[l][1]for l in (x,y,z))
            signed=sum(w[int(val<0)]*val for w,val in zip(corners,(j-k,k-i,i-j)))
            need(signed>0,('orientation box',view,x,y,z))
    evidence=contact.whole(end,job.tri,moving,guard)
    need(evidence.pop('ok'))
    evidence.pop('elapsed_s')
    return evidence


def safety(B,S,T,parent,goal):
    R=B.R
    j=R.j
    source=R.base[S]
    key=R.key[S]
    on=R.y[S]
    moving=source[:,2]!=key
    ids=np.flatnonzero(np.isin(parent,j.support))
    fixed=j.protected[R.P[S]].any(axis=1)
    patch=T[ids]
    actual=np.flatnonzero(moving[T].any(axis=1))
    z=SimpleNamespace(tri=T,xyz=source,sign=j.sign,target=goal,
                locked=~moving,support=ids,patch=patch,actual_faces=actual,
                risk=np.flatnonzero(fixed[T].any(axis=1)))
    z.edges=stroke.Problem.links(z)
    need(set(z.risk).isdisjoint(actual)and len(z.risk)==len(j.risk))
    need(np.array_equal(T[z.risk],j.tri[j.risk]))
    for p in range(j.n,len(source)):
        need(not fixed[p])
    start=ma.units(source[:,2])
    move=ma.units(on[:,2])-start
    raw=ma.units(key.astype('d'))-start
    need(np.all(move*j.sign>=0)and np.all(raw*j.sign>=0))
    need(not moving[:j.n][j.locked].any())
    need(all(np.max(abs(r))*1000*5<=3*U and abs(r).sum()*1000<=16*U for r in (move,raw)))
    need(len(patch)<=512)
    anchor,w=j.anchor
    origin=[sum(F(float(t))*F(float(u))for t,u in zip(column,w))
            for column in j.xyz[j.tri[anchor]].T]
    distance=max(sum((F(float(x))-c)**2 for x,c in zip(row,origin))for row in source[moving])
    need(distance<=F(15,1000)**2)
    position=tr.proof(z,key)
    need(position['ok'])
    chart={v:sheet(z,source,v)for v in VIEW}
    motion=continuous(z,key)
    return dict(hinges=position['hinges'],contact=motion,views=chart,
                raw=int(abs(raw).sum()),dose=int(abs(move).sum()),peak=int(abs(move).max()),
                radius_nm_upper=1+isqrt(int(distance*10**18)))


def rms_interval(start,on,ref,T):
    # Integral of square by mid-edge rule and outward radical bounds.
    a,b,c=[ma.units(x).tolist()for x in (start,on,ref)]
    den=[0,0]
    sums=[[0,0],[0,0]]
    for t in T.tolist():
        n=tr.chord_vectors(c,t)
        lower=isqrt(tr.dot(n,n)<<28)
        weights=(lower,lower+1)
        for h in (0,1):
            den[h]+=weights[h]
        for j,row in enumerate((a,b)):
            u,v,w=[row[i][2]-c[i][2]for i in t]
            e=(u+v)**2+(v+w)**2+(w+u)**2
            for h in (0,1):
                sums[j][h]+=weights[h]*e
    prior=isqrt((sums[0][0]*10**30)//(12*den[1]*U**2))
    final=1+isqrt((sums[1][1]*10**30)//(12*den[0]*U**2))
    return prior-final
