"""An angular corner missed by an earlier search, and an attempted repair."""
from pathlib import Path
import sys,os,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,pin,loaded,read,ensure_isolated,sources_lock,verify_sources
import slope_plan as plan
import box_margin as mb
import lamp_challenge as challenge
import terminator as tm
import numpy as np

ep=plan.ep
ui=ep.ui
ls=ui.ls
io=ls.io


def known():
    j,a,rows=plan.remaining()
    slot=rows[5]
    raw=io.unbox(HERE/'exchange_more.json.gz',plan.MORE)
    first=raw['rows'][5]['attempts'][0]['attempts'][-1]
    need(first['reason']=='incomplete_cover' and first['stress_gain']>.021 and first['sample']>0)
    return j,ep.switch(a,slot),slot,first


def attack(j,s,key,field,direction):
    signs=dict(direction['samples'])
    c,r=ls.interval(j,s)
    on=j.xyz.copy()
    on[:,2]=io.endpoint(j,key)
    proof=dict(point=direction['point'],flags=[signs.get(x,0)for x in field.nodes])
    return proof,challenge.inspect(j.xyz,on,c,j.patch,s,3,proof,False)


class Redo(ui.Require):
    def ask(self,h):
        a=self.a
        item=dict(key=ui.pack.change(a.full,h))
        self.candidates.append(item)
        def stop(reason):
            item['reason']=reason
            return dict(outcome=reason),None
        if a.m.violations(h):
            return stop('angle')
        field=tm.rays(a.full,a.ans,h)
        rays=tm.separate(field,list(a.gallery))
        val,rays0=rays[0]
        for _,d in rays[:3]:
            a.gallery[tuple(d['point'])]=True
        item['discovered']=val
        a.v.probes(h,None)
        item['gain']=a.v.stressed.statistics(h)['improved_mm']
        if val<=0:
            item['challenge']=attack(a.full,a.ans,h,field,rays0)
            return stop('worse')
        if val<1.e-7 or item['gain']<=.021:
            return stop('provisional')
        note=self.energy(h)
        if not note['proof']['verified']:
            return stop('energy')
        checks=a.m.check(h)
        if not (checks['monotone']and checks['feasible_normals']):
            return stop('angular')
        state=ui.ex.ag.state(a.m.jobs,h)
        if not state.get('verified'):
            return stop('physical')
        visible=ui.ball.ri.ur.approval(a.m,h,a.view)
        if not visible['ok']:
            return stop('visibility')
        try:
            probe=mb.prove(a.full,a.ans,h)
        except ValueError as err:
            item['exception']=str(err)
            return stop('cover')
        return dict(outcome='confirmed'),dict(key=item['key'],balance=note,angular=checks,
                      cover=probe,nominal=state['minimum_gain_mm'],visible=visible)


def work(root,dep,sub):
    j,s,b,initial=known()
    need(sub.parent==root and sub.name.startswith('twilight_'))
    sub.mkdir()
    start=time.perf_counter()
    ui.cones.runtime(dep)
    ui.ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    view=ui.ex.post.live(root,ui.CASE)
    methods=sources_lock([HERE/n for n in ('terminator.py','twilight.py','box_margin.py')])
    y=io.key(j.xyz,initial['key'])
    field=tm.rays(j,s,y)
    loss,direction=tm.separate(field)[0]
    need(loss<0)
    negative,bound=attack(j,s,y,field,direction)
    pt=save(sub/'REFUTATION.json',dict(negative=negative,bound=bound))
    print(bound,flush=True)
    output=[]
    for offset in (.3e-6,0.,-.4e-6):
        step=ui.ball.Bundle(j,s,view)
        seek=Redo(step)
        step.recheck.reason=seek.ask
        extra=[direction['point'],initial['point'],*b['light']]
        for q in output:
            extra.extend(e['challenge'][0]['point']for e in loaded(q)['trials']if 'challenge'in e)
        outcome=step.solve(ui.ball.ba.displacement(j,y)[j.free],extra,steps=13,offset=offset)
        output.append(save(sub/f'ROUND_{len(output)}.json',
            dict(trials=seek.candidates,result=outcome,iterations=step.logs,offset=offset)))
        print(len(output),len(seek.candidates),bool(outcome),step.logs[-1]['objective'],flush=True)
        if outcome:
            break
    verify_sources(methods)
    log=save(sub/'END.json',dict(attack=pt,paths=output,seconds=time.perf_counter()-start,methods=methods))
    f=sub/'twilight.json.gz'
    ui.pack.export(f,dict(source=log['sha256'],prior=plan.MORE,attack=loaded(pt),positive=outcome))
    print(pin(f))


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    work(q,Path(sys.argv[2]).resolve(),(q/sys.argv[3]).resolve())
