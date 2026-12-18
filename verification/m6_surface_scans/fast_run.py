"""Record a zero-query screen on nominal inputs, without any trial readings."""
from pathlib import Path
from collections import Counter
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,pin,verify,loaded,save,ensure_isolated,verify_sources
import screen_gate as gate
import prospect_protocol as pc
import pack
from paths import sources_lock


def screen(path,sha,dep,where):
    src=pin(path)
    need(src['sha256']==sha)
    a=pc.io.unbox(verify(src),sha)
    pc.ps.rt.cones.runtime(dep)
    where.mkdir()
    lock=save(where/'LOCK.json',dict(chart=src,time_ns=time.time_ns(),
         frozen=sources_lock(list(HERE.glob('*.py'))+[HERE/'LATER.md'])))
    records={}
    context={}
    for k in a['ordered']:
        j=pc.job(a,k)
        nodes=pc.window(j)
        need(nodes==gate.region(j))
        context[k]=j,nodes
    begin=time.perf_counter()
    for k,(j,nodes)in context.items():
        v=gate.screen(j,nodes)
        t=time.perf_counter()
        if v['receipt']is not None:
            q=gate.replay(j,nodes,v['receipt'])
            need(q==pack.subset(v,'outcome','bound_pm')and q['outcome']==gate.SKIP)
        else:
            need(v['outcome']==gate.DEFER)
        records[k]=dict(v,replay_s=time.perf_counter()-t,nodes=nodes)
    elapsed=time.perf_counter()-begin
    stopped=[k for k,v in records.items()if v['outcome']==gate.SKIP]
    counts=Counter(v['outcome'] for v in records.values())
    verify_sources(loaded(lock)['frozen'])
    pack.export(where/'fast.json.gz',dict(chart=sha,order=a['ordered'],records=records,
                methods=lock['sha256'],screen_and_replay_s=elapsed,stopped=stopped))
    print('cases',len(records),counts,'seconds',elapsed,'stops',stopped,flush=True)
    return save(where/'DECIDED.json',dict(method=lock,pack=pin(where/'fast.json.gz'),
                disposition=stopped,seconds=elapsed,time_ns=time.time_ns()))


if __name__=='__main__':
    ensure_isolated()
    path,sha,dep,dst=sys.argv[1:]
    print(screen(Path(path),sha,Path(dep).resolve(strict=True),Path(dst)))
