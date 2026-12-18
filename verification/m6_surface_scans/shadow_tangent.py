"""Construct supporting tangents with explicit bound pivots."""
import numpy as np


def simplex(m,init=None):
    n=len(m)
    a=np.zeros(n)
    a[int(np.argmin(np.diag(m)))]=1.
    work=np.eye(n)
    best=a.copy()
    lower=-np.inf
    scale=max(1.,abs(m).max())
    for epoch in range(4*n):
        grad=m@a
        val=a@grad
        i=int(np.argmin(grad))
        if 2*grad[i]-val>lower:
            best=a.copy()
            lower=2*grad[i]-val
        if val-grad[i]<1.e-7 or lower>.05:
            break
        active=np.flatnonzero(a>0).tolist()
        if i not in active:
            active.append(i)
        for _ in range(n):
            ids=np.asarray(active)
            if len(ids)<=1:
                break
            X=m[np.ix_(ids,ids)]
            H=X[1:,1:]-X[:1,1:]-X[1:,:1]+X[0,0]
            ev,Q=np.linalg.eigh(H)
            gap=Q.T@((X[0,0]-X[1:,0])-H@a[ids[1:]])
            Z=ev<scale*1.e-13
            null=Q[:,Z]@gap[Z]
            stuck=abs(null).max()>2.e-8
            if stuck:
                d=null
            else:
                d=Q[:,~Z]@(gap[~Z]/ev[~Z])
            d=np.r_[-d.sum(),d]
            downs=np.where(d<-1.e-15)[0]
            if len(downs)==0:
                break
            limits=-a[ids[downs]]/d[downs]
            j=np.argmin(limits)
            rate=limits[j]
            if rate>=1. and not stuck:
                a[ids]+=d
                break
            a[ids]+=d*rate
            a[ids[downs[j]]]=0.
            del active[downs[j]]
        a[a<1.e-13]=0.
        a/=a.sum()
    return best
