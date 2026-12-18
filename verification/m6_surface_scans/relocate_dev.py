"""Post-reveal replay of all pre-stopped original P plans."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,read,loaded,pin,save,ensure_isolated,sources_lock,verify_sources
import reroute
from reroute import va,inf,ps,pack
import relocate


def run(root,dep,folder):
    a,jobs,notes=va.inputs()
    gate=va.after.vr
    prior=gate.af.unpack(HERE/'fast.json.gz',gate.FAST)
    ps.rt.cones.runtime(dep)
    ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    name=root/'prospect'/folder
    need(folder.startswith('relocate_') and Path(folder).name==folder)
    name.mkdir()
    reg=pin(root/'prospect/intake_001/REGISTERED.json')
    need(a['source']==reg['sha256'])
    out={}
    lock=save(name/'LOCK.json',dict(previous=gate.FAST,origin=reg,posterior=True,time_ns=time.time_ns(),
               methods=sources_lock(list(HERE.glob('*.py')))))
    for k in prior['stopped']:
        j,t,tag=jobs[k]
        need(tag=='foreclosed')
        rec=relocate.decide(j,prior['records'][k]['receipt'])
        f=save(name/(k+'_PROPOSAL.json'),rec)
        trial=None
        if rec['proposed']is not None:
            v=inf.view(root,loaded(reg),k)
            trial=reroute.answer(j,t,rec['proposed'],v)
        print(k,len(rec['checked']),trial['status']if trial else 'none',round(rec['seconds'],3),flush=True)
        out[k]=save(name/(k+'.json'),dict(sha256=f['sha256'],plan=rec,test=trial))
    verify_sources(loaded(lock)['methods'])
    mark=save(name/'RESULTS.json',dict(lock=lock,cases=out))
    pack.export(name/'relocate.json.gz',dict(schema=1,units='metres',prior=gate.FAST,
           source=mark['sha256'],cases={k:loaded(b)for k,b in out.items()}))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
