"""Precommitted coverage objective. Inspect the disclosed target only after selection."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,pin,verify_sources,ensure_isolated,sources_lock
import numpy as np
import balanced as b
import balanced_audit as ba
import refine_select as rs
import mesh_grid as mg
import mesh_account as ma
import several as ms
import pack

METHODS=['COVERAGE.md','COVERAGE_CONTROL.md','balanced.py','balanced_audit.py',
 'coverage_run.py','mesh_grid.py','mesh_account.py','refine_cones.py',
 'density_audit.py','trajectory.py','contact.py','stroke.py','several.py']
PROTOCOL='f9ea8d3637c57617548368c26b47097c299171e642e94730161d5daf04270574'


def greedy(board,scope):
    r=board.R
    start=ma.units(r.base[:,2])
    costs=np.stack([abs(ma.units(x)-start) for x in (r.y[:,2],r.key.astype(float))])
    used=np.sum(costs[:,:r.j.n],axis=1)
    m={p:0 for p in board.active}
    free=set(scope)-board.forbid
    # Integer length rank on the original mesh.
    priority={}
    neighbours={}
    for v in free:
        a,c=r.P[v][::2]
        priority[v]=sum((x-y)**2 for x,y in zip(r.x0[a],r.x0[c]))
        neighbours[v]=sorted((p,1<<board.mid[p].index(v)) for p in r.star[v] if p in m)
    keep=[]
    while free and len(r.j.support)+2*(len(keep)+1)<=512:
        opts=[]
        for v in free:
            edges=neighbours[v]
            gain=sum(m[p]==0 for p,h in edges)
            if gain and all(m[p]|h in board.allowed[p]for p,h in edges):
                opts.append((-gain,-priority[v],v))
        if not opts:
            break
        v=min(opts)[-1]
        free.remove(v)
        if max(used+costs[:,v])*1000>16*mg.UNIT:
            continue
        keep.append(v)
        used+=costs[:,v]
        for p,h in neighbours[v]:
            m[p]|=h
    return sorted(keep)


def select(board):
    f,price,cap,keep,split=board.lp({})
    if split is not None:
        keep=board.lp({},True)
    score=board.value(keep)
    need(cap==score)
    return dict(price=price,bound=cap,relaxed=f,integer=split is not None,
          sets=dict(full=board.edges,longest=board.longest(),constrained=greedy(board,board.longest()),
                greedy=greedy(board,board.edges),joint=keep))


def assess(row,board,ids,baseline):
    R=board.R
    keep,T,parent,hits,lost=board.emit(ids,baseline)
    before=R.base[keep]
    after=R.y[keep]
    goal=mg.xyz(mg.interpolate(row[7],R.P[keep]))
    patch=T[np.isin(parent,R.j.support)]
    old=np.flatnonzero(keep)
    need(np.array_equal(old[R.j.n:],ids))
    need(len(patch)==len(R.j.support)+2*len(ids))
    need(np.array_equal(after[:R.j.n],row[4]))
    gain=ba.rms_interval(before,after,goal,patch)
    start=ma.units(before[:,2])
    dose=ma.units(after[:,2])-start
    stored=ma.units(R.key[keep].astype(float))-start
    totals=[int(abs(s).sum())for s in (stored,dose)]
    peak=max(int(abs(s).max())for s in (stored,dose))
    hard=len(set(ids)&board.forbid)
    over=len(set(ids)&R.unusable)
    move=dose!=0
    actual=ma.angles(before,after,goal,T,move)
    flags=dict(protection=hard>0,outer_box=lost>0,overshoot=over>0,patch=len(patch)>512,
         total=max(totals)*1000>16*mg.UNIT,peak=peak*5000>3*mg.UNIT,
         actual_normal=bool(actual['worse']),actual_rms=gain<=21*10**9,actual_fold=bool(actual['fold_more']))
    # The two raw baselines stop at the first necessary failure.
    flags={k:True for k,v in flags.items()if v}
    if not baseline:
        need(not flags,(row[0],flags))
    audit=None if flags else ba.safety(board,keep,T,parent,goal)
    if audit is not None:
        need((audit['dose'],audit['raw'])==(totals[1],totals[0]))
    return dict(added=len(ids),count=len(patch),covered=hits,changed=int(sum(move)),
       movement=totals,peak=peak,protected=hard,unsafe=lost,insufficient=over,actual=actual,
       gain_floor_pm=gain,failures=flags,audit=audit,
       arrays=mg.token(T,parent,R.P[keep],before,after,goal))


def run(root,dep,label):
    out=root/label
    need(out.resolve().parent==root)
    out.mkdir()
    need(pin(HERE/'COVERAGE.md')['sha256']==PROTOCOL)
    methods=sources_lock([HERE/v for v in METHODS])
    save(out/'LOCK.json',methods)
    b.cones.runtime(dep)
    records={}
    start=time.perf_counter()
    for row in ms.cases():
        k=row[0]
        board=b.Board(rs.assemble(row))
        tick=time.perf_counter()
        plan=select(board)
        cost=time.perf_counter()-tick
        receipt=save(out/(k+'-selection.json'),plan)
        actual={n:assess(row,board,l,n in ('longest','full'))for n,l in plan['sets'].items()}
        records[k]=dict(plan=plan,score=actual,affected=len(board.active),seconds=cost,selection=receipt['sha256'])
        print(k,len(board.active),[v['covered']for v in actual.values()],
              [v['added']for v in actual.values()],flush=True)
    verify_sources(methods)
    pack.export(out/'coverage.json.gz',dict(cases=records,schema=1,units='metres',
               methods=methods,elapsed=time.perf_counter()-start))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
