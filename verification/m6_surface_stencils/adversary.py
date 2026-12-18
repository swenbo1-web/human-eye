"""A single public first view, with two matching explanations for every
possible adaptive one-vertex follow-up, including a different unbounded axis.
"""
import sys, warnings, time, math, gzip
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
if __name__=='__main__':
    sys.path.insert(1,sys.argv[1])
import numpy as np
from fractions import Fraction as F
from scipy import sparse as sp
from scipy.optimize import linprog, OptimizeWarning
from patch import must,write
from design import RIM, common, features, SCALE
from algebra import Slice,approx,numer

COST=F(28835,1092)
GUARDS=[(i,j)for j in range(-8,9)for i in range(-8,9)if max(abs(i),abs(j))>4]
SA=common(0,0,[])
SB=common(1,1,[])
COMMON=SA+SB
L=np.array([RIM.index(k)for k in COMMON])
POLY=np.zeros((76,32),dtype=object)
POLY[:38,:16]=features(SA)
POLY[38:,16:]=features(SB)
COEF=np.tile(np.array(SCALE,dtype=float)/8**6,2)


def both(u):
    a=features([u])[0]
    return np.r_[a,-a]


def relax():
    # Rows are |P at each valid datum - the common measurement| <= 1/2,
    # |P_A - P_B| <= 1 at the selected guard, and a common target gap.
    Y=sp.csr_matrix((-np.ones(76),(np.arange(76),L)),shape=(76,56))
    anchor=np.r_[np.zeros(56),1.][None,:]
    Z=sp.hstack((Y,np.zeros((76,1))))
    base=sp.vstack((Z,-Z,np.zeros((2,57)),anchor),format='csr')
    F0=POLY.astype(float)*COEF
    goal=both((-2,-2)).astype(float)*COEF
    slabs=[]
    for g in GUARDS:
        h=both(g).astype(float)*COEF
        slabs.append(sp.csr_matrix(np.vstack((F0,-F0,h,-h,-goal))))
    A=sp.hstack((sp.vstack([base]*len(GUARDS)),sp.block_diag(slabs)),format='csr')
    b=np.tile(np.r_[np.full(152,.5),1,1,0],len(GUARDS))
    c=np.zeros(A.shape[1])
    c[56]=-1
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',OptimizeWarning)
        z=linprog(c,A_ub=A,b_ub=b,bounds=(None,None),method='highs-ds',
                  options={'threads':1,'primal_feasibility_tolerance':1.e-8,
                           'dual_feasibility_tolerance':1.e-9})
    must(z.success and abs(-z.fun-float(COST))<1.e-8)
    return z.x[:56],z.x[57:].reshape(-1,32)*COEF,z.slack.reshape(-1,155)


def eliminate(g,s,eps):
    left,right=[],[]
    for i in np.flatnonzero(s<=eps):
        u=[0]*57
        if i<152:
            j=int(i)%76
            left.append(POLY[j])
            u[L[j]]=COST.denominator
            u[-1]=COST.denominator//2*(1 if i<76 else -1)
        elif i<154:
            left.append(both(g))
            u[-1]=COST.denominator*(1 if i==152 else -1)
        else:
            left.append(both((-2,-2)))
            u[-1]=COST.numerator
        right.append(u)
    eliminated=Slice(np.array(left,dtype=object).reshape(-1,32))
    rhs=np.array(right,dtype=object).reshape(-1,57)
    eqs=[]
    for row in eliminated.project(rhs):
        scale=math.gcd(*row)
        if scale:
            eqs.append(row//scale)
    return eliminated,rhs,eqs


def construct(approx_y,approx_w,slack,eps):
    details=[]
    projected=[]
    for g,active in zip(GUARDS,slack):
        el,rhs,eqs=eliminate(g,active,eps)
        details.append((g,el,rhs))
        projected.extend(eqs)
    constraints=np.array(projected,dtype=object).reshape(-1,57)
    joint=Slice(constraints[:,:-1])
    y=joint.lift(-constraints[:,-1],approx_y)
    print(len(constraints),'global constraints, rank',len(joint.piv),flush=True)
    public=np.r_[y,F(1)]*F(1,COST.denominator)
    table=[]
    for j,(g,el,rhs) in enumerate(details):
        pol=el.lift(rhs@public,approx_w[j])
        pp=POLY@pol
        diff=both(g)@pol
        gap=both((-2,-2))@pol
        vio=[max(abs(pp-y[L]))-F(1,2),abs(diff)-1,COST-gap]
        must(max(vio)<=0,(g,list(map(float,vio))))
        ns,d=numer(pol)
        table.append(dict(site=g,numerators=ns,denominator=d))
    num,den=numer(y)
    return dict(initial=num,den=den,models=table,target=[-2,-2],
                min_gap=[COST.numerator,COST.denominator])


if __name__=='__main__':
    t=time.perf_counter()
    y,w,slack=relax()
    report=construct(y,w,slack,1.e-8)
    print('seconds',time.perf_counter()-t)
    print(write(sys.argv[2],report))
