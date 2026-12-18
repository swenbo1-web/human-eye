"""Tighten unresolved post-hoc measurements without changing the decision test.

Use exact curvature compensation for the nonuniform height boxes. Each
trial is replayable without the optimizer. A positive numeric sample is
never accepted unless the full square was proved. No Blender writes here.
"""
from pathlib import Path
from fractions import Fraction as F
import os,time,sys
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,read,loaded,save,sources_lock,verify_sources,pin,ensure_isolated
import numpy as np
import height_proof as hp
import lamp_branches as br
import lighting_balance as ball
import verify_relit as vr
import pack,cones
from lamp_branches import ex,ls,CASE

CODES='6a3f557d3ab579f35ca60c62f4a0d4ae470c412e1f0c4afbb1b4080339d1d7fb'
SWAPS='2b6a3ef4c2255f04e10818069098bc90d68597723bb1a3d2c86ea6ee510c3a50'


class Require:
    def __init__(self,a):
        self.a=a
        self.candidates=[]
        self.extra=[]
        self.m=a.m
        self.small=hp.chart(a.m,ls.pc.ps.rt.R)
        self.full=hp.cb.Band(a.m.jobs,[])

    def energy(self,h):
        r=self.a.v.stressed.statistics(h)['rms_mm']
        k=F(round(r*10**9),10**9)
        tab=hp.cv.Curved(self.small,0)
        need(self.m.jobs[0].target.tobytes()==self.m.jobs[1].target.tobytes())
        note=dict(k=str(k),compensation=hp.es.prices(tab,tab.terms(h,k)))
        proof=hp.fc.verify(tab,self.full,h,note)
        return dict(proof=proof,note=note)

    def ask(self,h):
        a=self.a
        j=a.full
        item=dict(key=pack.change(j,h))
        self.candidates.append(item)
        def stop(s):
            item['reason']=s
            return dict(outcome=s),None
        if a.m.violations(h):
            return stop('angle')
        moved=j.xyz.copy()
        moved[:,2]=ls.io.endpoint(j,h)
        c,r=ls.interval(j,a.ans)
        field=ball.lamp_search.Trial(j.xyz,moved,c,j.patch,r)
        ray=field.seek(3,seed=32,extra=9)
        a.gallery[tuple(ray['point'])]=True
        item.update(sample=ray['value'],point=ray['point'])
        a.v.probes(h,None)
        gain=a.v.stressed.statistics(h)['improved_mm']
        item['stress_gain']=gain
        if ray['value']<2.e-7 or gain<=.021:
            return stop('sample')
        note=self.energy(h)
        item['energy_lower']=note['proof']['integer']
        if not note['proof']['verified']:
            return stop('energy')
        checks=a.m.check(h)
        if not checks['monotone']or not checks['feasible_normals']:
            return stop('angular')
        other=ex.ag.state(a.m.jobs,h)
        if not other.get('verified'):
            return stop('physical')
        visible=ball.ri.ur.approval(a.m,h,a.view)
        if not visible['ok']:
            return stop('reference_view')
        try:
            cover=vr.coverage(j,a.ans,h,3)
        except ValueError as err:
            item['open']=str(err)[:160]
            return stop('incomplete_cover')
        return dict(outcome='covered'),dict(cover=cover,balance=note,angular=checks,
                    visible=visible,nominal=other['minimum_gain_mm'],key=item['key'])


def inside(j,s,view,w,y,offset=.5e-6,steps=20):
    a=ball.Bundle(j,s,view)
    guard=Require(a)
    a.recheck.reason=guard.ask
    result=a.solve(y,[q['point']for q in w['images']],steps=steps,offset=offset)
    return dict(solve=a.logs,attempts=guard.candidates,result=result,offset=offset,
                status='constructed' if result else 'open')


def requests(kind):
    if kind=='swap':
        scan=ls.io.unbox(HERE/'swaps.json.gz',SWAPS)
        one=[(int(i),None,q)for i,q in scan['outcomes'].items()if q['status']=='open']
        # Use just the response from the fresh owner read for 849, plus
        # the old packet (with the discarded address removed).
        from verify_exposures import W
        copy=ls.io.unbox(HERE/'swap.json.gz',W)['cases']['swap']
        ans=dict(zip(copy['ids'],copy['observations']['values'],strict=True))
        return one,ans[849]
    need(kind=='reply')
    pack0=ls.io.unbox(HERE/'light_codes.json.gz',CODES)
    return [(q['i'],q['x'],q)for q in pack0['outcomes']if q['status']=='open'],None


def study(root,dep,kind,sub):
    ensure_isolated()
    need(Path(sub).name==sub and sub.startswith('interior_'))
    start=time.perf_counter()
    out=root/sub
    out.mkdir()
    seen=set()
    def audit(event,args):
        if event=='open'and isinstance(args[0],str)and args[0].endswith('.json.gz'):
            seen.add(Path(args[0]).name)
    sys.addaudithook(audit)
    j,a,_,_,_=br.inputs()
    todo,extra=requests(kind)
    methods=sources_lock([HERE/u for u in ('lighting_balance.py','lamp_interior.py',
              'lamp_search.py','curved_budget.py','audit_lamp.py','finite_cells.py')])
    order=save(out/'TASK.json',dict(methods=methods,kind=kind,cells=[[i,x]for i,x,_ in todo],
                    labels_known=True,purpose='post-hoc',extra=extra))
    view=None
    ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    view=ex.post.live(root,CASE)
    cones.runtime(dep)
    records=[]
    for i,x,r in todo:
        t=time.perf_counter()
        if kind=='swap':
            s={v:t for v,t in a.items()if v!=i}
            s[849]=extra
            _,seq,_=ex.propose(j,s,steps=7)
            _,w,y=seq[-1]
        else:
            s=a|{i:x}
            w,y=r['witness'],np.array(r['relaxation'])
        if (i,x)==(849,-1002):
            note=ex.exterior(j,s,w,40000,8500,9)
            need(note['upper_pm']<=ex.THRESHOLD)
            row=dict(status='excluded',bound=note)
        else:
            row=inside(j,s,view,w,y)
        records.append(save(out/(str(i)+'_'+str(x)+'.json'),dict(row,i=i,x=x,seconds=time.perf_counter()-t)))
        print(i,x,row['status'],round(time.perf_counter()-t,2),flush=True)
    need(seen=={'later.json.gz',ls.W[0],'light_positions.json.gz','beam.json.gz'}|
              ({'light_codes.json.gz'}if kind=='reply'else{'swaps.json.gz','swap.json.gz'}))
    verify_sources(methods)
    stamp=save(out/'FINISH.json',dict(plan=order,records=records,reads=sorted(seen),elapsed_s=time.perf_counter()-start))
    f=out/('interior_'+kind+'.json.gz')
    pack.export(f,dict(units='metres',schema=1,source=stamp['sha256'],prior=SWAPS if kind=='swap'else CODES,
              kind=kind,details=[loaded(p)for p in records]))
    return pin(f)


if __name__=='__main__':
    print(study(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3],sys.argv[4]))
