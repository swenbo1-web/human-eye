"""Address-first trials with and without extra height information."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import target_steps as ts
import verify_interior as vi
from verify_interior import it,ms,vc
from paths import save,HERE,need,verify_sources,sources_lock,ensure_isolated
import pack


def qualify(R,p,f,rec):
    data=it.pool(R,f)
    rows=it.candidates()
    counts=0
    valid=[]
    for i,(w,n)in enumerate(rows):
        if not ts.qualify(R,f,w,i,data):
            continue
        counts+=1
        valid.append(i)
    need(counts>=rec['counts'].get('usable',0))
    if valid:
        return dict(available=valid,bits=[])
    bits=[]
    for v in range(3):
        offers=[]
        for side in (-1,1):
            index=next((i for i,(w,n)in enumerate(rows)
                        if ts.qualify(R,f,w,i,data,(v,side))),None)
            offers.append(index)
        bits.append(offers)
    return dict(available=[],bits=bits)


def run(root,label):
    out=root/label
    need(out.resolve().parent==root)
    out.mkdir()
    methods=sources_lock([HERE/q for q in ['COUPLED_HEIGHT.md','target_steps.py','verify_interior.py','coupling_run.py']])
    save(out/'START.json',methods)
    tick=time.perf_counter()
    old=ms.io.unbox(HERE/'interior.json.gz',vi.ID)['cases']
    raw={}
    for row in ms.cases():
        name=row[0]
        if not old[name]:
            continue
        R=it.cr.rs.assemble(row)
        items={}
        for p,f in it.missing(R).items():
            rec=old[name][str(p)]
            result=qualify(R,p,f,rec)
            items[str(p)]=result
            print(name,p,len(result['available']),result['bits'],flush=True)
        save(out/(name+'-table.json'),items)
        raw[name]=items
    verify_sources(methods)
    pack.export(out/'coupled.json.gz',dict(schema=1,units='metres',cases=raw,methods=methods,
                   seconds=time.perf_counter()-tick))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
