"""A posterior lower bound by complement sets and explicit coverage."""
from pathlib import Path
from itertools import product,combinations
import time,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,pin,save,read,loaded,sources_lock,verify_sources,ensure_isolated
import reroute as rr
from reroute import ps,va,pack,inf

CASE='P102v-smooth'
GROUPS=[[1823,1918,2020],[1521,1736]]
THREE=[1521,2020,2044]


def catalogue(eligible):
    allowed=set(eligible)
    known=[sorted(allowed-set(c))for c in GROUPS]
    known.extend(sorted(v)for v in product(*GROUPS))
    for n in range(4):
        for p in combinations(THREE,n):
            if list(p)not in known:
                known.append(list(p))
    return known


def start(root,dep,label):
    a,tasks,_=va.inputs()
    j,t,tag=tasks[CASE]
    need(tag=='foreclosed')
    ps.rt.cones.runtime(dep)
    ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    out=root/'prospect'/label
    need(Path(label).name==label and label.startswith('triad_'))
    out.mkdir()
    choices=sorted(va.after.readings(j,t))
    plans=catalogue(choices)
    need(len(choices)==82 and plans[-1]==THREE)
    source=pin(root/'prospect/intake_001/REGISTERED.json')
    need(a['source']==source['sha256'])
    lock=save(out/'LOCK.json',dict(posterior=True,plan=pin(HERE/'TRIAD.md'),source=source,
        code=sources_lock(list(HERE.glob('*.py'))),case=CASE,rows=plans,before_ns=time.time_ns()))
    view=inf.view(root,loaded(source),CASE)
    results=[]
    for n,loc in enumerate(plans):
        data=rr.answer(j,t,loc,view)
        results.append(save(out/(str(n)+'.json'),data))
        print(n,len(loc),data['status'],data['upper']['upper']['upper_mm'],flush=True)
    verify_sources(loaded(lock)['code'])
    raw=save(out/'SCORES.json',dict(lock=lock,results=results,end_ns=time.time_ns()))
    pack.export(out/'triad.json.gz',dict(schema=1,units='metres',case=CASE,nodes=choices,
        origin=va.ARCHIVE,log=raw['sha256'],tests=[loaded(r)for r in results]))


if __name__=='__main__':
    ensure_isolated()
    start(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
