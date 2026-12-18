"""Native storage and evaluation checks of the frozen equal-coverage proposals."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import density_native as dn
import match_plates as mt
from verify_match import DATA
from paths import HERE,need,pin,save,read,ensure_isolated,sources_lock,verify_sources


def run(root,sub):
    out=root/sub
    need(out.resolve().parent==root)
    out.mkdir()
    archive=mt.ms.io.unbox(HERE/'reached.json.gz',DATA)
    audit=read(root/'MATCH_RECHECK.json')
    need(audit['source']==DATA and audit['totals']['covered']==2776)
    verify_sources(archive['methods'])
    src=sources_lock([HERE/s for s in ('match_native.py','match_plates.py','density_native.py',
                                        'density_host.py','native_probe.py')])
    contract=save(out/'PLAN.json',dict(data=DATA,results=pin(root/'MATCH_RECHECK.json'),
                                      names=mt.NAMED,sources=src))
    blender=read(root/'runtime/DEPLOY.json')['blender']
    rows={r[0]:r for r in mt.ms.cases()}
    receipt={}
    for name in mt.NAMED:
        rec=archive['cases'][name]
        B,T,p,g,hits=mt.product(rows[name],rec['plan'])
        R=B.R
        control=R.j.protected[R.P].any(1)
        key=R.base.astype('<f4')
        key[:,2]=R.key
        need(mt.mg.token(R.P,T,p,R.base,R.key,R.y,g)==rec['evaluation']['whole']['digest'])
        need(audit['cases'][name]['cover']==hits)
        receipt[name]=dn.submit(blender,out/name,name,name+'-half-area',T,R.P,R.base,key,
                                control,R.y,contract)
        print(name,hits,len(key)-R.j.n,receipt[name]['held'],receipt[name]['loops'],flush=True)
    verify_sources(src)
    print(save(out/'SUMMARY.json',dict(plan=contract,records=receipt)))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
