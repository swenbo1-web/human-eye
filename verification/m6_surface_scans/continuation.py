"""Reweight the angular dual by an objective valid for every admissible reading."""
from fractions import Fraction as F
import time
from paths import need
import energy_window as ew
import screening as sn
from screening import az,fb,af


def common(m,price,limit=None):
    groups=az.limits(m)
    ids=sorted(i for g,_ in groups for i in g)
    if not ids:
        need(price=={})
        return None
    b,g=fb.support(m,ids,price['face'])
    b+=af.sum_support(m,price['angular'],g)
    u=F(price['total'])
    v=F(price['sweep'])
    top,budget,sweep=fb.caps(m,limit)
    need(min(u,v)>=0 and (v==0 or sweep is not None))
    b+=u*budget
    if v:
        b+=v*sweep
    volume=fb.volume(m)
    for i in ids:
        g[i]-=u+v*volume[i]
    table=[]
    weight=F(0)
    for row in price['objective']:
        z=F(row['weight'])
        probe={int(i):round(F(x)*m.unit/1000)for i,x in row['probe'].items()}
        need(z>0 and probe.keys()<=set(ids))
        weight+=z
        table.append((z,probe))
    need(weight>0)
    return b,g,table,weight,[(group,min(top,cap))for group,cap in groups]


def value(m,shared,mode,previous=None):
    if shared is None:
        return F(0)
    b,base,table,weight,groups=shared
    g=base.copy()
    e=ew.Energy(m,mode,az.encode(m,previous))
    for z,p in table:
        c,h=e.cut(list(g),p)
        b+=z*c
        for i,x in h.items():
            g[i]+=z*x
    for group,cap in groups:
        b+=cap*max(F(0),sum(g[i]for i in group))
    return az.du.up(max(F(0),b/weight))


def rerate(j,answers,allowed,row,modes=('centers','adverse','physical'),previous=None,limit=None):
    started=time.perf_counter()
    m=az.chart(j,answers,allowed)
    ss=az.ss.reduce(m)
    need(ss==row['stress'])
    common_part=common(m,row['price'],limit)
    out={mode:value(m,common_part,mode,previous)for mode in modes}
    return dict(values=out,extra_s=time.perf_counter()-started)
