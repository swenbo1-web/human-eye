"""Orthographic box pixels for a disclosed pair of distant emitters.

No Maya, Blender, stochastic sampling or image files are involved here.
Coordinates, clipping, sign of the projected footprint and integral coverage
of each triangle are rational. Pixel intensities use outward enclosures.
"""
from pathlib import Path
from fractions import Fraction as F
from functools import lru_cache
from itertools import product
import math
from paths import need,HERE
import numpy as np
import mixed_bounds as mb
import rig_proof as rp
import several as ms
from verify_rig import CASE,RIG

# The two stored sensor axes, not an unreported idealization of the orbit.
SCALE=F(0.10000000149011612)
VIEW={'front':(1.,0.,0.,0.),
      'oblique':(.8660253286361694,-.5000001192092896,.1250000298023224,.21650633215904236)}
CAMERA_SHA256='de904dd86ea61a2cc9152c1501955401da1d1b4163de8d5f013bf6c372b3fcbe'
D=1<<48
Z=F(0)


def jobs():
    row=next(q for q in ms.cases()if q[0]==CASE)
    entry=ms.io.unbox(HERE/'rig.json.gz',RIG)
    j=row[2]
    need(not row[3]and entry['case']==CASE and np.all(row[6]==.008))
    y=j.xyz.copy()
    key=ms.io.key(j.xyz,entry['record']['closed']['record']['row']['key'])
    y[:,2]=ms.io.endpoint(j,key)
    need(np.array_equal(y[:,2]!=j.xyz[:,2],row[4][:,2]!=j.xyz[:,2]))
    return row,y,entry['lights']


def raw(q):
    return tuple(tuple(F(float(s))for s in a)for a in q)


def project(points,view):
    a,b,c,d=map(F,VIEW[view])
    p=F(640)/SCALE
    return [(320+p*((x-c)*a+(z-d)*b),320+y*p)for x,y,z in points]


def det(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def cycle(seq):
    return zip(seq,seq[1:]+seq[:1])


def strip(a,b):
    x,y=a
    v,w=b
    if w==y:
        return
    if w<y:
        x,y,v,w=v,w,x,y
    m=(v-x)/(w-y)
    for t in range(math.floor(y),math.ceil(w)):
        bot,top=max(y,t),min(w,t+1)
        yield t,x+(bot-y)*m,x+(top-y)*m,top-bot


def partial(x,y,i):
    # Integral on unit time of clip(lerp(x,y)-i,0,1).
    lo=min(x,y)-i
    hi=max(x,y)-i
    if hi<=0:
        return Z
    if lo>=1:
        return F(1)
    if lo==hi:
        return lo
    a=max(Z,lo)
    b=min(F(1),hi)
    return ((b*b-a*a)/2+max(Z,hi-1))/(hi-lo)


def nonzero_line(x,y,low,high):
    a=max(low,math.floor(min(x,y)))
    b=min(high,math.ceil(max(x,y)))
    return min(max(a,low),high),max(low,b)


def test_rect(a,b,box):
    # Does the open rectangle intersect even part of this segment?
    low,high=Z,F(1)
    for x,y,l,h in zip(a,b,box[:2],box[2:],strict=True):
        if x==y:
            if not l<x<h:
                return False
        else:
            u=(l-x)/(y-x)
            v=(h-x)/(y-x)
            low=max(low,min(u,v))
            high=min(high,max(u,v))
    return low<high


class Sensor:
    def __init__(self,row,new,view):
        self.view=view
        self.row=row
        _,_,j,_,old,c,r,t=row
        self.j=j
        self.tables=points=[j.xyz,old,new,c,t]
        self.labels=['start','old','new','reference','disclosed']
        self.shapes=z=[project(raw(v),view)for v in points]
        need(all(np.array_equal(j.xyz[:,:2],v[:,:2])for v in points))
        self.xy=z[3]
        # Radius 0.008 mm = 1/125000 m, positive magnitude.
        self.rad=abs(F(VIEW[view][1])*640/SCALE/125000)
        varying=np.any((j.xyz[:,2]!=old[:,2])[j.tri],1)
        vertices=np.unique(j.tri[varying])
        xs,ys=zip(*(m[i]for m in z[:3]for i in vertices))
        self.box=(math.floor(min(xs))-1,math.floor(min(ys))-1,
                  math.ceil(max(xs))+1,math.ceil(max(ys))+1)
        l,b,h,u=self.box
        need(0<l<h<640 and 0<b<u<640)
        self.cols=h-l
        self.rows=u-b
        self.size=self.cols*self.rows
        self.face=[tuple(t)for t in j.tri.tolist()]
        self.narrow=[]
        for p,xy in enumerate(z):
            check=self.chart(xy,self.rad if p==3 else Z)
            self.narrow.append(check)
        self.mesh=self.narrow[3]
        need(all(abs(q[0]-v[0])<=self.rad and q[1]==v[1]for q,v in zip(z[4],self.xy)))

    def chart(self,xy,r):
        """Use boundary cancellation and degree 1 on a connected open rectangle.

        Include all faces whose conservative bounding box meets a pixel in the
        crop. Neighboring boundary edges cancel identically (same originals).
        Any unpaired edge must stay outside the open crop for the whole box.
        Every contributing face is positively oriented for the whole box.
        """
        l,b,h,u=self.box
        active=[]
        pending={}
        for f in self.face:
            corners=[xy[i]for i in f]
            xs,ys=zip(*corners)
            if min(xs)-r>=h or max(xs)+r<=l or min(ys)>=u or max(ys)<=b:
                continue
            sign=det(*corners)
            need(sign>r*sum(abs(y[1]-x[1])for x,y in cycle(corners)),('orientation',self.view,f))
            active.append(f)
            for e in cycle(f):
                need(e not in pending)
                rev=e[::-1]
                if rev in pending:
                    del pending[rev]
                else:
                    pending[e]=f
        for i,k in pending:
            need(not test_rect(xy[i],xy[k],(l-r,b,h+r,u)),('open edge',i,k))
        origin=(l+F(37,139),b+F(31,127))
        count=0
        for f in active:
            side=[det(xy[i],xy[v],origin)for i,v in cycle(f)]
            need(min(side)!=0)
            count+=int(min(side)>0)
        need(count==1,('winding',count))
        return active

    def exposure(self,index,lamps,report=False):
        xy=self.shapes[index]
        cells=self.narrow[index]
        l,b,h,u=self.box
        n=len(lamps)
        buf=[[0]*n for _ in range(self.size)]
        coverage=[Z]*self.size
        p=self.tables[index]
        den=math.lcm(*(float(x).as_integer_ratio()[1]for x in p.ravel()))
        mesh=mb.mesh(p,set(v for f in cells for v in f),den)
        zeros=0
        @lru_cache(None)
        def edge(i,j):
            a,c=xy[i],xy[j]
            # Signed area to left of each projected directed edge.
            sign=1 if a[1]<c[1]else -1
            data={}
            for row,x,y,length in strip(a,c):
                if b<=row<u:
                    a0,a1=nonzero_line(x,y,l,h)
                    base=self.cols*(row-b)-l
                    for col in range(l,a0):
                        data[base+col]=sign*length
                    for col in range(a0,a1):
                        data[base+col]=sign*length*partial(x,y,col)
            return data
        for tri in cells:
            pix={}
            for i,j in cycle(tri):
                factor=1 if i<j else -1
                for loc,value in edge(min(i,j),max(i,j)).items():
                    pix[loc]=pix.get(loc,Z)+factor*value
            nrm=mb.graph(mesh,tri)
            light=[max(0,rp.signed(nrm,v))for v in lamps]
            for loc,a in pix.items():
                if a==0:
                    continue
                need(0<a<=1)
                coverage[loc]+=a
                for k,t in enumerate(light):
                    buf[loc][k]+=a*t
        need(all(p==1 for p in coverage))
        edge.cache_clear()
        # Floors of the intensity at resolution 1/D, crossed with the
        # angular floor. True irradiance is < I+1/D+1/Q <= I+2/D.
        need(D<=rp.Q)
        return [[int(v*D//rp.Q)for v in vals]for vals in buf]


def diff(start,after):
    return [[a-b for a,b in zip(x,y,strict=True)]for x,y in zip(start,after,strict=True)]


def energy(a,b,c):
    # Gram of a two-lamp response diff, then its gain from a to b.
    def gram(p,q):
        return [sum(x[i]*x[j]for x in diff(p,q))for i,j in ((0,0),(0,1),(1,1))]
    aa,bb=gram(a,c),gram(b,c)
    # Per pixel the difference of exact and rounded errors has magnitude
    # <= 2/D, and any error amplitude is <= sqrt(19)<4.36. Two products,
    # two terms each, per entry. A debit of 40/D is conservative.
    debit=40*len(a)*D
    result=[u-v for u,v in zip(aa,bb)]
    return aa,bb,result,debit


def stationary(values):
    a,b,c=values
    d=a+c-2*b
    if d<=0:
        return F(int(a<c)),min(a,c)
    p=min(F(1),max(Z,F(c-b,d)))
    return p,p*p*a+2*p*(1-p)*b+c*(1-p)**2


def within(span,mix):
    u,v,w=span
    p=mix
    return p*p*u+2*p*(1-p)*v+w*(1-p)**2
