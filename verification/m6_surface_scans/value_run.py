"""First compare equal point counts. Separately record the entire suggested set."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,pin,loaded,read,ensure_isolated,sources_lock,verify_sources
import area_run as prior
import observed_run as obs
import finite_reading as fr
import uncertainty_run as study
import value_fit as vf
import cones,pack,intake


def locations(jobs,record):
    region=sorted(set(jobs[0].patch.ravel().tolist()))
    weights={int(i):v for i,v in record['priority'].items()}
    need(set(weights)<=set(region))
    order=sorted(region,key=lambda i:(-weights.get(i,0.),i))
    size=max(len(weights),record['proof']['minimum'])
    return order[:size]


def survey(jobs,y,old):
    q=vf.proposals(jobs,y,old)
    problem=vf.Coupled(jobs,q,jobs[0].motion(y)[jobs[0].free])
    return problem.evaluate(30)


def run(root,dep,name,resume=None):
    need(Path(name).name==name and name.startswith('value_'))
    out=root/name
    if resume is None:
        out.mkdir()
        methods=sources_lock([HERE/'VALUE.md']+list(HERE.glob('*.py')))
        lock=save(out/'LOCK.json',dict(method=methods,origin=prior.OBS,
             stamp=time.time_ns(),posthoc=True,order=list(obs.NAMES)))
    else:
        lock=pin(out/'LOCK.json')
        need(lock['sha256']==resume)
        methods=loaded(lock)['method']
        verify_sources(methods)
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    rows={}
    previous=prior.original()
    start=time.perf_counter()
    for k,jobs,v,y in prior.all_answers():
        path=out/(k+'.json')
        if path.exists():
            rows[k]=pin(path)
            continue
        old=previous[k]['tests']['own']
        plan=survey(jobs,y,old)
        proposal=locations(jobs,plan)
        view=study.snapshot(root,k)
        tests={}
        sets={}
        own=list(old['pins'])
        count=len(own)
        for label,ids in [('same',list(dict.fromkeys(proposal+own))[:count]),('all',proposal)]:
            tag=frozenset(ids)
            if tag in sets:
                tests[label]=dict(pins=ids,source=sets[tag])
            else:
                tests[label]=obs.attempt(jobs,view,ids)
                sets[tag]=label
        rows[k]=save(path,dict(plan=plan,tests=tests,comparison=own))
        print(k,plan['proof']['minimum'],[(len(x['pins']),x.get('supplement',{}).get('state',
                    x.get('status','same')))for x in tests.values()],round(time.perf_counter()-start,1),flush=True)
    verify_sources(methods)
    record=save(out/'RESULTS.json',dict(lock=lock,rows=rows,seconds=time.perf_counter()-start))
    pack.export(out/'value.json.gz',dict(schema=1,units='metres',source=record['sha256'],
                cases={k:loaded(v)for k,v in rows.items()}))
    print(record)


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),*sys.argv[3:])
