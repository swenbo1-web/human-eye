"""Which tighter coordinate would invalidate a one-light impossibility proof?

This is a post-hoc test of an acquisition heuristic. The ranking uses only
the public witness and admissible reply alphabet. Each low upper bound
excludes that particular reply. A high upper bound is only inconclusive.
"""
from pathlib import Path
from math import isqrt
from fractions import Fraction as F
from collections import Counter
from copy import copy
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,pin,loaded,read,sources_lock,verify_sources,ensure_isolated
import shade_ceiling as sc
import verify_beam as vb
import lighting_sources as ls
import next_read as nr
import pack

CASE=vb.beam_case.CASE
GY=vb.beam_case.GY
RESERVE=(275000,3300,7)
PM=10**12


def pull(b,new):
    """Another RMS tangent, using exact mass by edge midpoints."""
    G=b.check
    d=b.scenario.copy()
    d.update(new)
    pressure={i:0 for i in b.ids}
    low=high=cost=den=inner=0
    for f,ids in G.tri.items():
        n=G.vertex(f,[d[i]for i in ids])
        t=isqrt(sum(x*x for x in n))
        low+=t
        high+=t+1
        for v,w in zip(ids,ids[1:]+ids[:1]):
            y=d[v]+d[w]
            p=max(0,y-b.probe.get(v,0)-b.probe.get(w,0))
            cost+=(t+1)*y*y
            den+=(t+1)*p*p
            inner+=t*p*y
            if v in pressure:
                pressure[v]+=t*p
            if w in pressure:
                pressure[w]+=t*p
    D=1+isqrt(12*high*den)
    unit=sc.M*D
    val=unit*(1+isqrt(cost//(12*low)))-sc.M*inner
    for i,g in pressure.items():
        need(0<b.caps[i]<=d[i])
        val+=b.caps[i]*max(0,g*sc.M+b.transfers[i]*D)
    return F(val,unit*G.L)


def local(bound,f,parameters):
    tol,limit,n=parameters
    q=sc.Piece(bound,f,bound.price[f])
    p=bound.domain(f,n)
    v=q.search(p,tol*bound.den//PM,limit)
    return v,q.calls


def original(j,ans,w):
    b=sc.Bound(j,ans,w)
    G=b.check
    U=G.L
    code=ls.io.key(j.xyz,w['goal'])
    b.scenario={i:j.sign*(round(F(float(code[i]))*U*1000)-p[2])for i,p in G.xyz.items()}
    for i,x in b.scenario.items():
        need(x>=0 and abs(x-G.d[i])<=b.radii[i])
    b.transfers=Counter()
    for f,(r,s)in b.price.items():
        for i,v in zip(G.tri[f],(-r-s,r,s)):
            b.transfers[i]+=v
    b.probe={i:round(F(x)*U)for i,x in zip(b.ids,w['probe'])}
    b.worst=Counter()
    one,=w['images']
    b.flags=dict(one['samples'])
    b.lamp,=b.images
    b.reuse={f:local(b,f,RESERVE)for f in b.faces}
    b.loc={i:[f for f in b.faces if i in G.tri[f]]for i in G.xyz}
    return b


def response(b,i,x):
    G=b.check
    new=copy(b)
    new.check=copy(G)
    y=G.sign*(x*(G.L*1000//(1<<20))-G.xyz[i][2])
    need(G.L*1000%(1<<20)==0 and b.radii[i]==16*G.unit and
         abs(y-G.d[i])<=15*G.unit and y>G.unit)
    new.check.d={**G.d,i:y}
    new.radii={**b.radii,i:G.unit}
    new.caps=b.caps.copy()
    if i in new.caps:
        new.caps[i]=min(3*G.L//5,y-G.unit)
    ray,h,mu=b.lamp
    new.images=[(ray,{**h,i:y+G.sign*b.flags.get(i,0)*G.unit},mu)]
    amount=pull(new,{i:y})
    correction=sum(v[0]for v in b.reuse.values())
    calls=0
    for f in b.loc[i]:
        val,n=local(new,f,RESERVE)
        correction+=val-b.reuse[f][0]
        calls+=n
    total=amount+F(correction,b.den)
    return -((-total*PM)//1),calls


def order(j,ans,entries):
    points=nr.available((j,j),list(ans))
    need(len(points)==50 and set(points)==set(entries))
    def key(i):
        fields=entries[i]
        need([r[0]for r in fields]==ls.pc.ps.alphabet(j,i))
        return -min(r[1]for r in fields),-F(sum(r[1]for r in fields),len(fields)),i
    rank=sorted(points,key=key)
    nearest=min(points,key=lambda i:(float(j.mm[i,:2]@j.mm[i,:2]),i))
    bins={i:sum(y>GY for _,y,_ in entries[i]) for i in points}
    return dict(priority=rank,choices={'priced':rank[0],'nearest':nearest},
          outcomes=sum(len(v)for v in entries.values()),
          excluded=sum(y<=GY for e in entries.values()for x,y,_ in e),
          all_excluded=sum(v==0 for v in bins.values()),open_counts=dict(Counter(bins.values())))


def load():
    d=ls.io.unbox(HERE/'beam.json.gz',vb.DIGEST)
    j,ans,_,_=ls.strokes()[CASE]
    b=original(j,ans,d['witness'])
    return j,ans,b


def run(root,sub):
    need(Path(sub).name==sub and sub.startswith('sensitivity_'))
    out=root/sub
    out.mkdir()
    files=sources_lock([HERE/t for t in ('RELIGHT.md','beam_queries.py','beam_case.py','beam.json.gz',
            'slope_hull.py','shade_ceiling.py','lighting_sources.py')])
    start=save(out/'LOCK.json',dict(methods=files,prior=vb.DIGEST,regions=RESERVE))
    t0=time.perf_counter()
    j,ans,b=load()
    data={}
    log={}
    for pos,i in enumerate(nr.available((j,j),list(ans)),1):
        data[i]=[[x,*response(b,i,x)]for x in ls.pc.ps.alphabet(j,i)]
        log[i]=save(out/(str(i)+'.json'),dict(i=i,items=data[i]))
        if pos%5==0:
            print(pos,round(time.perf_counter()-t0,2),flush=True)
    verify_sources(files)
    result=order(j,ans,data)
    print(result)
    receipt=save(out/'CHOSEN.json',dict(plan=start,summary=result,entries=log,seconds=time.perf_counter()-t0))
    pack.export(out/'light_positions.json.gz',dict(schema=1,units='metres',source=receipt['sha256'],
           prior=vb.DIGEST,cells=data,summary=result))
    return pin(out/'light_positions.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),sys.argv[2]))
