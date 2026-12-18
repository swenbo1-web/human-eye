from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated,sources_lock,verify_sources
import proof_io as io
import sparse_support as sg
import slope_rank as sr
import uncertainty_run as study
import pack


def tasks():
    p=sg.plans()
    for k,jobs,x in study.inputs():
        for a in ('N','R'):
            yield k,a,jobs,x if a=='N'else io.key(jobs[0].xyz,p[k]['R'][0])


def run(root,which):
    need(which.startswith("rank_")and Path(which).name==which)
    dest=root/which
    dest.mkdir()
    methods=sources_lock([HERE/'LINEAR.md']+list(HERE.glob("*.py")))
    stamp=save(dest/'LOCK.json',dict(method=methods,time_ns=time.time_ns()))
    t=time.perf_counter()
    result={}
    for k,letter,jobs,v in tasks():
        d=sr.prove(jobs,v)
        result.setdefault(k,{})[letter]=d
        print(k,letter,d['same_positions'],d['arbitrary_two_readings'],flush=True)
    verify_sources(methods)
    entry=save(dest/'RESULTS.json',dict(plan=stamp,cases=result,seconds=time.perf_counter()-t))
    pack.export(dest/'ranks.json.gz',dict(schema=1,units='metres',source=entry['sha256'],cases=result))
    return entry


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),sys.argv[2]))
