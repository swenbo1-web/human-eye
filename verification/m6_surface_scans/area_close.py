"""Post-hoc tightening of the four active-area cases. No extra observations."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,loaded,need,sources_lock,verify_sources,ensure_isolated
import area_run as first
import area_information as ai
import finite_cells as fc
import sparse_finish as sf
import pin_search as ps
import energy_questions as eq
import finite_reading as fr
import surface_error as se
import energy_support as es
import proof_io as io
import cones,pack

AREA='92e47db3536b130ed483d9fa4c6128239ed9a64fd035f1b8a295baaed07cbd72'


def finish(jobs,y,row):
    edges=ai.local(jobs,y)
    arm=min((ev['proof']['margin_mm4'],side)for side,ev in enumerate(row['read']['energy']))[1]
    t=fc.Residual(jobs,y,arm,edges)
    sign=t.minimize(t.fixed)
    cap,_,plan,_=ps.roots(t,sign)
    chosen=plan['sel']
    values=t.family(sign)
    for _ in range(4):
        _,r=eq.strength(t,sign,chosen)
        h=round(r*eq.GRID)
        plan=ps.optimize(t,t.upper(values,h,h),cap)
        chosen=plan['sel']
    need(len(chosen)==cap and all(set(chosen)&set(e)for e in edges))
    _,residual=eq.strength(t,t.minimize(chosen,sign),chosen)
    m=fr.reading(jobs,chosen,ai.obs.R)
    guard=m.check(y)
    need(guard['monotone']and guard['feasible_normals'])
    positive=fc.lower(t,chosen,residual)
    other=es.certify(se.Budget(m,1-arm),y)
    need(positive['proof']['verified'] and other['proof']['verified'])
    negative=sf.exclude(t,sign,cap-1)
    return dict(count=cap,locations=chosen,side=arm,guard=guard,positive=positive,other=other,
                adversary=sign,excluded=negative)


def run(root,dep,name):
    need(Path(name).name==name and name.startswith('area_close'))
    d=root/name
    d.mkdir()
    base=io.unbox(HERE/'area.json.gz',AREA)['cases']
    methods=sources_lock([HERE/'AREA_INFORMATION.md']+list(HERE.glob('*.py')))
    plan=save(d/'LOCK.json',dict(method=methods,prior=AREA,posthoc=True,time_ns=time.time_ns()))
    cones.runtime(dep)
    files={}
    for k,jobs,full,y in first.all_answers():
        r=base[k]['new']
        if 'extended'in r:
            note=finish(jobs,y,r)
            files[k]=save(d/(k+'.json'),note)
            print(k,len(r['local']),len(r['extended']['proposed']),note['count'],len(note['excluded']),flush=True)
    verify_sources(methods)
    summary=save(d/'RESULTS.json',dict(plan=plan,rows=files))
    pack.export(d/'area_close.json.gz',dict(schema=1,units='metres',source=summary['sha256'],
                  cases={k:loaded(p)for k,p in files.items()}))
    print(summary)


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
