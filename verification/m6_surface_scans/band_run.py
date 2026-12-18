"""Adaptive scan of nested strips using the original 32 paired charts."""
from fractions import Fraction as F
import sys
import time
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,read,pin,loaded,save,need,sources_lock,verify_sources,ensure_isolated
import certified_band as geom
import surface_error as se
import uncertainty_run as study
import uncertainty_close as outer
import transition_search as tr
import cones
import pack
import intake


def stations(root,name,j):
    place=name.split('-')[0]
    prefix=dict(G=root,H=root/'transfer',L=root/'validation')[place[0]]
    raw=pin(prefix/'trial01'/place/'base/workspace/PROFILE.json')
    readings=loaded(raw)['profile']['stations']
    need(len(readings)==5)
    result=[]
    for record in readings:
        point=record['point']
        f=point['triangle']
        tri=j.tri[f]
        need(f==point['front']['triangle'] and point['ordered_vertices']==tri.tolist())
        v=j.mm[tri]
        world=v.T@np.array(point['barycentric'])
        need(np.max(abs(world-1000*np.array(point['world_m'])))<1.e-11)
        need(point['pixel'][1]==320.0 and abs(world[1])<1.e-11 and min(v[:,1])<=0<=max(v[:,1]))
        result.append(dict(face=f,weights=point['barycentric'],pixel=point['pixel'],xyz_mm=world.tolist()))
    return dict(origin=raw,readings=result)


def fixed(jobs,v,levels,bands,index):
    m=geom.Band(jobs,geom.cumulative(bands,index))
    d=study.record(m,v)
    return dict(index=index,half_mm=levels[index],count=len(m.known),check=d)


def original(jobs,v,levels,bands):
    angle=geom.fixed_requirement(jobs,v,levels,bands)
    trials=[]
    for i in range(angle['index'],len(bands)):
        result=fixed(jobs,v,levels,bands,i)
        trials.append(result)
        if result['check'].get('proved'):
            break
    return dict(necessary=angle,attempts=trials)


def attempt(m,view,sides=512,quick=True):
    tray=geom.Strict(m)
    history={}
    try:
        result=tr.outer(m,2048,layout=tray)
        u=geom.dual(m,result['price'])
        history.update(upper=u,price=result['price'])
        if u['upper_mm']<=.021:
            return dict(status='excluded',**history)
    except (ValueError,ArithmeticError)as e:
        history["outer_error"]=str(e)
    trial,y=tr.inner(m,tray.start,sides,layout=tray)
    history.update(sides=sides,tries=len(trial['steps']))
    if y is None:
        return dict(status="unknown",diagnostic=trial['steps'],**history)
    note=study.record(m,y)
    history.update(key=pack.change(m.jobs[0],y),nominal=trial['state']['minimum_gain_mm'],proof=note)
    if note.get('proved'):
        visibility=study.approval(m,y,view)
        history.update(visibility=visibility)
        if visibility['ok']:
            return dict(status='constructed',**history)
    return dict(status='unknown',**history)


def assess(jobs,view,bands,levels,index):
    t=time.perf_counter()
    known=geom.cumulative(bands,index)
    m=geom.Band(jobs,known)
    d=attempt(m,view)
    return dict(seconds=time.perf_counter()-t,index=index,half_mm=levels[index],count=len(known),**d)


def entry(root,name,jobs,v,view):
    j=jobs[0]
    line=stations(root,name,j)
    levels,bands=geom.order(j)
    standard=original(jobs,v,levels,bands)
    result=assess(jobs,view,bands,levels,0)
    return dict(stations=line,levels=len(levels),total=sum(map(len,bands)),original=standard,center=result)


def make(root,dep,part,seed=None):
    need(Path(part).name==part and part.startswith('band_'))
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    dest=root/part
    dest.mkdir()
    methods=sources_lock([HERE/'BAND.md']+list(HERE.glob('*.py')))
    rows={}
    earlier=None
    if seed is not None:
        need(seed.startswith('band_') and Path(seed).name==seed)
        earlier=pin(root/seed/'RESULTS.json')
        prior=loaded(earlier)
        verify_sources(loaded(prior['plan'])['method'])
    chosen=list(study.inputs())
    plan=save(dest/'LOCK.json',dict(method=methods,initial=outer.ORIGINAL,earlier=earlier,
        time_ns=time.time_ns(),ordered=[k for k,j,v in chosen],width=str(geom.EPS),
        note='post hoc. Conditional. No added registrations or permissions.'))
    start=time.perf_counter()
    cache=None
    for k,jobs,v in chosen:
        t=time.perf_counter()
        block=k.split('-')[0]
        if not cache or cache[0]!=block:
            cache=block,study.snapshot(root,k)
        view=cache[1]
        if not earlier:
            d=entry(root,k,jobs,v,view)
            a=d['original']['attempts'][-1]
            label=[d['center']['status'],a['index'],a['check'].get('proved',False)]
        else:
            d=expand(jobs,v,view,loaded(prior['rows'][k]),dest,k)
            label=[d['low'],d['high'],d['uncertain']]
        rows[k]=save(dest/(k+'.json'),dict(**d,total_s=time.perf_counter()-t))
        print(k,*label,round(time.perf_counter()-t,2),flush=True)
    verify_sources(methods)
    result=save(dest/'RESULTS.json',dict(steps=len(rows),plan=plan,rows=rows,elapsed_s=time.perf_counter()-start))
    pack.export(dest/'band.json.gz',dict(schema=1,units='metres',source=result['sha256'],
               cases={k:loaded(p)for k,p in rows.items()}))
    return result


def expand(jobs,v,view,baseline,dest,k):
    levels,bands=geom.order(jobs[0])
    known=baseline['original']['attempts'][-1]
    hi=known['index'] if known['check'].get('proved') else len(levels)-1
    lo=-1
    seen={0:baseline['center']}
    if seen[0]['status']=='constructed':
        hi=0
    if seen[0]['status']=='excluded':
        lo=0
    steps={}
    while hi-lo>1:
        left=[i for i in range(lo+1,hi) if i not in seen]
        if not left:
            break
        index=min(left,key=lambda i:abs(2*i-hi-lo))
        step=assess(jobs,view,bands,levels,index)
        seen[index]=step
        steps[str(index)]=save(dest/(k+'_'+str(index)+'.json'),step)
        if step["status"]=='constructed':
            hi=index
        elif step["status"]=='excluded':
            lo=index
        else:
            # Avoid an exhaustive search across unresolved reports.
            if sum(q['status']=='unknown' for q in seen.values())>=4:
                break
    return dict(low=lo,high=hi,uncertain=hi-lo-1,queries={i:loaded(p)for i,p in steps.items()})


if __name__=='__main__':
    ensure_isolated()
    print(make(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),*sys.argv[3:]))
