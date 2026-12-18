"""Candidate discovery, independent of subsequent certification."""
import sys,time,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shadow_fit as sf
from paths import need,save,HERE,ensure_isolated,sources_lock,verify_sources


def execute(q,d,which,steps):
    need(d.parent==q and d.name.startswith('envelope_'))
    d.mkdir()
    sources=sources_lock([HERE/'shadow_fit.py',HERE/'shadow_try.py'])
    save(d/'START.json',dict(sources=sources,which=which,steps=steps))
    t=time.perf_counter()
    sf.engines(q/'convex_tools')
    data=sf.prep()
    def report(it,v,err,stats):
        import numpy as np
        vals={f'key{k}':a for k,a in v['support'].items()}
        for k in ('scale','coefficients','regular','shift','active','gram','branch'):
            vals[k]=np.asarray(v[k])
        fn=d/f'raw_{it}.npz'
        need(not fn.exists())
        np.savez_compressed(fn,**vals)
    point=sf.execute(data,sf.GROUPS[which],steps,report)
    verify_sources(sources)
    save(d/'END.json',dict(wall_s=time.perf_counter()-t,scale=float(point['scale']),status=point['status']))


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    execute(q,q/sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
