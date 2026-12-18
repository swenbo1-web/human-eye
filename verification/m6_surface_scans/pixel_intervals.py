"""Certified diagnostic exposures. Never changes the user's lighting.

For each normalized power knot, compute camera-space irradiance intervals
for all possible reference heights. Nominal pixel areas are corrected by
the signed change of each incident edge, once. Interpolating two knots is
an outer approximation because any fixed state is linear in power.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fractions import Fraction as F
from math import floor,ceil,isqrt
import numpy as np
import verify_pixel as vp
import encoded_camera as ec
import sensor_projection as sp
import sensor_target as st
from paths import need,hashed

S=ec.B
N=512
SHIFT=17
STEPS=(0,64,128,192,224,240,248,252,254,256,258,260,264,272,288,320,384,448,512)


def affected(s,edge):
    """At each pixel integrate the strip swept by a moving edge.

    Intersections are axis-aligned box integrals. Choose the worst of the
    left or right envelope even if the two edge endpoints move oppositely.
    """
    i,j=edge
    if not s.rad or s.xy[i][1]==s.xy[j][1]:
        return
    l,b,h,u=s.box
    for row,x,y,length in sp.strip(s.xy[i],s.xy[j]):
        if not b<=row<u:
            continue
        r=s.rad
        start,end=sp.nonzero_line(min(x,y)-r,max(x,y)+r,l,h)
        for col in range(start,end):
            F0=sp.partial(x,y,col)
            neg=ceil(length*S*(F0-sp.partial(x-r,y-r,col)))
            pos=ceil(length*S*(sp.partial(x+r,y+r,col)-F0))
            need(0<=neg<=S and 0<=pos<=S)
            if max(neg,pos)>0:
                yield (row-b)*s.cols+col-l,neg,pos


def cones(B):
    # Two power axes in physical units, total energy 1.
    const=st.Q
    div=const*const
    weights=[]
    for a,b,c in B.L:
        f=isqrt((const*c)**2//(a*a+b*b+c*c))
        weights.append(f)
    fields=[]
    for lo,hi,_ in B.table:
        L=np.maximum(0,lo)*weights*S//div
        H=-((-np.maximum(0,hi)*(np.array(weights,object)+1)*S)//div)
        L=np.asarray(L,np.int64)
        H=np.minimum(np.asarray(H,np.int64),S+1)
        # Use a common local corner across both rays, but never assume
        # that gains of different pixels can cancel before rounding.
        need(np.all((0<=L)&(L<=H))and H.max()<=S+1)
        low=[]
        top=[]
        for k in STEPS:
            low.append(int((k*L[:,0]+(N-k)*L[:,1]).min()//N))
            top.append(int((k*H[:,0]+(N-k)*H[:,1]+N-1).max()//N))
        fields.append((low,top))
    return fields


def enclose(B):
    s=B.s
    fields=cones(B)
    n=len(STEPS)
    hi=[[0]*s.size for _ in range(n)]
    lo=[[0]*s.size for _ in range(n)]
    balance={}
    for f,face in enumerate(B.incidence):
        low,top=fields[f]
        for pix,area in vp.pixels(s,[s.xy[i]for i in face]):
            p,q=floor(area*S),ceil(area*S)
            for k in range(n):
                lo[k][pix]+=low[k]*p
                hi[k][pix]+=top[k]*q
        for i,j in sp.cycle(face):
            if (j,i)not in balance:
                need((i,j)not in balance)
                balance[i,j]=f
            else:
                g=balance.pop((j,i))
                if s.xy[j][1]>s.xy[i][1]:
                    left,right=f,g
                else:
                    left,right=g,f
                previous=fields[left]
                later=fields[right]
                for pix,a,b in affected(s,(i,j)):
                    for k in range(n):
                        z=previous[0][k]-later[1][k]
                        t=previous[1][k]-later[0][k]
                        lo[k][pix]+=min(-a*t,b*z,0)
                        hi[k][pix]+=max(-a*z,b*t,0)
    need(all(not list(affected(s,e))for e in balance))
    down=np.asarray([[max(t//S,0)for t in w]for w in lo],np.int64)
    up=np.asarray([[min(-(-t//S),S)for t in w]for w in hi],np.int64)
    need(np.all(down<=up))
    ref=ec.endpoints([B.start,B.end],B.L)
    sheet=[]
    for z,k in enumerate(STEPS):
        a,b=k,N-k
        both=ref[:,0]*a+ref[:,1]*b
        sheet.append((np.vstack([both[:,0]//N,down[z]]),np.vstack([(both[:,1]+N-1)//N,up[z]])))
    return sheet


def panels(sheet,bits,shift=SHIFT):
    """Return closed intervals of guaranteed improvement, at fixed work.

    Unresolved pieces are not a sign of degradation. Distant intervals
    may be merged after certification, with the lowest lower bound.
    """
    need(type(bits)is int and 1<=bits<=16 and 12<=shift<=24)
    n=1<<shift
    lev=(1<<bits)-1
    def quant(interval):
        lo,hi=interval
        return (lev*lo+S//2)//S,(lev*hi+S//2)//S
    leaves=[]
    def part(a,b,L,R,l,r):
        lo=np.minimum(l[0],r[0])
        hi=np.maximum(l[1],r[1])
        minimum=int(ec.gap(lo,hi).sum())
        if minimum>0 or b<=a+1:
            leaves.append((a,b,minimum))
            return
        need((a+b)%2==0)
        # Each lower (upper) endpoint is rounded away from the interval.
        m=(a+b)//2
        c=(L[0]+R[0])//2,(L[1]+R[1]+1)//2
        q=quant(c)
        part(a,m,L,c,l,q)
        part(m,b,c,R,q,r)
    for k in range(len(STEPS)-1):
        x,y=sheet[k:k+2]
        part(n*STEPS[k]//N,n*STEPS[k+1]//N,x,y,quant(x),quant(y))
    union=[]
    for a,b,price in leaves:
        if price<=0:
            continue
        if union and a==union[-1][1]:
            union[-1][1]=b
            union[-1][2]=min(union[-1][2],price)
        else:
            union.append([a,b,price])
    need(leaves[0][0]==0 and leaves[-1][1]==n)
    return dict(covered=union,scale=n,count=len(leaves),bits=bits,
       checked=hashed(np.array(leaves,'<i8').tobytes()),
       unverified_ticks=sum(b-a for a,b,p in leaves if p<=0))
