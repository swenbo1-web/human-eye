"""039 independent raw-QPC scheduler/task interval fusion, with closed failure.

This module reads already captured artifacts only. It never starts tracing,
loads a kernel, queries a live process, requests elevation or changes affinity.
Intervals are half open. PID attribution uses kernel ThreadStart/End lifetimes,
never the CSwitch event header's emitting process or a periodic sample.
"""
from __future__ import annotations
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import struct
import time
import uuid

HERE=Path(__file__).resolve().parent
OUT=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/recovery/verify')
THREAD_GUID='3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c'
LOST_EVENT_GUID='6a399ae0-4bc6-4de9-870b-3657f8947e7e'
REPAIR_CONFIG_SHA256='4a2d85555ba6b2b456e6a8c285844b228a6334b2996eff97cb12e1fff4bd8530'
REPAIR_SESSION='HumanEye039RecoverySchedulingRepair002'
REPAIR_CLEANUP_REGISTRY={
    'repair_002':(REPAIR_CONFIG_SHA256,REPAIR_SESSION),
    'repair_003':('a75d049ce0b568c28f35887b4258cc5bdc78f3c2657fd6f3d44963713f7afcc0',
                  'HumanEye039RecoverySchedulingRepair003'),
}
CONTROLTRACE_REFERENCE='https://learn.microsoft.com/en-us/windows/win32/api/evntrace/nf-evntrace-controltracew'


class InvalidTrace(ValueError):
    pass


def need(value,reason):
    if not value:raise InvalidTrace(reason)


def integer(value,reason,minimum=0):
    need(type(value)is int and value>=minimum,reason)
    return value


def read(path):return json.loads(Path(path).read_bytes())
def artifact(path):
    p=Path(path).resolve(strict=True);b=p.read_bytes()
    return {'path':str(p),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}


def checked(ref):
    need(type(ref)is dict and all(k in ref for k in('path','bytes','sha256')),'missing_source_artifact')
    actual=artifact(ref['path'])
    need(all(actual[k]==ref[k]for k in('bytes','sha256')),'source_artifact_identity_changed:'+str(ref['path']))
    return Path(actual['path'])


def jsonl(path):
    result=[]
    for number,line in enumerate(Path(path).read_bytes().splitlines(),1):
        if line.strip():
            try:result.append(json.loads(line))
            except Exception as exc:raise InvalidTrace('invalid_source_jsonl_line:'+str(number))from exc
    return result


def topology_from_bytes(raw):
    rows=[];offset=0
    while offset<len(raw):
        need(offset+48<=len(raw),'truncated_native_topology')
        relation,size=struct.unpack_from('<II',raw,offset)
        need(relation==0 and size>=48 and offset+size<=len(raw),'invalid_native_processor_core_record')
        group_count=struct.unpack_from('<H',raw,offset+30)[0]
        need(group_count>=1 and size>=32+16*group_count,'invalid_native_processor_core_group_count')
        physical=len(rows);members=[]
        for k in range(group_count):
            mask,group=struct.unpack_from('<QH',raw,offset+32+16*k)
            for cpu in range(64):
                if mask>>cpu&1:members.append((group,cpu))
        need(len(members)==2,'expected_two_logical_siblings_per_physical_core')
        rows.append({'physical_core_id':physical,'members':members,'raw_record_offset':offset,'raw_record_bytes':size})
        offset+=size
    need(len(rows)==6 and offset==len(raw),'expected_six_complete_native_physical_cores')
    mapping={}
    for row in rows:
        for key in row['members']:
            need(key not in mapping,'logical_processor_in_multiple_physical_cores')
            mapping[key]=row['physical_core_id']
    need(set(mapping)=={(0,i)for i in range(12)},'expected_group_zero_twelve_logical_processors')
    return mapping,rows


def union(intervals):
    result=[]
    for start,end in sorted(intervals):
        need(start<end,'nonpositive_union_member')
        if result and start<=result[-1][1]:result[-1][1]=max(result[-1][1],end)
        else:result.append([start,end])
    return result


def _provider(row):return str(row.get('provider','')).lower().strip('{}')


def _source_events(switches,threads,records):
    """Independently check source rows and the stable raw payload identity fields."""
    by_index={}
    for row in records:
        index=integer(row.get('record_index'),'source_record_missing_index')
        need(index not in by_index,'duplicate_raw_source_record_index')
        by_index[index]=row
    seen=set()
    for kind,rows in(('switch',switches),('thread',threads)):
        for row in rows:
            index=integer(row.get('record_index'),'normalized_event_missing_source_record')
            need(index in by_index and index not in seen,'missing_or_duplicate_normalized_source_event')
            seen.add(index);raw=by_index[index]
            for key in('qpc','provider','version','opcode','raw_user_data_hex'):
                need(row.get(key)==raw.get(key),'normalized_event_differs_from_raw_source:'+key)
            need(_provider(row)==THREAD_GUID,'unsupported_scheduler_provider')
            need(row.get('version')in(2,3,4)or(kind=='switch'and row.get('version')==5),
                 'unsupported_thread_or_switch_payload_version')
            try:header=bytes.fromhex(raw['raw_event_header_hex']);context=bytes.fromhex(raw['buffer_context_hex'])
            except Exception as exc:raise InvalidTrace('missing_or_invalid_raw_event_header')from exc
            need(len(header)==80 and len(context)==4,'raw_event_header_or_buffer_context_size')
            need(struct.unpack_from('<q',header,16)[0]==row['qpc'],'raw_header_QPC_mismatch')
            need(str(uuid.UUID(bytes_le=header[24:40]))==_provider(row),'raw_header_provider_mismatch')
            need((header[42],header[45])==(row['version'],row['opcode']),'raw_header_version_opcode_mismatch')
            flags=struct.unpack_from('<H',header,4)[0]
            need(flags==raw.get('flags'),'raw_header_flags_mismatch')
            native_cpu=struct.unpack_from('<H',context)[0]if flags&0x200 else context[0]
            need(raw.get('group')==0 and raw.get('cpu')==native_cpu,'raw_buffer_processor_mismatch')
            try:data=bytes.fromhex(row['raw_user_data_hex'])
            except Exception as exc:raise InvalidTrace('invalid_scheduler_raw_payload_hex')from exc
            need(len(data)>=8,'short_scheduler_payload')
            if kind=='switch':
                valid_length=(row.get('version')in(2,3,4)and len(data)>=24)or(row.get('version')==5 and len(data)==28)
                need(row.get('opcode')==36 and valid_length,'not_a_supported_raw_context_switch')
                new,old=struct.unpack_from('<II',data)
                need((new,old)==(row.get('new_tid'),row.get('old_tid')),'CSwitch_native_TID_payload_mismatch')
                for key in('group','cpu'):need(row.get(key)==raw.get(key),'normalized_switch_processor_changed')
            else:
                expected={1:'start',2:'end',3:'dcstart',4:'dcend'}
                need(expected.get(row.get('opcode'))==row.get('kind'),'Thread_lifecycle_opcode_mismatch')
                pid,tid=struct.unpack_from('<II',data)
                need((pid,tid)==(row.get('pid'),row.get('tid')),'Thread_native_PID_TID_payload_mismatch')
    # No source CSwitch or thread lifecycle record may be silently filtered.
    raw_relevant={i for i,r in by_index.items()if _provider(r)==THREAD_GUID and r.get('opcode')in(1,2,3,4,36)}
    need(seen==raw_relevant,'raw_thread_or_switch_records_omitted_from_parse')
    # EventTrace opcode32 is an extension event, not Lost_Event. Authenticate
    # the actual native provider/opcode from each raw header before deciding;
    # normalized labels cannot hide or fabricate a loss marker.
    for row in records:
        try:header=bytes.fromhex(row['raw_event_header_hex'])
        except Exception as exc:raise InvalidTrace('missing_or_invalid_raw_event_header')from exc
        need(len(header)==80,'raw_event_header_size')
        native_provider=str(uuid.UUID(bytes_le=header[24:40]));native_version=header[42];native_opcode=header[45]
        if native_provider==LOST_EVENT_GUID or _provider(row)==LOST_EVENT_GUID:
            need((_provider(row),row.get('version'),row.get('opcode'))==(native_provider,native_version,native_opcode),
                 'loss_marker_label_differs_from_raw_source')
            need(native_opcode not in(32,33,34),'raw_trace_lost_event_record')


def _lifetimes(threads):
    live={};result={};seen=set()
    for row in sorted(threads,key=lambda r:(r['qpc'],r['record_index'])):
        qpc=integer(row.get('qpc'),'invalid_thread_qpc');tid=integer(row.get('tid'),'invalid_native_thread_id')
        pid=integer(row.get('pid'),'invalid_native_thread_pid');kind=row.get('kind')
        need(row['record_index']not in seen,'duplicate_thread_event');seen.add(row['record_index'])
        if tid==0:
            need(pid==0,'idle_native_TID_has_nonidle_PID')
            continue
        prior=live.get(tid)
        if kind=='start':
            need(prior is None,'native_TID_reused_without_observed_end')
            item={'pid':pid,'tid':tid,'start_qpc':qpc,'end_qpc':None,
                  'start_record':row['record_index'],'end_record':None,'start_kind':'start','end_kind':None}
            result.setdefault(tid,[]).append(item);live[tid]=item
        elif kind=='dcstart':
            if prior is None:
                item={'pid':pid,'tid':tid,'start_qpc':qpc,'end_qpc':None,
                      'start_record':row['record_index'],'end_record':None,'start_kind':'dcstart','end_kind':None}
                result.setdefault(tid,[]).append(item);live[tid]=item
            else:need(prior['pid']==pid,'DCStart_conflicts_with_observed_thread_owner')
        elif kind=='end':
            if prior is None:
                # A pre-existing, unrelated thread may exit before rundown.
                result.setdefault(tid,[]).append({'pid':pid,'tid':tid,'start_qpc':None,'end_qpc':qpc,
                    'start_record':None,'end_record':row['record_index'],'start_kind':None,'end_kind':'end'})
            else:
                need(prior['pid']==pid and prior['start_qpc']<=qpc,'ThreadEnd_owner_or_time_mismatch')
                prior.update(end_qpc=qpc,end_record=row['record_index'],end_kind='end');del live[tid]
        elif kind=='dcend':
            if prior is not None:need(prior['pid']==pid,'DCEnd_conflicts_with_observed_thread_owner')
        else:raise InvalidTrace('unsupported_thread_lifecycle_kind')
    return result


def _run_intervals(switches,cpu_map,start,end):
    per_cpu={key:[]for key in cpu_map}
    seen=set()
    for row in switches:
        key=(integer(row.get('group'),'invalid_processor_group'),integer(row.get('cpu'),'invalid_processor_number'))
        need(key in per_cpu,'switch_processor_absent_from_native_topology')
        integer(row.get('qpc'),'invalid_switch_qpc');integer(row.get('old_tid'),'invalid_old_native_tid');integer(row.get('new_tid'),'invalid_new_native_tid')
        need(row['record_index']not in seen,'duplicate_switch_record');seen.add(row['record_index']);per_cpu[key].append(row)
    runs=[];prefixes=[]
    for key,rows in per_cpu.items():
        rows.sort(key=lambda r:(r['qpc'],r['record_index']))
        if not rows:
            prefixes.append({'group':key[0],'cpu':key[1],'start_qpc':start,'end_qpc':end,'old_tid_at_first_switch':None})
            continue
        first=rows[0]
        if first['qpc']>start:prefixes.append({'group':key[0],'cpu':key[1],'start_qpc':start,'end_qpc':min(end,first['qpc']),
                                               'old_tid_at_first_switch':first['old_tid']})
        for i,row in enumerate(rows):
            after=rows[i+1]if i+1<len(rows)else None
            if after is not None:need(after['old_tid']==row['new_tid'],'CPU_context_switch_state_chain_discontinuity')
            lo=max(start,row['qpc']);hi=min(end,after['qpc']if after else end)
            if lo<hi:runs.append({'group':key[0],'cpu':key[1],'physical_core_id':cpu_map[key],
                'tid':row['new_tid'],'claimed_pid':row.get('new_pid'),
                'claimed_out_pid':None if after is None else after.get('old_pid'),
                'start_qpc':lo,'end_qpc':hi,'switch_in_record':row['record_index'],
                'switch_out_record':None if after is None else after['record_index'],
                'right_boundary':'guaranteed_active_trace_end'if after is None else'next_raw_CSwitch'})
    return runs,prefixes


def verify_documents(parse,tasks,switches,threads,records,topology_bytes,*,synthetic=False,require_overlap=None):
    """Pure verifier used by synthetic tests; synthetic evidence cannot qualify."""
    started=time.perf_counter()
    try:
        clock=parse.get('clock',{});other=tasks.get('clock',{})
        need(clock.get('kind')=='QPC'and clock.get('raw_timestamp')is True,'raw_ETW_QPC_clock_required')
        frequency=integer(clock.get('frequency_hz'),'missing_QPC_frequency',1)
        need(parse.get('status')=='parsed_complete','ETL_parser_did_not_complete')
        header=parse.get('header',{})
        need(header.get('PerfFreq')==frequency and header.get('ReservedFlags')==1,'raw_QPC_header_not_confirmed')
        need(parse.get('ProcessTrace_returncode')==0 and parse.get('CloseTrace_returncode')==0,'native_ETL_reader_did_not_complete')
        need(other.get('kind')=='QPC'and other.get('raw_timestamp')is True and other.get('frequency_hz')==frequency,
             'task_clock_not_proved_same_raw_QPC')
        trace=parse.get('trace',{})
        start=integer(trace.get('start_qpc'),'missing_guaranteed_trace_start')
        end=integer(trace.get('end_qpc'),'missing_guaranteed_trace_end');need(start<end,'empty_trace_active_interval')
        need(trace.get('bounds_kind')=='guaranteed_active_interior','trace_bounds_not_guaranteed_active_interior')
        for key in('events_lost','buffers_lost'):
            need(type(trace.get(key))is int and trace[key]==0,'trace_loss_or_missing_counter:'+key)
        losses=trace.get('loss_fields')
        need(type(losses)is dict and losses and all(type(v)is int and v==0 for v in losses.values()),'trace_loss_fields_nonzero_or_missing')
        errors=trace.get('parse_errors')
        need((type(errors)is int and errors==0)or(type(errors)is list and not errors),'parse_errors_or_missing_count')
        need(parse.get('switch_source')=='raw_context_switch_events','samples_or_unproved_switch_source_rejected')
        cpu_map,topology=topology_from_bytes(topology_bytes)
        claimed={}
        for row in parse.get('topology',[]):
            key=(row.get('group'),row.get('logical_processor'));need(key not in claimed,'duplicate_claimed_logical_processor')
            claimed[key]=row.get('physical_core_id')
        need(claimed==cpu_map,'parsed_topology_differs_from_native_core_records')
        _source_events(switches,threads,records)
        lifetimes=_lifetimes(threads)
        runs,prefixes=_run_intervals(switches,cpu_map,start,end)
        task_rows=tasks.get('tasks');need(type(task_rows)is list and task_rows,'actual_native_task_boundaries_required')
        arm=tasks.get('arm')
        need(arm in('A','S1','S2'),'explicit_arm_required_for_worker_and_overlap_gate')
        expected_workers=2 if arm=='S2'else 1
        require_overlap=(arm=='S2')if require_overlap is None else require_overlap
        need(arm!='S2'or require_overlap,'S2_cannot_disable_positive_overlap_gate')
        identities=set();workers={};clipped=[];boundaries=[]
        for task in task_rows:
            task_id=task.get('invocation_id',task.get('task_id'))
            need(type(task_id)is str and task_id and task_id not in identities,'missing_or_duplicate_task_invocation')
            identities.add(task_id);worker=str(task.get('worker_id'))
            need(worker not in('None',''),'worker_identity_missing')
            pid=integer(task.get('pid'),'native_worker_PID_required',1);tid=integer(task.get('tid'),'native_worker_TID_required',1)
            lo=integer(task.get('start_qpc'),'actual_kernel_start_QPC_required');hi=integer(task.get('end_qpc'),'actual_kernel_end_QPC_required')
            need(start<=lo<hi<=end,'task_outside_guaranteed_active_trace_boundary')
            need(task.get('source_record')is not None,'task_boundary_source_record_required')
            ownership=[life for life in lifetimes.get(tid,[])if life['pid']==pid and life['start_kind']=='start'
                and life['end_kind']=='end'and start<=life['start_qpc']<=lo<hi<=life['end_qpc']<=end]
            need(len(ownership)==1,'task_PID_TID_not_bounded_by_unique_actual_ThreadStart_End')
            life=ownership[0];workers.setdefault(worker,set()).add((pid,tid))
            for prefix in prefixes:
                need(not(prefix['old_tid_at_first_switch']==tid and prefix['start_qpc']<hi and lo<prefix['end_qpc']),
                     'required_thread_runs_into_unresolved_CPU_prefix')
            pieces=[]
            for run in runs:
                if run['tid']!=tid:continue
                left=max(lo,run['start_qpc']);right=min(hi,run['end_qpc'])
                if left>=right:continue
                need(run['claimed_pid']in(None,pid),'switch_claimed_PID_disagrees_with_lifetime')
                need(run['claimed_out_pid']in(None,pid),'switch_out_claimed_PID_disagrees_with_lifetime')
                piece={**run,'start_qpc':left,'end_qpc':right,'pid':pid,'worker_id':worker,'task_id':task_id,
                       'thread_start_record':life['start_record'],'thread_end_record':life['end_record'],
                       'task_source_record':task['source_record']}
                pieces.append(piece);clipped.append(piece)
            need(pieces,'task_has_no_observed_scheduler_running_interval')
            boundaries.append({'task_id':task_id,'worker_id':worker,'pid':pid,'tid':tid,
                'start_qpc':lo,'end_qpc':hi,'thread_start_record':life['start_record'],'thread_end_record':life['end_record'],
                'running_ticks':sum(p['end_qpc']-p['start_qpc']for p in pieces),'source_record':task['source_record']})
        need(len(workers)==expected_workers and all(len(v)==1 for v in workers.values()),'expected_stable_native_worker_thread_count')
        need(len(set(next(iter(v))[0]for v in workers.values()))==expected_workers,'workers_must_be_distinct_native_processes')
        if arm=='A':need(set(workers)=={'A'},'A_native_worker_label_required')
        else:need(set(workers)=={str(i)for i in range(expected_workers)},'expected_spawn_worker_labels')
        # A native thread and one worker cannot execute two positive intervals at once.
        for key in('tid','worker_id'):
            groups={}
            for piece in clipped:groups.setdefault(piece[key],[]).append(piece)
            for pieces in groups.values():
                pieces.sort(key=lambda p:(p['start_qpc'],p['end_qpc']))
                for a,b in zip(pieces,pieces[1:]):need(a['end_qpc']<=b['start_qpc'],'same_thread_or_worker_overlapping_run_intervals')
        intersections=[];same_core=[]
        for i,a in enumerate(clipped):
            for b in clipped[i+1:]:
                if a['worker_id']==b['worker_id']:continue
                lo=max(a['start_qpc'],b['start_qpc']);hi=min(a['end_qpc'],b['end_qpc'])
                if lo>=hi:continue
                row={'start_qpc':lo,'end_qpc':hi,'workers':[a['worker_id'],b['worker_id']],
                    'tasks':[a['task_id'],b['task_id']],'native_PIDs':[a['pid'],b['pid']],'native_TIDs':[a['tid'],b['tid']],
                    'logical_processors':[[a['group'],a['cpu']],[b['group'],b['cpu']]],
                    'physical_cores':[a['physical_core_id'],b['physical_core_id']],
                    'source_switch_in_records':[a['switch_in_record'],b['switch_in_record']],
                    'source_switch_out_records':[a['switch_out_record'],b['switch_out_record']]}
                (same_core if a['physical_core_id']==b['physical_core_id']else intersections).append(row)
        merged=union((r['start_qpc'],r['end_qpc'])for r in intersections)
        ticks=sum(b-a for a,b in merged);longest=max((b-a for a,b in merged),default=0)
        need(not require_overlap or ticks>0,'no_positive_different_physical_core_kernel_overlap')
        return {'schema':'m6-039-raw-scheduler-fusion-v1','status':'pass',
            'evidence_kind':'synthetic_only'if synthetic else'actual_raw_ETW_QPC',
            'qualified_real_dual_core':not synthetic and arm=='S2'and ticks>0,'arm':arm,
            'clock':clock,'trace_active_qpc':[start,end],'zero_loss_and_complete_parse':True,
            'physical_topology':topology,'unresolved_unrelated_CPU_prefixes':prefixes,
            'prefix_rule':'never backfill an unknown CPU prefix; required threads must have actual in-window ThreadStart/End and no required old-TID prefix overlap',
            'task_boundaries':boundaries,'actual_task_running_intervals':clipped,
            'different_core_source_intersections':intersections,'same_physical_core_SMT_intersections':same_core,
            'different_core_overlap_union_qpc':merged,'different_core_overlap_ticks':ticks,
            'different_core_overlap_seconds_exact':str(Fraction(ticks,frequency)),
            'different_core_overlap_ns':ticks*1_000_000_000//frequency,
            'different_core_overlap_ns_exact':str(Fraction(ticks*1_000_000_000,frequency)),
            'longest_continuous_different_core_overlap_ticks':longest,
            'longest_continuous_seconds_exact':str(Fraction(longest,frequency)),
            'longest_continuous_overlap_ns':longest*1_000_000_000//frequency,
            'longest_continuous_overlap_ns_exact':str(Fraction(longest*1_000_000_000,frequency)),
            'source_switch_event_count':len(switches),'source_thread_event_count':len(threads),
            'verification_wall_s':time.perf_counter()-started,'sample_substitution':False}
    except (InvalidTrace,KeyError,TypeError,ValueError,struct.error)as exc:
        return {'schema':'m6-039-raw-scheduler-fusion-v1','status':'fail','qualified_real_dual_core':False,
                'reason':str(exc),'evidence_kind':'synthetic_only'if synthetic else'actual_raw_ETW_QPC',
                'different_core_overlap_ticks':None,'longest_continuous_different_core_overlap_ticks':None,
                'different_core_overlap_ns':None,'longest_continuous_overlap_ns':None,
                'verification_wall_s':time.perf_counter()-started,'sample_substitution':False}


def verify_collector_cleanup(closed):
    """Retain archived v1 rules; bind repair002's documented invalidated handle.

    ControlTrace STOP0/234 invalidates its handle; QUERY87 can then be normal.
    That branch requires successful handle-only STOP AND separate name absence,
    with the exact frozen generation config, READY and raw cleanup record.
    """
    generation=closed.get('generation')
    if generation is None:
        if type(closed.get('config'))is dict:
            config=read(checked(closed['config']))
            need(config.get('schema')!='039-fixed-elevated-trace-service-v2',
                 'new_collector_cannot_downgrade_to_legacy_cleanup_rule')
        need(closed['stop']['code']in(0,234)and closed['post_stop_query']['code']==4201,
             'owned_trace_stop_or_absence_not_proven')
        return {'rule':'archived_v1_strict_stop_and_QUERY4201'}
    need(generation in REPAIR_CLEANUP_REGISTRY,'unsupported_collector_cleanup_generation')
    expected_config_sha256,expected_session=REPAIR_CLEANUP_REGISTRY[generation]
    config_path=checked(closed.get('config'));config=read(config_path)
    need(artifact(config_path)['sha256']==expected_config_sha256,'repair_collector_config_not_frozen_identity')
    need(config.get('schema')=='039-fixed-elevated-trace-service-v2'and config.get('generation')==generation,
         'repair_collector_config_generation_mismatch')
    source_refs={name:artifact(checked(ref))for name,ref in config['sources'].items()}
    need(closed.get('session_name')==expected_session and closed.get('ownership_acquired')is True
         and closed.get('owned_absence_verified')is True,'repair_owned_StartTrace_identity_missing')
    handle=integer(closed.get('handle'),'repair_missing_successful_StartTrace_handle',1)
    directory=Path(closed['directory']).resolve()
    need(directory.name==closed.get('label'),'repair_slot_label_directory_mismatch')
    need(directory.parent==config_path.parent.parent/'slots','repair_slot_not_same_config_namespace')
    ready_path=directory/'READY.json';ready=read(ready_path)
    for key in('generation','label','handle','session_name','ownership_acquired','collector_identity',
               'start_call_before_qpc','start_call_after_qpc','active_start_qpc','qpc_frequency_hz','config'):
        need(ready.get(key)==closed.get(key),'repair_READY_binding_mismatch:'+key)
    service_path=config_path.parent/'SERVICE_READY.json';service=read(service_path)
    need(service.get('generation')==generation and service.get('nonce')==config['nonce']
         and service.get('config')==closed['config']and service.get('source_identity')==config['sources'],
         'repair_service_ready_source_binding_mismatch')
    need(service.get('process_identity')==closed.get('collector_identity')
         and service.get('pid')==closed['collector_identity'].get('pid'),
         'repair_collector_process_identity_mismatch')
    integer(closed['collector_identity'].get('pid'),'repair_collector_native_PID_missing',1)
    integer(closed['collector_identity'].get('creation_time_100ns'),'repair_collector_create_time_missing',1)
    checked(closed['collector_identity'].get('image_ref'))
    attempts=closed.get('stop_attempts')
    need(type(attempts)is list and len(attempts)==1,'repair_cleanup_not_single_normal_stop')
    attempt=attempts[0];attempt_path=directory/'CLEANUP_ATTEMPT_01.json'
    need(read(attempt_path)==attempt,'repair_cleanup_attempt_artifact_mismatch')
    need(attempt.get('number')==1 and attempt.get('owned_handle')==handle,'repair_cleanup_handle_binding_mismatch')
    for key,closed_key in(('stop','stop'),('owned_query','post_stop_query'),('name_query','name_absence_query')):
        need(attempt.get(key)==closed.get(closed_key),'repair_cleanup_fields_differ_from_attempt:'+key)
    need(attempt.get('before_qpc')==closed.get('stop_call_before_qpc')
         and attempt.get('after_qpc')==closed.get('stop_call_after_qpc'),'repair_cleanup_clock_binding_mismatch')
    for key in('stop','post_stop_query'):
        need(closed[key].get('owned_handle')==handle and closed[key].get('lookup')=='successful_StartTrace_handle_only',
             'repair_control_not_successful_handle_only:'+key)
    stop=closed['stop']['code'];query=closed['post_stop_query']['code'];name=closed['name_absence_query']
    need(stop in(0,234)and query in(87,4201),'repair_successful_stop_or_invalidated_handle_not_proven')
    need(name.get('code')==4201 and name.get('lookup')=='name_QUERY_only'and name.get('name')==expected_session,
         'repair_independent_private_name_absence_not_proven')
    basis='owned_handle_NOT_FOUND4201'if query==4201 else'successful_owned_STOP_invalidated_handle87_and_name_NOT_FOUND4201'
    need(closed.get('absence_basis')==basis,'repair_absence_basis_mismatch')
    need(closed.get('control_api_reference')==CONTROLTRACE_REFERENCE,'repair_native_API_semantics_source_missing')
    return {'rule':generation.replace('_','')+'_successful_owned_STOP_and_bound_absence','generation':generation,
        'stop_code':stop,'owned_query_code':query,
        'name_query_code':4201,'config':artifact(config_path),'ready':artifact(ready_path),
        'service_ready':artifact(service_path),'cleanup_attempt':artifact(attempt_path),'collector_sources':source_refs,
        'native_API_reference':CONTROLTRACE_REFERENCE}


def verify(parse_path,tasks_path,output=None):
    """Read immutable real artifacts and optionally write a new verify receipt."""
    references={}
    try:
        parse=read(parse_path);tasks=read(tasks_path)
        references={'parse':artifact(parse_path),'tasks':artifact(tasks_path),'verifier':artifact(__file__)}
        for name in('etl_ref','records_ref','switches_ref','threads_ref','topology_ref','collector_ref'):
            references[name]=artifact(checked(parse.get(name)))
        closed=read(references['collector_ref']['path'])
        need(closed.get('status')=='trace_closed'and closed.get('reason')=='requested','owned_trace_did_not_close_normally')
        need(closed.get('clock_kind')=='QPC'and closed.get('clock_client_context')==1,'collector_did_not_request_raw_QPC')
        need(closed.get('qpc_frequency_hz')==parse['clock']['frequency_hz'],'collector_ETL_QPC_frequency_mismatch')
        need(closed.get('active_start_qpc')==parse['trace']['start_qpc']and closed.get('active_end_qpc')==parse['trace']['end_qpc'],
             'parsed_active_bounds_do_not_match_collector')
        need(closed['start_call_before_qpc']<=closed['start_call_after_qpc']==closed['active_start_qpc']
             <closed['active_end_qpc']<=closed['stop_call_before_qpc']<=closed['stop_call_after_qpc'],
             'collector_interior_QPC_boundaries_not_proven')
        need(closed['etl']['sha256']==references['etl_ref']['sha256'],'collector_ETL_identity_mismatch')
        references['collector_cleanup_proof']=verify_collector_cleanup(closed)
        for name in('EventsLost','LogBuffersLost','RealTimeBuffersLost'):
            need(type(closed['stop'].get(name))is int and closed['stop'][name]==0,'collector_loss_or_missing_counter:'+name)
        # The pinned parser predates these readable aliases. Derive them only
        # from its native raw-header/reader and the bound collector proof.
        need(parse.get('schema')=='039-raw-qpc-etl-v1'and parse.get('ProcessTraceMode')=='0x10001000',
             'unsupported_original_raw_ETL_parser_contract')
        parse={**parse,'trace':dict(parse['trace'],bounds_kind='guaranteed_active_interior'),
               'switch_source':'raw_context_switch_events'}
        need(type(tasks.get('source_refs'))is list and tasks['source_refs'],'task_ledger_source_artifacts_required')
        references['task_ledger_sources']=[artifact(checked(ref))for ref in tasks['source_refs']]
        allowed={ref['sha256']for ref in references['task_ledger_sources']}
        for task in tasks.get('tasks',[]):
            link=task.get('source_record')
            need(type(link)is dict and type(link.get('source_ref'))is dict,'actual_task_source_artifact_and_line_required')
            source=checked(link['source_ref']);need(link['source_ref']['sha256']in allowed,'task_source_not_in_frozen_ledger_sources')
            line=integer(link.get('line'),'actual_task_source_line_required',1)
            raw_lines=source.read_bytes().splitlines();need(line<=len(raw_lines),'task_source_line_outside_ledger')
            original=json.loads(raw_lines[line-1]);native_clock=original.get('clock',original)
            need(original.get('event')in('accepted','completed','kernel'),'source_is_not_actual_completed_kernel_ledger')
            need(original.get('task_id')==task.get('task_id'),'task_identity_differs_from_source_ledger')
            for key in('pid','tid','start_qpc','end_qpc'):
                need(native_clock.get(key)==task.get(key),'task_boundary_differs_from_source_ledger:'+key)
            if 'qpf'in native_clock:need(native_clock['qpf']==tasks['clock']['frequency_hz'],'task_source_QPC_frequency_mismatch')
            need(str(original.get('worker_id',original.get('lane')))==str(task.get('worker_id')),'task_worker_differs_from_source_ledger')
        result=verify_documents(parse,tasks,jsonl(references['switches_ref']['path']),jsonl(references['threads_ref']['path']),
            jsonl(references['records_ref']['path']),Path(references['topology_ref']['path']).read_bytes())
        result['derived_provenance']={'bounds_kind':'bound collector postStartTrace/preStopTrace QPC interior',
            'switch_source':'pinned native OpenTrace RAW_TIMESTAMP, ETL clock header and independently decoded source records; not a parser checkbox'}
    except (InvalidTrace,OSError,ValueError,KeyError,TypeError)as exc:
        result={'schema':'m6-039-raw-scheduler-fusion-v1','status':'fail','qualified_real_dual_core':False,
                'reason':str(exc),'different_core_overlap_ticks':None,'different_core_overlap_ns':None,
                'longest_continuous_overlap_ns':None,'sample_substitution':False}
    result['sources']=references
    if output is not None:
        path=Path(output).resolve();need(path.is_relative_to(OUT.resolve()),'verifier_output_scope')
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('x',encoding='utf8',newline='\n')as stream:json.dump(result,stream,indent=2,ensure_ascii=False);stream.write('\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--parse',required=True,type=Path)
    parser.add_argument('--tasks',required=True,type=Path);parser.add_argument('--output',type=Path);args=parser.parse_args()
    result=verify(args.parse,args.tasks,args.output);print(json.dumps(result,ensure_ascii=False));raise SystemExit(0 if result['status']=='pass'else 1)
