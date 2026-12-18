"""Uneliminated prices as a lower bound conditional on a binary pattern.

For any set of exact vertices A, feasibility would imply
    count(A intersect relevant) >= const + sum_t f_t(A intersect t).
Costs are rounded down after cancellation. Prices can be signed.
Only faces meeting a free vertex enter the count.
"""
from pathlib import Path
from itertools import product,combinations
from fractions import Fraction as F
import math,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import price_bound as pb
import finite_price as fp

UNIT=10**10


def conditional(jobs,d,mandatory=None):
    free,cap=pb.displacements(jobs)
    j=jobs[0]
    labels=j.actual_faces.tolist()
    idx={f:j.tri[f].tolist()for f in labels}
    relevant=sorted({i for tri in idx.values()for i in tri})
    base={i:tuple(F(x)*1000 for x in j.xyz[i])for i in relevant}
    constant,x=pb.motion_price(jobs,base,free,d['energy'])
    cost={i:F(1)for i in relevant}
    equal=fp.masks(jobs) if 'balanced'in d else {}
    terms={f:[]for f in labels}
    for f,g,subset,i,price in d.get('balanced',[]):
        need(g in terms and f in terms and f!=g)
        need(set(subset)<=set(idx[g])&set(idx[f]))
        need(i is None or i in cap and i in idx[g] and i in idx[f])
        terms[f].append((subset,i,F(price)))
        terms[g].append((subset,i,-F(price)))
    examined=set()
    buckets=[]
    for plane in d["faces"]:
        f=plane['face']
        need(f in terms and f not in examined)
        examined.add(f)
        tri=idx[f]
        u=list(map(F,plane['x']))
        q=list(map(F,plane['q']))
        need(len(u)==len(q)==3)
        for i,a,b in zip(tri,u,q):
            if i in cap:
                x[i]-=a
            else:
                need(a==0)
            cost[i]-=b
        supports=[[]for _ in pb.BITS]
        for code,side,signs,w,price in plane['planes']:
            need(type(code)is int and 0<=code<8 and price>=0)
            coeff,intercept=pb.plane(jobs,base,f,pb.BITS[code],side,signs,w)
            supports[code].append((coeff,intercept,F(price)))
        values=[]
        for code,bits in enumerate(pb.BITS):
            mask={i for i,h in zip(tri,bits) if h}
            intercept=sum(v*b for v,b in zip(q,bits))
            charge={i:v for i,v in zip(tri,u)if i in cap}
            for c,offset,price in supports[code]:
                intercept-=price*offset
                for i in charge:
                    charge[i]+=c[i]*price
            for positions,p,price in terms[f]:
                if all(i in mask for i in positions):
                    if p is None:
                        intercept+=price
                    else:
                        charge[p]+=price
            if (f,code)in equal:
                intercept+=min(0,sum(charge.values()))*equal[f,code]
            else:
                intercept+=sum(min(charge[i],0)*cap[i][int(i in mask)]for i in charge)
            values.append(intercept)
        buckets.append((tuple(tri),values))
    need(examined==set(labels))
    for i in relevant:
        term=min(0,x[i])if i in x else 0
        weight=cap.get(i,(0,0))
        buckets.append(((i,),[term*weight[0],cost[i]+term*weight[1]]))
    tables=[]
    for row,weights in buckets:
        low=min(weights)
        constant+=low
        entries=[math.floor((q-low)*UNIT)for q in weights]
        if max(entries)>0:
            tables.append((row,entries))
    return dict(variables=relevant,constant=math.floor(constant*UNIT),factors=tables)


def distribute(d):
    """Return a simpler bound with one term per vertex by packing factors.

    This is valid without a gradient or any assumption about the optimizer.
    Every local table is nonnegative. Charge a guaranteed fraction of each
    residual to one at a time. Only needed to speed up enumeration.
    """
    base=d['constant']
    weights={i:0 for i in d['variables']}
    rest=[]
    for row,table in d['factors']:
        current=table.copy()
        for k,i in enumerate(row):
            flag=1<<(len(row)-1-k)
            for h in [False,True]:
                use=[t for t in range(len(table))if bool(flag&t)==h]
                charge=min(current[t]for t in use)
                if h:
                    weights[i]+=charge
                else:
                    weights[i]-=charge
                    base+=charge
                for t in use:
                    current[t]-=charge
        if max(current):
            rest.append((row,current))
    return base,weights,rest


def evaluate(d,subset):
    value=d['constant']
    for row,table in d['factors']:
        index=0
        for i in row:
            index=2*index+int(i in subset)
        value+=table[index]
    return value


def enumerate_feasible(d,budget):
    """Exact multi-price branch-and-bound over all binary sensor subsets."""
    source=d[0]['variables']
    need(all(v['variables']==source for v in d))
    packed=[distribute(t)for t in d]
    weights=[w for b,w,t in packed]
    order=sorted(source,key=lambda i:(min(w[i]for w in weights),sum(w[i]for w in weights),i))
    where={i:l for l,i in enumerate(order)}
    last=[[]for i in order]
    bases=[]
    params=[]
    extension=[]
    for k,(b,w,r)in enumerate(packed):
        for row,vals in r:
            indices=tuple(where[i]for i in row)
            last[max(indices)].append((k,indices,vals))
        bases.append(b)
        params.append([w[i]-UNIT for i in order])
        extension.append([[0]+list(np.cumsum(sorted(min(0,w[i]-UNIT)for i in order[h:])[:budget],dtype=object))
                          for h in range(len(order)+1)])
    totals=[0,0,0]
    state=[0]*len(order)
    def visit(level,count,cost):
        totals[0]+=1
        allowance=budget-count
        if any(t+ext[level][min(allowance,len(order)-level)]>0 for t,ext in zip(cost,extension)):
            totals[1]+=1
            return
        if level==len(order):
            totals[2]+=1
            yield tuple(sorted(order[i]for i,x in enumerate(state)if x))
            return
        for bit in range(1+int(allowance>0)):
            state[level]=bit
            new=[v+p[level]*bit for v,p in zip(cost,params)]
            for k,idx,vals in last[level]:
                term=0
                for h in idx:
                    term=term*2+state[h]
                new[k]+=vals[term]
            yield from visit(level+1,count+bit,new)
    survivors=list(visit(0,0,bases))
    return survivors,totals
