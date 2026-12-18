"""Primal construction for the registration-local refinement problem."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from collections import Counter
import numpy as np
import refine_prices as rp
import refine_cones as rc
import mesh_grid as mg
import density_audit as da
import cones
import several as ms
import pack
from paths import need,HERE,pin,read,save,ensure_isolated,verify_sources,sources_lock


def surrounding(R,p,lost):
    V,_,kind=rp.points(R,p)
    # Keep every remaining vertex. Remove only the prescribed points
    # in the model before maximizing the *attainable* total.
    candidates={p:[tri for tri in rp.candidates(R,p)if lost.isdisjoint(tri)]}
    if not candidates[p]:
        return None
    table=rp.build(R,[p],candidates)
    _,value,T,frac=rp.lp(table)
    target=len(set(V)-lost)-3
    if abs(value-target)>1.e-5:
        return None
    if frac:
        _,value,T,frac=rp.lp(table,True)
    if abs(value-target)>1.e-5:
        return None
    need({v for t in T[p]for v in t}==set(V)-lost)
    return T[p]


def unify(R):
    initial=R.initial()
    active=set(initial).union(*(R.star[v]for v in R.unusable))
    attempts=[]
    for i in range(len(R.j.tri)+1):
        if not active:
            return dict(choices={},removed=[],prices=[],cap=0,held=0,active=[],attempts=[])
        rec=rp.solve(R,active)
        choices=rec.pop('T')
        lost=set(rec['removed'])
        around=set().union(*(R.star[v]for v in lost))-active
        extra=set()
        for p in sorted(around):
            grant=surrounding(R,p,lost)
            if grant is not None:
                choices[p]=grant
            else:
                extra.add(p)
        attempts.append(dict(region=sorted(active),forced=sorted(extra),size=len(lost)))
        if not extra:
            return dict(rec,attempts=attempts,choices={str(k):f for k,f in choices.items()})
        active.update(extra)
    raise ArithmeticError('inconsistent graph')


def emit(R,rec):
    retain=np.ones(len(R.P),bool)
    if rec['removed']:
        retain[rec['removed']]=False
    need(retain[:R.j.n].all() and not retain[list(R.unusable)].any())
    ix=retain.cumsum()-1
    raw=[]
    parents=[]
    for p,seq in enumerate(R.old):
        cells=rec['choices'].get(str(p),seq)
        raw.extend(cells)
        parents.extend([p]*len(cells))
    raw=np.asarray(raw,'i4')
    need(retain[raw].all())
    tri=ix[raw].astype('i4')
    parents=np.asarray(parents,'i4')
    da.mapping(tri,parents,R.P[retain],R.j.tri,R.j.n)
    return retain,tri,parents,raw


def assemble(row):
    k,role,j,ans,v,c,r,truth=row
    return rc.Layout(j,v,c,r)


def product(row,R,solution):
    retain,T,p,raw=emit(R,solution)
    area=R.considered()
    need(all(R.good(f)for f,u in zip(raw.tolist(),p.tolist())if u in area))
    Rxyz=R.base[retain]
    Rtarget=R.y[retain]
    mask=np.isin(p,R.j.support)
    # First inspection of actual target after the combinatorial result.
    from mesh_account import angles,rms,integral
    B=mg.xyz(mg.interpolate(row[7],R.P[retain]))
    move=Rtarget[:,2]!=Rxyz[:,2]
    a=angles(Rxyz,Rtarget,B,T,move)
    need(not a['worse'])
    volume=integral(Rxyz,Rtarget[:,2]-Rxyz[:,2],T[mask])
    return dict(support=int(mask.sum()),faces=len(T),vertices=len(Rxyz),
              root=R.j.n,available=len(R.P)-R.j.n,kept=len(Rxyz)-R.j.n,
              applied=mg.token(T,p,R.P[retain],Rxyz,Rtarget,B),volume_six=volume,
              error=rms(T[mask],(Rxyz,Rtarget,B)),**a)


def run(root,runtime,sub):
    out=root/sub
    need(out.resolve().parent==root)
    out.mkdir()
    need(pin(HERE/'REFINING.md')['sha256']=='a6923dfa3f9e97c0cb4ba1100cf13175ab9cf9f7f5bdf057c42e22c4604729b6')
    methods=sources_lock([HERE/name for name in ('REFINING.md','refine_cones.py','refine_prices.py','refine_select.py')])
    save(out/'METHODS.json',methods)
    cones.runtime(runtime)
    before=time.perf_counter()
    cases={}
    for row in ms.cases():
        name=row[0]
        tick=time.perf_counter()
        R=assemble(row)
        initial=R.initial()
        solution=unify(R)
        solved=time.perf_counter()-tick
        plan=save(out/(name+'-selection.json'),solution)
        metrics=product(row,R,solution)
        cases[name]=dict(selection=solution,initial=len(initial),excluded=sorted(R.unusable),
               failed=sum(map(len,initial.values())),proof=plan,actual=metrics,solve_s=solved)
        print(name,len(initial),len(solution['attempts']),solution['cap']-solution['held'],
           len(solution['removed']),metrics['kept'],metrics['fold_peak_udeg'],round(solved,3),flush=True)
    verify_sources(methods)
    pack.export(out/'refinement.json.gz',dict(schema=1,units='metres',cases=cases,methods=methods,
                    seconds=time.perf_counter()-before))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
