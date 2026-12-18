"""Compare full, sparse and energy-augmented evidence at nonzero residual width."""
from pathlib import Path
from fractions import Fraction as F
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,read,save,pin,loaded,need,sources_lock,verify_sources,ensure_isolated
import finite_reading as fr
import uncertainty_run as study
import proof_io as io
import area_information as ai
import sparse_support as sp
import observed_run as obs
import pack,cones,intake

OBS='1108f8a5e4cd176a2a9a130753141ff7ea0ef87e4d0e6217d57d929235212f7c'


def original():
    return io.unbox(HERE/'observed.json.gz',OBS)['cases']


def all_answers():
    plans=original()
    for k,jobs,full,seed in ai.actions():
        row=plans[k]['tests']['own']
        yield k,jobs,full,io.key(jobs[0].xyz,row['key'])


def audit(jobs,y,current):
    edges=ai.local(jobs,y)
    limits,n=sp.optimal(edges)
    m=fr.reading(jobs,limits,obs.R)
    first=study.record(m,y)
    need(first['affected']['feasible_normals']and first['affected']['monotone'])
    vis=study.approval(m,y,current)
    need(vis['ok'])
    item=dict(cuts=list(map(list,edges)),local=limits,calls=n,read=first,visibility=vis)
    if not first['proved']:
        plan=ai.suggest(jobs,y,[s['support']['k']for s in first['energy']],edges)
        check=study.record(fr.reading(jobs,plan['proposed'],obs.R),y)
        need(check['proved'])
        item.update(extended=plan,verified=check)
    return item


def run(root,dep,name):
    need(Path(name).name==name and name.startswith('area_'))
    dest=root/name
    dest.mkdir()
    methods=sources_lock([HERE/'AREA_INFORMATION.md']+list(HERE.glob('*.py')))
    plan=save(dest/'LOCK.json',dict(method=methods,original=OBS,time_ns=time.time_ns(),posthoc=True,
       status='Post hoc conversion of eight observed evidence controls, including four area proposals.'))
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    paths={}
    for k,jobs,full,new in all_answers():
        current=study.snapshot(root,k)
        notes=[audit(jobs,y,current)for y in (full,new)]
        print(k,[(len(row['local']),len(row.get('extended',{}).get('proposed',[])))for row in notes],flush=True)
        paths[k]=save(dest/(k+'.json'),dict(full=notes[0],new=notes[1]))
    verify_sources(methods)
    entry=save(dest/'RESULTS.json',dict(plan=plan,rows=paths))
    pack.export(dest/'area.json.gz',dict(schema=1,units='metres',source=entry['sha256'],
                  cases={k:loaded(p)for k,p in paths.items()}))
    print(entry)


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
