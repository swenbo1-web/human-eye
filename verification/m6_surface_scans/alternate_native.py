"""Two newly eligible W strokes. Original order, separate additional witness."""
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,loaded,pin,save,need,sources_lock,verify_sources,ensure_isolated
import later_native as ln


def run(root,digest,sub):
    need(sub.startswith('native_')and Path(sub).name==sub)
    path=root/'prospect'/sub
    audit=pin(root/'ALTERNATE_RECHECK.json')
    need(audit['sha256']==digest)
    rep=loaded(audit)
    io=ln.vp.ec.io
    chart=io.unbox(HERE/'later.json.gz',rep['chart'])
    d=io.unbox(HERE/'later_evidence.json.gz',rep['original'])
    w=io.unbox(HERE/'alternate_evidence.json.gz',rep['new_measurements'])
    record=pin(root/'prospect/response_prospect/SEALED.json')
    need(record==dict(d['protected'],path=record['path']))
    actual=loaded(loaded(record)['issued'])['cases']
    order=[k for k in chart['ordered']if k in rep['cases']and rep['cases'][k]['solved']]
    need(len(order)==2)
    scoped=dict(source=d['source'],measurements=w['measurements'],
                histories={k:{'W':w['histories'][k]}for k in order})
    path.mkdir()
    files=sources_lock([HERE/(f+'.py')for f in ('alternate_native','native_probe','later_native',
                  'museum_photo','alternate_verify','verify_prospect','later_verify','bench','lab',
                  'response_host','prospect_protocol')]+[HERE/'alternate_evidence.json.gz'])
    lock=save(path/'LOCK.json',dict(audit=audit,first=order[0],additional=order[1:],
                                    source=record,methods=files,at_ns=time.time_ns()))
    results={}
    for k in order:
        dest=path/k
        dest.mkdir()
        results[k]=ln.store(root,dest,k,'W',chart,scoped,rep['cases'][k],actual[k],lock)
    verify_sources(files)
    return save(path/'SUMMARY.json',dict(lock=lock,results=results,first=order[0]))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),*sys.argv[2:]))
