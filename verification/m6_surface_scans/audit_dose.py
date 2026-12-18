"""An independent proof checker for the fixed-dose information comparison.

All terms are assembled directly from the binary inputs, using exact rational
scalars, squared midpoint quadrature and directed dyadic roots. Except for
constant-motion restrictions there is no solver or dual builder dependency.
"""
from pathlib import Path
from fractions import Fraction as F
from collections import defaultdict
from math import isqrt,floor
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import proof_io as io
import early_verify as ev
from trajectory import dot
from lattice import integer,GRID
import lattice_audit

UNIT=1<<100


def root(x):
    a,b=x.as_integer_ratio()
    need(a>=0 and b>=1)
    w=isqrt(a*UNIT**2//b)
    return F(w,UNIT),F(w+1,UNIT)


def square(u):
    return sum((x+y)**2 for x,y in zip(u,u[1:]+u[:1]))


def xy(j):
    return {i:tuple(F(float(v))*1000 for v in j.xyz[i])for i in np.unique(j.patch).tolist()}


def intervals(j):
    xyz=xy(j)
    target={i:(x,y,F(float(j.target[i,2]))*1000)for i,(x,y,z)in xyz.items()}
    d={i:(p[2]-xyz[i][2])*j.sign for i,p in target.items()}
    need(min(d.values())>=0)
    data=[]
    lo=hi=small=large=F()
    for tri in j.patch.tolist():
        n=io.chart_normal(target,tri)
        a,b=root(dot(n,n))
        need(a>0)
        value=square([d[i]for i in tri])
        small+=a
        large+=b
        lo+=a*value
        hi+=b*value
        data.append((tri,a,b))
    start=root(lo/(12*large))[0],root(hi/(12*small))[1]
    return d,data,small,large,start


def cost(j,key):
    actual=io.endpoint(j,key)
    x={i:(F(float(actual[i]))-F(float(j.xyz[i,2])))*1000*j.sign
                         for i in np.flatnonzero(actual!=j.xyz[:,2]).tolist()}
    need(x and set(x)<=set(j.free.tolist())and min(x.values())>0)
    return x


def volume(j):
    u=xy(j)
    out=defaultdict(F)
    for tri in j.patch.tolist():
        weight=io.chart_normal(u,tri)[2]/F(6)
        need(weight>0)
        for i in tri:
            out[i]+=weight
    return dict(out)


def usage(x,w):
    return max(x.values()),sum(x.values()),sum(w[i]*z for i,z in x.items())


def effect(j,x):
    d,parts,a,b,initial=intervals(j)
    lo=hi=F()
    for tri,l,h in parts:
        u=[d[i]-x.get(i,0)for i in tri]
        need(min(u)>=0)
        v=square(u)
        lo+=l*v
        hi+=h*v
    return initial[0]-root(hi/(12*a))[1],initial[1]-root(lo/(12*b))[0]


def tangent(assembled,point):
    d,parts,a,b,start=assembled
    norm=F()
    coeff=defaultdict(F)
    for tri,lo,hi in parts:
        r=[z-max(0,min(z,F(point.get(str(i),0))))for i in tri for z in (d[i],)]
        norm+=hi*square(r)
        for u,v,s,t in zip(tri,tri[1:]+tri[:1],r,r[1:]+r[:1]):
            coeff[u]+=lo*(s+t)
            coeff[v]+=lo*(s+t)
    need(norm>0)
    den=root(12*b*norm)[1]
    g={i:q/den for i,q in coeff.items()}
    return start[1]-sum(g[i]*s for i,s in d.items()),g


def polar(m,row):
    f=row['face']
    need(type(row['code'])is int and 0<=row['code']<len(m.choices))
    tri,n,terms=m.rows[f]
    t,z=terms[row['code']]
    need(n==io.chart_normal(m.base,tri)and t==io.chart_normal({i:(*m.base[i][:2],u)for i,u in zip(tri,z)},tri))
    s=[F(x)for x in row['w']]
    need(len(s)==3 and t[2]==n[2]>0 and dot(t,n)>0)
    tt,nt,st=dot(t,t),dot(n,t),dot(s,t)
    rho=root((dot(n,n)*tt-nt*nt)*(dot(s,s)*tt-st*st))[1]/nt
    h=tuple(x-y*(st+rho)/tt for x,y in zip(s,t))
    norm=-dot(h,n)/n[2]
    need(norm>=0)
    p={}
    for i in tri:
        q={v:m.base[v]for v in tri}
        x,y,w=q[i]
        q[i]=x,y,w+m.jobs[0].sign
        e=io.chart_normal(q,tri)
        p[i]=dot(h,[u-v for u,v in zip(e,n)])*m.unit/(n[2]*1000)
    need(sum(p.values())==0)
    return norm,p


def availability(m):
    remaining=set(m.initial)
    while True:
        before=len(remaining)
        for f,(tri,n,table)in m.rows.items():
            free=set(tri)&remaining
            if not free or len(free)==3:
                continue
            for code,(t,z)in enumerate(table):
                if dot(t,n)<=0:
                    continue
                g=ev.vl.row(m,code,f)
                if all(g[i]<=0 for i in free):
                    remaining.difference_update(free)
                    break
        if before==len(remaining):
            break
    need(remaining==set(m.closure()['remaining']))
    bundles=[]
    for group in ev.paired_stress.combine([m.rows[f][0]for f in m.parallel]):
        if set(group)<=remaining:
            z=[integer(m.jobs[0].xyz[i,2])*m.jobs[0].sign for i in group]
            cap=floor(min(m.vertex[i]for i in group)*GRID/1000)
            end=lattice_audit.scan(z,cap)[0]
            if end>0:
                bundles.append((list(group),F(end*1000,GRID)))
        remaining.difference_update(group)
    return bundles+[([i],m.vertex[i])for i in sorted(remaining)]


def upper(m,terms,limit,actual):
    ev.vl.vb.tie_proofs(m)
    for step in terms['stress']:
        ev.stresses(m,step)
    packets=availability(m)
    if not packets:
        need(terms['bound']['upper_mm']==0.)
        return F(0)
    u=volume(actual)
    if limit is not None:
        top,cap,vol=usage(cost(actual,limit),u)
    else:
        top,cap,vol=F(3,5),F(16),None
    data=intervals(actual)
    rules=terms['price']
    ws,wv=F(rules['total']),F(rules['sweep'])
    need(ws>=0 and wv>=0 and (vol is not None or wv==0))
    columns={v:-ws-wv*u[v] for endpoints,c in packets for v in endpoints}
    mass=F()
    value=ws*cap+wv*(vol or 0)
    for r in rules['objective']:
        q=F(r['weight'])
        need(q>0)
        c,g=tangent(data,r['probe'])
        value+=q*c
        mass+=q
        for i in columns:
            columns[i]+=g[i]*q
    need(mass>0)
    for r in rules['face']:
        q=F(r['weight'])
        need(q>=0)
        c,g=polar(m,r)
        value+=c*q
        for i,v in g.items():
            if i in columns:
                columns[i]-=v*q
    for bundle,v in packets:
        value+=min(top,v)*max(0,sum(columns[i]for i in bundle))
    need(value>=0 and value/mass<=(F(terms['bound']['upper_mm'])+F(1,10**11)))
    return value/mass
