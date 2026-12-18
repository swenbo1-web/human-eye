"""Second rank proof using a direct residual derivative and chart normals."""
from pathlib import Path
from itertools import chain
from statistics import median
from fractions import Fraction as F
import math,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
from trajectory import dot
import proof_io as io
import rank_run
from verify_sparse import unit_domain,RADIUS

BLOCKS='6409c169a8af8311a90127bc89c6cc0757d6e23be3f17df0342cb36c97e06b4f'
POINTS='e107484ad945af27be568e162fc037e6a50cfc33e671b1226c1791c390287d54'
UNIT=10**18


def independently(job,key):
    d,a,z,new=unit_domain(job,key)
    end={i:(p[0],p[1],new[i])for i,p in a.items()}
    ref={i:(p[0],p[1],z[i])for i,p in a.items()}
    rt=10**60
    rows=[]
    for tri in job.patch.tolist():
        now=io.chart_normal(a,tri)
        after=io.chart_normal(end,tri)
        if now==after:
            continue
        origin=io.chart_normal(ref,tri)
        # Multiply the desired signed-cosine condition by |after|>0.
        q=math.isqrt(dot(after,after)*rt**2//dot(now,now))
        v=tuple(i*rt-j*q for i,j in zip(after,now))
        upper=dot(v,origin)+abs(dot(now,origin))
        row={}
        for i in tri:
            t={p:ref[p]for p in tri}
            x,y,h=t[i]
            t[i]=(x,y,h+int(RADIUS*d)*job.sign)
            w=tuple(c-b for c,b in zip(io.chart_normal(t,tri),origin))
            row[i]=dot(v,w)
            upper+=abs(dot(now,w))
        need(upper>=0)
        if sum(map(abs,row.values()))>upper:
            rows.append((row,upper))
    for i in np.flatnonzero(job.xyz[:,2]!=key).tolist():
        w=min((F(float(job.target[i,2]))-F(float(p)))*1000*job.sign/RADIUS
              for p in (key[i],io.endpoint(job,key)[i]))
        if w<1:
            rows.append(({i:w.denominator},w.numerator))
    return rows


def rank_certificate(norms,blocks,ids):
    # Disjoint support is essential so that a closed infinity-norm unit
    # sphere maps to vectors on that same sphere before linear measurements.
    loc={}
    for j,terms in enumerate(blocks):
        need(len(terms)>0)
        for i,sign in terms:
            need(i in ids and i not in loc and type(sign)is int and abs(sign)==1)
            loc[i]=(j,sign)
    reduced=[]
    for rule,b in norms:
        vec={}
        for i,v in rule.items():
            if i in loc:
                h,sign=loc[i]
                vec[h]=vec.get(h,0)+sign*v
        w=[(i,abs(d))for i,d in vec.items() if d]
        if w and sum(d for i,d in w)>b:
            reduced.append((w,b))
    values=[UNIT]*len(blocks)
    # Simultaneous, outward-rounded Jacobi enclosure. No LP or FPU residual.
    for _ in range(500):
        if max(values,default=0)<UNIT:
            break
        next_values=values.copy()
        for w,b in reduced:
            q=sum(d*values[i]for i,d in w)+b*UNIT
            for i,d in w:
                hint=(q+d-1)//d-values[i]
                need(hint>=0)
                next_values[i]=min(next_values[i],hint)
        if next_values==values:
            break
        values=next_values
    need(max(values,default=0)<UNIT,"unit vector not excluded")
    return len(blocks)


def profile(rr):
    return dict(per_side=rr[:2],same=max(rr),separate=sum(rr[:2]),
          two=(sum(rr[:2])+1)//2)


def verify():
    blocks=io.unbox(HERE/'blocks.json.gz',BLOCKS)['cases']
    old=io.unbox(HERE/'ranks.json.gz',POINTS)['cases']
    table={}
    need(set(blocks)==set(old))
    for k,l,jobs,key in rank_run.tasks():
        a,b=[independently(j,key)for j in jobs]
        ids=set(jobs[0].patch.ravel().tolist())
        one=[]
        two=[]
        init=old[k][l]
        for variant,rows in [('left',a),('right',b),('same',a+b)]:
            prior=init[variant]
            rr=rank_certificate(rows,[[(i,1)]for i in prior["ids"]],ids)
            need(rr==prior['bound'])
            one.append(rr)
            test=rank_certificate(rows,blocks[k][l][variant],ids)
            need(test>=rr)
            two.append(test)
        need(profile(one)['same']==init['same_positions'])
        need(profile(one)['two']==init['arbitrary_two_readings'])
        table.setdefault(k,{})[l]=dict(original=profile(one),extended=profile(two))
    need(len(table)==len(blocks)==32)
    out={}
    for l in 'NR':
        current=[r[l]['extended']for r in table.values()]
        out[l]={k:dict(low=min(m[k]for m in current),median=median(m[k]for m in current),
               high=max(m[k]for m in current))for k in ('same','separate','two')}
    return dict(summary=out,cases=table)


if __name__=='__main__':
    ensure_isolated()
    d=verify()
    if len(sys.argv)==2:
        save(Path(sys.argv[1]),d)
    print(d['summary'])
