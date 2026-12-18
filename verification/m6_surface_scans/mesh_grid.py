"""Conforming midpoint descendants with explicit material registration.

No global projection, welding, surface inference or upstream edit. The
root chart is recorded by vertex stencil and ordered parent ID.
"""
import numpy as np
import math
from paths import need,hashed
from stroke import evaluate,rank,unrank,restrict

UNIT=1<<50
STAGES={'original':0,'full1':1,'full2':2,'local2':2}


def midpoint(faces,active,n):
    """Keep orientation and shared vertices, including transition faces."""
    pending=np.ones(len(faces),bool) if active is None else active[faces].any(1)
    edges=np.stack((faces,np.roll(faces,-1,axis=1)),axis=2)
    edges.sort(axis=2)
    ids=edges[:,:,0].astype('i8')*n+edges[:,:,1]
    split=np.unique(ids[pending].ravel())
    index=np.searchsorted(split,ids)
    on=split[np.minimum(index,len(split)-1)]==ids
    left=split//n
    right=split%n
    code=on@np.array([1,2,4])
    new=[]
    prior=[]
    for mask in range(8):
        idx=np.flatnonzero(code==mask)
        if not len(idx):
            continue
        pc=mask.bit_count()
        shift=((0,1,2)[(1,2,4).index(mask)]if pc==1 else
               ((3,6,5).index(mask)if pc==2 else 0))
        a,b,c=np.roll(faces[idx],-shift,axis=1).T
        i,j,k=np.roll(index[idx]+n,-shift,axis=1).T
        # i,j,k bisect ab,bc,ca in the local cycle. If two split,
        # the shared corner is b and the green diagonal is i-c.
        lines=[[(a,b,c)],[(a,i,c),(i,b,c)],[(i,b,j),(a,i,c),(i,j,c)],
               [(a,i,k),(b,j,i),(c,k,j),(i,j,k)]][pc]
        for line in lines:
            new.append(np.stack(line,axis=1))
            prior.append(idx)
    return np.vstack(new).astype('<i4'),np.concatenate(prior),left,right


def build(j,old,mode):
    T=j.tri
    original=np.arange(j.n)[:,None]
    parents=np.arange(len(T))
    for level in range(STAGES[mode]):
        active=None
        if mode.startswith('local'):
            active=np.zeros(len(original),bool)
            active[:j.n]=old[:,2]!=j.xyz[:,2]
        T,ids,u,v=midpoint(T,active,len(original))
        parents=parents[ids]
        original=np.vstack([np.tile(original,(1,2)),
                              np.hstack([original[u],original[v]])])
        original.sort(axis=1)
    return T,parents.astype('<i4'),original.astype('<i4')


def interpolate(T0,P):
    q=(T0*UNIT).astype('i8')
    n=P.shape[1]
    # For these charts each component is a multiple of 2^-48 m.
    need(np.array_equal(q,T0*UNIT) and np.max(abs(q))<1<<49 and np.all(q%n==0))
    out=q[P].sum(1)//n
    need(np.max(abs(out))<1<<49)
    return out/UNIT


def xyz(t):
    return t.astype('<f4').astype('d')


def encode(s,destination,goal,sign):
    """Round heights and, separately, keep both encoded and evaluated Z inside the bound."""
    umax=sign*destination
    need(np.all(umax>=0.))
    base=s[:,2]
    initial=base.astype('<f4')
    bound=base+sign*np.minimum(umax,np.maximum(0,sign*(goal[:,2]-base)))
    control=restrict(base,bound,bound.astype('<f4'),sign)
    need(np.all((control.astype(float)-base)*sign>=0))
    need(np.all((evaluate(base,control)-base)*sign>=0))
    idx=control!=initial
    # A next representable key value on the same ray must overrun a cap.
    nxt=np.nextafter(control,np.float32(math.inf*sign))
    need(np.all(np.maximum((nxt.astype('d')-bound)*sign,(evaluate(base,nxt)-bound)*sign)>0))
    return control


def registered(row,mode):
    name,role,j,answers,on,c,r,actual=row
    faces,parent,P=build(j,on,mode)
    start,end,goal=(interpolate(v,P)for v in [j.xyz,on,actual])
    base,proposed,target=map(xyz,(start,end,goal))
    need(np.array_equal(start[:,:2],end[:,:2]) and np.array_equal(start[:,:2],goal[:,:2]))
    delta=end[:,2]-start[:,2]
    cap=encode(base,delta,target,j.sign)
    return faces,parent,P,(start,end,goal),(base,proposed,target),cap


def state(base,z):
    out=base.copy()
    out[:,2]=evaluate(base[:,2],z)
    return out


def token(*args):
    return hashed(b''.join(np.array(x,dtype=x.dtype.newbyteorder('<')).tobytes()for x in args))
