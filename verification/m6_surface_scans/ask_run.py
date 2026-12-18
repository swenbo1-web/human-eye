"""Compare the positions suggested by the fractional allocation with matched counts."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,sources_lock,verify_sources,loaded,save,read,need
import uncertainty_run as study
import band_run
import certified_band as cb
import proof_io as io
import cones
import intake
import pack


def positions(jobs,record):
    j=jobs[0]
    all_ids=sorted(set(j.tri[j.actual_faces].ravel().tolist()))
    distance={i:sum(x*x for x in j.mm[i,:2])for i in all_ids}
    level={i:min(a.demand[i]for a in jobs)for i in all_ids}
    weights={int(i):float(x)for i,x in record['priority'].items()}
    need(set(weights)<=set(all_ids))
    size=max(len(weights),record['proof']['minimum'])
    p=sorted(all_ids,key=lambda i:(-weights.get(i,0.),i))
    c=sorted(all_ids,key=lambda i:(distance[i],i))
    d=sorted(all_ids,key=lambda i:(-level[i],distance[i],i))
    need(0<size<=len(all_ids))
    return {name:track[:size]for name,track in zip("PCD",[p,c,d])}


def run(root,dep,name):
    need(name.startswith('ask_')and Path(name).name==name)
    dest=root/name
    dest.mkdir()
    prices=io.unbox(HERE/'prices.json.gz',PRICES)['cases']
    methods=sources_lock([HERE/'ASK.md']+list(HERE.glob("*.py")))
    plan=save(dest/'LOCK.json',dict(method=methods,time_ns=time.time_ns(),original=PRICES,post_hoc=True))
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    start=time.perf_counter()
    rows={}
    for k,jobs,init in study.inputs():
        sets=positions(jobs,prices[k])
        view=study.snapshot(root,k)
        result={}
        for label,ids in sets.items():
            t=time.perf_counter()
            m=cb.Band(jobs,ids)
            trial=band_run.attempt(m,view)
            result[label]=dict(pins=ids,seconds=time.perf_counter()-t,**trial)
        rows[k]=save(dest/(k+'.json'),result)
        print(k,len(sets['P']),''.join(d['status'][0]for d in result.values()),round(time.perf_counter()-start,2),flush=True)
    verify_sources(methods)
    entry=save(dest/'RESULTS.json',dict(plan=plan,rows=rows,elapsed_s=time.perf_counter()-start))
    pack.export(dest/'ask.json.gz',dict(schema=1,units='metres',source=entry['sha256'],
        cases={k:loaded(v)for k,v in rows.items()}))
    return entry


PRICES='5efb90cb30fe3d5b643317c41af86ede55b5396067ecf6dc608a6e30ffd3ddea'


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
