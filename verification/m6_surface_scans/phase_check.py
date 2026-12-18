"""Find necessary conditions on local translations under stored coordinates."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import mesh_grid as mg
import dyadic_support as ds
import numpy as np
from paths import pin,save,need,verify_sources,sources_lock,HERE,ensure_isolated
import pack
import several as ms

DENSITY='230d5a585824eb29f0215fb309e6a9a304878c7e9beec3ca9fe4045721d6a5a8'


def trace(row,scene):
    name,_,j,*_=row
    reg=mg.registered(row,'local2')
    T,parent,P,ex,init,cap=reg
    need(mg.token(P,T,parent)==scene['registry'])
    flat=ds.records(row,reg)
    V=ds.components(T,flat)
    z=init[0][:,2]
    patterns=[]
    for b in V:
        seq=np.array(b)
        lengths=[ds.unit(abs(ex[1][i,2]-ex[0][i,2]))for i in b]
        shift,usable,tried,n=ds.endpoint(list(map(ds.unit,z[seq])),min(lengths),j.sign)
        roots=[x for x in b if x<j.n]
        patterns.append(dict(vertices=b,roots=roots,prior=min(lengths),largest=shift,
                 minor=max(lengths),direct_key=usable,touched=tried,bins=n))
    return dict(flat={str(k):v for k,v in flat.items()},groups=patterns)


def run(root,sub):
    out=root/sub
    need(out.resolve().parent==root)
    out.mkdir()
    need(pin(HERE/'FLAT.md')['sha256']=='3b9524708e7efb29315cafbaac72dd901186bd6c6afd9cae36bf71447f55d099')
    t0=time.perf_counter()
    book=ms.io.unbox(HERE/'density.json.gz',DENSITY)
    lock=sources_lock([HERE/k for k in ['dyadic_support.py','phase_check.py','FLAT.md','mesh_grid.py']])
    save(out/'PRIOR.json',lock)
    result={}
    for row in ms.cases():
        name=row[0]
        rec=trace(row,book['cases'][name]['local2'])
        result[name]=rec
        for v in rec['groups']:
            print(name,len(v['roots']),len(v['vertices']),round(v['prior']*1000/ds.DEN,9),
                     round(v['largest']*1000/ds.DEN,9),v['direct_key'],v['touched'],flush=True)
    verify_sources(lock)
    pack.export(out/'translation.json.gz',dict(schema=1,units='metres',scale=ds.DEN,
                   density=DENSITY,source=lock,cases=result,seconds=time.perf_counter()-t0))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
