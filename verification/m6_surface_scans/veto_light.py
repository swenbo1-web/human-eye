"""Exploration on a known difficult case. The price search gets no true target."""
from pathlib import Path
import os,sys,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import need,read,pin,save,sources_lock,verify_sources,HERE,ensure_isolated
import lighting_sources as lsr,scalar_stop as stop,mixture_seek
import shade_step as st,light_adjust as ba,sky_challenge as sc
import reilluminate as rl,cones,pack,intake,stroke,several as ms
from proof_io import endpoint

CASE='P180v-smooth'


def oldon(row):
    y=row[4][:,2]
    h=y.astype(np.float32)
    need(np.array_equal(endpoint(row[2],h),y))
    return h


def after(row,key):
    z=row[2].xyz.copy()
    z[:,2]=endpoint(row[2],key)
    return row[:4]+(z,)+row[5:]


def witness(row,a=.45):
    _,_,j,_,y,*_=row
    s=j.xyz.copy()
    s[:,2]+=a*(y[:,2]-s[:,2])
    w=mixture_seek.seek(ms.trial(row[:4]+(s,)+row[5:],False),3,False,steps=6)
    return dict(lights=w['lights'],flags=w['flags'])


def proposal(row,limit=16,reserve=.00018,hold=(430,)):
    _,_,j,ans,y,center,radius,_=row
    row=row[:7]+(None,)
    policy=st.Policy(j,ans,oldon(row),3)
    policy.smooth(1.35)
    q=policy.q
    q.additional.append((np.isin(q.ids,hold).astype(float),0.))
    trace=[]
    for i in range(limit):
        key,p=policy.solve()
        need(p>.021)
        low=policy.challenge(key,reserve)
        cand=after(row,key)
        if low>=-5.e-5:
            block=sc.choose(cand,3,[],seed=50+i)['record']
            low=min(low,block['value'])
            g=ms.trial(cand,False)
            goal=center.copy()
            goal[g.nodes,2]+=.001*radius[g.nodes]*np.array(block['flags'])
            policy.add(key,goal,block['lights'],reserve)
        trace.append(dict(numerical=low,predicted=p,key=pack.change(j,key)['sha256']))
        if low>reserve*.9 and rl.ur.record(q.m,key).get('proved'):
            return key,trace
    raise ArithmeticError('search failed')


def test(q,d,dep):
    need(d.parent==q and d.name.startswith('refit_'))
    d.mkdir()
    intake.install(read(q/'runtime/DEPLOY.json'))
    cones.runtime(dep)
    pins=sources_lock([HERE/n for n in ['shade_step.py','veto_light.py','scalar_stop.py']])
    info=save(d/'PLAN.json',dict(sources=pins,case=CASE,development=True,extra_freeze=[430]))
    row=next(z for z in ms.cases()if z[0]==CASE)
    probes=witness(row)
    scalar=stop.run(row,probes)
    methods={}
    for radius in (2,3):
        start=time.perf_counter()
        if radius==2:
            policy=st.Policy(row[2],row[3],oldon(row),2)
            policy.smooth(1.)
            key,nom=policy.solve()
            path=[dict(numerical=None,predicted=nom)]
        else:
            key,path=proposal(row)
        issue=rl.Issue(row[2],row[3],oldon(row),rl.live(q,CASE),3)
        # Check the full one-direction square even for the narrow proposal.
        outcome,trial=issue.reason(key)
        new=after(row,key)
        record=dict(status=outcome,mixed_horizons=ms.whole(new,radius,False),
                trace=path,key=pack.change(row[2],key),trial=trial,seconds=time.perf_counter()-start)
        methods[str(radius)]=save(d/f'method_{radius}.json',record)
        print(radius,outcome['outcome'],len(path),record['mixed_horizons'],record['seconds'],flush=True)
    verify_sources(pins)
    print(save(d/'FINISH.json',dict(start=info,methods=methods,lights=probes,scalar=scalar)))


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    test(q,(q/sys.argv[3]).resolve(),Path(sys.argv[2]).resolve())
