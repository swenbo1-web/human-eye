"""Independently exhaust the registered addresses and audit the half-height answers."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated
import step_audit as sa
from step_audit import vi,it
from verify_interior import vc,ms,ba,ma
import numpy as np

DIGEST='cb311d40b9a3463d7ddf557af1a63bf542600daeba5c46f4b0dbbcd751317658'


def extended(row,plan,coverage):
    board,T,p,g,n=vi.native_state(row,plan,coverage)
    R=board.R
    audit=ba.safety(board,np.ones(len(R.y),bool),T,p,g)
    area=T[np.isin(p,R.j.support)]
    gain=ba.rms_interval(R.base,R.y,g,area)
    stats=ma.angles(R.base,R.y,g,T,R.y[:,2]!=R.base[:,2])
    need(gain>21*10**9 and not stats['worse'])
    return dict(covered=n,patch=len(area),gain_mm=gain/1.e12,geometry=audit,actual=stats)


def audit_one(R,face,rec):
    data=it.pool(R,face)
    valid=rec['available']
    bits=rec['bits']
    sites=it.candidates()
    if valid:
        need(not bits)
        received=[i for i,(w,n)in enumerate(sites)if sa.verify_one(R,face,w,i,data)]
        need(received==valid,('changed',len(received),len(valid)))
        return valid[0]
    # If none can be certified in the single adverse octant, neither has
    # one per individual adverse half. Test that stronger claim directly.
    adverse=[]
    need(len(bits)==3)
    for i,b in enumerate(bits):
        need(b in [[0,None],[None,0]])
        good=1 if b[0]is None else -1
        cut=[0]*3
        cut[i]=good
        need(sa.verify_one(R,face,sites[0][0],0,data,cut))
        adverse.append(-good)
    for i,(w,n)in enumerate(sites):
        if sa.verify_one(R,face,w,i,data,adverse):
            for j,value in enumerate(adverse):
                cut=[value if t==j else 0 for t in range(3)]
                need(not sa.verify_one(R,face,w,i,data,cut))
    return None


def verify():
    start=time.perf_counter()
    archive=ms.io.unbox(HERE/'coupled.json.gz',DIGEST)
    vc.vr.verified(archive['methods'])
    src=archive['cases']
    original=ms.io.unbox(HERE/'coverage.json.gz',vc.DIGEST)['cases']
    old=ms.io.unbox(HERE/'interior.json.gz',vi.ID)['cases']
    report={}
    checked=passed=separate=0
    for row in ms.cases():
        k=row[0]
        if not old[k]:
            need(k not in src)
            continue
        R=it.cr.rs.assemble(row)
        plan={}
        for p,f in it.missing(R).items():
            key=str(p)
            rec=src[k][key]
            choice=audit_one(R,f,rec)
            checked+=len(it.candidates())
            passed+=len(rec['available'])
            separate+=int(choice is None)
            plan[key]=dict(first=choice)
        result=extended(row,plan,original[k])if any(z['first']is not None for z in plan.values())else None
        report[k]=dict(plan=plan,examined=result)
        print(k,plan,flush=True)
    return dict(checks=checked,usable=passed,remaining=separate,repaired=report,seconds=time.perf_counter()-start,
                coupled=DIGEST)


if __name__=='__main__':
    ensure_isolated()
    r=verify()
    print(r['checks'],r['usable'],r['remaining'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),r))
