"""Search for a matrix majorant adapted to the worst illumination mixture.

The spectral choices influence only certificate size/success. Integer
verification in ray_tubes.py accepts imperfect decompositions when
the remaining margin compensates for their full error.
"""
from pathlib import Path
import sys,os
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import pack
import ray_split as sl
import ray_tubes as rt
from paths import hashed,encoded,need


def factors(terms):
    result=[]
    for u,v in terms:
        t=u.shape[1]
        q,r=np.linalg.qr(np.hstack([u,v])/rt.S,mode='reduced')
        cost=r[:,:t]@r[:,t:].T
        eig,b=np.linalg.eigh(cost+cost.T)
        keep=abs(eig)>1.e-19
        result.append(((q@b[:,keep])*np.sqrt(abs(eig[keep])),np.sign(eig[keep])))
    return result


def pack_bound(terms,p):
    # Minimize the p-weighted trace of each positive plus negative part.
    pairs=[]
    cols=[]
    for f,s in terms:
        v,b=np.linalg.eigh(f.T@p@f)
        take=v>np.max(v,initial=0.)*1.e-13
        w=b[:,take]*np.sqrt(v[take])
        m,u=np.linalg.eigh((w.T*s)@w)
        take=np.abs(m)>np.max(abs(m),initial=0.)*2.e-13
        d=((f*s)@w@u[:,take])/np.sqrt(abs(m[take]))
        s,t=d[:,m[take]>0],d[:,m[take]<0]
        pairs.append((s.shape[1],t.shape[1]))
        cols.extend((s,t))
    return pairs,np.column_stack(cols)


def explore(x,y,terms,steps=26,rho=2.e-5,starts=0):
    rng=np.random.default_rng(171)
    init=sl.optimize(x,y,sl.worst2(x,y)[0])[0]
    K=x@x.T-y@y.T
    p=np.outer(init,init)+np.eye(len(init))*rho/len(init)
    z=init
    score=-np.inf
    for _ in range(steps):
        counts,b=pack_bound(terms,p)
        extra=np.column_stack([y,b])
        pool=[z,init,sl.worst2(x,extra)[0]]
        for _ in range(starts):
            v=np.zeros(len(x))
            v[rng.choice(len(x),size=3,replace=False)]=1./3.
            pool.append(v)
        if starts:
            # Remove redundant negative columns before repeated face searches.
            e,t=np.linalg.eigh(K-b@b.T)
            a0=t[:,e>0]*np.sqrt(e[e>0])
            b0=t[:,e<0]*np.sqrt(-e[e<0])
        else:
            a0,b0=x,extra
        z,price=min((sl.optimize(a0,b0,r.copy(),100)[:2]for r in pool),key=lambda u:u[1])
        if price>score:
            score=price
            result=(counts,b,z)
        direction=np.outer(z,z)-p
        low=0.
        high=1.
        f=max(1.e-6,min(.8,abs(price)/(z@K@z+1.e-8))**2)
        for turn in range(12):
            _,q=pack_bound(terms,p+direction*f)
            diff=np.sum(direction*(K-q@q.T))
            if diff>0:
                high=f
            else:
                low=f
            if low>0 and high/low<1.6:
                break
            f=min(.999,f*2)if high==1. else(low+high)/2
        p+=direction*(low or high*.5)
    return score,result


def lift(score,w):
    v=score@w
    cost=float(v@w)
    d=2*v-cost
    if np.min(d)<=0.:
        return None
    g=score-v[:,None]-v[None,:]+cost
    p=np.ones(len(w))/len(w)
    for _ in range(20):
        s=np.sqrt(p)
        e,z=np.linalg.eigh((g*s[:,None])*s[None,:])
        pos=(z[:,e>1.e-12]/s[:,None])*np.sqrt(e[e>1.e-12])
        minus=(z[:,e<0]/s[:,None])*np.sqrt(-e[e<0])
        p*=np.sqrt(np.sum(minus**2,axis=1)/d)
        p=np.maximum(p/max(1.e-12,p.sum()),1.e-7)
    if np.max(pos@pos.T-score)>-1.e-5:
        pos,_,_=sl.tighten(pos,score,eps=min(cost*.22,3.e-5),show=False)
    return pos


def lower(x,y,d,cols,count,budget):
    lo=x@x.T-y@y.T-budget[:,None]-budget[None,:]
    a=0
    for (u,v),(s,t)in zip(d,count,strict=True):
        h=cols[:,a:a+s]
        w=cols[:,a+s:a+s+t]
        a+=s+t
        p,q=h@h.T,w@w.T
        k=u@v.T
        lo-=p+q+abs(k+k.T-p+q)
    return lo


def fit(row,width,**kwargs):
    rays,x,y,terms,budget=rt.table(row,width)
    value,(sizes,col,w)=explore(x/rt.S,y/rt.S,factors(terms),**kwargs)
    b=np.rint(col*rt.S).astype(np.int64)
    score=lower(x,y,terms,b,sizes,budget)/(rt.S**2)
    pos=lift(score,w)
    if pos is None:
        return dict(status='open',score=float(value))
    delta=float(np.min(score-pos@pos.T))
    if delta<1.e-6:
        return dict(status='open',score=float(value),delta=delta)
    doc=dict(rays=hashed(encoded(rays)),columns=sizes,basis=pack.frame(b,'<i4'),
             support=pack.frame(np.rint(pos*rt.S),'<i4'))
    checked=rt.check(row,width,doc)
    return dict(status='verified',trial=doc,check=checked)
