"""Post-hoc direct light controls on seven known counterexamples.

All inputs to a proposal are the earlier stroke, the same recorded
instrument returns, original reference uncertainty and the declared lights.
A candidate is re-evaluated after binary32 rounding. No new light is
invented to replace a failing check. Failed search is never an exclusion.
"""
from pathlib import Path
import os,sys,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import need,HERE,read,save,loaded,pin,ensure_isolated,sources_lock,verify_sources
import beam_case as bc
import light_adjust as ba
import lamp_record as lr
import lamp_proof as lp
import agreement as ag
import uncertainty_run as ur
import verify_lamp
import lighting_sources as ls
import proof_io as io
import stroke,pack,intake,cones

CASE=bc.CASE
GUARD='602a000f9d0e8eb86a32050d1aacd0b534b0c55d60a7f9c47204437a2cff4ce8'
MARGINS=(.00022,.0008,.0004,.0014)


def selected():
    book=io.unbox(HERE/'lamps.json.gz',verify_lamp.DIGEST)
    return sorted(k for k,z in book['cases'].items()
              if z['observed']['decision']['square_3']['status']=='counterexample')


def live(root,k):
    path=root/'x'if k.startswith('X')else root
    return ls.pc.ps.ic.inf.view(path,read(path/'prospect/intake_001/REGISTERED.json'),k)


def test(j,answers,key,radius):
    c,w=ls.interval(j,answers)
    z=j.xyz.copy()
    z[:,2]=io.endpoint(j,key)
    return lr.Claim(j.xyz,z,c,j.patch,answers,False).decide('square_'+str(radius),lp.box(radius))


class Issue:
    def __init__(self,j,answers,key,view,radius=3,limit='point'):
        self.answers=answers
        self.view=view
        self.m=m=ls.pc.ps.model(j,answers)
        self.j=j
        self.old=key
        self.amount=ba.displacement(j,key)
        self.radius=radius
        self.limit=limit
        self.history=[]
        self.layout=ba.cb.Strict(m)
        self.z,self.width=ls.interval(j,answers)
        self.target=self.m.jobs[0]

    def reason(self,key):
        m=self.m
        disp=ba.displacement(self.j,key)
        note=dict(digest=pack.change(self.j,key)['sha256'],peak=float(disp.max()),
                  amount=float(disp.sum()),moved=int(np.count_nonzero(disp)))
        def refuse(why):
            note['outcome']=why
            return note,None
        if self.limit=='point'and np.any(disp>self.amount):
            return refuse('point_budget')
        if self.limit=='peak'and (disp.sum()>self.amount.sum()or disp.max()>self.amount.max()):
            return refuse('dose_budget')
        amount=self.target.initial-stroke.mass_error(self.target.demand-disp,self.target.patch,
                                    stroke.area(self.target.goal,self.target.patch))
        note['nominal']=float(amount)
        if amount<=.021:
            return refuse('below_nominal')
        if m.violations(key):
            return refuse('normal')
        on=self.j.xyz.copy()
        on[:,2]=io.endpoint(self.j,key)
        guess=lr.lamp_search.Trial(self.j.xyz,on,self.z,self.j.patch,self.width)
        fast=guess.seek(self.radius,seed=9,extra=2)
        note['search_min']=fast['value']
        if fast['value']<0:
            note['sample']=fast['point']
            return refuse('numerical_counterexample')
        check=ag.state(m.jobs,key)
        if not check.get('verified'):
            return refuse('physical')
        proof=ur.record(m,key)
        if not proof.get('proved'):
            return refuse('robust_unknown')
        screen=ur.approval(m,key,self.view)
        if not screen['ok']:
            return refuse('visibility')
        light=test(self.j,self.answers,key,self.radius)
        note['cover']=light
        if light['status']!='covered':
            return refuse(light['status'])
        need(light['lower_pm']>0)
        result=dict(status='constructed',nominal=check['minimum_gain_mm'],
                    key=pack.change(self.j,key),proof=proof,visibility=screen)
        note['outcome']='covered'
        return note,dict(status='constructed',row=result)

    def scaled(self,p):
        j=self.target
        x=stroke.encode(j,self.amount[j.free]*(p/64.))
        return self.layout.encoded(j.free,x)

    def try_step(self,key,**details):
        note,data=self.reason(key)
        self.history.append(dict(note,**details))
        if data:
            return self.final(data)

    def final(self,trial=None):
        return dict(method=self.limit,radius=self.radius,trial=trial,steps=self.history)

    def uniform(self):
        for i in range(63,0,-1):
            solved=self.try_step(self.scaled(i),numerator=i)
            if solved:
                return solved
        return self.final()

    def free(self,margins=MARGINS,n=32):
        for margin in margins:
            q=ba.Rebalance(self.j,self.answers,self.old,limit=self.limit)
            try:
                for i,k in enumerate(q.iteration(margin,n,self.radius)):
                    solved=self.try_step(k,margin=margin,iteration=i)
                    if solved:
                        return solved
            except (ValueError,ArithmeticError)as e:
                self.history.append(dict(outcome='search_error',reason=str(e),margin=margin))
        return self.final()


def study(root,sub,dep):
    need(sub.startswith('redistribution_')and Path(sub).name==sub)
    path=root/sub
    path.mkdir()
    intake.install(read(root/'runtime/DEPLOY.json'))
    cones.runtime(dep)
    records=ls.strokes()
    names=selected()
    need(len(names)==7)
    files=sources_lock([HERE/t for t in ('beam_case.py','lamp_record.py','reilluminate.py',
                  'lighting_sources.py','light_adjust.py')])
    begin=save(path/'PLAN.json',dict(known=True,failed=names,methods=files,
            source=verify_lamp.DIGEST,margin=MARGINS,grid=64,cap='point',radius=3,limit=32))
    closure=io.unbox(HERE/'beam.json.gz',GUARD)
    rows={}
    for name in names:
        j,answers,on,_=records[name]
        key=bc.previous(name,j)
        need(np.array_equal(io.endpoint(j,key),on[:,2]))
        if name==CASE:
            q=bc.prove(j,answers,closure['witness'])
            rows[name]=dict(single_light_excludes=GUARD,upper_pm=q['upper_pm'])
            arms=[('reduce_range',2)]
        else:
            rows[name]={}
            arms=[('uniform',3),('point',3)]
        view=live(root,name)
        for arm,r in arms:
            then=time.perf_counter()
            effort=Issue(j,answers,key,view,r)
            ans=effort.uniform()if arm=='uniform'else effort.free()
            entry=save(path/(name+'_'+arm+'.json'),dict(ans,seconds=time.perf_counter()-then))
            rows[name][arm]=entry
            print(name,arm,len(ans['steps']),ans['steps'][-1]['outcome']if ans['steps']else None,
                  bool(ans['trial']),round(time.perf_counter()-then,3),flush=True)
    verify_sources(files)
    origin=save(path/'COMPLETE.json',dict(plan=begin,results=rows))
    compact={k:{a:(loaded(b) if isinstance(b,dict)else b)for a,b in t.items()}for k,t in rows.items()}
    pack.export(path/'redistribution.json.gz',dict(schema=1,units='metres',source=origin['sha256'],
              records=compact,lamps=verify_lamp.DIGEST))
    return pin(path/'redistribution.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(study(Path(sys.argv[1]).resolve(),sys.argv[3],Path(sys.argv[2]).resolve()))
