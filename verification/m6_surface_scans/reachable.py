"""Contracted enclosing boxes. Never shrink the accepted point measurements."""
from pathlib import Path
import sys,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_bounds as nb
from native_bounds import vc,rc,it,pc
import balanced as b
import numpy as np
from paths import need

CASES=('same','instrument','storage','combined')


def bounds(R,ans,policy):
    need(policy in CASES)
    use=policy in ('instrument','combined')
    grid=policy in ('storage','combined')
    q=copy.copy(R)
    q.radius=R.radius.copy()
    q.mean=R.mean.copy()
    q.pad=R.pad.copy()
    for i in range(R.j.n):
        m,r=R.mean[i],R.radius[i]
        if i in ans and use:
            need(r==rc.S//2000000 and m==(rc.S>>20)*ans[i])
            r=nb.HALF
        lo,hi=nb.contain(m-r,m+r,grid)
        need((lo+hi)%256==0 and (hi-lo)%256==0)
        q.radius[i]=(hi-lo)//2
        q.mean[i]=(hi+lo)//2
    q.gain={}
    q.unusable=set()
    for u,row in enumerate(R.P.tolist()):
        m=sum(q.mean[v]for v in row)//4
        w=sum(q.radius[v]for v in row)//4
        q.mean[u]=m
        h=q.pad[u]=rc.half_step(abs(m)+w)if u>=q.j.n else 0
        low=q.j.sign*(m-q.x0[u][2])-w-h
        move=max(abs(z-q.x0[u][2])for z in (rc.component(q.key[u]),q.x1[u][2]))
        if move and move>low:
            q.unusable.add(u)
    return q


def first_pass(r,ids,data):
    padded=None
    rounded=None
    for h,(w,d)in enumerate(it.candidates()):
        if padded is None and it.child(r,ids,w,h,*data)=='usable':
            padded=h
        if rounded is None and nb.cu.ts.qualify(r,ids,w,h,data):
            rounded=h
        if padded is not None and rounded is not None:
            break
    return dict(pad=padded,one=rounded)


def outcomes(R,ans,prior):
    p=it.missing(R)
    got={case:{}for case in CASES}
    for name in CASES:
        r=bounds(R,ans,name)
        for k,ids in p.items():
            key=str(k)
            info=first_pass(r,ids,it.pool(r,ids))
            if name=='same':
                need(info['pad']==prior[key]['first'])
            got[name][key]=info
    return got
