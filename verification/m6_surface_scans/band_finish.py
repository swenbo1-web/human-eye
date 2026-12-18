"""Post-hoc closure of the eight width brackets that first remained open.

Only test the monotone extreme needed to close each interval. Separate
re-optimization on an allowed adverse target from the verification on
the full original error box.
"""
from fractions import Fraction as F
from pathlib import Path
import sys
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,pin,save,read,sources_lock,verify_sources,ensure_isolated
import proof_io as io
import trace_check
import uncertainty_run as study
import uncertainty_close as ext
import certified_band as cb
import curved_budget
import energy_support as es
import transition_search as tr
import agreement as ag
import pack
import intake
import cones

WIDTHS='8622757ec612a2ae00baa008f14c53d1ecbee19aaf54af7daaf63ce86b66f922'


def data():
    return io.unbox(HERE/'widths.json.gz',WIDTHS)['cases']


def field(m,arm,y):
    j=m.jobs[arm]
    v=io.key(j.xyz,ext.adverse_seed(j,y,m.width))
    ids=list(m.known)
    v[ids]=j.target[ids,2]
    return pack.change(j,v)


def shifted(jobs,known,arm,z):
    old=jobs[arm]
    ids=list(known)
    depth=io.key(old.xyz,z)
    need(np.array_equal(depth[ids],old.target[ids,2]))
    a=cb.Band(jobs,known)
    candidate,info=ext.challenge(jobs,a.width,arm,z)
    # Only scoring functions in the search are replaced. The margin check
    # and the final proof both use the original domain of adverse goals.
    a.jobs=candidate.jobs
    return a,info


def close(name,jobs,old,view):
    # On these already examined brackets the upper or lower end is sufficient.
    constructive=name in ('L102v-split','L211v-smooth')
    arm=1 if name.endswith('-split') else 0
    index=old['low']+1 if constructive else old['high']-1
    j=jobs[0]
    levels,bands=cb.order(j)
    known=cb.cumulative(bands,index)
    reference=old['queries'][str(index)]
    need(reference['status']=='unknown')
    proposal=io.key(j.xyz,reference['key'])
    orig=cb.Band(jobs,known)
    raw=field(orig,arm,proposal)
    m,info=shifted(jobs,known,arm,raw)
    layout=cb.Strict(m)
    record=dict(index=index,side=arm,field=raw,perturbation=info,
              half_mm=levels[index],count=len(known),old=reference['nominal'])
    if not constructive:
        support=tr.outer(m,4096,layout)['price']
        check=cb.dual(m,support)
        need(check["upper_mm"]<=.021)
        return dict(**record,status='excluded',price=support,upper=check)
    diagnostic,y=tr.inner(m,layout.start,4096,layout)
    need(y is not None)
    guard=orig.check(y)
    state=ag.state(jobs,y)
    need(guard['monotone']and guard['feasible_normals'] and state['verified'])
    tight=curved_budget.certify(orig,y,arm,io.independent(m.jobs[arm],y)['after'])
    other=es.certify(separate(orig,1-arm),y)
    need(tight['proof']['verified']and other['proof']['verified'])
    vis=study.approval(orig,y,view)
    need(vis["ok"])
    return dict(**record,status='constructed',key=pack.change(j,y),
       nominal=state['minimum_gain_mm'],proposed=diagnostic['state']['minimum_gain_mm'],
       actual_visibility=vis,guard=guard,curvature=tight,second=other)


def separate(m,side):
    from surface_error import Budget
    return Budget(m,side)


def advance(root,dep,which):
    need(Path(which).name==which and which.startswith("band_finish"))
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    all_items=data()
    out=root/which
    out.mkdir()
    chosen=[(k,j)for k,j,y in study.inputs() if all_items[k]['uncertain']]
    need(len(chosen)==8)
    sources=sources_lock([HERE/'BAND.md']+list(HERE.glob('*.py')))
    lock=save(out/'LOCK.json',dict(methods=sources,sites=[k for k,j in chosen],
             first=WIDTHS,phase="post hoc. Only adjacencies still unsettled.",time_ns=time.time_ns()))
    records={}
    for k,jobs in chosen:
        start=time.perf_counter()
        current=study.snapshot(root,k) if k in ('L102v-split','L211v-smooth')else None
        result=close(k,jobs,all_items[k],current)
        result.update(seconds=time.perf_counter()-start)
        records[k]=result
        print(k,result['status'],result['index'],result['half_mm'],result.get('nominal',result.get('upper')),flush=True)
    verify_sources(sources)
    artifact=save(out/'RESULTS.json',dict(lock=lock,cases=records))
    pack.export(out/'finish.json.gz',dict(schema=1,units='metres',source=artifact['sha256'],cases=records))
    return artifact


if __name__=='__main__':
    ensure_isolated()
    print(advance(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
