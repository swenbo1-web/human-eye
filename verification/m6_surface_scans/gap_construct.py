"""Second construction only. Both identical copies of a corner map to one constraint."""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,pin,read,save,verify_sources,sources_lock,ensure_isolated
import gap_adapter
import gap_replay as g
import pack

OLD='6b2fd3c9af2648a1ae6593aa60fe92b27ac82174473255955b5347b9e1bf0619'
sc=g.sc
pc=g.pc


def propose(m,key,sides):
    allowed=set(m.closure()['remaining'])
    layout=sc.cb.Strict(m)
    log=[]
    margins={}
    for _ in range(6):
        allowed=layout.allowed(allowed)
        if not allowed:
            break
        indices=np.array(sorted(allowed),dtype=int)
        row=dict(still_allowed=len(allowed),offsets=len(margins))
        log.append(row)
        try:
            y=sc.optimize(m,layout,indices,margins,sides,key)
        except (ArithmeticError,ValueError)as e:
            row.update(reason=str(e))
            if not margins:
                break
            for f,k in margins:
                allowed.difference_update(m.rows[f][0])
            margins={}
            continue
        issue=m.violations(y)
        row['bad']=issue
        if not issue:
            return y,log
        pending={}
        for f,k in issue:
            t=m.rows[f][2][k][0]
            index=next(c for c,entry in enumerate(m.rows[f][2])if entry[0]==t)
            if (f,index) in margins:
                allowed.difference_update(m.rows[f][0])
            pending[f,index]=2.e-7
        margins.update(pending)
    return None,log


def solve(root,dep):
    gap_adapter.install()
    sc.propose=propose
    pc.ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    pc.ps.rt.cones.runtime(dep)
    a,d=g.vp.load()
    old=pc.io.unbox(HERE/'gap.json.gz',OLD)
    registry=read(root/'prospect/intake_001/REGISTERED.json')
    path=root/'prospect/gap_003'
    path.mkdir()
    guard=sources_lock(list(HERE.glob('*.py')))
    stamp=save(path/'LOCK.json',dict(methods=guard,before=OLD,start_ns=time.time_ns(),
                            operation='normalize duplicate copies once per iteration as in transition_search.inner'))
    report={}
    for k in a['ordered']:
        if k not in old['cases']:
            continue
        j,h,ans,both,keys=g.pair(a,d,k)
        view=pc.ps.ic.inf.view(root,registry,k)
        record=sc.obtain(j,both,keys[0],view,512)
        orig=old['cases'][k]['choice']
        need(record['steps'][0]==orig['steps'][0])
        for f,c in orig['steps'][0]['bad']:
            need([f,c%8+8*(c<8)]in orig['steps'][0]['bad'])
        report[k]=record
        save(path/(k+'.json'),record)
        print(k,record['status'],record.get('nominal'),[(v['still_allowed'],v['offsets'])for v in record['steps']],flush=True)
    verify_sources(guard)
    pack.export(path/'same.json.gz',dict(schema=1,units='metres',source=OLD,lock=stamp,cases=report))
    return pin(path/'same.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(solve(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True)))
