"""Propose finite identities for a one-extra-reading decision rule."""
from pathlib import Path
import sys, itertools, warnings, math,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
if __name__=='__main__':
    sys.path.insert(1,sys.argv[1])
import numpy as np
from fractions import Fraction as F
from scipy.optimize import linprog, OptimizeWarning
from scipy import sparse as sp
from algebra import exact_nonzeros,numer
from design import features,common,TARGET,RIM
from patch import must,write

FINAL=(-2,-5)
BUDGET=F(28835,1092)


def probes(t):
    x,y=t
    if t==(-1,-1):
        return [(-2,8),(8,-2),(-5,-2),(-1,8)]
    return [(x,-5),(x,8)] if x<=y else [(-5,y),(8,y)]


def constraints(t,kind,extras):
    # The first unknown polynomial is identically zero. Translation by a common
    # polynomial cancels from all differences. Column zero starts the 56 measurements.
    masks=[0,1,2] if kind=='third' else [0,1]+[0,1]*len(extras)
    row_count=38*len(masks)+(0 if kind=='third' else 1+len(extras))
    shape=(row_count,56+16*(len(masks)-1))
    h=np.zeros(shape,dtype=object)
    c=np.zeros(shape[1],dtype=object)
    c[56:72]=-features([t])[0]
    cursor=0
    for n,m in enumerate(masks):
        obs=common(m,m,[])
        ii=[RIM.index(p)for p in obs]
        h[np.arange(cursor,cursor+38),ii]=-1
        if n:
            h[cursor:cursor+38,56+16*(n-1):56+16*n]=features(obs)
        cursor+=38
    cost=np.ones(len(h),dtype=int)
    if kind!='third':
        for j,k in enumerate([FINAL]+extras):
            if j:
                h[cursor,56+16*(2*j-1):56+16*(2*j)]=features([k])[0]
            h[cursor,56+16*(2*j):56+16*(2*j+1)]=-features([k])[0]
            cost[cursor]=2
            cursor+=1
    must(cursor==shape[0])
    return h,c,cost


def certified(t,kind):
    virtual=[] if kind=='third' else [g for g in probes(t)if g!=FINAL]
    h,c,cost=constraints(t,kind,virtual)
    magn=np.maximum(1,np.max(np.abs(h.astype(float)),axis=0))
    V=sp.csr_matrix(h.astype(float)/magn)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',OptimizeWarning)
        z=linprog(np.tile(cost,2),A_eq=sp.hstack((V.T,-V.T)),b_eq=c.astype(float)/magn,
                  method='highs-ds',options={'threads':1,'primal_feasibility_tolerance':1.e-9,
                                              'dual_feasibility_tolerance':1.e-9})
    must(z.success,str(z))
    w=exact_nonzeros(h.T,z.x[:len(cost)]-z.x[len(cost):],c)
    total=sum(i*int(k) for i,k in zip(abs(w),cost))*F(1,2)
    must(total<=BUDGET,(kind,t,total))
    ns,den=numer(w)
    m=3 if kind=='third' else 2*(len(virtual)+1)
    slots=[]
    for n in range(m):
        points=common(n if kind=='third'else n%2,n if kind=='third'else n%2,[])
        terms=[[RIM.index(p),v] for p,v in zip(points,ns[n*38:(n+1)*38])if v]
        slots.append(terms)
    return dict(t=t,slots=slots,scale=den,links=ns[m*38:],probes=virtual,
                twice=[int(total.numerator),int(total.denominator)])


if __name__=='__main__':
    now=time.perf_counter()
    studies={}
    for name in ('third','adaptive'):
        studies[name]=[]
        for t in TARGET:
            row=certified(t,name)
            studies[name].append(row)
        print(name,max(F(*r['twice'])for r in studies[name]),time.perf_counter()-now,flush=True)
    print(write(sys.argv[2],studies))
