"""Synthetic full-file interface controls for repair002 STOP/absence evidence."""
from __future__ import annotations
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/recovery/repair/interface/cleanup_verify_001')
CONFIG=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/recovery/trace/generations/repair_002/control/SERVICE_CONFIG.json')

def load(name):
    spec=importlib.util.spec_from_file_location('_cleanup_test_'+name,HERE/(name+'.py'))
    mod=importlib.util.module_from_spec(spec);sys.modules[spec.name]=mod;spec.loader.exec_module(mod);return mod

def main():
    fixtures=load('recovery_verify_trace_tests');v=fixtures.v;cases=[]
    def write(path,value):
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('x',encoding='utf8')as stream:json.dump(value,stream)
        return v.artifact(path)
    def case(name,expected,*,legacy=False,stop=0,query=87,name_query=4201,mutate=None):
        base=ROOT/name;base.mkdir(parents=True,exist_ok=False)
        data=fixtures.fixture();parse,tasks,switches,threads,records,topology=data
        for filename,rows in(('records',records),('switches',switches),('threads',threads)):
            path=base/(filename+'.jsonl');path.write_text(''.join(json.dumps(r)+'\n'for r in rows),encoding='utf8')
            parse[filename+'_ref']=v.artifact(path)
        path=base/'topology.bin';path.write_bytes(topology);parse['topology_ref']=v.artifact(path)
        etl=base/'synthetic-not-real.etl';etl.write_bytes(b'focused synthetic file interface only; never Windows capture')
        parse['etl_ref']=v.artifact(etl);parse['schema']='039-raw-qpc-etl-v1';parse['ProcessTraceMode']='0x10001000'
        ledger=base/'task_source.jsonl'
        ledger_rows=[dict(event='completed',task_id=t['task_id'],worker_id=t['worker_id'],
            clock={k:t[k]for k in('pid','tid','start_qpc','end_qpc')})for t in tasks['tasks']]
        ledger.write_text(''.join(json.dumps(r)+'\n'for r in ledger_rows),encoding='utf8');ref=v.artifact(ledger)
        tasks['source_refs']=[ref]
        for line,task in enumerate(tasks['tasks'],1):task['source_record']={'source_ref':ref,'line':line}
        counters=dict(EventsLost=0,LogBuffersLost=0,RealTimeBuffersLost=0)
        closed=dict(status='trace_closed',reason='requested',clock_kind='QPC',clock_client_context=1,
            qpc_frequency_hz=10000000,start_call_before_qpc=0,start_call_after_qpc=0,active_start_qpc=0,
            active_end_qpc=1000,stop_call_before_qpc=1002,stop_call_after_qpc=1010,etl=parse['etl_ref'],
            stop=dict(counters,code=stop),post_stop_query={'code':query})
        if not legacy:
            control=base/'generations/repair_002/control';control.mkdir(parents=True)
            config=control/'SERVICE_CONFIG.json';config.write_bytes(CONFIG.read_bytes());conf=json.loads(config.read_bytes())
            cfg=v.artifact(config);directory=control.parent/'slots'/name;directory.mkdir(parents=True)
            identity=dict(pid=444,creation_time_100ns=123456,image_path=conf['python']['path'],image_ref=conf['python'],status='running')
            closed.update(generation='repair_002',label=name,directory=str(directory),config=cfg,
                session_name=v.REPAIR_SESSION,ownership_acquired=True,owned_absence_verified=True,
                handle=55,collector_identity=identity,control_api_reference=v.CONTROLTRACE_REFERENCE,
                absence_basis='owned_handle_NOT_FOUND4201'if query==4201 else'successful_owned_STOP_invalidated_handle87_and_name_NOT_FOUND4201')
            closed['stop'].update(owned_handle=55,lookup='successful_StartTrace_handle_only')
            closed['post_stop_query'].update(owned_handle=55,lookup='successful_StartTrace_handle_only')
            closed['name_absence_query']=dict(code=name_query,lookup='name_QUERY_only',name=v.REPAIR_SESSION)
            attempt=dict(number=1,before_qpc=1002,after_qpc=1010,owned_handle=55,stop=deepcopy(closed['stop']),
                owned_query=deepcopy(closed['post_stop_query']),name_query=deepcopy(closed['name_absence_query']))
            closed['stop_attempts']=[attempt]
            if mutate:mutate(closed)
            # Bind raw artifacts after mutation so semantic rejection is tested,
            # independently from the separate mismatched-artifact test.
            write(directory/'CLEANUP_ATTEMPT_01.json',closed['stop_attempts'][0])
            ready={k:closed.get(k)for k in('generation','label','handle','session_name','ownership_acquired','collector_identity',
                'start_call_before_qpc','start_call_after_qpc','active_start_qpc','qpc_frequency_hz','config')}
            write(directory/'READY.json',ready)
            write(control/'SERVICE_READY.json',dict(generation='repair_002',nonce=conf['nonce'],config=cfg,
                source_identity=conf['sources'],process_identity=identity,pid=444))
            closed_path=directory/'CLOSED.json'
        else:closed_path=base/'CLOSED.json'
        write(closed_path,closed);parse['collector_ref']=v.artifact(closed_path)
        parse_path=base/'PARSE.json';task_path=base/'TASKS.json';write(parse_path,parse);write(task_path,tasks)
        result=v.verify(parse_path,task_path)
        assert result['status']==expected,(name,result)
        cases.append({'case':name,'expected':expected,'status':result['status'],'reason':result.get('reason'),
            'cleanup_proof':result.get('sources',{}).get('collector_cleanup_proof'),
            'synthetic_interface_only':True,'actual_qualification':False})
    case('legacy_query4201','pass',legacy=True,query=4201)
    case('legacy_query87_still_rejected','fail',legacy=True,query=87)
    case('repair_stop0_query87_name4201','pass')
    case('repair_stop234_query87_name4201','pass',stop=234)
    case('repair_stop0_query4201_name4201','pass',query=4201)
    case('failed_stop_query87','fail',stop=5)
    case('denied_owned_query','fail',query=5)
    case('name_still_exists','fail',name_query=0)
    case('missing_name_absence','fail',mutate=lambda c:c.pop('name_absence_query'))
    case('wrong_owned_handle','fail',mutate=lambda c:c['stop'].update(owned_handle=999))
    case('wrong_process_identity','fail',mutate=lambda c:c['collector_identity'].update(pid=888))
    case('wrong_generation','fail',mutate=lambda c:c.update(generation='repair_003'))
    case('generation_downgrade','fail',query=4201,mutate=lambda c:c.pop('generation'))
    case('multiple_cleanup_attempts','fail',mutate=lambda c:c['stop_attempts'].append(deepcopy(c['stop_attempts'][0])))
    case('missing_native_handle_ownership','fail',mutate=lambda c:c.update(ownership_acquired=False))
    output={'status':'pass','case_count':len(cases),'cases':cases,'verifier':v.artifact(v.__file__),
        'test_source':v.artifact(__file__),'frozen_collector_config':v.artifact(CONFIG),
        'actual_ETW_sessions_started':0,'UAC_started':False,'actual_qualification':False,
        'scope':'synthetic raw-file interface fixtures; does not certify actual scheduling'}
    ref=write(ROOT/'RESULT.json',output);print(json.dumps(ref))

if __name__=='__main__':main()
