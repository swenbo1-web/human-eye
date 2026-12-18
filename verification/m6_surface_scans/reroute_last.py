"""One substitution in the last 16-address list. Posterior diagnostic."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,pin,save,verify_sources,sources_lock,loaded,read,ensure_isolated
import reroute_finish as rf
import focus_value as fv
import numpy as np

FINAL='7bbf96fed7aa94b84ea2f3ec5e5dff29a266ae53b7b5ffbd1b387eca062330bc'
CASE='P171v-split'


class Forecast:
    def __init__(self,j,readouts):
        self.j=j
        self.C=readouts
        self.m=fv.Local(j,list(readouts))
        self.old=self.m.prior.copy()
        self.r=self.m.radii.copy()

    def score(self,ids,n=1):
        m=self.m
        m.prior[:]=self.old
        m.radii[:]=self.r
        m.prior[ids]=m.delta*(np.array([self.C[i] for i in ids])/fv.TICK-self.j.xyz[ids,2])
        m.radii[ids]=fv.R
        return float(m.problem(None,None,steps=n)[0])


def inputs():
    a,jobs,data=rf.inputs()
    extra=rf.va.after.vr.io.unbox(HERE/'reroute_finish.json.gz',FINAL)
    need(extra['source']==rf.ARCHIVE)
    return a,jobs,data,extra['cases']


def run(root,dep,label):
    a,jobs,data,ext=inputs()
    rf.ps.rt.cones.runtime(dep)
    rf.ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    p=root/'prospect'/label
    need(label.startswith('reroute_')and Path(label).name==label)
    p.mkdir()
    lock=save(p/'LOCK.json',dict(files=sources_lock(list(HERE.glob('*.py'))),
        prior=FINAL,case=CASE,seen_development=True,rank=70,before_ns=time.time_ns()))
    j,t,_=jobs[CASE]
    ids=ext[CASE]['trials'][1]['test']['locations']
    reads=rf.va.after.readings(j,t)
    engine=Forecast(j,reads)
    rep=lambda i,v:sorted(set(ids)-{i}|{v})
    start=time.perf_counter()
    roster=sorted([(engine.score(rep(i,v)),i,v) for i in ids for v in reads if v not in ids],reverse=True)
    precise=sorted([(engine.score(rep(i,v),5),i,v)for _,i,v in roster[:70]],reverse=True)
    _,i,v=precise[0]
    current=rf.inf.view(root,read(root/'prospect/intake_001/REGISTERED.json'),CASE)
    result=rf.rr.answer(j,t,rep(i,v),current)
    verify_sources(loaded(lock)['files'])
    receipt=save(p/'TRIAL.json',dict(case=CASE,pre=ids,scored=len(roster),ranked=precise,test=result,
           elapsed_s=time.perf_counter()-start,previous=lock['sha256']))
    print(i,v,len(roster),result['status'])
    print(receipt)


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
