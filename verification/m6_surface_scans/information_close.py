"""Supplementary proofs. Keep the original exclusions and all incomplete solutions."""
from fractions import Fraction as F
from pathlib import Path
import time,sys,gzip,json
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,pin,loaded,sources_lock,verify_sources,read,ensure_isolated,hashed
import information as inf,extra_range as er
import surface_stress as st
import ribs
import pack
from lattice import GRID
cb=inf.rt.cb
vm=inf.vm

LIMIT='19449b70410a3af255820aa863a9a71377750d9ce7eb989a7b36b294c1f227ba'
MARK=('M140v-smooth','M230v-split')


def previous():
    raw=(HERE/'limits.json.gz').read_bytes()
    need(hashed(raw)==LIMIT)
    d=json.loads(gzip.decompress(raw))
    need(d['measurements']==vm.MEASUREMENTS)
    return d['cases']


def benchmark(jobs,truth,scope):
    if scope=='ideal':
        return cb.Band(truth,sorted(set(truth[0].patch.ravel().tolist())))
    return inf.ranges(jobs,truth,'exact_addresses')[1]


def inner_error_box(jobs,truth):
    """One subset of the full rounded box. Missing or fixed sites exact."""
    ids=er.full(jobs,truth)
    center=inf.read_at(truth,truth,ids)
    all_points=sorted(set(jobs[0].patch.ravel().tolist()))
    ratio=inf.rt.R/cb.EPS
    m=ribs.Measured(center,{i:(i,ratio if i in ids else F(0))for i in all_points})
    seeds=set(m.parallel)-{int(f)for block in m.joins for f in block}
    forced={f:proof for f,(tri,n,table)in m.rows.items()if set(tri)&set(m.initial)
            and (proof:=cb.constant(m,tri))is not None}
    need(set(forced)==seeds)
    m.parallel.update(forced)
    return m


def run(root,dep,label):
    need(Path(label).name==label and label.startswith('limit_close'))
    out=root/'museum'/label
    out.mkdir()
    old=previous()
    assets,data=vm.inputs()
    source=read(root/'museum/response_museum/LOCK.json')
    registry=loaded(source['registration'])
    inf.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    inf.rt.cones.runtime(dep)
    lock=save(out/'LOCK.json',dict(input=LIMIT,methods=sources_lock(list(HERE.glob('*.py'))),
              created=time.time_ns(),earlier=vm.MEASUREMENTS,supplement=True))
    results={}
    for name in MARK:
        jobs,truth=inf.setup(assets,data,name)
        current=inf.view(root,registry,name)
        need(old[name]['whole']['status']=='excluded')
        inner=inner_error_box(jobs,truth)
        v=old[name]['whole']['result']
        cert=cb.dual(inner,v['price'])
        need(cert['upper_mm']<=.021)
        record=dict(included_set=cert)
        for role in ('ideal','exact_addresses'):
            t=time.perf_counter()
            m=benchmark(jobs,truth,role)
            stress=st.reduce(m)
            layout=cb.Strict(m)
            groups=[dict(nodes=r['ids'],max_stored_mm=1000*layout.caps[r['ids'][0]]/GRID)
                      for r in layout.enclosures.values()]
            result=inf.rt.br.attempt(m,current,1024)
            record[role]=dict(stress=stress,groups=groups,proof=result,elapsed_s=time.perf_counter()-t)
            print(name,role,result['status'],result.get('nominal'),result.get('upper',{}).get('upper_mm'),groups)
        results[name]=save(out/(name+'.json'),record)
    verify_sources(loaded(lock)['methods'])
    close=save(out/'RESULTS.json',dict(lock=lock,proofs=results))
    pack.export(out/'stress_field.json.gz',dict(units='metres',schema=1,source=close['sha256'],
           prior=LIMIT,checks={k:loaded(v)for k,v in results.items()}))
    return close


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
