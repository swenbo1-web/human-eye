"""039 read-only closure of the failed owned ETW capability experiment."""
from __future__ import annotations
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
RAW=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/trace')
ATTEMPT=RAW/'attempt_001'

def pin(path):
    path=Path(path).resolve(strict=True);body=path.read_bytes()
    return {'path':str(path),'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()}

def save(path,value):
    with Path(path).open('xb') as stream:stream.write((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode())
    return pin(path)

def main():
    result=json.loads((ATTEMPT/'RESULT.json').read_bytes())
    env=json.loads((ATTEMPT/'ENVIRONMENT.json').read_bytes())
    assert result['wpr']['returncode']==0x80070005
    assert result['raw_system']['StartTraceW']==5
    assert result['raw_manifest_alternative']['StartTraceW']==0
    assert result['raw_manifest_alternative']['SystemSchedulerProvider_EnableTraceEx2']['code']==5
    # STOP ERROR_MORE_DATA is documented as already stopped. Verify independently
    # using only the exact names belonging to this stage, without STOP/UPDATE.
    closure=[]
    spec=importlib.util.spec_from_file_location('_039_trace_api',HERE/'trace_gate.py')
    api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
    for name in (result['raw_system']['name'],result['raw_manifest_alternative']['name']):
        argv=['logman.exe','query',name,'-ets']
        done=subprocess.run(argv,capture_output=True,timeout=10)
        for suffix,body in (('stdout.bin',done.stdout),('stderr.bin',done.stderr)):
            path=ATTEMPT/(name+'.closure.'+suffix)
            if path.exists():assert path.read_bytes()==body
            else:
                with path.open('xb') as stream:stream.write(body)
        control_buf,control_props=api.props(name,ATTEMPT/'unused-query-path.etl',False)
        query=int(api.A.ControlTraceW(0,name,control_props,0))
        closure.append({'name':name,'argv':argv,'returncode':done.returncode,
            'stdout':pin(ATTEMPT/(name+'.closure.stdout.bin')),
            'stderr':pin(ATTEMPT/(name+'.closure.stderr.bin')),
            'output':done.stdout.decode('utf8',errors='replace')+done.stderr.decode('utf8',errors='replace'),
            'native_ControlTraceW_QUERY':query,'native_error':api.C.FormatError(query),
            'expected_not_found':query==4201})
    ns={'e':'http://schemas.microsoft.com/win/2004/08/events/event'}
    doc=ET.parse(ATTEMPT/'empty_etl.xml')
    events=[]
    for event in doc.getroot():
        system=event.find('e:System',ns);assert system is not None
        provider=system.find('e:Provider',ns)
        events.append({'provider':provider.attrib,'opcode':system.findtext('e:Opcode',namespaces=ns),
            'event_id':system.findtext('e:EventID',namespaces=ns),
            'execution':system.find('e:Execution',ns).attrib})
    assert len(events)==2
    # Only trace metadata, neither a thread context switch nor a run interval.
    assert not any(event['opcode']=='36' for event in events)
    summary=(ATTEMPT/'empty_etl.summary.txt').read_text(encoding='utf8',errors='replace')
    unchanged=(ATTEMPT/'sessions_before.stdout.bin').read_bytes()==(ATTEMPT/'sessions_after.stdout.bin').read_bytes()
    records={path.name:pin(path) for path in sorted(ATTEMPT.iterdir()) if path.is_file()}
    data={'schema':'039-truthful-scheduling-gate-v1','status':'not_passed_permission_block',
        'contract_commit':'bc1cc22dadd56912c97ae39f6621f7ca0e98e49d',
        'failed_interfaces':{'owned_custom_WPR_HRESULT':'0x80070005',
            'owned_raw_system_logger_StartTraceW':5,'owned_ordinary_session_SystemSchedulerProvider_EnableTraceEx2':5},
        'os':env['os'],'token_scope':'medium integrity; Administrators deny-only; Performance Log Users enabled; SeSystemProfilePrivilege absent',
        'topology':env['topology'],'physical_cores':6,'logical_processors':12,
        'empty_alternative_session':{'decoded_events':events,'context_switch_events':0,
            'reported_total_events':2,'reported_events_lost':0,
            'zero_loss_scope':'only empty metadata trace; no enabled scheduling provider; not lossless scheduling proof',
            'decode_warning':'tracerpt reported some events do not match schema; only trace metadata observed',
            'summary_text':summary},
        'ownership':{'only_own_sessions_controlled':True,'no_privilege_or_ACL_changes':True,
            'no_existing_sessions_consumed':True,'session_inventory_before_after_byte_equal':unchanged,
            'STOP_MORE_DATA_234_preserved_in_attempt':True,'independent_absence':closure,
            'owned_session_cleanup_verified':all(row['expected_not_found'] for row in closure) and unchanged},
        'legitimate_alternatives_checked':[
            {'method':'ordinary user ETW + SystemSchedulerProvider','result':'ordinary session available, scheduling provider access denied5'},
            {'method':'GetCurrentProcessorNumber(Ex)','result':'current logical processor only; no context-switch interval history'},
            {'method':'ReadThreadProfilingData / PERFORMANCE_DATA','result':'context-switch count and cycle totals; no per-switch timestamp/core intervals'},
            {'method':'QueryThreadCycleTime / GetThreadTimes / performance sampling','result':'aggregate CPU/cycle metrics; cannot establish scheduling interval overlap'},
            {'method':'affinity masks / process coexistence / SMT siblings','result':'insufficient per frozen contract; never accepted as replacement'}],
        'eligibility':{'tiny_compute_not_run_because_capture_start_failed':True,
            'formal_timings_run':False,'blender_run':False,'new_billing':False,
            'PID_TID_task_QPC_intervals_available':False,'drops_for_required_trace':None,
            'different_physical_core_overlap_union':None,'longest_continuous_overlap':None,
            'passes_contract_trace_gate':False},
        'source_execution':{'executed_source':pin(ATTEMPT/'trace_gate.executed.py'),
            'current_source':pin(HERE/'trace_gate.py'),
            'explanation':'attempt001 preserved; later launcher-only fixes restore control buffer length, interpret documented STOP234, guard unexpected success, and allow fresh output name. No second trace session experiment executed.'},
        'finalization_recovery':'FINALIZE_001.json preserves overly narrow assumed logman HRESULT check; actual logman0x80300002 explicitly says Data Collector Set was not found. Final independent native ControlTraceW_QUERY=4201 establishes absence without relying on that HRESULT.',
        'sources':[
            'https://learn.microsoft.com/en-us/windows/win32/etw/configuring-and-starting-a-systemtraceprovider-session',
            'https://learn.microsoft.com/en-us/windows/win32/api/evntrace/nf-evntrace-starttracew',
            'https://learn.microsoft.com/en-us/windows/win32/api/evntrace/nf-evntrace-controltracew',
            'https://learn.microsoft.com/en-us/windows/win32/etw/system-providers',
            'https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getlogicalprocessorinformationex',
            'https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-performance_data',
            'https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getcurrentprocessornumber',
            'https://learn.microsoft.com/en-us/windows/win32/api/realtimeapiset/nf-realtimeapiset-querythreadcycletime'],
        'artifacts':records}
    out=save(RAW/'TRACE_GATE.json',data)
    print(json.dumps(out));print(json.dumps(data['ownership']))
    assert data['ownership']['owned_session_cleanup_verified']

if __name__=='__main__':main()
