"""Read this run only: pair feed export, clocks, actual Work and scope notes."""
from __future__ import annotations
from collections import Counter
import hashlib
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
RAW=Path('D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001/serial')
CONTROL=RAW.parent/'certificate/controls_001/RESULT.json'

def read(p):return json.loads(Path(p).read_bytes())
def pin(p):
    p=Path(p).resolve(strict=True)
    with p.open('rb')as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=sha)
def save(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n')as f:json.dump(x,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
    return pin(p)
def add(c,w):
    for k,v in w.items():
        if type(v)is int:c[k]+=v

def export(family,feed):
    names={}
    for ref in feed['packets']:
        p=read(ref['path'])['packet']
        for r in p.get('coverage',[]):
            oid=r.get('object_id');name=r.get('name')
            if oid and name:names[oid]=name
        capture=p.get('capture',{})
        for r in capture.get('meshes',[]):
            if r.get('object_id')and r.get('name'):names[r['object_id']]=r['name']
    with np.load(feed['arrays']['path'],allow_pickle=False)as arrays:
        tasks=[]
        for t in feed['tasks']:
            if t['request_label']!='nearest':continue
            x={k:v for k,v in t.items()if k not in ('left','right')}
            for side in ('left','right'):
                ref=t[side];key=ref['array_key'];v=arrays[key+'_vertices'];f=arrays[key+'_faces']
                x[side]=dict(ref, name=names.get(ref['object_id'],ref.get('name')),vertices=v.tolist(),faces=f.tolist(),
                    vertices_dtype=v.dtype.str,faces_dtype=f.dtype.str,original_native_face_order_preserved=True)
            x['original_options_descriptor'].update(selected_solver_path=t['expected_result'].get('work',{}).get('solver_path'),
                prepared_state_absent=not any(k in t['entry_option_state']for k in ('_prepared_pair','_prepared_trees','_boundary_contact')))
            if '_mesh_cache'in x['original_options_descriptor']:
                x['original_options_descriptor']['_mesh_cache_ignored_by_selected_032']=x['original_options_descriptor']['selected_solver_path']=='032'
            tasks.append(x)
    cold_ranks=[r for r in feed['ranks']if tasks and tasks[0]['start_ns']<=r['stage']['start_ns']<=tasks[-1]['end_ns']+2_000_000_000]
    # The first stock rank follows the cold calls, before the next request.
    rank=next((r for r in feed['ranks']if tasks and r['stage']['start_ns']>=tasks[-1]['end_ns']),None)
    value=dict(schema='m6-r3-pair-parallel-normalized-cold-nearest-v1',family=family,source=pin(RAW/'attempt_001'/family/'diagnostic/CORRELATED_PAIR_BUNDLE.json'),
        arrays=feed['arrays'],tasks=tasks,expected_rank=rank['result']if rank else None,rank_source=rank,
        request=feed['requests']['nearest'],request_deadline_s=30,original_actual_request_deadline_monotonic_s=tasks[0].get('original_request_budget')if tasks else None,
        costs=dict(task_kernel_ns={t['task_id']:t['wall_ns']for t in tasks},scope='actual diagnostic outer measure invocation, including small entry bookkeeping; nested stage timers retained separately'),
        official_source_sha256=read(RAW/'PLAN_02.json')['arms']['untouched']['source_sha256'],diagnostic_identity=feed['identity'],
        original_work_and_result_preserved=True,offline_authority='Only a separately authorized offline batch; no ordinary deadline renewal or future pair-admission claim',
        all_arrays_are_actual_captured_world_metres=True)
    return save(RAW/'exports'/f'{family}_NEAREST_TASKS.json',value)

def main():
    plan=read(RAW/'PLAN_02.json');result=read(RAW/'attempt_001/RESULTS.json');assert result['status']=='pass'
    controls=read(CONTROL)if CONTROL.exists()else{}
    interval=(controls.get('started_ns',196104893265200),controls.get('ended_ns',196104977998100))
    groups={};overlaps=[];exports={}
    for family in plan['order']:
        folder=RAW/'attempt_001'/family;group=read(folder/'GROUP.json');cells={}
        feed=read(folder/'diagnostic/CORRELATED_PAIR_BUNDLE.json')
        if family in ('G508','D48'):exports[family]=export(family,feed)
        for which in plan['arm_order']:
            cell=read(folder/which/'CELL.json');logs=[json.loads(x)for x in(folder/which/'client/AUDIT.jsonl').read_bytes().splitlines()if x]
            rows=[]
            for r in cell['rows']:
                start,end=r['timing']['started_ns'],r['body_decoded_ns'];overlap=max(0,min(end,interval[1])-max(start,interval[0]))
                if overlap:overlaps.append(dict(family=family,arm=which,label=r['label'],overlap_ns=overlap))
                task=[t for t in feed['tasks']if t['request_label']==r['label']]if which=='diagnostic'else[]
                raw_events=[e for e in logs if e.get('event')=='observe'and e.get('request_id')==r['telemetry'].get('request_id')]
                work=r['telemetry']['work'];summed=Counter();routes=Counter();pair_rows=[]
                for item in work:
                    details=item.get('pairs',{})
                    for key,v in details.items()if isinstance(details,dict)else enumerate(details):
                        sw=v.get('surface_work',{});add(summed,sw)
                        if sw:routes[sw.get('solver_path','not_published')]+=1
                        pair_rows.append(dict(pair_key=key,cache_hit=v.get('surface_pair_cache_hit'),surface_work=sw))
                if which=='diagnostic':
                    ds=Counter();dr=Counter()
                    for t in task:add(ds,t['expected_result'].get('work',{}));dr[t['expected_result'].get('work',{}).get('solver_path','not_published')]+=1
                else:ds=dr=None
                rows.append(dict(label=r['label'],request=plan['cases'][family]['requests'][r['label']],
                    actual_business_ns=end-start,start_ns=start,end_ns=end,status=r['result']['status'],coverage=r['result'].get('coverage'),
                    original_public=r['result'],trace=r['telemetry'],original_work=work if work else None,
                    summed_surface_integer_work=dict(summed)if work else None,actual_routes=dict(routes)if work else None,
                    pair_rows=pair_rows if work else None,diagnostic_true_solver_calls=len(task)if which=='diagnostic'else None,
                    diagnostic_sum_actual_work=dict(ds)if ds is not None else None,diagnostic_paths=dict(dr)if dr is not None else None,
                    diagnostic_solver_ns=sum(t['wall_ns']for t in task)if which=='diagnostic'else None,
                    diagnostic_timed_stages=[s for s in feed['stages']if start<=s['start_ns']<=s['end_ns']<=end]if which=='diagnostic'else None,
                    task_times=[dict(task_id=t['task_id'],object_ids=[t['left']['object_id'],t['right']['object_id']],path=t['expected_result'].get('work',{}).get('solver_path'),
                        wall_ns=t['wall_ns'],result=t['expected_result'],native_tree_returns=t.get('native_tree_returns'))for t in task],
                    control_overlap_ns=overlap))
            lifecycle=cell.get('lifecycle');processes=lifecycle['processes']if lifecycle else cell.get('processes',{})
            unique={(p['pid'],p['creation_time_100ns']):p for p in processes.values()}
            os_ns=lifecycle['os_survival_ns']if lifecycle else cell.get('os_survival_ns')
            last=rows[-1]['end_ns'];events={e['name']:e['at_ns']for e in lifecycle['events']}if lifecycle else{}
            spans=dict(last_business_to_stdin_close_ns=events.get('stdin_close_begin',last)-last if lifecycle else None,
                original_EOF_wait_ns=events['wrapper_wait_end']-events['wrapper_wait_begin']if lifecycle else None,
                reader_join_ns=events['reader_join_end']-events['reader_join_begin']if lifecycle else None,
                raw_wire_archive_ns=lifecycle['archive']['closed_ns']-lifecycle['archive']['started_ns']if lifecycle else None,
                source='original process boundary memory marks; missing Yanyite fields remain null')
            cells[which]=dict(valid=cell['valid'],source_sha256=plan['arms'][which]['source_sha256'],rows=rows,
                contiguous_business_chain_ns=cell['business_chain_ns'],client_creation_through_record_end_ns=cell['ended_ns']-cell['started_ns'],
                actual_OS_survival_ns=os_ns,lifecycle=spans,full_original_lifecycle=lifecycle,
                lifetime_CPU_s=sum(p['kernel_100ns']+p['user_100ns']for p in unique.values())/1e7,
                process_boundary_before=cell['product_before'],process_boundary_after=cell['product_after'])
        delta={}
        for u,d in zip(cells['untouched']['rows'],cells['diagnostic']['rows']):
            delta[u['label']]=dict(untouched_ns=u['actual_business_ns'],diagnostic_ns=d['actual_business_ns'],
                diagnostic_minus_untouched_ns=d['actual_business_ns']-u['actual_business_ns'],relative=d['actual_business_ns']/u['actual_business_ns']-1,
                recorded_integer_Work_equal=(u['summed_surface_integer_work']==d['diagnostic_sum_actual_work'])if u['summed_surface_integer_work']is not None else None,
                interpretation='One descriptive paired observation; includes natural host/runtime variation, cannot causally attribute all change to instrumentation')
        groups[family]=dict(cells=cells,paired_diagnostic_effect=delta,GUI_original_close=group['close'],
            GUI_full_ns=group['ended_ns']-group['started_ns'],all_native_and_public_checks_pass=group['valid'])
    summary=dict(schema='m6-r3-pair-parallel-serial-summary-v1',status='pass',plan=pin(RAW/'PLAN_02.json'),results=pin(RAW/'attempt_001/RESULTS.json'),groups=groups,exports=exports,
        independent_control_overlap=dict(source=pin(CONTROL)if CONTROL.exists()else None,start_ns=interval[0],end_ns=interval[1],wall_ns=interval[1]-interval[0],
            clock='same-host Windows perf_counter_ns/QPC monotonic',business_intersections=overlaps,
            interpretation='Retain any actual intersection. No sample removed or rerun; this first-phase diagnostic is descriptive.'),
        source_scope='Official unmodified F7075... compared with separately identified diagnostic145 copy; only callback/timers, unchanged algorithm options/Work/absolute deadline',
        unknown_is_not_zero=['Yanyite original public replies do not expose Work or shell-stage detail; those remain absent for untouched arm.',
            'Only diagnostic actual solver Work is known there. No closed-solid-relation was requested by any of these first-phase queries.',
            'Nested function durations overlap and may not be added; diagnostic outer invocation includes its entry bookkeeping.',
            'Native linear/zero-reuse best_pair is not invented when no tree callback occurred.'],
        new_parallel_calls=0,new_ETW=0,production_changed=False,report_source=pin(__file__))
    print(save(RAW/'SUMMARY.json',summary))
    print(save(HERE/'SUMMARY.json',dict(status='pass',raw=pin(RAW/'SUMMARY.json'),exports=exports)))

if __name__=='__main__':main()
