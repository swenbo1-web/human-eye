"""Post-disclosure check on the two optimistic on-line exceptions.

The reference parameter on every scored triangle may be perturbed within
a box, provided both references retain their exact nominal full horizontal
trace. No reader, solver or Blender installation is needed for verification.
"""
from pathlib import Path
from fractions import Fraction as F
import sys
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,ensure_isolated,pin,read,loaded,save,sources_lock,verify_sources
from line_space import Trace,components
import certified_band as cb
import uncertainty_close as ext
import uncertainty_run as study
import transition_search as tr
import proof_io as io
import cones
import pack

CENTER='97af4356308318d62e30b1dcb27a5f42e1ac805e4fec7059be560ffd2e590dc5'


def source():
    return io.unbox(HERE/'line.json.gz',CENTER)['cases']


def pending():
    original=source()
    return [(k,jobs,original[k])for k,jobs,v in study.inputs() if original[k]['center']['status']!='excluded']


def challenge(m,field,arm):
    # Keep every vertex on *or incident to* a crossing fixed. This one
    # adversarial field is feasible even if more than a continuous trace is known.
    old=m.jobs[arm]
    z=io.key(old.xyz,field)
    a=old.mm[old.tri,1]
    mask=(a.min(axis=1)<=0)&(a.max(axis=1)>=0)
    need(np.array_equal(z[old.tri[mask]],old.target[:,2][old.tri[mask]]))
    n,record=ext.challenge(m.jobs,m.width,arm,field)
    m.jobs=n.jobs
    return record


def price(m):
    q=tr.outer(m,2048,cb.Strict(m))['price']
    return dict(price=q,upper=cb.dual(m,q))


def corners(jobs,d):
    j=jobs[0]
    verts={i for p in d['stations']['readings'] for i in j.tri[p['face']].tolist()}
    return cb.Band(jobs,verts&set(np.unique(j.patch).tolist()))


def run(root,dep,which):
    need(Path(which).name==which and which.startswith('line_slope'))
    cones.runtime(dep)
    todo=pending()
    need(len(todo)==2)
    dest=root/which
    dest.mkdir()
    methods=sources_lock([HERE/'BAND.md',HERE/'line_space.py',HERE/'trace_check.py',HERE/'certified_band.py'])
    lock=save(dest/'LOCK.json',dict(stage='post hoc, two center exceptions only. No new measurements.',
        started_ns=time.time_ns(),evidence=CENTER,methods=methods))
    results={}
    for name,jobs,center in todo:
        five=price(corners(jobs,center))
        m=Trace(jobs)
        first=price(m)
        rec=dict(five=five,continuous=first)
        need(five['upper']['upper_mm']<=.021)
        if first['upper']['upper_mm']>.021:
            trial,y=tr.inner(m,cb.Strict(m).start,512,cb.Strict(m))
            need(y is not None)
            j=jobs[0]
            proposal=ext.adverse_seed(j,y,m.width)
            z=io.key(j.xyz,proposal)
            on=list(components(j))
            z[on]=j.target[on,2]
            field=pack.change(j,z)
            info=challenge(m,field,0)
            second=price(m)
            need(second['upper']['upper_mm']<=.021)
            rec['refined']=dict(**second,field=field,observed=info,side=0,
                diagnostic=pack.change(j,y),diagnostic_only=True,
                nominal_mm=io.independent(j,y)['gain'],actual_mm=io.independent(m.jobs[0],y)['gain'])
        print(name,rec['five']['upper'],first['upper'],rec.get('refined',{}).get('upper'),flush=True)
        results[name]=rec
    verify_sources(methods)
    message=save(dest/'RESULTS.json',dict(lock=lock,sites=results))
    pack.export(dest/'slopes.json.gz',dict(schema=1,units='metres',source=message['sha256'],cases=results))
    return message


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
