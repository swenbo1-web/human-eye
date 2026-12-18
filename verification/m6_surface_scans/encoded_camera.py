"""Uniform quantizer bounds on a single disclosed, registered target.

Inputs to this module are bounded linear box pixel integrals. The two
light strengths sum to unity *before* normalization by their incidence.
All ratio comparisons in the branch certificate are exact integers.
"""
import math
from fractions import Fraction as F
import numpy as np
import sensor_projection as sp
from paths import need,hashed

B=1<<30
MAX=24


def endpoints(images,L,den=B):
    # Floor each cos-normalized amplitude. Give the upper amplitude two
    # additional integral units of S/D from the projection proof.
    result=[]
    for layer in images:
        ray=[]
        for i,(x,y,z)in enumerate(L):
            w=(x*x+y*y+z*z)*sp.D**2
            need(z>0)
            v=[a[i]for a in layer]
            lo=[math.isqrt((a*z*den)**2//w)for a in v]
            hi=[math.isqrt(((a+2)*z*den)**2//w)+1 for a in v]
            ray.append([lo,hi])
        result.append(ray)
    e=np.array(result,dtype=np.int64)
    need(np.all(e>=0)and np.all(e<=den+2))
    return np.minimum(e,den)


def exact_codes(images,L,p,level):
    # High precision enclosure for a single rational power ratio.
    p=F(p)
    den=1<<53
    q=endpoints(images,L,den).astype(object)
    a=p.numerator
    b=p.denominator-a
    total=(a+b)*den
    ampl=(q[:,0]*a+q[:,1]*b)*level
    code=(2*ampl+total)//(2*total)
    need(np.array_equal(code[:,0],code[:,1]))
    start,end,goal=code[:,0].astype(np.int64)
    k=ampl[:,0]%(total)
    margin=min(abs(2*u-total)for u in k.ravel())
    v=np.asarray([start,end,goal],'<i4')
    old=int(np.sum((start-goal)**2))
    new=int(np.sum((end-goal)**2))
    return dict(before=old,after=new,gain=old-new,
                min_distance_to_half=float(F(margin,2*total)),
                changed=int(np.sum(start!=end)),code_hash=hashed(v.tobytes()))


def gap(lo,hi):
    # Minimum over three independent integer intervals. Since the
    # difference of squares is affine in T, T takes an endpoint.
    a,b,c=lo
    x,y,z=hi
    def diff(t):
        d=np.maximum(np.maximum(a-t,t-x),0)
        v=np.maximum(y-t,t-b)
        return d*d-v*v
    return np.minimum(diff(c),diff(z))


def certify(images,L,bits,limit=100000):
    need(type(bits)is int and 1<=bits<=16 and len(images)==3)
    levels=(1<<bits)-1
    data=endpoints(images,L)
    size=data.shape[-1]
    # Promote products only after the interval has been divided out.
    need((1<<MAX)*B<2**62 and levels*B*3<2**62 and size*levels**2<2**61)
    def point(d,left):
        a,b=left,(1<<d)-left
        raw=a*data[:,0]+b*data[:,1]
        v=raw[:,0]>>d
        w=(raw[:,1]+(1<<d)-1)>>d
        return (v*levels+B//2)//B,(w*levels+B//2)//B
    start=point(0,0)
    stop=point(0,1)
    todo=[(0,0,start,stop)]
    least=None
    visits=leaves=0
    high=0
    total=0
    transcript=[]
    while todo:
        d,k,left,right=todo.pop()
        visits+=1
        low=np.minimum(left[0],right[0])
        top=np.maximum(left[1],right[1])
        score=int(gap(low,top).sum())
        if score<=0:
            if visits>=limit or d>=MAX:
                return dict(status='open',at=[k,1<<d],work=visits)
            mid=point(d+1,2*k+1)
            todo.extend(((d+1,2*k+1,mid,right),(d+1,2*k,left,mid)))
        else:
            need(total==k*(1<<(MAX-d)))
            total+=1<<(MAX-d)
            transcript.append([d,k,score])
            high=max(d,high)
            leaves+=1
            least=score if least is None else min(score,least)
    need(total==(1<<MAX)and 2*leaves==visits+1)
    return dict(status='positive',bits=bits,intervals=leaves,depth=high,gain_code_squared=least,
                partition=hashed(np.array(transcript,'<i8').tobytes()))
