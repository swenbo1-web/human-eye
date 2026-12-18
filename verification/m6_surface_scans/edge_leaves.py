"""Search for an outer certificate after disjoining on actual edge differences."""
from pathlib import Path
import sys,os,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,HERE,loaded,read,save,ensure_isolated,sources_lock,verify_sources
import exchange_tree as et
import numpy as np

ed=et.ed
sp=et.sp
ep=et.ep
ui=ep.ui
FIRST=(668,673,10800)
SECOND=(868,-1,14000)
THIRD=(676,668,11200)
BUDGET=21_000_000_000


def route(sequence):
    return [[*item,1 if letter=='l'else -1]for item,letter in zip([FIRST,SECOND,THIRD],sequence)]


def leafpath(ix):
    return ('h','lh','llh','lll')if ix==1 else ('h','lh','ll')


def score(note):
    return note['data']['guess']


def branch(root,out,j,a,b,orig,ix,code,rules,**kwargs):
    s=ep.switch(a,b)
    now=time.perf_counter()
    v,states,_=ed.initial(j,s,b,orig)
    result=[]
    proofs=[]
    label=f'{ix}_{code}'
    goal=None
    errors=[]
    slot=out/label
    slot.mkdir()
    for attempt,(clip,N,it) in enumerate(kwargs['settings']):
        more=[]
        try:
            for item in ed.iterations(v,states,it,rules,clip,N):
                more.append(item)
                if len(more)>=2 and score(item)<.020977:
                    break
        except ArithmeticError as err:
            errors.append([attempt,str(err)])
        if not more:
            continue
        record=min(more,key=score)
        attempt_id=save(slot/f'LOG_{attempt}.json',dict(index=attempt,series=more))
        result.append(attempt_id)
        if score(record)<.021010:
            tight=(850,23000,7) if score(record)>.020995 else (8000,12000,6)
            note=et.verify(v,more,rules,settings=tight)
            proof=save(slot/f'WITNESS_{attempt}.json',note)
            proofs.append(proof)
            goal=note['bound'].get('upper_pm',0)
            if goal<=BUDGET:
                break
        if len(more)>1 and min(score(x)for x in more)>.021032:
            break
    outcome='excluded' if goal is not None and goal<=BUDGET else 'open'
    print(label,outcome,[(round((min(score(x)for x in loaded(p)['series'])-.021)*1.e6,2))for p in result],
          (goal-BUDGET)/1.e6 if goal is not None else None,errors,round(time.perf_counter()-now,2),flush=True)
    return save(slot/'RUN.json',dict(i=ix,code=code,route=rules,errors=errors,attempts=result,
                proofs=proofs,goal=goal,status=outcome,time_s=time.perf_counter()-now))


def run(root,dep,dest,items):
    start=time.perf_counter()
    need(dest.parent==root and dest.name.startswith('cover_edges_'))
    dest.mkdir()
    methods=sources_lock([HERE/n for n in ('edge_design.py','edge_cover.py','edge_leaves.py','slope_prices.py')])
    j,a,left=sp.remaining()
    ui.cones.runtime(dep)
    base=et.baseline(root)
    controls={}
    for ix in items:
        for code in leafpath(ix):
            controls[f'{ix}_{code}']=branch(root,dest,j,a,left[ix],base[ix],ix,code,route(code),
                    settings=[(.008,18,4),(.003,27,5)])
    verify_sources(methods)
    print(save(dest/'END.json',dict(sources=methods,parent=et.PARENT,rows=controls,
                elapsed_s=time.perf_counter()-start)))


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    run(q,Path(sys.argv[2]).resolve(),(q/sys.argv[3]).resolve(),list(map(int,sys.argv[4:])))
