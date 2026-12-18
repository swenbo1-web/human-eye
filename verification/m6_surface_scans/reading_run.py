"""Separate admissible error at a selected location from the old pressure range."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,read,loaded,pin,need,sources_lock,verify_sources,ensure_isolated
import finite_reading as fr
import uncertainty_run as study
import band_run as br
import proof_io as io
import pack,cones,intake


def evaluate(jobs,pins,key,view):
    entry=fr.brackets(jobs,pins,key)
    questions={}
    last=False
    for r in fr.RADII:
        now=fr.reading(jobs,pins,r)
        initial=study.record(now,key)
        check=initial['affected']
        need(bool(r*entry['denominator']<=entry['through']*fr.cb.EPS)==bool(
             check['feasible_normals']and check['monotone']))
        if initial.get('proved'):
            need(not last)
            outcome=dict(status='retained')
        elif last:
            outcome=dict(status='subset_of_excluded')
        else:
            outcome=br.attempt(now,view)
            last=outcome['status']=='excluded'
        questions[str(r)]=dict(before=initial,result=outcome)
    return dict(bracket=entry,pins=pins,tests=questions)


def run(root,dep,name,prior=None):
    need(Path(name).name==name and name.startswith('reading_'))
    out=root/name
    cases=list(fr.arms())
    need(len(cases)==25)
    if prior is None:
        out.mkdir()
        methods=sources_lock([HERE/'FINITE.md']+list(HERE.glob('*.py')))
        lock=save(out/'LOCK.json',dict(method=methods,posthoc=True,equal_to_nominal=True,
            original=pin(root/'DESIGN_RECHECK.json'),radii=list(map(str,fr.RADII)),started=time.time_ns()))
    else:
        lock=pin(out/'LOCK.json')
        need(lock['sha256']==prior)
        methods=loaded(lock)['method']
        verify_sources(methods)
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    start=time.perf_counter()
    docs={}
    for k,jobs,pins,key in cases:
        path=out/(k+'.json')
        if not path.exists():
            row=evaluate(jobs,pins,key,study.snapshot(root,k))
            docs[k]=save(path,row)
        else:
            docs[k]=pin(path)
            row=loaded(docs[k])
        print(k,format(row['bracket']['mm'],'.4g'),
              [x['result']['status']for x in row['tests'].values()],round(time.perf_counter()-start,1),flush=True)
    verify_sources(methods)
    record=save(out/'RESULTS.json',dict(lock=lock,rows=docs,seconds=time.perf_counter()-start))
    pack.export(out/'reading.json.gz',dict(schema=1,units='metres',source=record['sha256'],
           cases={k:loaded(p)for k,p in docs.items()}))
    print(record)


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),*sys.argv[3:])
