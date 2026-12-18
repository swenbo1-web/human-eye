"""Maximal reuse of a proposed lineage by positively oriented chains.

Use only the obstructed parent faces to bound omissions. On an active
triangle, an interior edge must cancel, each selected boundary vertex must
start one forward boundary edge. Neighbours use the same selection bit.
Euler gives 2*(# retained non-original points) = sum(q)-#parents +
sum((2-incidence)*s), with q oriented subtriangle indicators and s selected
shared boundary nodes. A fractional upper bound can be rounded down.
"""
from itertools import combinations
from collections import Counter
import numpy as np
import refine_cones as rc
import cones
from paths import need


def cycle(tri):
    a,b,c=tri
    return ((a,b),(b,c),(c,a))


def points(R,p):
    vertices=sorted(set(u for f in R.old[p]for u in f))
    a,b,c=R.j.tri[p]
    kinds={}
    coords={}
    for u in vertices:
        x=R.P[u].tolist().count(int(b))
        y=R.P[u].tolist().count(int(c))
        coords[u]=(x,y)
        kinds[u]=sum(1<<i for i,w in enumerate((y,4-x-y,x))if w==0)
    return vertices,coords,kinds


def candidates(R,p):
    V,P,K=points(R,p)
    change=p in R.considered()
    out=[]
    for a,b,c in combinations([v for v in V if v not in R.unusable],3):
        orient=rc.turn(P[a],P[b],P[c])
        if not orient:
            continue
        tri=(a,b,c)if orient>0 else (a,c,b)
        if not change or R.good(tri):
            out.append(tri)
    return out


def build(R,active,partial=None):
    price={}
    rhs={}
    role=[]
    candidates_all=[]
    def row(id,v=0):
        if id not in price:
            rhs[id]=v
            price[id]=len(price)
        else:
            need(rhs[id]==v)
        return price[id]
    incidence=Counter()
    znodes={}
    for p in sorted(active):
        verts,pts,kind=points(R,p)
        for v in verts:
            if not kind[v]:
                continue
            ix=row((p,v),int(v<R.j.n))
            if v>=R.j.n and v not in R.unusable:
                incidence[v]+=1
                znodes.setdefault(v,[]).append((ix,-1))
        triangles=candidates(R,p)if partial is None else partial[p]
        for tri in triangles:
            edges=[]
            for u,v in cycle(tri):
                if kind[u]&kind[v]:
                    edges.append((row((p,u),int(u<R.j.n)),1))
                else:
                    edges.append((row((p,min(u,v),max(u,v))),1 if u<v else -1))
            role.append(edges)
            candidates_all.append((p,tri))
    need(all(1<=n<=2 for n in incidence.values()))
    costs=[1]*len(candidates_all)
    for v,rows in sorted(znodes.items()):
        costs.append(2-incidence[v])
        role.append(rows)
    return dict(coef=role,cost=costs,impact=candidates_all,z=sorted(znodes),
                b=list(rhs.values()),keys=list(price),count=len(active))


def verify(table,dual,shift=0):
    scale=1<<24
    cols=table['coef']
    b=table['b']
    # Any dual prices. The nonnegative reduced-value excess is
    # multiplied by unit upper bounds of the indicator variables.
    need(len(dual)==len(b)and all(type(d)is int for d in dual))
    bound=sum(a*y for a,y in zip(b,dual,strict=True))
    for col,z in zip(cols,table['cost'],strict=True):
        term=scale*z-sum(d*dual[i]for i,d in col)
        bound+=max(0,term)
    ticks=bound-table['count']*scale
    return ticks//(2*scale)


def lp(table,domain=False):
    import highspy as hp
    H=cones.make_solver()
    H.setOptionValue("time_limit",20.)
    fail=hp.HighsStatus.kError
    rhs=np.array(table['b'],float)
    cols=table['coef']
    cost=-np.asarray(table['cost'],float)
    k=len(cost)
    ind=[i for col in cols for i,d in col]
    coeff=[d for col in cols for i,d in col]
    ptr=np.r_[0,np.cumsum(list(map(len,cols)))].astype('i4')
    need(H.addRows(len(rhs),rhs,rhs,0,[],[],[])!=fail)
    need(H.addCols(k,cost,np.zeros(k),np.ones(k),len(ind),ptr,np.asarray(ind,'i4'),np.asarray(coeff,float))!=fail)
    if domain:
        need(H.changeColsIntegrality(k,np.arange(k,dtype='i4'),np.ones(k,np.uint8))!=fail)
    need(H.run()!=fail and H.getModelStatus()==hp.HighsModelStatus.kOptimal,str(H.getModelStatus()))
    sol=H.getSolution()
    value=-H.getObjectiveValue()
    prices=np.rint(-np.asarray(sol.row_dual)*(1<<24)).astype('i8').tolist()
    best=(value-table['count'])/2
    x=np.array(sol.col_value)
    fractional=np.any(np.minimum(abs(x),abs(1-x))>1e-6)
    chosen={}
    for value,(p,f)in zip(x,table['impact']):
        if value>.5:
            chosen.setdefault(p,[]).append(f)
    return prices,best,chosen,bool(fractional)


def solve(R,active):
    table=build(R,active)
    prices,lpval,T,fraction=lp(table)
    cap=verify(table,prices)
    if fraction:
        _,val,T,still=lp(table,True)
        need(not still)
    else:
        val=lpval
    retained={v for seq in T.values()for f in seq for v in f if v>=R.j.n}
    allv={v for p in active for f in R.old[p]for v in f if v>=R.j.n}
    omitted=allv-retained
    need(abs(len(retained)-val)<1e-6 and len(retained)<=cap)
    return dict(active=sorted(active),lpval=lpval,cap=cap,held=len(retained),
                fraction=fraction,removed=sorted(omitted),prices=prices,
                T=T,terms=len(table['coef']))
