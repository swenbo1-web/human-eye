"""Repair002 ownership/client tests. Native ETW/process/privilege APIs are mocked."""
from __future__ import annotations
import argparse
import ast
import importlib.util
import json
import os
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
RAW=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/recovery/repair/trace')

def load(name):
    spec=importlib.util.spec_from_file_location('_repair_test_'+name,HERE/(name+'.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def read(path):return json.loads(Path(path).read_bytes())

def main():
    p=argparse.ArgumentParser();p.add_argument('--attempt',default='tests_001');args=p.parse_args()
    out=(RAW/args.attempt).resolve();assert out.is_relative_to(RAW.resolve());out.mkdir(parents=True,exist_ok=False)
    checks=[];artifacts=[]
    identity={'pid':777,'status':'running','creation_time_100ns':12345,'image_path':'C:/fixed/python.exe',
        'image_ref':{'path':'C:/fixed/python.exe','bytes':10,'sha256':'0'*64}}

    def owner_case(name,start_code=0,handle_value=99,stop_codes=(0,),query_codes=(4201,),name_code=4201,raises=False):
        m=load('recovery_trace_collector');api=m.api;root=out/name;root.mkdir();api.RAW=root;m.ROOT=root
        calls=[];clock=[1000];states={'stops':0,'queries':0}
        def qpc():clock[0]+=1;return clock[0]
        api.qpc=qpc;api.qpf=lambda:1000;m.time.sleep=lambda _:None
        def start(handle,session,props):
            calls.append(('start',session));handle._obj.value=handle_value
            if start_code==0:(root/'slots/x/scheduling.etl').write_bytes(b'mock ETL')
            return start_code
        def control(handle,code):
            assert handle==handle_value and handle>0
            calls.append(('handle_only',handle,code))
            if code==1:
                index=states['stops'];states['stops']+=1
                if raises:raise RuntimeError('mock STOP exception')
                rc=stop_codes[min(index,len(stop_codes)-1)]
            else:
                index=states['queries'];states['queries']+=1;rc=query_codes[min(index,len(query_codes)-1)]
            return dict(code=rc,EventsLost=0,LogBuffersLost=0,RealTimeBuffersLost=0,BuffersWritten=1)
        api.A.StartTraceW=start;api.control=control;api.query_name=lambda:dict(code=name_code,lookup='name_QUERY_only')
        log=[];owner=m.OwnedTrace({'path':'mockconfig'},{'path':'mocktopology'},identity,lambda kind,**kw:log.append((kind,kw)),10**9)
        response=owner.begin('x')
        if start_code or handle_value==0:
            assert response['status']=='start_failed' and owner.active is None
            assert not any(x[0]=='handle_only' for x in calls)
        else:
            ref=owner.stop('requested');row=read(ref['path']);artifacts.append(ref)
            known_absence=(query_codes[-1]==4201 or (stop_codes[0] in (0,234) and query_codes[-1]==87 and name_code==4201 and not raises))
            if not known_absence:
                assert owner.active is not None and row['status']=='cleanup_unresolved' and states['stops']==3
                again=owner.stop('finally');assert owner.active is not None and states['stops']==3
            else:
                assert owner.active is None and row['owned_absence_verified']
                expected='trace_closed' if len(stop_codes)==1 and stop_codes[0] in (0,234) and len(query_codes)==1 and query_codes[0] in (87,4201) and name_code==4201 and not raises else 'trace_not_qualified'
                assert row['status']==expected,(name,row['status'],expected)
        return owner,calls,states

    for code in (5,87,183):owner_case('failed_start_'+str(code),start_code=code)
    owner,_,_=owner_case('invalid_success_handle',handle_value=0);assert owner.ownership_unknown
    checks+=['failed StartTrace5/87/183 never owns/stops by name','success with zero handle reports unknown ownership']
    owner_case('normal')
    owner_case('normal_invalidated_handle87',query_codes=(87,))
    owner_case('more_data_invalidated_handle87',stop_codes=(234,),query_codes=(87,))
    owner_case('stop_failure_active',stop_codes=(87,),query_codes=(0,))
    owner_case('failed_stop_invalid_handle_not_proof',stop_codes=(5,),query_codes=(87,))
    owner_case('stop_exception_active',query_codes=(0,),raises=True)
    _,_,state=owner_case('stop_success_query_transient',query_codes=(5,4201));assert state['stops']==1
    owner_case('failed_stop_but_absent',stop_codes=(5,))
    owner_case('foreign_name_after_owned_absent',name_code=0)
    checks+=['active retained until successful-handle absence','three bounded stop attempts/finally no reset',
        'successful STOP is never repeated after transient QUERY failure','failed STOP not hidden by later absence',
        'foreign same-name session never stopped']
    checks+=['STOP0/234 invalidates handle; QUERY87 plus name4201 accepted','failed STOP plus invalid handle87 alone never accepted']

    # Success establishes ownership before subsequent clock/artifact failures.
    m=load('recovery_trace_collector');api=m.api;root=out/'post_start_qpc_failure';root.mkdir();api.RAW=root;m.ROOT=root
    call=[0];stops=[]
    def failing_qpc():
        call[0]+=1
        if call[0]==2:raise RuntimeError('clock failed after successful StartTrace')
        return 1000+call[0]
    api.qpc=failing_qpc;api.qpf=lambda:1000
    def start_owned(handle,name,props):
        handle._obj.value=81;(root/'slots/x/scheduling.etl').write_bytes(b'mock');return 0
    api.A.StartTraceW=start_owned
    def finish_owned(handle,code):
        assert handle==81;stops.append(code)
        return dict(code=0 if code==1 else 87,EventsLost=0,LogBuffersLost=0,RealTimeBuffersLost=0)
    api.control=finish_owned;api.query_name=lambda:{'code':4201}
    owner=m.OwnedTrace({}, {'path':'mock'},identity,lambda *a,**kw:None,10**9)
    try:owner.begin('x')
    except RuntimeError:pass
    else:raise AssertionError('clock failure not injected')
    assert owner.active['handle']==81
    row=read(owner.stop('exception_finally')['path']);assert row['owned_absence_verified'] and row['status']=='trace_not_qualified'
    assert stops==[1,0]
    checks.append('successful StartTrace ownership retained before following QPC raises')

    # Exercise actual wrapper argument construction against a stub DLL entry.
    api=load('recovery_trace_api');native=[]
    def native_stub(handle,name,props,code):
        v=props.contents
        assert v.LoggerNameOffset==120 and v.LogFileNameOffset==4216 and v.Wnode.BufferSize==8312
        assert api.C.string_at(api.C.addressof(v)+v.LoggerNameOffset,2)==b'\0\0'
        assert api.C.string_at(api.C.addressof(v)+v.LogFileNameOffset,2)==b'\0\0'
        assert v.LogFileMode==0 and v.EnableFlags==0
        native.append((handle,name,code));return 4201
    api.A.ControlTraceW=native_stub
    api.control(99,1);api.query_name()
    try:api.control(0,1)
    except AssertionError:pass
    else:raise AssertionError('zero-handle stop accepted')
    assert native==[(99,None,1),(0,api.SESSION,0)]
    checks.append('actual control wrapper STOP supplies only successful handle; name allowed QUERY only')
    checks.append('fresh zero-filled ControlTrace output offsets valid; no proposed filename or start flags')

    # Full mocked main verifies a failing owned cleanup still emits honest EXIT.
    m=load('recovery_trace_collector');api=m.api;root=out/'full_main_failure';api.RAW=root;m.ROOT=root
    m.CONTROL=root/'control';m.CONFIG=m.CONTROL/'SERVICE_CONFIG.json'
    config={'schema':'039-fixed-elevated-trace-service-v2','generation':api.GENERATION,'nonce':'2'*64,
        'sources':{name:api.pin(HERE/name) for name in m.SOURCES},'python':api.pin(api.PYTHON),
        'max_service_seconds':1200,'max_trace_seconds':45,'poll_seconds':.01}
    api.save(m.CONFIG,config);api.process_identity=lambda *a,**kw:identity
    m.profile_privilege=lambda:(None,None,{'mock':True});api.query_name=lambda:{'code':0}
    api.topology=lambda folder:{'topology':[{'group':0,'logical_processor':0,'physical_core_id':0}]}
    def main_start(handle,name,props):
        handle._obj.value=456;(root/'slots/x/scheduling.etl').write_bytes(b'mock');return 0
    main_calls=[]
    def main_control(handle,code):
        assert handle==456;main_calls.append((handle,code));return dict(code=87 if code==1 else 0,EventsLost=0,LogBuffersLost=0,RealTimeBuffersLost=0)
    api.A.StartTraceW=main_start;api.control=main_control
    for seq,(action,label) in enumerate((('start','x'),('stop','x')),1):
        api.save(m.CONTROL/('REQUEST_%06d.json'%seq),dict(schema='039-owned-trace-request-v1',nonce='2'*64,sequence=seq,action=action,label=label))
    argv=sys.argv;sys.argv=['collector','--serve']
    try:m.main()
    finally:sys.argv=argv
    final=read(m.CONTROL/'SERVICE_EXIT.json');assert final['status']=='failed' and not final['owned_cleanup_verified']
    assert final['unresolved_owned_trace']['handle']==456 and len([x for x in main_calls if x[1]==1])==3
    checks.append('full mocked service emits failed EXIT with unresolved handle; no false clean')

    def client_case(name,ack=True,reused=False,exit_status='closed',absence=4201):
        c=load('recovery_trace_client');api=c.api;root=out/name;api.RAW=root;c.ROOT=root;c.CONTROL=root/'control';c.CONFIG=c.CONTROL/'SERVICE_CONFIG.json'
        conf={'generation':api.GENERATION,'nonce':'3'*64};api.save(c.CONFIG,conf);cfg=api.pin(c.CONFIG)
        api.save(c.CONTROL/'SERVICE_READY.json',{'generation':api.GENERATION,'config':cfg,'nonce':'3'*64,'pid':777,'process_identity':identity})
        original_save=api.save
        def save(path,value):
            result=original_save(path,value)
            if Path(path).name.startswith('REQUEST_'):
                assert value['action']=='exit'
                if ack:original_save(c.CONTROL/('RESPONSE_%06d.json'%value['sequence']),
                    dict(status='service_exiting',action='exit',sequence=value['sequence'],nonce='3'*64))
                original_save(c.CONTROL/'SERVICE_EXIT.json',dict(status=exit_status,generation=api.GENERATION,
                    source_config=cfg,process_identity=identity,owned_cleanup_verified=True,name_absence_verified=True))
            return result
        api.save=save
        observed=dict(identity,status='running' if reused else 'exited',creation_time_100ns=888 if reused else 12345)
        api.process_identity=lambda *a,**kw:observed;api.query_name=lambda:{'code':absence,'lookup':'name_QUERY_only'}
        result=c.close(.2);row=read(result);artifacts.append(api.pin(result))
        assert row['original_process_exit_verified']
        expected='close_unverified' if absence!=4201 else 'closed_with_prior_error' if not ack or exit_status!='closed' else 'close_verified'
        assert row['status']==expected
        if not ack:assert row['ack_error'] and row['ack_error']['receipt_path']
        assert c.close()==result # idempotent receipt return, no second request
        return row
    client_case('client_clean')
    client_case('client_failed_ack',ack=False)
    client_case('client_failed_service',exit_status='failed')
    row=client_case('client_pid_reuse',reused=True);assert row['process_observations'][0]['original_process_exited_PID_reused']
    client_case('client_absence_unknown',absence=5)
    checks+=['client waits final EXIT plus native identity exit and absence',
        'failed/missing ACK preserved without masking final close','failed service not upgraded to successful close',
        'PID reuse proves original exit without touching new process','name-query failure is unverified','close idempotent no automatic retry']

    c=load('recovery_trace_client');api=c.api;root=out/'client_timeout';api.RAW=root;c.ROOT=root
    c.CONTROL=root/'control';c.CONFIG=c.CONTROL/'SERVICE_CONFIG.json'
    api.save(c.CONFIG,{'nonce':'4'*64,'generation':api.GENERATION})
    timer=[0.0]
    def monotonic():timer[0]+=1;return timer[0]
    c.time.monotonic=monotonic;c.time.sleep=lambda _:None
    try:c.request('start','never_ack',.001)
    except c.TraceClientError as exc:
        timeout=read(exc.receipt_path);assert timeout['primary_error']['type']=='TimeoutError'
        assert timeout['request_ref'] and timeout['response_ref'] is None
        assert not (c.CONTROL/'ORDINARY_CLIENT.lock').exists();artifacts.append(api.pin(exc.receipt_path))
    else:raise AssertionError('missing ACK timeout did not preserve diagnostic')
    checks.append('request timeout preserves original request/no ACK and releases own lock without retry')

    # Pre-UAC originals are never rewritten by this repair.
    before=read(RAW/'before/BEFORE.json')+read(RAW/'before/RUNAS_BEFORE.json')
    for row in before:
        if row['original'].endswith('.json'):
            current=api.pin(row['original']);assert current['bytes']==row['bytes'] and current['sha256']==row['sha256']
    checks.append('pre-UAC config and prior RunAs manifests unchanged')
    final={'status':'pass','checks':checks,'artifacts':artifacts,'generation':'repair_002',
        'native_ETW_calls':False,'native_process_calls':False,'UAC_or_RunAs':False,'workload_or_Bpy':False,
        'source_refs':{p.name:api.pin(p) for p in HERE.glob('recovery_trace*') if p.is_file()}}
    # api.save currently belongs to last mocked case, so use an explicit append-only write here.
    path=out/'RESULT.json'
    with path.open('x',encoding='utf8') as stream:json.dump(final,stream,indent=2)
    print(json.dumps(api.pin(path)))

if __name__=='__main__':main()
