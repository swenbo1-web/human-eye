"""Measure a cold pool paid for once by work already present in a private queue."""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from adaptive_pool import Pool, bind, check, digest, merge, solve
from adaptive_router import bucket, decide, split
from adaptive_study import Archive, resources, rotating, write


def choose_queue(cases, model, ready, cap, free, deadline):
    totals={w:0. for w in (1,2,4) if w<=cap}
    for case in cases:
        weights=[model['bucket_ms'].get(bucket(case['meshes'],t)) for t in case['tickets']]
        _,_,estimates=decide(weights,model,ready=True,capacity=cap,free_bytes=free,remaining_ms=1e9,independent=True)
        if not estimates:
            return 1,{}
        totals={w:v+estimates[w] for w,v in totals.items() if w in estimates}
    for w in totals:
        if w>1 and not ready:
            totals[w]+=model['lifecycle_ms'][str(w)]
    options=[w for w,t in totals.items() if t*1.2<(deadline-time.perf_counter_ns())/1e6]
    if not options:
        return 1,totals
    best=min(options,key=totals.get)
    return (best if totals[1]-totals[best]>=max(5.,.10*totals[1]) else 1),totals


def run_queue(path, cases, model, slot, arm, physical):
    pool=None
    if slot['ready'] and arm!='serial':
        pool=Pool(path,slot['capacity'],time.perf_counter_ns()+30_000_000_000)
    begin=time.perf_counter_ns()
    deadline=begin+30_000_000_000
    estimates={}
    if arm=='auto':
        cores,free=resources(physical)
        width,estimates=choose_queue(cases,model,slot['ready'],min(cores,slot['capacity']),free,deadline)
    else:
        width=1 if arm=='serial' else slot['capacity']
    parts=[]
    checked=[]
    try:
        if width>1 and pool is None:
            pool=Pool(path,width,deadline)
        for case in cases:
            ts=time.perf_counter_ns()
            tickets=case['tickets']
            if width==1:
                values,metrics=solve(case['meshes'],tickets,deadline)
                messages=[dict(rows=values,metrics=metrics)]
            else:
                messages=pool.query(split(tickets,width),case['meshes'],deadline)
            checked.append(merge(tickets,messages))
            parts.append(time.perf_counter_ns()-ts)
        if pool is not None and not slot['ready']:
            pool.close()
        end=time.perf_counter_ns()
    finally:
        if pool is not None:
            pool.close()
    check(end<deadline,'queue deadline')
    for case,values in zip(cases,checked,strict=True):
        check(all(digest(r)==case['expected'][i] for (r,_),(i,_,_) in zip(values,case['tickets'],strict=True)),
              'ordered queue results')
    return dict(arm=arm,width=width,estimate_ms=estimates,ns=end-begin,parts_ns=parts,
                start_ns=pool.start_ns if pool else 0,close_ns=pool.close_ns if pool else 0,
                returncodes=pool.returncodes if pool else [])


def controls(path, model, case):
    args=dict(ready=True,capacity=4,free_bytes=10**10,remaining_ms=30000,independent=True)
    tested={}
    for name,w,options in [('hit',[],{}),('single',[100],{}),('unknown',[None,30],{}),
           ('ordered',[100]*10,{'independent':False}),('memory',[100]*10,{'free_bytes':0}),
           ('deadline',[100]*10,{'remaining_ms':1}),('capacity',[100]*10,{'capacity':1})]:
        width,reason,_=decide(w,model,**(args|options))
        check(width==1,name)
        tested[name]=reason
    ticket=[(0,'left','right')]
    for name,rows in [('missing',[]),('duplicate',[[0,'left','right',{},1]]*2),
                      ('endpoints',[[0,'right','left',{},1]])]:
        try:
            merge(ticket,[dict(rows=rows)])
        except ValueError as e:
            tested[name]=str(e)
        else:
            raise ValueError(name+' accepted')
    pool=Pool(path,2,time.perf_counter_ns()+30_000_000_000)
    try:
        try:
            pool.query(split(case['tickets'],2),case['meshes'],time.perf_counter_ns()-1)
        except (TimeoutError,ValueError) as e:
            tested['expired']=dict(error=type(e).__name__,joined=pool.closed,codes=pool.returncodes)
        else:
            raise ValueError('expired packet returned')
    finally:
        pool.close()
    return tested


def tree_builds(case):
    from unittest.mock import patch
    from human_eye_plugin import surface_geometry
    build=surface_geometry._bvh_from_flat_bounds
    rows={}
    for width in (1,2,4):
        calls=0
        endpoints=0
        for lane in split(case['tickets'],width):
            endpoints+=len({oid for _,a,b in lane for oid in (a,b)})
            with patch.object(surface_geometry,'_bvh_from_flat_bounds',wraps=build) as spy:
                values,_=solve(case['meshes'],lane,time.perf_counter_ns()+30_000_000_000)
            check(all(digest(v)==case['expected'][i] for i,a,b,v,ns in values),'tree partition parity')
            calls+=spy.call_count
        rows[width]=dict(actual_tree_builds=calls,lane_mesh_copies=endpoints)
    return rows


def verify_worker_recovery(path, case):
    import _winapi

    tickets = case['tickets'][:8]
    lanes = split(tickets, 2)
    pool = Pool(path, 2, time.perf_counter_ns() + 30_000_000_000)
    try:
        _winapi.TerminateProcess(pool.handles[0], 7)
        check(_winapi.WaitForSingleObject(pool.handles[0], 5000)==0, 'controlled worker exit')
        try:
            pool.query(lanes, case['meshes'], time.perf_counter_ns() + 30_000_000_000)
        except (OSError, ValueError, TimeoutError) as error:
            rejection = type(error).__name__
        else:
            raise ValueError('partial worker batch accepted')
    finally:
        pool.close()
    check(pool.closed and len(pool.returncodes)==2 and any(pool.returncodes), 'failed workers joined')

    replacement = Pool(path, 2, time.perf_counter_ns() + 30_000_000_000)
    try:
        messages = replacement.query(lanes, case['meshes'], time.perf_counter_ns() + 30_000_000_000)
        values = merge(tickets, messages)
        check(all(digest(value)==case['expected'][i] for (value, _), (i, _, _) in zip(values, tickets, strict=True)),
              'fresh workers reproduce the original batch')
    finally:
        replacement.close()
    return dict(rejection=rejection, failed_codes=pool.returncodes, replacement_codes=replacement.returncodes,
                recovered_pairs=len(values), result_sha256=digest([result for result, _ in values]))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path)
    path=p.parse_args().plan.resolve()
    base=path.parent
    plan=json.loads(path.read_bytes())
    design=json.loads((base/'SUPPLEMENT.json').read_bytes())
    model=json.loads((base/'MODEL.json').read_bytes())
    check(digest(model)==design['model'],'frozen model')
    bind(plan['release'],plan['installed'])
    archive=Archive(plan)
    cases=[archive.case(name,3) for name in ('G60_first','Assembly_first')]
    if not (base/'CONTROLS.json').exists():
        write(base/'CONTROLS.json',dict(guards=controls(path,model,cases[0]),
              partition_cost={k:tree_builds(c) for k,c in zip(('G60','Assembly'),cases)}))
    for wave in range(design['rounds']):
        target=base/f'queue_{wave+1:02d}.json'
        if target.exists():
            continue
        report={}
        for j,slot in enumerate(rotating(design['slots'],wave)):
            jobs=[cases[i%2] for i in range(slot['batches'])]
            report[slot['name']]=[run_queue(path,jobs,model,slot,arm,plan['hardware']['physical_cores'])
                                 for arm in rotating(design['arms'],wave+j)]
        write(target,dict(wave=wave+1,cases=report,model_sha256=digest(model)))
        print('committed queue',wave+1,flush=True)
    if not (base/'RECOVERY.json').exists():
        write(base/'RECOVERY.json', verify_worker_recovery(path, cases[0]))


if __name__=='__main__':
    main()
