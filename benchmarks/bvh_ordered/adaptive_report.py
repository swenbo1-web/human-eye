"""Recheck complete receipts, repository and raw evidence for the 057 scheduling study."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from adaptive_pool import check, digest
from adaptive_router import calibrate
from adaptive_native import fit_overlap


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def paired(xs,ys):
    comparisons=list(zip(xs,ys,strict=True))
    return dict(serial_ms=median(xs)/1e6,arm_ms=median(ys)/1e6,
                saved_ms=median((x-y)/1e6 for x,y in comparisons),
                saved_pct=median(100*(1-y/x) for x,y in comparisons),faster=sum(y<x for x,y in comparisons),
                windows=len(xs))


def verified_model(root, plan):
    training = read(root/'TRAINING.json')
    samples = []
    for cell in training['cells']:
        if cell['width']==1:
            samples.extend(zip(cell['buckets'], cell['pair_ns'], strict=True))
    starts = {width: [] for width in (2, 4)}
    for pool in training['pools']:
        width = pool['width']
        check(len(pool['returncodes'])==width and not any(pool['returncodes']) and
              all(worker['source']==plan['installed']['source'] for worker in pool['ready']), 'calibration pool exit')
        starts[width].append(pool['start_ns']+pool['close_ns'])
    model = read(root/'MODEL.json')
    check(calibrate(samples, training['cells'], starts)==model, 'recompute frozen costs from calibration only')
    return model


def native_answers(folder,source):
    wire=[json.loads(x) for x in (folder/'wire.jsonl').read_bytes().splitlines()]
    requests={v['id']:v for v in wire if 'id' in v and 'method' in v}
    replies={v['id']:v['result'] for v in wire if 'result' in v}
    check(requests.keys()==replies.keys() and read(folder/'close.json')['returncode']==0,'stdio span and exit')
    meta=replies[1]['_meta']['human_eye']
    check(meta['source_file_count']==147 and meta['source_sha256']==source and meta['production_mode'],'native fixed entry')
    answers=[]
    for i,req in requests.items():
        if req['method']!='tools/call':
            continue
        check(req['params']['arguments']['include_image'] is False and req['params']['arguments']['response_detail']=='full','normal full request')
        result=replies[i]
        check(not result.get('isError') and [v['type'] for v in result['content']]==['text'],'no-image receipt')
        ans=json.loads(result['content'][0]['text'])
        check(ans['binding']['runtime_source_sha256']==source and ans['execution_authority'] is False and ans['status']=='complete','receipt binding')
        answers.append(dict(ans,trace_id=None))
    return answers


def native(root,plan):
    result={}
    receipts=0
    follow_up = read(root/'NATIVE_OVERLAP_PLAN.json')
    overlap_model = read(root/'NATIVE_OVERLAP_MODEL.json')
    native_model = read(root/'NATIVE_MODEL.json')
    check(digest(native_model) == follow_up['native_model'], 'frozen first native model')
    check(fit_overlap(root, follow_up, native_model['models']['ready']['worker_bytes']['2'])==overlap_model,
          'overlap costs recomputed from original calibration records')
    baseline_groups = ('calibration_ready','calibration_cold','ready','mixed','cold')
    scenes = read(HERE/'056_RESULTS.json')['plan']['scenes']
    for group in (*baseline_groups, *follow_up['groups']):
        waves=[]
        calibration = group.startswith('calibration')
        rounds=2 if calibration else follow_up['rounds'] if group in follow_up['groups'] else 6
        for i in range(rounds):
            window=root/'native'/group/str(i+1)
            accept=read(window/'accepted.json')
            slot=window/accept['slot']
            check(sha(slot/'results.json')==accept['result_sha256'],'native output digest')
            occupancy=read(slot/'occupancy.json')
            check(occupancy['samples'] and not occupancy['errors'] and
                  not any(v['external'] for v in occupancy['samples']),'native overlap')
            row=read(slot/'results.json')
            expected_model = None if calibration else native_model['models']['cold' if group=='cold' else 'ready']
            check(row['model_sha256'] == digest(expected_model), 'native model used in window')
            if group in follow_up['groups']:
                check(row['overlap_sha256'] == digest(overlap_model) and
                      row['documents'] == follow_up['groups'][group], 'held-out ready documents and cost model')
            references=[]
            for j,name in enumerate(row['documents']):
                scene=scenes[name]
                session=read(slot/f'doc_{j}'/'SESSION.json')
                close=read(next((slot/f'doc_{j}').glob('CLOSE_*.json')))
                check(session['asset_sha256']==scene['asset_sha256'] and close['process_reaped']
                      and close['protected_files_unchanged'] and close['source_file_unchanged']
                      and close['error'] is None and close['exit_code']==0,'host and protected source close')
                first=native_answers(slot/f'prime_{j}',plan['installed']['source'])
                check(len(first)==1 and digest(first[0])==row['references'][j],'native oracle')
                references.append(first[0])
            for arm,phases in row['cells'].items():
                for j,ref in enumerate(references):
                    answers=native_answers(slot/f'{arm}_{j}',plan['installed']['source'])
                    check(len(answers)==len(phases) and all(a==ref for a in answers),'all fields and original document order')
                    audit = [e for line in (slot/f'{arm}_{j}'/'audit.jsonl').read_bytes().splitlines()
                             if (e := json.loads(line))['event']=='observe']
                    for (phase, measurement), event in zip(phases.items(), audit, strict=True):
                        work = event['task_work']
                        job = measurement['jobs'][j]
                        check(job['service_pid']==event['pid'] and job['kernel_calls']==work['kernel_calls']
                              and job['result_cache_hit']==work['result_cache_hit'], 'native compute record')
                        if phase=='repeat':
                            check(work['kernel_calls']==0 and work['result_cache_hit'], 'verified native cache hit')
                        else:
                            check(work['kernel_calls']>0, 'verified first geometry work')
                    receipts+=len(answers)
                for measure in phases.values():
                    check(len({j['service_pid'] for j in measure['jobs']})==len(references),'process separation')
            waves.append(row)
        result[group]=dict(rows=waves,phases={})
        for ph in waves[0]['cells']['1']:
            stats={}
            for arm in waves[0]['cells']:
                cells=[w['cells'][arm][ph] for w in waves]
                stats[arm]=dict(makespan=paired([w['cells']['1'][ph]['ns'] for w in waves],[c['ns'] for c in cells]),
                                to_receipts=paired([w['cells']['1'][ph]['receipt_ns'] for w in waves],[c['receipt_ns'] for c in cells]),
                                widths=[c['width'] for c in cells],
                                per_document_rpc_ms=[median(c['jobs'][i]['rpc_ns'] for c in cells)/1e6 for i in range(2)])
            result[group]['phases'][ph]=stats
    return result,receipts


def offline(root,plan,model):
    output={}
    calls=0
    for temp in ('ready','cold'):
        count=plan['offline_warm_rounds'] if temp=='ready' else plan['offline_cold_rounds']
        waves=[read(root/f'{temp}_{i:02d}.json') for i in range(1,count+1)]
        check(all(w['model_sha256']==digest(model) for w in waves),'held-out frozen predictor')
        if temp=='ready':
            for w in waves:
                pool=w['pool']
                check(len(pool['returncodes'])==len(pool['ready'])==4 and not any(pool['returncodes']) and
                      all(p['source']==plan['installed']['source'] for p in pool['ready']), 'resident pool binding and exit')
        check(all(w['inventory']==waves[0]['inventory'] for w in waves), 'frozen cases and oracles')
        results={}
        for name,case in waves[0]['cases'].items():
            arms={}
            for code in (1,2,4,'auto'):
                measures=[next(r for r in w['cases'][name]['modes'] if r['requested']==code) for w in waves]
                base=[next(r['ns'] for r in w['cases'][name]['modes'] if r['requested']==1) for w in waves]
                calls+=sum(len(r['pair_ns']) for r in measures)
                check(all(len(r['pair_ns'])==case['tickets'] and not any(r['returncodes']) for r in measures),'offline counts and exits')
                stats=paired(base,[r['ns'] for r in measures])
                rows=[]
                for r in measures:
                    lanes=r['lanes']
                    span=max(l['end_ns'] for l in lanes)-min(l['start_ns'] for l in lanes)
                    rows.append(dict(width=r['width'],ns=r['ns'],decision=r['decision'],startup_ns=r['startup_ns'],close_ns=r['close_ns'],
                            tx_bytes=sum(l.get('tx_bytes',0) for l in lanes),rx_bytes=sum(l.get('rx_bytes',0) for l in lanes),
                            lane_cpu_per_span=sum(l['cpu_ns'] for l in lanes)/span,
                            working_set_bytes=sum(l.get('working_set',0) for l in lanes),span_ns=span))
                arms[str(code)]=dict(timing=stats,windows=rows)
            results[name]=dict(tickets=case['tickets'],arms=arms)
        output[temp]=results
    return output,calls,waves[0]['inventory']


def main():
    pa=argparse.ArgumentParser(description=__doc__)
    pa.add_argument('root',type=Path)
    pa.add_argument('output',type=Path)
    args=pa.parse_args()
    root=args.root.resolve()
    plan=read(root/'PLAN.json')
    wheel_dir=Path(plan['archive'])/'install'/'build'
    wheels=list(wheel_dir.glob(f"*-{plan['installed']['version']}-*.whl"))
    check(len(wheels)==1 and sha(wheels[0])==plan['installed']['wheel'] and
          sha(Path(plan['release'])/'admin'/'target_runtime_entry.py')==plan['installed']['entry'],
          'installed distribution and fixed entry')
    model=verified_model(root,plan)
    comparisons,calls,inventory=offline(root,plan,model)
    live,receipts=native(root,plan)
    design=read(root/'SUPPLEMENT.json')
    waves=[read(root/f'queue_{i:02d}.json') for i in range(1,design['rounds']+1)]
    check(all(w['model_sha256']==digest(model) for w in waves),'stream predictor')
    queued={}
    for slot in design['slots']:
        series=[w['cases'][slot['name']] for w in waves]
        for cells in series:
            check(all(len(r['parts_ns'])==slot['batches'] and not any(r['returncodes']) for r in cells),
                  'all committed batches and owned process exits')
        times={k:[next(x['ns'] for x in group if x['arm']==k) for group in series] for k in design['arms']}
        queued[slot['name']]=dict(timing={k:paired(times['serial'],v) for k,v in times.items()},windows=series)
    history={}
    files={'nearest_038':'verification/m6_nearest_windows_spawn_038/REPORT.md',
           'independent_039':'verification/m6_independent_pair_dual_spawn_039/LIVE_SCIENCE_004_REPORT.md',
           'factorial_040':'verification/m3_bvh_deep_compare_040/REPORT.md'}
    for k,path in files.items():
        commit=plan['history'][k]
        data=subprocess.check_output(['git','show',commit+':'+path],cwd=HERE)
        history[k]=dict(commit=commit,path=path,sha256=hashlib.sha256(data).hexdigest())
    index={p.relative_to(root).as_posix():sha(p) for p in sorted(root.rglob('*')) if p.is_file() and p.name!='INDEX.json'}
    (root/'INDEX.json').write_bytes((json.dumps(index,indent=2)+'\n').encode())
    controls=read(root/'CONTROLS.json')
    controls['worker_recovery']=read(root/'RECOVERY.json')
    recovery=controls['worker_recovery']
    check(any(recovery['failed_codes']) and not any(recovery['replacement_codes']) and
          recovery['recovered_pairs']==8, 'rejected whole batch and recovered on fresh workers')
    expired=controls['guards']['expired']
    check(expired['joined'] and len(expired['codes'])==2, 'expired native workers reaped')
    final=dict(plan=plan,model=model,native_model=read(root/'NATIVE_MODEL.json'),history=history,
               overlap_design=read(root/'NATIVE_OVERLAP_PLAN.json'),overlap_model=read(root/'NATIVE_OVERLAP_MODEL.json'),
               raw=dict(directory=str(root),count=len(index),index_sha256=sha(root/'INDEX.json')),
               pair_matrix=comparisons,pair_inventory=inventory,verified_timed_pairs=calls,native=live,measured_stdio_receipts=receipts,
               queue_design=design,queue=queued,controls=controls)
    args.output.write_bytes((json.dumps(final,indent=2,allow_nan=False)+'\n').encode())
    print('verified',calls,'measured pair returns and',receipts,'full stdio receipts;',len(index),'indexed files')


if __name__=='__main__':
    main()
