"""Check energy of the smallest vertex sets for the two frozen movement choices."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,loaded,ensure_isolated,sources_lock,verify_sources
import sparse_support as sg
import proof_io as io
import certified_band as cb
import uncertainty_run as study
import pack
import cones


def entry(jobs,key,band):
    j=jobs[0]
    levels,bands=cb.order(j)
    known=cb.cumulative(bands,band)
    need(len(known))
    edges=sg.local(jobs,key)
    pins,nodes=sg.optimal([s for s,_ in edges])
    need(all(not known.isdisjoint(s)and not set(pins).isdisjoint(s) for s,d in edges))
    m=cb.Band(jobs,pins)
    first=study.record(m,key)
    need(first['affected']['feasible_normals']and first['affected']['monotone'])
    return dict(known=len(known),minimum=len(pins),queries=pins,cuts=edges,states=nodes,
                outside=sorted(set(pins)-known),first=first)


def run(root,dep,name):
    need(name.startswith('sparse_')and Path(name).name==name)
    dest=root/name
    dest.mkdir()
    methods=sources_lock([HERE/'SPARSE.md']+list(HERE.glob("*.py")))
    plans=sg.plans()
    plan=save(dest/'LOCK.json',dict(method=methods,time_ns=time.time_ns(),post_hoc=True,sets=sorted(plans)))
    cones.runtime(dep)
    start=time.perf_counter()
    records={}
    for k,jobs,initial in study.inputs():
        output={}
        for arm,(v,rank) in plans[k].items():
            key=io.key(jobs[0].xyz,v) if v else initial
            d=entry(jobs,key,rank)
            output[arm]=d
        records[k]=save(dest/(k+'.json'),output)
        print(k,*[(d['minimum'],d['first']['proved'])for d in output.values()],flush=True)
    verify_sources(methods)
    index=save(dest/'RESULTS.json',dict(rows=records,plan=plan,duration_s=time.perf_counter()-start))
    pack.export(dest/'sparse.json.gz',dict(schema=1,units='metres',source=index['sha256'],
        cases={k:loaded(p)for k,p in records.items()}))
    return index


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
