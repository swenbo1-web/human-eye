"""Offline choice of trustworthy extra vertices. The linear program only
suggests certificates. audit_design.py verifies them over the integers.
"""
import sys, json, itertools, math, warnings, time
from fractions import Fraction as F
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from patch import must, write
if __name__=='__main__'and len(sys.argv)>1:
    sys.path.insert(1,sys.argv[1])
from scipy.optimize import linprog, OptimizeWarning

TARGET=[(x,y) for y in range(-2,3) for x in range(-2,3)]
RIM=[(x,y)for y in range(-4,5)for x in range(-4,5)if max(abs(x),abs(y))>=3]
SEEDS=[(x,y)for y in range(5,9)for x in range(1-y,y+1)]
CHECK_ORDER=sorted(TARGET,key=lambda v:(v not in [(-2,-2),(0,0),(0,-2),(-2,0)],sum(v),v))
SCALE=[8**(6-i-j) for i in range(4)for j in range(4)]
n_lp=0


def orbit(x,y):
    return [(x,y),(-y,x),(-x,-y),(y,-x)]


def mask(k,v):
    x,y=v
    return (x<=-3,y<=-3,x>=3,y>=3,False)[k]


def common(a,b,extra):
    return [v for v in RIM if not mask(a,v)and not mask(b,v)]+extra


def phi(v):
    x,y=v
    return [int(x)**i*int(y)**j for i in range(4)for j in range(4)]


def features(vs):
    return np.array(list(map(phi,vs)),dtype=object)


def inverse(table):
    """Pivoted fraction-free Gauss-Jordan. Both inversion orders checked."""
    A=np.asarray(table,dtype=object).copy()
    n=len(A)
    U=np.eye(n,dtype=object)
    prev=1
    for i in range(n):
        if not A[i,i]:
            k=next(j for j in range(i+1,n)if A[j,i])
            A[[k,i]]=A[[i,k]]
            U[[k,i]]=U[[i,k]]
        sel=np.arange(n)!=i
        piv=A[i,i]
        U[sel]=(piv*U[sel]-np.outer(A[sel,i],U[i]))//prev
        A[sel]=(piv*A[sel]-np.outer(A[sel,i],A[i]))//prev
        prev=piv
    gcd=math.gcd(*U.flat,prev)*(1 if prev>0 else -1)
    U//=gcd
    d=prev//gcd
    I=d*np.eye(n,dtype=object)
    must(d>0 and (table@U==I).all() and (U@table==I).all(),'integer inverse')
    return U,d


def solve(M,t):
    global n_lp
    fac=np.array(SCALE,dtype=float)/8**6
    X=M.astype(float)*fac
    a=np.array(phi(t))*fac
    args=dict(A_ub=np.r_[X,-X],b_ub=np.ones(2*len(X)),method='highs-ds',
              options=dict(threads=1,primal_feasibility_tolerance=1.e-9,
                           dual_feasibility_tolerance=1.e-9))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',OptimizeWarning)
        n_lp+=1
        y=linprog(-a,bounds=(None,None),**args)
        if y.status==3:
            # For an unbounded objective a single large finite lower bound suffices.
            y=linprog(-a,bounds=(-1.e6,1.e6),**args)
    must(y.status==0,str(y))
    return y


def scaled_poly(M,t,z):
    ints=[s*round(float(x)*2**35) for x,s in zip(z.x,SCALE)]
    norm=max(abs(M@ints))
    val=sum(x*y for x,y in zip(phi(t),ints))
    return F(val,max(norm,1)),dict(t=t,poly=ints,den=max(norm,1))


def sharp(M,t,z=None):
    """Exact interpolant AND polynomial attaining its L1 amplification."""
    if z is None:
        z=solve(M,t)
    m=len(M)
    weights=z.ineqlin.marginals[m:]-z.ineqlin.marginals[:m]
    fac=np.array(SCALE,dtype=float)/8**6
    X=M.astype(float)*fac
    v=X@z.x
    active=np.flatnonzero(np.abs(np.abs(v)-1.)<2.e-7)
    ids=[]
    for i in sorted(map(int,active),key=lambda j:-abs(weights[j])):
        if np.linalg.matrix_rank(X[ids+[i]],tol=1.e-11)>len(ids):
            ids.append(i)
        if len(ids)==16:
            break
    must(len(ids)==16,('missing basis',t,len(ids)))
    inv,d=inverse(M[ids])
    u=inv@[1 if v[i]>0 else -1 for i in ids]
    a=phi(t)
    w=inv.T@a
    must(max(abs(M@u))<=d and a@u==sum(map(abs,w)),('not sharp',t,ids))
    gcd=math.gcd(*u,d)
    g=math.gcd(*w,d)
    return F(a@u,d),dict(t=t,poly=(u//gcd).tolist(),den=d//gcd,
                         weights=[[i,value//g] for i,value in zip(ids,w)if value],scale=d//g)


def probe(placed,bound):
    extra=sum([orbit(*k)for k in placed],[])
    M=features(common(0,1,extra))
    cached=[]
    for t in CHECK_ORDER:
        ans=solve(M,t)
        lower,rec=scaled_poly(M,t,ans)
        if lower>bound:
            return lower,rec,None
        cached.append((t,ans))
    all_rows=[]
    for t,ans in cached:
        lower,rec=sharp(M,t,ans)
        all_rows.append((lower,rec))
    best,proof=max(all_rows,key=lambda p:p[0])
    return best,proof,[row[1]for row in all_rows]


def search(n):
    lower=[]
    seed={1:[(1,7)],2:[(1,5),(-1,8)]}[n]
    bound=F(100000)
    base=tuple(seed)
    pool=[base]+[q for q in itertools.combinations(SEEDS,n)if q!=base]
    for placed in pool:
        v,rec,ups=probe(placed,bound)
        if v<bound:
            must(ups is not None)
            print('candidate',n,placed,float(v),flush=True)
            best=placed
            bound=v
            upper=ups
        lower.append(dict(placed=placed,**{k:rec[k]for k in ('t','poly','den')}))
    must(bound>F(25,7))
    return dict(best=best,worst=[bound.numerator,bound.denominator],
                lower=lower,upper=upper)


if __name__=='__main__':
    t=time.perf_counter()
    out=Path(sys.argv[2])
    doc={str(4*n):search(n)for n in (1,2)}
    print('LPs',n_lp,'elapsed',time.perf_counter()-t,flush=True)
    print(write(out,doc))
