"""Reprice the *remaining* post-disclosure single-coordinate alternatives.

One fixed set of dual transfers can become loose even at an unhelpful
address. Re-optimize the prices but accept exclusions only if integer
recalculation succeeds for an outer set over the full continuous chart.
This is not a prospective sensor ranking. The two initial attempts stand.
"""
from pathlib import Path
import os,sys,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import HERE,pin,read,save,need,loaded,verify_sources,sources_lock,ensure_isolated
import lighting_sources as ls
import beam_queries as bq
from beam_queries import vb,sc,GY,CASE
import radiance_price as rp
import verify_relit as vr
import pack
import agreement as ag
import stroke

POSITIONS='aa04638cca1b8dd0f131fd7133760d3c08d27fab655d46a38185d2e126c85cc6'
TWO='985f95d99bcec774ad65b4a9978b55fde4174bcf8f41a3ec94c8a1951cac892f'
BASE=(350000,3500,7)
MID=(95000,7500,8)


def original():
    evidence=ls.io.unbox(HERE/'beam.json.gz',vb.DIGEST)
    grid=ls.io.unbox(HERE/'light_positions.json.gz',POSITIONS)
    cells={int(i):d for i,d in grid['cells'].items()}
    j,ans,y,t=ls.strokes()[CASE]
    truth=ls.old.truth(vr.actuals()['X'],CASE,j)
    need(np.array_equal(t,truth.target))
    key=vb.beam_case.previous(CASE,j)
    need(np.array_equal(y[:,2],ls.io.endpoint(j,key)))
    return j,ans,key,truth,evidence['witness'],cells


def queries(t,cells):
    # These are replays of the final unblinding. They cost no fresh reads
    # and are not passed to the initial acquisition challenge.
    for i,q in sorted(cells.items()):
        code=round(float(t.target[i,2])*(1<<20))
        value,=[g for p,g,_ in q if p==code]
        yield i,code,value


def initial(j,ans,key,witness):
    _,seeds,_=rp.hunt(j,ans,key,17,.00014,'point')
    a,=witness['images']
    return seeds+[dict(point=a['point'],samples=a['samples'])]


def fit(j,ans,key,extra,w,states):
    v=rp.Envelope(j,ans|extra,key,'original')
    v.lights(states)
    old=ls.io.key(j.xyz,w['goal'])
    for i,x in extra.items():
        old[i]=x/(1<<20)
    v.adv=pack.change(v.j,old)
    v.stressed=rp.reading_close.context(v.m.jobs,list(v.answers),ls.pc.ps.rt.R,0,v.adv)[0].jobs[0]
    v.probe=np.array(w['probe'])
    v.g,v.bias=ag.scoring(v.stressed,v.ids,v.probe)
    return v


def attempt(v,passes=9,stop=.02058):
    states=list(v.S)
    best=1.
    best_witness=None
    path=[]
    main=None
    for idx in range(passes):
        v.lights(states)
        cells=v.sample(256,9)
        w,y,g=v.optimize(cells,cap=50,maximum=1.)
        h=stroke.encode(v.j,y)
        val=float(g[-1][1]+g[-1][2])
        path.append(val)
        if val<best:
            best=val
            best_witness=w
            main=y
        if best<stop:
            break
        add=rp.scenario(v.input,v.answers,h)
        if add not in states:
            states.append(add)
        elif idx>1 and abs(val-path[-2])<1.e-6:
            break
        z=.65*y+.35*v.probe
        v.probes(stroke.encode(v.j,z),z)
    return best_witness,main,path


def bill(j,answers,w):
    b=sc.Bound(j,answers,w)
    result=[]
    for settings in (BASE,MID):
        h=b.certify(*settings)
        h.pop('faces')
        result.append(dict(settings=list(settings),**h))
        if h['upper_pm']<=GY or h['upper_pm']>GY+600_000_000:
            break
    return result


def inspect(j,ans,key,i,code,rec,samples):
    v=fit(j,ans,key,{i:code},rec,samples)
    w,x,y=attempt(v)
    bound=bill(j,v.answers,w)
    return dict(witness=w,probe=x.tolist(),estimates=y,checks=bound)


def analyze(root,dep,sub):
    need(Path(sub).name==sub and sub.startswith('beam_repeat_'))
    out=root/sub
    out.mkdir()
    rp.cones.runtime(dep)
    j,answers,key,t,rec,cells=original()
    files=sources_lock([HERE/q for q in ('beam_queries.py','beam_audit.py','reprice_lamp.py',
             'shade_ceiling.py','radiance_price.py','light_adjust.py','RELIGHT.md')])
    start=save(out/'MODE.json',dict(posthoc=True,methods=files,addresses=POSITIONS,original=TWO))
    t0=time.perf_counter()
    states=initial(j,answers,key,rec)
    copies=save(out/'INPUT.json',states)
    rows={}
    for i,code,value in queries(t,cells):
        if value<=GY:
            continue
        data=inspect(j,answers,key,i,code,rec,states)
        rows[i]=save(out/(str(i)+'.json'),dict(i=i,answer=code,**data))
        print(i,code,round(min(data['estimates']),6),data['checks'][-1]['upper_pm'],flush=True)
    verify_sources(files)
    close=save(out/'FINAL.json',dict(start=start,pool=copies,results=rows,seconds=time.perf_counter()-t0))
    pack.export(out/'repriced.json.gz',dict(schema=1,units='metres',source=close['sha256'],
             case=CASE,prior=POSITIONS,decisions={str(i):loaded(r)for i,r in rows.items()}))
    return pin(out/'repriced.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(analyze(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
