"""Adaptive closed splits after an inexpensive relaxation gets stuck.

Geometry, angular and irradiance requirements are unchanged. Inside a
branch we only need *necessary* conditions. A seed provides lamp states
whose individual validity is checked in the independent integer replay.
"""
from pathlib import Path
import sys,os,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,HERE,loaded,read,save,sources_lock,verify_sources,ensure_isolated
import edge_refine as er
import numpy as np

el=er.el
et=el.et
ed=el.ed
sq=ed.sq
ex=sq.ex


def seeds(root,i):
    hist=[]
    for pat in ('cover_edges_001','dense_edges_001'):
        for folder in sorted((root/pat).glob(f'{i}_*')):
            for f in [*folder.glob('LOG_*.json'),*folder.glob('SERIES_*.json')]:
                values=read(f)['series']
                if values:
                    hist.extend((values[-1],min(values,key=el.score)))
    choose=[]
    for item in hist:
        for tag in item['price']['images']:
            if tag['weight']>.0005:
                pair=dict(point=tag['point'],samples=tag['samples'])
                if pair not in choose:
                    choose.append(pair)
    return choose


def optimize(j,s,b,prior,rt,extra,clip=.005,cycles=7,trials=17):
    v,states,y=ed.initial(j,s,b,prior)
    for record in extra:
        if record not in states:
            states.append(record)
    series=[]
    for k in range(cycles):
        v.lights(states)
        solver=er.Dense(v,clip,rt)
        solver.h.setOptionValue('primal_feasibility_tolerance',7.e-10)
        solver.h.setOptionValue('dual_feasibility_tolerance',1.e-9)
        w,y,note=solver.propose_all(trials)
        value,add=ed.challenge(v,states,y)
        record=dict(y=y.tolist(),price=w,data=note,loss=float(value),add=add)
        series.append(record)
        if (k>=1 and el.score(record)<.020981)or el.score(record)<.02092:
            break
        states.extend(add)
        v.probes(ex.stroke.encode(v.j,y),y)
        if not add and len(series)>=3:
            break
    return v,series


def entry(root,j,a,b,prior,ix,route,slot,extra,choices):
    s=el.ep.switch(a,b)
    slot.mkdir()
    t=time.perf_counter()
    trials=[]
    status='open'
    for k,parameters in enumerate(choices):
        try:
            v,series=optimize(j,s,b,prior,route,extra,*parameters)
        except ArithmeticError as err:
            trials.append(save(slot/f'FAIL_{k}.json',dict(message=str(err),method=parameters)))
            continue
        for r in series:
            for x in r['price']['images']:
                d=dict(point=x['point'],samples=x['samples'])
                if x['weight']>.0005 and d not in extra:
                    extra.append(d)
        proof=None
        goal=None
        approx=min(el.score(r)for r in series)
        if approx<=.021009:
            policy=(600,34000,8)if approx>.020995 else (2800,16000,6)
            obj=et.verify(v,series,route,settings=policy)
            proof=save(slot/f'BOUND_{k}.json',obj)
            goal=obj['bound'].get('upper_pm',0)
            if goal<=el.BUDGET:
                status='excluded'
        print(slot.name,k,round((approx-.021)*1.e6,2),goal,len(series),round(time.perf_counter()-t,1),flush=True)
        trials.append(save(slot/f'LOG_{k}.json',dict(method=parameters,series=series,proof=proof)))
        if status=='excluded' or approx>.021015:
            break
    return save(slot/'RUN.json',dict(route=route,index=ix,items=trials,status=status,seconds=time.perf_counter()-t))


def driver(root,dep,dest,tasks,options):
    start=time.perf_counter()
    need(dest.parent==root and dest.name.startswith('traced_edges_'))
    dest.mkdir()
    methods=sources_lock([HERE/n for n in ('edge_cover.py','edge_design.py','edge_leaves.py',
            'edge_refine.py','edge_branch.py','slope_prices.py')])
    j,a,left=el.sp.remaining()
    el.ui.cones.runtime(dep)
    base=et.baseline(root)
    pools={i:seeds(root,i)for i in set(case for case,_ in tasks.values())}
    booked=save(dest/'BEGIN.json',dict(methods=methods,parent=et.PARENT,pools=pools,tasks=tasks,options=options))
    out={}
    for name,(ix,route)in tasks.items():
        folder=dest/name
        need(folder.parent==dest)
        out[name]=entry(root,j,a,left[ix],base[ix],ix,route,folder,pools[ix],options)
    verify_sources(methods)
    print(save(dest/'END.json',dict(inputs=booked,results=out,total_s=time.perf_counter()-start)))


def routes(indices):
    tasks={}
    next_test=(868,-1,16200)
    for ix in indices:
        left=el.route('lh')
        tasks[f'{ix}_hi']=ix,left+[[*next_test,-1]]
        tasks[f'{ix}_low']=ix,left+[[*next_test,1]]
    return tasks


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    driver(q,Path(sys.argv[2]).resolve(),(q/sys.argv[3]).resolve(),
           routes(list(map(int,sys.argv[4:]))),[(.005,7,17),(.002,5,28)])
