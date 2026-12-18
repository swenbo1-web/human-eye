"""Post-hoc rank and motion comparison on exact line-height observations."""
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,read,pin,loaded,save,ensure_isolated,sources_lock,verify_sources
import ribs as rb
import certified_band as cb
import band_run as br
import uncertainty_run as study
import cones
import intake
import pack


def calculate(jobs,source):
    table={}
    for p,more in rb.POLICIES.items():
        t=time.perf_counter()
        w,r=rb.subspace(jobs[0],rb.PRIMARY+more)
        if r['latent']==0:
            pins={i for i in jobs[0].patch.ravel().tolist() if i in w}
            need(all(w[i][1]==0 for i in pins)and len(pins)==r['exact'])
            m=cb.Band(jobs,pins)
        else:
            m=rb.Measured(jobs,w)
        q=br.attempt(m,source)
        table[p]=dict(rank=r,**q,seconds=time.perf_counter()-t)
    return table


def run(root,dep,name):
    need(name.startswith("ribs_")and Path(name).name==name)
    target=root/name
    target.mkdir()
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    cases=list(study.inputs())
    methods=sources_lock([HERE/'LINES.md']+list(HERE.glob("*.py")))
    note=save(target/'LOCK.json',dict(started=time.time_ns(),method=methods,sets=[k for k,j,v in cases],
        ordered=list(rb.POLICIES),assumption='ideal complete PL chart traces, all layers, no deviations',
        additional_hosts=0,development=True))
    t=time.perf_counter()
    rows={}
    old,source=None,None
    for k,jobs,key in cases:
        if k.split('-')[0]!=old:
            old,source=k.split('-')[0],study.snapshot(root,k)
        table=calculate(jobs,source)
        rows[k]=save(target/(k+'.json'),table)
        print(k,''.join(d['status'][0]for d in table.values()),round(time.perf_counter()-t,2),flush=True)
    verify_sources(methods)
    index=save(target/'RESULTS.json',dict(lock=note,rows=rows,duration_s=time.perf_counter()-t))
    pack.export(target/'ribs.json.gz',dict(schema=1,units='metres',source=index['sha256'],
        cases={k:loaded(v)for k,v in rows.items()}))
    return index


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
