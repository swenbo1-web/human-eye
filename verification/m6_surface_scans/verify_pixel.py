"""Camera independent replay for the two-light development fixture.

Re-evaluate every price array with integer arithmetic. Additionally
compare the edge primitive with direct clipped polygons at each pixel
in each of the five distinct states and at two interior height probes.
"""
from pathlib import Path
from fractions import Fraction as F
from math import floor,ceil,isqrt
from collections import Counter
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated,hashed
import sensor_projection as sp
import sensor_target as st
from several import io
import numpy as np

FILE='510bef94e49627985228ce9ed07ecff690367b2cf3042b201aa5272063cbb8bf'


def cut(a,k,x,step):
    result=[]
    if not a:
        return []
    x=F(x)
    for p,q in zip(a,a[1:]+a[:1]):
        a0=step*(p[k]-x)
        b0=step*(q[k]-x)
        if a0>=0:
            result.append(p)
        if a0*b0<0:
            result.append(tuple((a0*v-b0*u)/(a0-b0)for u,v in zip(p,q)))
    return result


def pixels(s,T):
    l,b,r,u=s.box
    for j in range(max(b,floor(min(t[1]for t in T))),min(u,ceil(max(t[1]for t in T)))):
        band=cut(cut(T,1,j,1),1,j+1,-1)
        for i in range(max(l,floor(min(t[0]for t in band))),min(r,ceil(max(t[0]for t in band)))):
            pg=cut(cut(band,0,i,1),0,i+1,-1)
            if len(pg)>2:
                a=sum(t[0]*v[1]-t[1]*v[0]for t,v in zip(pg,pg[1:]+pg[:1]))/2
                need(0<=a<=1)
                if a:
                    yield (j-b)*s.cols+i-l,a


def polygon_test(s,L,i,exact,B):
    # A different projection expression, angular normalization and area
    # calculation. Return also the target weights at the central grid node.
    a,b,c,d=map(F,sp.VIEW[s.view])
    xyz=sp.raw(s.tables[i])
    screen=[((2*(a*(u-c)+b*(w-d))/sp.SCALE+1)*320,(2*v/sp.SCALE+1)*320) for u,v,w in xyz]
    need(screen==s.shapes[i])
    colors=[[]for _ in range(s.size)]
    pieces={}
    count=0
    for f in s.narrow[i]:
        area=list(pixels(s,[screen[k]for k in f]))
        pieces[f]=area
        if not area:
            continue
        p,q,t=[xyz[k]for k in f]
        x,y,z=[v-w for v,w in zip(q,p)]
        m,n,r=[v-w for v,w in zip(t,p)]
        g=(y*r-z*n,z*m-x*r,x*n-y*m)
        norm=sum(q0*q0 for q0 in g)
        val=[]
        for ray in L:
            flux=max(F(),sum(e*h for e,h in zip(ray,g))/ray[2])
            val.append(isqrt(floor((flux*sp.D)**2/norm)))
        for k,w in area:
            colors[k].append((val,w))
            count+=1
    overlap=0
    for k,line in enumerate(colors):
        need(sum(w for v,w in line)==1)
        overlap+=len(line)>1
        for h in (0,1):
            est=sum(w*v[h]for v,w in line)
            need(est-2<=exact[k][h]<=est+1)
    if i==3:
        compare_pixels(s,B,pieces,[B.n//2]*len(xyz))
    return dict(intersections=count,multiple_faces=overlap,
                world=hashed(np.asarray(s.tables[i],'<f4').tobytes()))


def compare_pixels(s,B,pieces,nodes):
    whole=B.n+1
    for f,data in zip(B.incidence,B.values,strict=True):
        a,b,c=[nodes[i]for i in f]
        pos=whole*(whole*a+b)+c
        val=data[pos]
        for k in (0,1):
            expected=sum(B.image[j//s.cols][j%s.cols][k]*v for j,v in pieces[f])
            need(abs(val[k]-expected)<=3)


def checkprobe(s,B):
    # Deterministic different height knots on the SAME shared vertices.
    for salt in (11,35):
        nodes=[(i*i*137+i*salt+salt*salt)% (B.n+1)for i in range(len(s.xy))]
        points=[(x+B.axis*F(2*nodes[i]-B.n,B.n),y)for i,(x,y)in enumerate(s.xy)]
        pieces={f:list(pixels(s,[points[i]for i in f]))for f in B.incidence}
        compare_pixels(s,B,pieces,nodes)


def closed(B,check):
    left=F()
    cache={}
    bottom=[]
    for cell in check['cells']:
        right=F(cell['end'])
        need(left<right<=1)
        lows=[]
        for u,d in zip([(left,left),(left,right),(right,right)],cell['prices'],strict=True):
            key=(*u,d['sha256'])
            if key not in cache:
                cache[key]=B.check(*u,d)
            else:
                io.unpack(d,'<i8')
            lows.append(cache[key])
        need(min(lows)==cell['lower']and min(lows)>0)
        bottom.append(min(lows))
        left=right
    need(left==1)
    return dict(segments=len(bottom),minimum_lower_e12=min(bottom),
           exact_coefficients=len(cache),entries=len(B.rings)*len(B.grid)*len(cache))


def audit(s,L,check):
    B=st.Balance(s,2,L,check['bins'])
    values={0:B.start,2:B.end}
    summaries={}
    for ix,label in enumerate(s.labels):
        if ix not in values:
            values[ix]=s.exposure(ix,L)
        summaries[label]=polygon_test(s,L,ix,values[ix],B)
    checkprobe(s,B)
    result=closed(B,check)
    images={}
    for a in (1,2):
        family={}
        for k in (3,4):
            old,new,q,err=sp.energy(values[0],values[a],values[k])
            w,lower=sp.stationary(q)
            u=F(L[0][2],sum(t[2]for t in L))
            at=lambda a:float(sp.within(a,u)/sp.D**2)
            low,high=[float((lower+v)/sp.D**2)for v in (-err,err)]
            need(high<0 and sp.within(q,u)+err<0 if a==1 else low>0)
            family[s.labels[k]]=dict(gain_coefficients=[str(e)for e in q],
                 min_gain_bounds=[low,high],weight_of_min_rounded=float(w),
                 pair_before=at(old),pair_after=at(new),fraction=at(new)/at(old)-1)
        images[s.labels[a]]=family
    return dict(shapes=summaries,pixels=s.size,box_y_up=s.box,height_cells=B.n,goal_faces=len(s.mesh),
                uncertain=result,images=images)


def verify():
    start=time.perf_counter()
    doc=io.unbox(HERE/'pixel.json.gz',FILE)
    row,y,L=sp.jobs()
    need(doc['rig']==sp.RIG and set(doc['proof'])==set(sp.VIEW))
    out={}
    for key in sp.VIEW:
        s=sp.Sensor(row,y,key)
        out[key]=audit(s,L,doc['proof'][key])
        print(key,out[key]['uncertain'],flush=True)
    # A changed state assignment should not be accepted as a proof for the
    # original key. The two equal-power intervals already have an adverse point.
    return dict(cameras=out,rays=L,squared_gain_scale=str(sp.D**2),
                sensor=sp.CAMERA_SHA256,proof=FILE,elapsed_s=time.perf_counter()-start)


if __name__=='__main__':
    ensure_isolated()
    evidence=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),evidence))
