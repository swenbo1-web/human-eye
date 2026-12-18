"""Extract local pressure scores, preserving dual and solver trace separately."""
from pathlib import Path
import time,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,sources_lock,verify_sources,loaded,save,need
import uncertainty_run as study
import price_design as pd
import pack
import cones


def run(root,dep,name):
    need(name.startswith("price_")and Path(name).name==name)
    dest=root/name
    dest.mkdir()
    cones.runtime(dep)
    cases=list(study.inputs())
    methods=sources_lock([HERE/'PRICE.md']+list(HERE.glob('*.py')))
    note=save(dest/'LOCK.json',dict(method=methods,steps=25,tol=1.e-6,when=time.time_ns(),
        cases=[k for k,jobs,y in cases],posthoc=True))
    rows={}
    t=time.perf_counter()
    for k,jobs,key in cases:
        result=pd.Mix(jobs).run(25,1.e-6)
        rows[k]=save(dest/(k+'.json'),result)
        print(k,result['proof']['minimum'],len(result['priority']),round(time.perf_counter()-t,1),flush=True)
    verify_sources(methods)
    summary=save(dest/'RESULTS.json',dict(plan=note,rows=rows,time_s=time.perf_counter()-t))
    pack.export(dest/'prices.json.gz',dict(schema=1,units='metres',source=summary['sha256'],
       cases={k:loaded(v)for k,v in rows.items()}))
    return summary


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
