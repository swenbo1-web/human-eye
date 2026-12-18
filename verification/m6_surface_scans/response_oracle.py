"""Diagnostic upper-information control. Never supplies data to the six-reading planner."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,pin,need,read,ensure_isolated,sources_lock,verify_sources
import response_trial as rt
import response_score as rs
import pack

HASH='b74c8956a71919338746cb08ca1ec3cb845d32085bff7d3f61ccf207ac993e0f'


def run(root,dep,folder):
    need(Path(folder).name==folder and folder.startswith('oracle_'))
    out=root/folder
    out.mkdir()
    rt.cones.runtime(dep)
    rt.intake.install(read(root/'runtime/DEPLOY.json'))
    current=rt.u.snapshot(root,rt.TAG)
    src=rt.io.unbox(HERE/'responses.json.gz',HASH)
    methods=sources_lock([HERE/'RESPONSES.md']+list(HERE.glob('*.py')))
    lock=save(out/'LOCK.json',dict(posthoc=True,methods=methods,input=HASH,time_ns=time.time_ns()))
    jobs,_=rt.baseline()
    records={}
    for name,row in src['cases'].items():
        pair=rs.realized(jobs,row['truth'])
        whole=rt.cb.Band(pair,sorted(set(pair[0].patch.ravel().tolist())))
        t=time.perf_counter()
        d=rt.br.attempt(whole,current,512)
        d['seconds']=time.perf_counter()-t
        print(name,d['status'],d.get('nominal'),flush=True)
        records[name]=d
        save(out/(name+'.json'),d)
    verify_sources(methods)
    pack.export(out/'oracle.json.gz',dict(schema=1,units='metres',source=lock['sha256'],cases=records))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
