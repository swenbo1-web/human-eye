"""A common label per future reading. Never assume which label a future reply will have.

One label per vertex is necessary, even if the endpoint of its subinterval
most favorable to each incident face is different. Tables are tiny and
summed exactly by variable elimination. The certificate also works with
weights from a relaxation that ignored the labels.
"""
from collections import defaultdict
from fractions import Fraction as F
from itertools import product
from math import lcm,ceil
import numpy as np
from paths import need
from trajectory import chord_vectors
import continuation as cc
import factor_min as fm
from continuation import az,af,fb

PREC=10**14


def bins(codes,n):
    need(1<=n<=len(codes))
    return [(codes[k*len(codes)//n],codes[(k+1)*len(codes)//n-1])for k in range(n)]


def candidates(m,f,count,accepted=None):
    tri=m.original_rows[f][0]
    variables=[]
    lookup=[]
    tick=F(m.unit,az.pc.ps.period)
    need(tick.denominator==1)
    for i,(ends,rad) in zip(tri,af.ranges(m,tri),strict=True):
        if i in m.pending:
            variables.append(i)
            codes=az.pc.ps.alphabet(m.jobs[0],i)
            if accepted is not None and i in accepted:
                codes=list(accepted[i])
                need(codes and codes==sorted(set(codes))and set(codes)<=set(az.pc.ps.alphabet(m.jobs[0],i)))
            sub=bins(codes,count)
            lookup.append([(sorted(set(int(tick)*z for z in segment)),rad)for segment in sub])
        else:
            lookup.append([(ends,rad)])
    keys=[]
    goals={}
    for pack in product(*lookup):
        row=[]
        for centers in product(*(z for z,_ in pack)):
            if centers not in goals:
                corners=[]
                for signs in az.SIGNS:
                    p={i:(*m.base[i][:2],z+s*r)for i,z,s,(_,r)in zip(tri,centers,signs,pack,strict=True)}
                    corners.append(chord_vectors(p,tri))
                goals[centers]=corners
            row.append(centers)
        keys.append(row)
    return variables,keys,goals


def aggregate(price):
    grouped=defaultdict(list)
    for row in price:
        f=row['face']
        w=F(row['weight'])
        v=row['v']
        need(w>=0 and len(v)==2 and all(type(x)is int for x in v))
        grouped[f].append((w,v))
    for f,rows in sorted(grouped.items()):
        y=[sum(w*v[i]for w,v in rows)for i in range(2)]
        den=lcm(*(x.denominator for x in y))
        yield f,[int(x*den)for x in y],den


def table(m,f,v,den,count=2,accepted=None):
    variables,keys,goals=candidates(m,f,count,accepted)
    cap={}
    co=None
    for z,group in goals.items():
        co,upper=af.exact_row(m,f,v,[group])
        cap[z]=upper/den
    block=[max(cap[k]for k in row)for row in keys]
    return variables,block,{i:w/den for i,w in co.items()}


def worst(m,price,count=2,accepted=None):
    form=dict(constant=0,variables=sorted(m.future),factors=[])
    g=defaultdict(F)
    weak=F(0)
    for f,v,den in aggregate(price):
        group,block,co=table(m,f,v,den,count,accepted)
        weak+=max(block)
        form['factors'].append((group,[-ceil(x*PREC)for x in block]))
        for i,val in co.items():
            g[i]+=val
    if count==2:
        info=fm.minimum(form)
        return F(-info['integer'],PREC),g,weak,info
    need(count==1)
    return weak,g,weak,None


def prepared(m,price,limit=None,count=2):
    no_angles=dict(price,angular=[])if price else price
    fixed=cc.common(m,no_angles,limit)
    if fixed is None:
        return None,{}
    b,g,table,weight,groups=fixed
    q,h,weak,labels=worst(m,price['angular'],count)
    for i,v in h.items():
        if i in g:
            g[i]-=v
    return (b+q,g,table,weight,groups),dict(angular=float(q),unshared=float(weak),labels=labels)


def value(m,price,limit=None,previous=None):
    k,side=prepared(m,price,limit)
    return dict(values={mode:cc.value(m,k,mode,previous)for mode in ('centers','physical')},side=side)
