"""Resolve the nine pre-existing area gaps. No new scenes."""
from pathlib import Path
from fractions import Fraction as F
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,ensure_isolated,save,sources_lock,verify_sources,loaded
import pin_search as ps
import energy_questions as eq
import certified_band as cb
import curved_budget as cv
import cones
import pack
import energy_support as es
import surface_error as se


def exclude(t,policy,budget):
    cells=t.family(policy)
    todo=[t.sectors(cells)]
    segments=[]
    while todo:
        lo,hi=todo.pop()
        q=ps.optimize(t,t.upper(cells,lo,hi),budget)
        if q['upper']<=0:
            segments.append(dict(lo=lo,hi=hi,upper=q['upper'],price=q['price']))
        else:
            mid=(lo+hi)//2
            need(lo<mid<hi and len(todo)+len(segments)<128)
            todo.extend([(mid,hi),(lo,mid)])
    return segments


def finish(t):
    adverse=ps.signs(t)
    cells=t.family(adverse)
    target,idx,r,old=ps.roots(t,adverse)
    pins=r['sel']
    for _ in range(3):
        gain,rms=eq.strength(t,adverse,pins)
        h=round(rms*eq.GRID)
        proposal=ps.optimize(t,t.upper(cells,h,h),target)
        pins=proposal['sel']
    need(len(pins)==target and all(set(pins).intersection(e)for e in t.edges))
    m=cb.Band(t.jobs,pins)
    check=m.check(t.key)
    need(check['feasible_normals'] and check['monotone'])
    trial=ps.signs(t,pins,adverse)
    margin,rms=eq.strength(t,trial,pins)
    one=cv.certify(m,t.key,t.side,rms)
    two=es.certify(se.Budget(m,1-t.side),t.key)
    need(one['proof']['verified']and two['proof']['verified'])
    lower=exclude(t,adverse,target-1)
    return dict(count=target,side=t.side,queries=pins,adversary=adverse,
                impossible=lower,guard=check,tight=one,other=two)


def run(root,dep,name):
    need(name.startswith('pin_')and Path(name).name==name)
    dest=root/name
    dest.mkdir()
    methods=sources_lock([HERE/'SPARSE_AREA.md']+list(HERE.glob('*.py')))
    plan=save(dest/'LOCK.json',dict(method=methods,time_ns=time.time_ns(),original=ps.ORIGINAL))
    cones.runtime(dep)
    rows={}
    start=time.perf_counter()
    for k,l,d,t in ps.records():
        tag=k+'_'+l
        receipt=finish(t)
        print(tag,d['minimum'],receipt['count'],len(receipt['impossible']),flush=True)
        rows[tag]=save(dest/(tag+'.json'),receipt)
    need(len(rows)==9)
    verify_sources(methods)
    ix=save(dest/'RESULTS.json',dict(plan=plan,rows=rows,duration_s=time.perf_counter()-start))
    pack.export(dest/'pins.json.gz',dict(schema=1,units='metres',source=ix['sha256'],
        cases={k:loaded(v)for k,v in rows.items()}))
    return ix


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
