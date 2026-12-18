"""Post-hoc precision stress test. Use only rechecked snapshots from this research."""
from pathlib import Path
from fractions import Fraction as F
import sys
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,read,save,pin,loaded,sources_lock,verify_sources,ensure_isolated
import surface_error as box
import energy_support as es
import transition_search as tr
import rounding_search as rs
import proof_io as io
import paired_inputs as pi
import stroke_run
import validation_run as va
import intake
import pack
import cones
import agreement as ag


def inputs():
    for name,jobs,d in rs.entries(rs.chart(HERE)):
        if d['agreement']['classification']=='common':
            yield name,jobs,io.key(jobs[0].xyz,d['agreement']['motion'])


def snapshot(root,name):
    label=name.split('-')[0]
    if label.startswith('L'):
        data=read(root/'validation/eval01/DECISIONS.json')
        return va.reopen(loaded(data['sites'][label])['registration']['origin'])[0]
    return pi.current(root,label)


def approval(m,v,current):
    a=m.jobs[0]
    need(np.array_equal(a.xyz,current.world) and np.array_equal(a.tri,current.faces))
    return stroke_run.endpoint(a,current,v)


def record(m,y):
    status=m.check(y)
    row={'affected':status}
    if status["monotone"] and status['feasible_normals']:
        checks=[es.certify(box.Budget(m,i),y)for i in range(2)]
        row['energy']=checks
        row['proved']=all(q['proof']['verified']for q in checks)
    return row


def attempt(m,key,current,earlier=None):
    t=time.perf_counter()
    def final(name,**fields):
        row.update(status=name,seconds=time.perf_counter()-t,**fields)
        return row
    j=m.jobs[0]
    row=dict(width=str(m.width),kind=m.kind)
    before=record(m,key)
    row.update(before=before)
    if before.get('proved'):
        return final('retained')
    if earlier is not None:
        return final('inherits',larger=earlier)
    tray=box.TubeLayout(m)
    row.update(eligible=sorted(tray.eligible),groups=len(tray.family),
               equal_triangles=len(m.parallel),forced_by_sign=tray.start['forced'])
    try:
        res=tr.outer(m,layout=tray)
        row.update(upper=res['upper'],price=res['price'])
    except (ValueError,ArithmeticError) as e:
        row['outer_error']=str(e)
    if row.get('upper',{}).get('upper_mm',1.)<=.021:
        return final("excluded")
    trial,y=tr.inner(m,tray.start,128,layout=tray)
    row['attempts']=len(trial['steps'])
    if y is None:
        return final('unknown',notes=trial['steps'])
    v=trial['state']
    need(v['verified']and not m.violations(y))
    row.update(key=pack.change(j,y),nominal=v['minimum_gain_mm'])
    row['after']=record(m,y)
    if row['after'].get('proved'):
        row['visibility']=approval(m,y,current)
        if row['visibility']['ok']:
            need(row['upper']['upper_mm']>.021 if 'upper'in row else True)
            return final('constructed')
    return final("unknown")


def full(root,which,dep):
    need(which.startswith('uncertainty') and Path(which).name==which)
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    out=root/which
    out.mkdir()
    examples=list(inputs())
    need(len(examples)==32)
    plan=sources_lock(list(HERE.glob('*.py'))+[HERE/'UNCERTAINTY.md'])
    seal=save(out/'LOCK.json',dict(method=plan,prior=[rs.CORE,rs.FIELD],
         started_ns=time.time_ns(),sites=[t for t,j,k in examples],
         arms=box.KINDS,radii=[str(v)for v in box.RADII],edit_authorization=False))
    started=time.perf_counter()
    rows={}
    for name,jobs,v in examples:
        started_row=time.perf_counter()
        record=snapshot(root,name)
        j=jobs[0]
        need(ag.state(jobs,v)['verified'])
        row=dict(initial=box.local_tolerance(jobs,v),seen=approval(box.Tube(jobs,box.RADII[0],'bias'),v,record),arms={})
        need(row['seen']['ok'])
        for k in box.KINDS:
            previous=None
            section=row['arms'][k]={}
            for w in box.RADII:
                m=box.Tube(jobs,w,k)
                try:
                    d=attempt(m,v,record,previous)
                except (ValueError,ArithmeticError)as e:
                    save(out/(name+'.failure.json'),dict(incomplete=row,diagnostic=str(e),radius=str(w),kind=k))
                    raise
                section[str(w)]=d
                if d['status'] in ('retained','constructed'):
                    previous=str(w)
        row['seconds']=time.perf_counter()-started_row
        rows[name]=save(out/(name+'.json'),row)
        print(name,*[[z['status']for z in y.values()]for y in row['arms'].values()],round(row['seconds'],2),flush=True)
    verify_sources(plan)
    store=save(out/'RESULTS.json',dict(lock=seal,elapsed_s=time.perf_counter()-started,items=rows))
    bundle={k:loaded(p)for k,p in rows.items()}
    pack.export(out/'uncertainty.json.gz',dict(schema=1,units='metres',source=store['sha256'],cases=bundle))
    return store


if __name__=='__main__':
    ensure_isolated()
    print(full(Path(sys.argv[1]).resolve(strict=True),sys.argv[2],Path(sys.argv[3]).resolve(strict=True)))
