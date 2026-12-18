"""Calibrated height intervals and optional source-grid closure on the 28 uncut faces."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
from verify_refinement import verified
import step_audit as sa
import match_proof as mp
from match_plates import it,vi,vc,ms,rb,CONTRACT
from collections import Counter


def first(R,tri,records):
    data=it.pool(R,tri)
    offered=next((i for i,(w,n)in enumerate(it.candidates())if sa.verify_one(R,tri,w,i,data)),None)
    need(offered==records['one'])
    # A pad-safe assertion is independent of the errors on other children.
    # Repeat with direct extremes until the first feasible candidate.
    for i,(w,den)in enumerate(it.candidates()):
        status=it.child(R,tri,w,i,*data)
        if status=='usable':
            need(i==records['pad'])
            break
    else:
        need(records['pad']is None)


def verify():
    start=time.perf_counter()
    calibration=ms.io.unbox(HERE/'calibration.json.gz',CONTRACT)
    verified(calibration['methods'])
    prior=ms.io.unbox(HERE/'interior.json.gz',vi.ID)['cases']
    controlled=ms.io.unbox(HERE/'coupled.json.gz',vc.DIGEST)['cases']
    tab={}
    results={}
    base=ms.io.unbox(HERE/'coverage.json.gz',vi.vc.DIGEST)['cases']
    for row in ms.cases():
        k=row[0]
        if k not in controlled:
            continue
        q=calibration['cases'][k]
        need(not q['extra']and len(row[3])==q['count'])
        R=it.cr.rs.assemble(row)
        old=controlled[k]
        rec=rb.outcomes(R,row[3],prior[k])
        for name,profiles in rec.items():
            child=rb.bounds(R,row[3],name)
            mp.rows(child,row,name)
            count=tab.setdefault(name,Counter())
            for label,trial in profiles.items():
                i=int(label)
                a,b=trial['pad'],trial['one']
                first(child,tuple(R.j.tri[i].tolist()),trial)
                count.update(faces=1,padded=int(a is not None),coupled=int(b is not None))
                if not old[label]['available']:
                    if name=='instrument':
                        need(b==q['tests'][label]['calibrated'])
                    if name=='combined':
                        need(b is not None and b==q['tests'][label]['stored'])
        motion={p:dict(first=v['one'])for p,v in rec['combined'].items()}
        checked=vc.extended(row,motion,base[k])
        need(checked['covered']==base[k]['affected'])
        results[k]=dict(different=rec,physical_checks=checked)
        print(k,checked['covered'],flush=True)
    print(tab)
    return dict(cases=results,totals=tab,calibration=CONTRACT,seconds=time.perf_counter()-start)


if __name__=='__main__':
    ensure_isolated()
    rec=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),rec))
