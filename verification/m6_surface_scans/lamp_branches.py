"""Counterfactual: which new reply codes can overturn the proof?

Post-hoc. Do not use the revealed asset, second attempts or actual codes at
unmeasured addresses. The original W packet and the nominal chart suffice.
This is an audit of possible messages, not a prior probability distribution.
"""
from pathlib import Path
import sys,time,os
from collections import Counter
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,read,loaded,pin,save,need,sources_lock,verify_sources,ensure_isolated
import numpy as np
import reprice_lamp as pre
from reprice_lamp import ls,CASE,GY
import relief_exchange as ex
import lamp_refine as polish
import pack,cones


def inputs():
    a=ls.io.unbox(HERE/ls.X[0],ls.X[1])
    w=ls.io.unbox(HERE/ls.W[0],ls.W[1])
    j=ls.pc.job(a,CASE)
    ans=dict(w['measurements'][w['histories'][CASE][-1]]['prior_heights'])
    key=pre.vb.beam_case.previous(CASE,j)
    old=ls.io.unbox(HERE/'beam.json.gz',pre.vb.DIGEST)['witness']
    grid=ls.io.unbox(HERE/'light_positions.json.gz',pre.POSITIONS)['cells']
    return j,ans,key,old,{int(i):z for i,z in grid.items()}


def selection(v,states,fast=True):
    v.lights(states)
    ex.fixed(v)
    v.probe[v.upper==0]=0.
    v.probes(ex.stroke.encode(v.j,v.probe),v.probe)
    cells=v.sample(192,7)
    w,guess,steps=v.optimize(cells,cap=50,maximum=1.)
    est=float(steps[-1][1]+steps[-1][2])
    meta={'initial':est}
    if fast and est<.02054:
        note=ex.exterior(v.input,v.answers,w,680000,1300,6)
        if note['upper_pm']<=GY:
            return dict(meta,status='excluded',phase='early',bound=note,witness=w),None
    sequence,log=ex.refine(v,steps=8)
    meta['log']=log
    best=min(sequence,key=lambda e:e[0])
    if best[0]<.0211:
        w=best[1]
        settings=(310000,3300,7)if best[0]<.02078 else(80000,8500,8)
        note=ex.exterior(v.input,v.answers,w,*settings)
        if note['upper_pm']<=GY:
            return dict(meta,status='excluded',phase='refined',bound=note,witness=w),None
    return meta,sequence


def classify(j,ans,key,i,x,old,pool,view):
    v=pre.fit(j,ans,key,{i:x},old,pool)
    info,results=selection(v,pool)
    if results is None:
        return info
    item=ex.post.Issue(j,v.answers,ex.ag.zero(j),view,3,'original')
    _,w,y=results[-1]
    a,g=polish.dyadic(v,y,item)
    if a:
        return dict(info,status='constructed',phase='fit',trial=a,attempts=g)
    return dict(info,status='open',phase='fit',attempts=g,witness=w,relaxation=y.tolist())


def scan(root,dep,sub):
    need(Path(sub).name==sub and sub.startswith('counterlight_'))
    path=root/sub
    path.mkdir()
    start=time.perf_counter()
    files=set()
    def log(event,args):
        if event=='open'and isinstance(args[0],str)and args[0].endswith('.json.gz'):
            files.add(Path(args[0]).name)
    sys.addaudithook(log)
    j,ans,key,w,grid=inputs()
    tasks=[(i,x)for i,steps in sorted(grid.items())for x,z,n in steps if z>GY]
    need(len(tasks)==150)
    methods=sources_lock([HERE/name for name in ('lamp_branches.py','relief_exchange.py',
      'reprice_lamp.py','radiance_price.py','reilluminate.py','lamp_refine.py','light_adjust.py',
      'beam_queries.py','lighting_sources.py','shade_ceiling.py','slope_hull.py')])
    record=save(path/'REQUEST.json',dict(posthoc=True,case=CASE,cells=tasks,methods=methods,
                      inputs=[ls.X[1],ls.W[1],pre.POSITIONS,pre.vb.DIGEST]))
    ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    view=ex.post.live(root,CASE)
    cones.runtime(dep)
    pool=pre.initial(j,ans,key,w)
    results=[]
    count=Counter()
    for i,x in tasks:
        then=time.perf_counter()
        h=classify(j,ans,key,i,x,w,pool,view)
        results.append(save(path/(str(i)+'_'+str(x)+'.json'),dict(h,i=i,x=x,seconds=time.perf_counter()-then)))
        count[h['status']]+=1
        if len(results)%10==0 or h['status']!='excluded':
            print(len(results),i,x,h['status'],dict(count),round(time.perf_counter()-start,2),flush=True)
    need(files=={'light_positions.json.gz','beam.json.gz',ls.W[0],ls.X[0]})
    verify_sources(methods)
    seal=save(path/'CLOSED.json',dict(start=record,results=results,reads=sorted(files),
              cost_s=time.perf_counter()-start))
    pack.export(path/'light_codes.json.gz',dict(schema=1,units='metres',source=seal['sha256'],prior=pre.POSITIONS,
                         outcomes=[loaded(r)for r in results]))
    return pin(path/'light_codes.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(scan(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
