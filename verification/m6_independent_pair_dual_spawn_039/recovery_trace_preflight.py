"""Pure synthetic collector controls plus native read of the prior empty ETL only."""
from __future__ import annotations
import ast
import importlib.util
import json
from pathlib import Path
import struct
import sys

HERE=Path(__file__).resolve().parent
RAW=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/recovery/trace')

def load(name):
    spec=importlib.util.spec_from_file_location('_039_test_'+name,HERE/(name+'.py'))
    obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj

def _archived_legacy_main():
    out=RAW/'preflight_001';out.mkdir(parents=True,exist_ok=False)
    reader=load('recovery_trace_etl');collector=load('recovery_trace_collector')
    api=collector.api;checks=[]
    for path in HERE.glob('recovery_trace*.py'):ast.parse(path.read_text(encoding='utf8'));checks.append('AST '+path.name)
    row={'record_index':0,'qpc':1000,'group':0,'cpu':2,'provider':reader.THREAD_GUID,'version':2,'opcode':36,
        'raw_user_data_hex':struct.pack('<II16x',111,222).hex()}
    kind,decoded=reader.decode_row(row);assert kind=='switch' and decoded['new_tid']==111 and decoded['old_tid']==222
    assert decoded['old_pid'] is None and decoded['new_pid'] is None
    for op,expected in ((1,'start'),(2,'end'),(3,'dcstart'),(4,'dcend')):
        row2=dict(row,opcode=op,raw_user_data_hex=struct.pack('<II',17,111).hex())
        kind,item=reader.decode_row(row2);assert kind=='thread' and item['pid']==17 and item['tid']==111 and item['kind']==expected
    for bad in (dict(row,version=1),dict(row,raw_user_data_hex='00')):
        try:reader.decode_row(bad)
        except ValueError:pass
        else:raise AssertionError('unsupported version/length accepted')
    checks+=['CSwitch raw prefix and unknown subject PID','all four native Thread lifecycle prefixes','unknown schema rejects']
    # No real trace/privilege call can occur below: replace native entry/control
    # before collector.main; this is a mock process-only service execution.
    native_calls=[]
    def fake_start(handle,name,props):
        native_calls.append(('mock_StartTraceW',name));handle._obj.value=123
        folder=api.RAW/'slots'/'normal';(folder/'scheduling.etl').write_bytes(b'synthetic not an ETL')
        return 0
    def fake_control(handle,code):
        native_calls.append(('mock_ControlTraceW',handle,code))
        return {'code':4201 if handle==0 else 0,'EventsLost':0,'LogBuffersLost':0,
            'RealTimeBuffersLost':0,'BuffersWritten':1,'NumberOfBuffers':1,'FreeBuffers':1,'error':'synthetic'}
    api.A.StartTraceW=fake_start;api.control=fake_control
    collector.profile_privilege=lambda:(None,None,{'synthetic':True})
    def case(name,bad=False):
        root=out/name;api.RAW=root;collector.CONTROL=root/'control';collector.CONFIG=collector.CONTROL/'SERVICE_CONFIG.json'
        conf={'schema':'039-fixed-elevated-trace-service-v1','nonce':'1'*64,
            'sources':{filename:api.pin(HERE/filename) for filename in collector.SOURCES},'python':api.pin(api.PYTHON),
            'max_service_seconds':1200,'max_trace_seconds':45,'poll_seconds':.01}
        api.save(collector.CONFIG,conf)
        requests=[('start','../outside')] if bad else [('start','normal'),('stop','normal'),('exit',None)]
        for seq,(action,label) in enumerate(requests,1):
            api.save(collector.CONTROL/('REQUEST_%06d.json'%seq),{'schema':'039-owned-trace-request-v1',
                'nonce':conf['nonce'],'sequence':seq,'action':action,'label':label})
        argv=sys.argv;sys.argv=['collector','--serve']
        try:collector.main()
        finally:sys.argv=argv
        result=json.loads((collector.CONTROL/'SERVICE_EXIT.json').read_bytes())
        if bad:
            assert result['status']=='failed' and not (root/'slots').exists()
        else:
            assert result['status']=='closed' and result['own_name_final_query']['code']==4201
            ready=json.loads((root/'slots/normal/READY.json').read_bytes());closed=json.loads((root/'slots/normal/CLOSED.json').read_bytes())
            assert closed['status']=='trace_closed'
            assert ready['active_start_qpc']==ready['start_call_after_qpc']
            assert closed['active_start_qpc']<closed['active_end_qpc']<=closed['stop_call_before_qpc']<=closed['stop_call_after_qpc']
        return api.pin(collector.CONTROL/'SERVICE_EXIT.json')
    normal=case('mock_normal');calls_after_normal=len(native_calls);invalid=case('mock_invalid',True)
    assert len(native_calls)==calls_after_normal+1 # final read-only query only
    checks+=['mock start/stop/exit exact sequence','inner QPC windows','mock finally own-name query','path traversal rejected before start']
    # New module instance uses real native ETL reader but never starts a session.
    reader=load('recovery_trace_etl')
    prior=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/trace/attempt_001/HumanEye039SchedulingPreflightManifestAlternative.etl')
    parsed=reader.parse(prior,out/'prior_empty_native_reader')
    parsed_json=json.loads(Path(parsed['path']).read_bytes())
    assert parsed_json['ProcessTrace_returncode']==0 and parsed_json['clock']['raw_qpc_confirmed']
    assert parsed_json['ProcessTraceMode']=='0x10001000' and parsed_json['counts']=={'records':2}
    checks+=['native OpenTrace+ProcessTrace RAW_TIMESTAMP old empty file','expected x64 structure layout','QPC metadata clock1 and10MHz']
    final={'status':'pass','checks':checks,'mock_native_calls':native_calls,'normal':normal,'invalid':invalid,
        'old_empty_etl_parse':parsed,'new_trace_started':False,'privileges_adjusted':False,'RunAs_launched':False,
        'source_refs':{p.name:reader.api.pin(p) for p in HERE.glob('recovery_trace*') if p.is_file()}}
    print(json.dumps(reader.api.save(out/'RESULT.json',final)))

def main():
    # The original native-reader evidence remains frozen in preflight_001.
    # Current pre-authorization checks use only the mocked repair harness.
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--attempt',default='preflight_repair_001')
    args=parser.parse_args()
    controls=load('recovery_trace_repair_tests')
    prior=sys.argv;sys.argv=['repair_controls','--attempt',args.attempt]
    try:controls.main()
    finally:sys.argv=prior

if __name__=='__main__':main()
