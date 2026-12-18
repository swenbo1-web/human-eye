"""A shared randomized threshold turned into a deterministic global energy certificate.

The threshold is a proof device. No random sample or floating point decision
is required by verify(). See CIRCUITS.md and METHOD.md for the two inequalities.
"""
from pathlib import Path
import sys
from fractions import Fraction as F
from math import isqrt,lcm
from itertools import product
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import dot,ceil,floor,chord_vectors
from duality import up_root,down,up

SCALE=10**15
TAU=F(21,1000)


def consecutive(n):
    """All ordered triples in 0..n differing by at most one."""
    need(type(n)is int and 1<=n<=512)
    return sorted({tuple(k+b for b in bits) for k in range(n) for bits in product(range(2),repeat=3)})


def squared(v):
    return dot(v,v)+sum(v)**2


def curvature(z,before,low,high,end,n,ratio):
    """Outward bound on E[area(X) g(X)] - area(lambda) g(lambda), in mm^4."""
    lengths=[up_root(sum((z[(i+1)%3][k]-z[(i+2)%3][k])**2 for k in (0,1))) for i in range(3)]
    nz=((z[1][0]-z[0][0])*(z[2][1]-z[0][1])-(z[1][1]-z[0][1])*(z[2][0]-z[0][0]))
    need(nz>0 and ratio>0)
    def grad(v):
        p=[(1+ratio)*x-ratio*d for x,d in zip(end,v)]
        return [(sum(p)+x)/6 for x in p]
    slope=[max(abs(a),abs(b)) for a,b in zip(grad(low),grad(high))]
    step=[(q-p)/n for p,q in zip(low,high)]
    need(all(min(p,q-p,u-q)>=0 for p,q,u in zip(end,low,high)))
    dn=dot(step,lengths)
    dh=dot(step,slope)
    positive_high=squared(high)/12
    need(squared(before)/12<=positive_high)
    # E||dN||² <= dn²/4. sqrt(E[(dh)²]) <= dh/2.
    # Norm tangent remainder <= ||dN||²/(4*nz) for one triangle's area.
    spread=positive_high*dn**2/(16*nz)
    correlation=dn*dh/8
    return ceil(SCALE*spread),ceil(SCALE*correlation)


class Cells:
    def __init__(self,m,key):
        need(not hasattr(m,'special')and m.r.numerator==1)
        self.m=m
        self.n=n=m.r.denominator
        self.codes=consecutive(n)
        self.rows={}
        external,end=m.moved(key)
        u=lcm(m.unit,external)
        need(u%external==0 and u%m.unit==0)
        self.unit=u
        a,b=u//m.unit,u//external
        sign=m.jobs[0].sign
        self.start={i:tuple(x*a*1000 for x in v) for i,v in m.base.items()}
        self.z0={i:(m.lower[i]*n*a*1000-self.start[i][2])*sign for i in self.start}
        self.change={i:m.delta[i]*a*1000*sign for i in self.start}
        self.applied={i:(end[i][2]*b*1000-v[2])*sign for i,v in self.start.items()}
        for f,(tri,_,_)in m.rows.items():
            u0=[self.z0[i]for i in tri]
            h=[self.change[i]for i in tri]
            row=[self.applied[i]for i in tri]
            dest=[q+d*n for q,d in zip(u0,h)]
            need(all(0<=x<=min(p,q)for x,p,q in zip(row,u0,dest)))
            z=[[F(t,u)for t in self.start[i]] for i in tri]
            low=[F(min(p,q),u)for p,q in zip(u0,dest)]
            high=[F(max(p,q),u)for p,q in zip(u0,dest)]
            before=[F(q,u)for q in u0]
            endrow=[F(q,u)for q in row]
            by_label=[]
            for label in self.codes:
                target=[p+d*l for p,d,l in zip(u0,h,label)]
                after=[p-x for p,x in zip(target,row)]
                frame={i:(*self.start[i][:2],self.start[i][2]+sign*q) for i,q in zip(tri,target)}
                v=chord_vectors(frame,tri)
                need(v[2]>0)
                length=isqrt(dot(v,v))
                by_label.append((length,squared(target),squared(after)))
            self.rows[f]=(z,before,low,high,endrow,by_label)

    def costs(self,k,tau=TAU):
        need(isinstance(tau,F) and isinstance(k,F) and k>0 and tau>0)
        # squared returns twelve times mean squared times unit².
        common=F(SCALE,2*self.unit**2)
        base=common/(12*self.unit**2)
        factors=[base,base*tau/k,common*tau*(tau+k)]
        den=lcm(*(s.denominator for s in factors))
        a,b,c=[s.numerator*(den//s.denominator) for s in factors]
        bounds={}
        errors=[0,0]
        for f,(z,p,lo,hi,end,row) in self.rows.items():
            upper=curvature(z,p,lo,hi,end,self.n,tau/k)
            errors=[a0+b0 for a0,b0 in zip(errors,upper)]
            costs=[]
            for h,s,t in row:
                numerator=(s-t)*a-t*b-c
                costs.append((h+(numerator<0))*numerator//den)
            bounds[f]=costs
        return bounds,tuple(errors)

    def verify(self,potential):
        """Integer-valued separable vertex functions sum to zero at every label."""
        k=F(potential['k'])
        tau=F(potential.get('tau','21/1000'))
        weights={int(f):row for f,row in potential['prices'].items()}
        need(set(weights)<=set(self.rows))
        balances={i:[0]*(self.n+1)for i in self.start}
        costs,errors=self.costs(k,tau)
        zero=[[0]*(self.n+1)for _ in range(3)]
        total=0
        for f in self.rows:
            pw=weights.get(f,zero)
            need(len(pw)==3 and all(len(z)==self.n+1 and all(type(x)is int for x in z) for z in pw))
            for i,z in zip(self.m.rows[f][0],pw):
                for c,w in enumerate(z):
                    balances[i][c]+=w
            total+=min(raw+p0[x]+p1[y]+p2[z] for p0,p1,p2 in (pw,) for raw,(x,y,z)in zip(costs[f],self.codes))
        need(all(not any(z) for z in balances.values()),"unbalanced price at a shared vertex")
        margin=total-sum(errors)
        return dict(verified=margin>0,threshold=str(tau),grid_lower=total,curvature=errors[0],
                    covariance=errors[1],scale=SCALE,net=margin,margin_mm4=down(F(margin,SCALE)),
                    triangles=len(costs),levels=self.n+1,states_per_face=len(self.codes))


def price(cells,k,tau=TAU):
    """Find a certificate by dualizing the label marginals. Only the integers are trusted."""
    import numpy as np
    import highspy as hp
    import cones
    solver=cones.make_solver()
    ok=hp.HighsStatus.kOk
    costs,_=cells.costs(k,tau)
    size=len(cells.codes)
    total=len(costs)*size
    scale=10**10
    need(solver.addCols(total,np.array(list(costs.values()),float).ravel()/scale,
                        np.zeros(total),np.full(total,np.inf),0,[],[],[])==ok)
    first={}
    row=list(np.arange(len(costs)+1)*size)
    cols=list(range(total))
    vals=[1.]*total
    rhs=[1.]*len(costs)
    links=[]
    base={f:i*size for i,f in enumerate(costs)}
    codes=np.array(cells.codes,int)
    indices=[[np.flatnonzero(codes[:,i]==j)for j in range(cells.n+1)]for i in range(3)]
    for f in costs:
        for h,i in enumerate(cells.m.rows[f][0]):
            if i not in first:
                first[i]=f,h
                continue
            g,q=first[i]
            for w in range(1,cells.n+1):
                plus=indices[h][w]+base[f]
                minus=indices[q][w]+base[g]
                cols.extend(plus.tolist()+minus.tolist())
                vals.extend([1.]*len(plus)+[-1.]*len(minus))
                row.append(len(cols))
                rhs.append(0.)
                links.append((g,q,f,h,w))
    need(solver.addRows(len(rhs),rhs,rhs,len(cols),row,cols,vals)==ok)
    need(solver.run()==ok and solver.getModelStatus()==hp.HighsModelStatus.kOptimal)
    values=solver.getSolution().row_dual[len(costs):]
    need(len(values)==len(links))
    results={f:[[0]*(cells.n+1)for i in range(3)] for f in costs}
    for p,(g,q,f,h,w)in zip(values,links):
        exact=round(float(p)*scale)
        results[g][q][w]+=exact
        results[f][h][w]-=exact
    return dict(prices={str(f):v for f,v in results.items()if any(map(any,v))},k=str(k),tau=str(tau))
