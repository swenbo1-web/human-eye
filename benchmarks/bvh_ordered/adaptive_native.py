"""Schedule complete observations on two independent, already owned Blender documents."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import importlib.util
import json
from pathlib import Path
from statistics import median
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent)]
from adaptive_pool import check, digest
from adaptive_router import decide
from adaptive_study import resources, rotating, write
from bvh_ordered.field import monitored
from bvh_ordered.resident import client
from run_bvh_live_051 import installed, sha


def overlap_decision(weights, costs, capacity, free_bytes, remaining_ms):
    if len(weights) != 2 or any(weight is None or weight <= 0 for weight in weights):
        return 1, 'missing_independent_document_prior', {}
    if capacity < 2 or free_bytes < costs['memory_allowance_bytes']:
        return 1, 'resources', {}
    serial_ms = sum(weights)
    concurrent_ms = max(weights) + costs['dispatch_ms'] + min(weights) * costs['interference']
    estimates = {1: serial_ms, 2: concurrent_ms}
    if concurrent_ms * 1.2 >= remaining_ms:
        return 1, 'deadline', estimates
    if serial_ms - concurrent_ms < max(5.0, 0.10 * serial_ms):
        return 1, 'insufficient_net_gain', estimates
    return 2, 'estimated_document_overlap', estimates


def fit_overlap(root, design, memory_allowance):
    samples = {'first': [], 'repeat': []}
    for rel in design['calibration_windows']:
        window = root / rel
        accepted = json.loads((window / 'accepted.json').read_bytes())
        file = window / accepted['slot'] / 'results.json'
        check(sha(file) == accepted['result_sha256'], 'fixed calibration window')
        cells = json.loads(file.read_bytes())['cells']
        for phase, pairs in samples.items():
            solo = [job['done_ns'] - job['start_ns'] for job in cells['1'][phase]['jobs']]
            parallel = cells['2'][phase]
            longest = max(job['done_ns'] - job['start_ns'] for job in parallel['jobs'])
            dispatch_ns = max(0, parallel['ns'] - longest)
            # Contention is charged only for the interval when both jobs can be active.
            pairs.append((dispatch_ns / 1e6, max(0, longest - max(solo)) / min(solo)))
    return {phase: dict(dispatch_ms=median(pair[0] for pair in pairs),
                        interference=median(pair[1] for pair in pairs),
                        memory_allowance_bytes=memory_allowance)
            for phase, pairs in samples.items()}


def batch(requested, calls, weights, model, physical, *, repeat=False, overlap_costs=None):
    start=time.perf_counter_ns()
    width=requested
    reason='forced'
    estimates={}
    if width=='auto':
        cap,free=resources(physical)
        width,reason,estimates=decide(weights,model,ready=True,capacity=cap,free_bytes=free,remaining_ms=30000,
                                      independent=True,compute=not repeat)
    elif width == 'overlap':
        cap, free = resources(physical)
        width, reason, estimates = overlap_decision(weights, overlap_costs, cap, free, 30000)
    def invoke(fn):
        begin=time.perf_counter_ns()
        answer,ns,receipt=fn()
        end=time.perf_counter_ns()
        return answer,dict(start_ns=begin-start,receipt_ns=receipt-start,done_ns=end-start,rpc_ns=ns)
    if width==1:
        returned=[invoke(fn) for fn in calls]
    else:
        with ThreadPoolExecutor(max_workers=width) as executor:
            pending=[executor.submit(invoke,fn) for fn in calls]
            returned=[future.result(timeout=60) for future in pending]
    elapsed=time.perf_counter_ns()-start
    return [a for a,b in returned],dict(requested=requested,width=width,reason=reason,estimate_ms=estimates,
            ns=elapsed,receipt_ns=max(b['receipt_ns'] for a,b in returned),jobs=[b for a,b in returned])


def run(plan_path, *, overlap_only=False):
    root=plan_path.parent
    plan=json.loads(plan_path.read_bytes())
    prior=json.loads((HERE/'056_RESULTS.json').read_bytes())
    config=prior['plan']
    release=Path(plan['release'])
    launcher,binding=installed(release)
    check(sha(launcher)==plan['installed']['entry'] and binding['identity']['source_sha256']==plan['installed']['source']
          and all(sha(Path(binding['site_packages'])/x['path'])==x['sha256'] for x in binding['source_files']),'installed bytes')
    helper_path=Path(config['helper'])
    blender=Path(config['blender'])
    check(sha(helper_path)==config['helper_sha256'] and sha(blender)==config['blender_sha256'],'native pins')
    spec=importlib.util.spec_from_file_location('private_blender_057',helper_path)
    helper=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    g508=json.loads((HERE/'054_RESULTS.json').read_bytes())['cases']['G508_first']['statistics']['candidate']
    historic={}
    for key,case in [('G60','G60_first'),('Assembly','Assembly_first'),('ContactGrid','Contact_control')]:
        stat=prior['cases'][case]['statistics']['candidate']
        historic[key]=dict(first=stat['scan_first']['arm_ms'],repeat=stat['scan_repeat']['arm_ms'],
                           cold=sum(stat[n]['arm_ms'] for n in ('initialize','scan_first','close')))
    historic['G508']=dict(first=g508['nearest_first']['arm_ms'],repeat=g508['nearest_repeat']['arm_ms'])
    physical=plan['hardware']['physical_cores']

    def window(scenario,names,wave,modes,model=None,overlap_models=None):
        base=root/'native'/scenario/str(wave+1)
        base.mkdir(parents=True,exist_ok=True)
        published=base/'accepted.json'
        if published.exists():
            accepted=json.loads(published.read_bytes())
            file=base/accepted['slot']/'results.json'
            check(sha(file)==accepted['result_sha256'],'native resume hash')
            return json.loads(file.read_bytes())
        cold=scenario in ('cold','calibration_cold')
        corpus=config['scenes']
        queries=[dict(mode='surface_nearest',objects=[dict(name=corpus[n]['focal'])]) if n=='G508'
                 else dict(mode='surface_scan',threshold_m=.005) for n in names]
        attempt=1
        while True:
            path=base/f'attempt_{attempt:02d}'
            attempt+=1
            if path.exists():
                continue
            path.mkdir()
            with monitored(root,path) as occupancy:
                with ExitStack() as ownership:
                    natives=[]
                    def close_native(native):
                        receipt=native.close()
                        check(receipt['process_reaped'] and receipt['exit_code']==0 and receipt['source_file_unchanged']
                              and receipt['protected_files_unchanged'] and receipt['error'] is None,'native reap')
                    for i,n in enumerate(names):
                        scene=corpus[n]
                        asset=Path(scene['asset'])
                        check(sha(asset)==scene['asset_sha256'],'frozen document')
                        native=helper.NativeSession.start(blender=blender,asset=asset,workspace=path/f'doc_{i}',
                            condition='P',expected_asset_sha256=scene['asset_sha256'],max_calls=20,
                            deadline_ns=time.perf_counter_ns()+240_000_000_000)
                        ownership.callback(close_native,native)
                        natives.append(native)
                    check(natives[0].port!=natives[1].port,'two independently owned native hosts')
                    # Warm the native host equally for every arm. Each measured service has a fresh query cache.
                    reference=[]
                    for i,native in enumerate(natives):
                        with client(release,native,path/f'prime_{i}') as observe:
                            answer,_=observe(queries[i])
                            reference.append(dict(answer,trace_id=None))
                    metrics={}
                    for requested in modes:
                        key=str(requested)
                        folders=[path/f'{key}_{i}' for i in range(len(names))]
                        with ExitStack() as services:
                            ready=[] if cold else [services.enter_context(client(release,native,p)) for native,p in zip(natives,folders)]
                            metrics[key]={}
                            for phase in (['cold'] if cold else ['first','repeat']):
                                def request(i):
                                    if cold:
                                        with client(release,natives[i],folders[i]) as observe:
                                            answer,ns=observe(queries[i])
                                            receipt=time.perf_counter_ns()
                                        return answer,ns,receipt
                                    answer,ns=ready[i](queries[i])
                                    return answer,ns,time.perf_counter_ns()
                                callbacks=[lambda i=i:request(i) for i in range(len(names))]
                                weights=[historic[n][phase] for n in names]
                                costs = overlap_models[phase] if overlap_models else None
                                answers,measurement=batch(requested,callbacks,weights,model,physical,repeat=phase=='repeat',
                                                          overlap_costs=costs)
                                check([dict(a,trace_id=None) for a in answers]==reference,'all document receipts in original order')
                                metrics[key][phase]=measurement
                        for i,folder in enumerate(folders):
                            events=[r for raw in (folder/'audit.jsonl').read_bytes().splitlines()
                                    if (r:=json.loads(raw))['event']=='observe']
                            check(len(events)==(1 if cold else 2) and events[0]['task_work']['kernel_calls']>0,'real first compute')
                            if not cold:
                                check(events[1]['task_work']['result_cache_hit'] and events[1]['task_work']['kernel_calls']==0,'real result hit')
                            check(json.loads((folder/'close.json').read_bytes())['returncode']==0,'service exit')
                            for phase,event in zip(metrics[key],events,strict=True):
                                rec=metrics[key][phase]['jobs'][i]
                                rec.update(service_pid=event['pid'],kernel_calls=event['task_work']['kernel_calls'],
                                           result_cache_hit=event['task_work']['result_cache_hit'])
            result=dict(scenario=scenario,wave=wave+1,documents=names,modes=modes,cells=metrics,
                        model_sha256=digest(model),references=[digest(a) for a in reference])
            if overlap_models is not None:
                result['overlap_sha256'] = digest(overlap_models)
            write(path/'results.json',result)
            if not any(s['external'] for s in occupancy):
                write(published,dict(slot=path.name,result_sha256=sha(path/'results.json')))
                print(scenario,wave+1,flush=True)
                return result

    model_path=root/'NATIVE_MODEL.json'
    if overlap_only:
        check(model_path.is_file(), 'overlap follow-up requires the frozen first model')
    if not model_path.is_file():
        fits={}
        for kind in ('ready','cold'):
            phase='first' if kind=='ready' else 'cold'
            factors={'1':[],'2':[]}
            for i in range(2):
                row=window('calibration_'+kind,['G60','Assembly'],i,rotating([1,2],i))
                for width in (1,2):
                    costs=[historic[n][phase] for n in row['documents']]
                    predicted=sum(costs) if width==1 else max(costs)
                    factors[str(width)].append(row['cells'][str(width)][phase]['ns']/1e6/predicted)
            # Both documents already own their independent hosts. Cold lifecycle is included in each weight.
            fits[kind]=dict(factor={k:median(v) for k,v in factors.items()},overhead_ms={'1':0,'2':0},
                            lifecycle_ms={'2':0},worker_bytes={'2':json.loads((root/'MODEL.json').read_bytes())['worker_bytes']['2']})
        write(model_path,dict(models=fits,single_document_prior_ms=historic))
    model=json.loads(model_path.read_bytes())
    check(model['single_document_prior_ms']==historic,'frozen native priors')
    if overlap_only:
        design = json.loads((root / 'NATIVE_OVERLAP_PLAN.json').read_bytes())
        check(digest(model) == design['native_model'], 'original native model')
        fit = fit_overlap(root, design, model['models']['ready']['worker_bytes']['2'])
        frozen = root / 'NATIVE_OVERLAP_MODEL.json'
        if not frozen.exists():
            write(frozen, fit)
        check(json.loads(frozen.read_bytes()) == fit, 'unchanged overlap calibration')
        for name, documents in design['groups'].items():
            for i in range(design['rounds']):
                window(name, documents, i, rotating(design['arms'], i), model['models']['ready'], fit)
        return
    for scenario,names in [('ready',['G60','Assembly']),('mixed',['ContactGrid','G508']),('cold',['G60','Assembly'])]:
        for i in range(6):
            window(scenario,names,i,rotating([1,2,'auto'],i),model['models']['cold' if scenario=='cold' else 'ready'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('--overlap', action='store_true', help='run the separate ready-document hold-out')
    args = parser.parse_args()
    run(args.plan.resolve(), overlap_only=args.overlap)
