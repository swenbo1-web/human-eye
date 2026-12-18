"""Power-domain proofs over all permitted target heights.

Check both endpoints and the interior of a recommended exposure range,
also comparing the envelopes to five concrete reference geometries.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fractions import Fraction as F
import numpy as np
import sensor_projection as sp
import sensor_target as st
import pixel_intervals as pi
import verify_encoding as ve
import encoded_camera as ec
from paths import need,ensure_isolated,save


def overlap(x,y):
    p=q=0
    out=[]
    while p<len(x)and q<len(y):
        a,b,r=x[p]
        c,d,s=y[q]
        u=max(a,c)
        v=min(b,d)
        if u<v:
            out.append([u,v,min(r,s)])
        p+=int(b<=d)
        q+=int(d<=b)
    return out


def measure(sheet,p,z,bits):
    k=int(p*pi.N)
    a=next(i for i in range(len(pi.STEPS)-1)if pi.STEPS[i]<=k<pi.STEPS[i+1])
    need(z*pi.N<=pi.STEPS[a+1])
    def raw(m):
        t=F((m*pi.N-pi.STEPS[a])/(pi.STEPS[a+1]-pi.STEPS[a]))
        u=t.numerator
        h=t.denominator
        v=h-u
        lo=v*sheet[a][0]+u*sheet[a+1][0]
        hi=v*sheet[a][1]+u*sheet[a+1][1]
        need(0<=u<=h<=1<<24)
        Q=(1<<bits)-1
        return ((lo//h*Q+pi.S//2)//pi.S,((hi+h-1)//h*Q+pi.S//2)//pi.S)
    l,r=raw(p),raw(z)
    return int(ec.gap(np.minimum(l[0],r[0]),np.maximum(l[1],r[1])).sum())


def check_samples(sensor,rows,lights,sheet):
    n=0
    for f in rows:
        t=ec.endpoints([f],lights,den=1<<41)[0]
        for k,power in enumerate(pi.STEPS):
            # 2^41*2^9 fits signed int64. The bounds of the true
            # continuous value must at least overlap the independent
            # high-precision enclosure of every tested state.
            lower,upper=sheet[k]
            interval=t[0]*power+t[1]*(pi.N-power)
            need(np.all(interval[0]<=upper[2]*(2048*pi.N)))
            need(np.all(interval[1]>=lower[2]*(2048*pi.N)))
            n+=sensor.size
    return n


def run():
    p,z=F(5175,10000),F(5225,10000)
    row,y,L=sp.jobs()
    e=ve.examples()
    records={}
    n=1<<pi.SHIFT
    for v in sp.VIEW:
        s=sp.Sensor(row,y,v)
        B=st.Balance(s,2,L,4)
        sheet=pi.enclose(B)
        goals=[s.exposure(i,L)for i in (3,4)]
        extra=[sp.Sensor(ve.goal(row,case),y,v).exposure(4,L)for case in e.values()]
        samples=check_samples(s,goals+extra,L,sheet)
        costs={}
        for b in range(8,17):
            w=pi.panels(sheet,b)
            need(w['scale']==n)
            costs[str(b)]=w
            if b in (8,9)and v=='front':
                t=F(e[str(b)]['power'])*n
                need(not any(a<=t<=d for a,d,_ in w['covered']))
        # Re-verify the exact closed decimal interval as a separate set of
        # leaves, not an extrapolation between two displayed endpoints.
        nr=1<<8
        ts=[p+i*(z-p)/nr for i in range(nr+1)]
        separate=[measure(sheet,a,d,8)for a,d in zip(ts,ts[1:])]
        need(min(separate)>0)
        need(any(a<=p*n and z*n<=d for a,d,_ in costs['8']['covered']))
        records[v]=dict(cases=costs,tested_pixels=samples,selected=dict(count=nr,
            minimum=min(separate),maximum=max(separate),at_52=measure(sheet,F(13,25),F(13,25),8)))
        print(v,records[v]['selected'],flush=True)
    combined={}
    for b in range(8,17):
        a,d=[r['cases'][str(b)]['covered']for r in records.values()]
        region=overlap(a,d)
        cnt=sum(v-u for u,v,floor in region)
        selected=[w for w in region if w[0]<=p*n and z*n<=w[1]]
        combined[str(b)]=dict(cells=region,scale=n,covered_ticks=cnt,
                   fraction=cnt/n,enclosing=selected)
        print(b,cnt,n,selected,flush=True)
    return dict(exposure=[str(p),str(z)],values=records,simultaneous=combined,
                independent_height_bounds=True,not_probability=True,one_channel=True)


if __name__=='__main__':
    ensure_isolated()
    out=run()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),out))
