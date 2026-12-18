"""First match the prior count, then disclose all positive locations separately."""
from pathlib import Path
from fractions import Fraction as F
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,pin,loaded,read,need,ensure_isolated,sources_lock,verify_sources
import observed_fit as fit
import verify_design as vd
import uncertainty_run as study
import finite_reading as fr
import band_run as br
import reading_close as rc
import ask_run as first
import cones,pack,intake

NAMES=('H12-smooth','H41-split','L102v-smooth','L102v-split',
       'L110v-smooth','L209v-smooth','L211v-smooth','L211v-split')
R=F(1,500)


def base_choices():
    prior,a,b,more=vd.files()
    return {k:x['tests']['F']['pins']for k,x in b.items()}


def options(jobs,old,plan):
    possible=first.positions(jobs,plan)['P']
    ranking=list(dict.fromkeys(possible+old))
    return dict(matched=ranking[:len(old)],own=possible)


def attempt(jobs,current,ids,r=R,sides=512):
    m=fr.reading(jobs,ids,r)
    result=br.attempt(m,current,sides)
    if result['status']=='unknown' and 'energy'in result.get('proof',{}):
        result['supplement']=rc.test(jobs,ids,r,result)
    return dict(pins=ids,**result)


def run(root,dep,name,prior=None):
    need(Path(name).name==name and name.startswith("observe_"))
    dest=root/name
    if prior is None:
        dest.mkdir()
        methods=sources_lock([HERE/'OBSERVE.md']+list(HERE.glob('*.py')))
        lock=save(dest/'LOCK.json',dict(method=methods,order=list(NAMES),smaller=str(R),
            original=pin(root/'READING_RECHECK.json'),full=pin(root/'UNCERTAINTY_RECHECK.json'),
            time_ns=time.time_ns(),posthoc=True))
    else:
        lock=pin(dest/'LOCK.json')
        need(lock['sha256']==prior)
        methods=loaded(lock)['method']
        verify_sources(methods)
    yes=loaded(loaded(lock)['full'])['measurements']
    need(sorted(k for k,t in yes.items()if t['independent'][str(R)]['status']=='constructed')==list(NAMES))
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    previous=base_choices()
    begin=time.perf_counter()
    rows={}
    for k,jobs,v in study.inputs():
        if k not in NAMES:
            continue
        old=previous[k]
        file=dest/(k+'.json')
        if file.exists():
            rows[k]=pin(file)
            continue
        view=study.snapshot(root,k)
        q=fit.Pick(jobs,R).evaluate()
        opts=options(jobs,old,q)
        d={}
        for method,ids in opts.items():
            if method=='own'and set(opts['matched'])==set(ids):
                d[method]=dict(pins=ids,source='matched')
            else:
                d[method]=attempt(jobs,view,ids)
        entry=dict(plan=q,tests=d,old=old)
        rows[k]=save(file,entry)
        print(k,q['proof']['minimum'],[(len(u['pins']),u.get('supplement',{}).get('state',u.get('status','same')))for u in d.values()],
             round(time.perf_counter()-begin,1),flush=True)
    verify_sources(methods)
    note=save(dest/'RESULTS.json',dict(lock=lock,rows=rows,elapsed_s=time.perf_counter()-begin))
    pack.export(dest/'observed.json.gz',dict(schema=1,units='metres',source=note['sha256'],
                cases={k:loaded(t)for k,t in rows.items()}))
    print(note)


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),*sys.argv[3:])
