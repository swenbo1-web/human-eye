"""Pure synthetic source-record tests; never actual scheduling qualification."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import struct
import sys
import uuid

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_039_recovery_trace_verifier',HERE/'recovery_verify_trace.py')
v=importlib.util.module_from_spec(spec);sys.modules[spec.name]=v;spec.loader.exec_module(v)


def topology():
    data=[];mapping=[]
    for core in range(6):
        raw=bytearray(48);struct.pack_into('<II',raw,0,0,48);raw[8]=1
        struct.pack_into('<H',raw,30,1);struct.pack_into('<QH',raw,32,3<<(2*core),0);data.append(raw)
        mapping.extend({'group':0,'logical_processor':cpu,'physical_core_id':core}for cpu in(2*core,2*core+1))
    return b''.join(data),mapping


def record(qpc,cpu,opcode,payload,version=3):
    header=bytearray(80);struct.pack_into('<HHHHIIq',header,0,80,0,0,0,99999,88888,qpc)
    header[24:40]=uuid.UUID(v.THREAD_GUID).bytes_le;header[42]=version;header[45]=opcode
    return {'record_index':0,'qpc':qpc,'group':0,'cpu':cpu,'provider':v.THREAD_GUID,'version':version,'opcode':opcode,
        'flags':0,'header_pid_untrusted_for_switch':88888,'header_tid_untrusted_for_switch':99999,
        'raw_event_header_hex':header.hex(),'buffer_context_hex':bytes((cpu,0,0,0)).hex(),'raw_user_data_hex':payload.hex()}


def fixture(cpu1=2,s0=None,s1=None):
    t0=[(0,0,0),(30,1001,0),(70,0,1001),(150,1001,0),(180,0,1001)]if s0 is None else s0
    t1=[(0,0,0),(50,2001,0),(100,0,2001),(130,2001,0),(190,0,2001)]if s1 is None else s1
    records=[]
    for pid,tid,begin,end in((100,1001,10,250),(200,2001,11,251)):
        for qpc,opcode in((begin,1),(end,2)):records.append(record(qpc,0,opcode,struct.pack('<II',pid,tid)))
    for cpu,rows in((0,t0),(cpu1,t1)):
        for qpc,new,old in rows:records.append(record(qpc,cpu,36,struct.pack('<II',new,old)+bytes(16)))
    records.sort(key=lambda r:(r['qpc'],r['cpu'],r['opcode']))
    for index,row in enumerate(records):row['record_index']=index
    switches=[];threads=[]
    for row in records:
        if row['opcode']==36:
            new,old=struct.unpack_from('<II',bytes.fromhex(row['raw_user_data_hex']))
            switches.append(dict(row,new_tid=new,old_tid=old,new_pid=None,old_pid=None))
        else:
            pid,tid=struct.unpack_from('<II',bytes.fromhex(row['raw_user_data_hex']))
            threads.append(dict(row,pid=pid,tid=tid,kind='start'if row['opcode']==1 else'end'))
    raw_topology,mapping=topology();clock={'kind':'QPC','frequency_hz':10_000_000,'raw_timestamp':True}
    parse={'status':'parsed_complete','clock':clock,'ProcessTrace_returncode':0,'CloseTrace_returncode':0,
        'header':{'PerfFreq':10_000_000,'ReservedFlags':1},'switch_source':'raw_context_switch_events',
        'trace':{'start_qpc':0,'end_qpc':1000,'bounds_kind':'guaranteed_active_interior',
                 'events_lost':0,'buffers_lost':0,'parse_errors':[],'loss_fields':{'header':0,'collector':0}},'topology':mapping}
    tasks={'arm':'S2','clock':clock.copy(),'tasks':[
        {'task_id':'t0','worker_id':'0','pid':100,'tid':1001,'start_qpc':40,'end_qpc':170,'source_record':{'synthetic_record':1}},
        {'task_id':'t1','worker_id':'1','pid':200,'tid':2001,'start_qpc':45,'end_qpc':180,'source_record':{'synthetic_record':2}}]}
    return [parse,tasks,switches,threads,records,raw_topology]


def remove_lifecycle(data,kind):
    removed={r['record_index']for r in data[3]if r['tid']==1001 and r['kind']==kind}
    data[3][:]=[r for r in data[3]if r['record_index']not in removed]
    data[4][:]=[r for r in data[4]if r['record_index']not in removed]


def run():
    cases=[]
    def check(name,data,expected,expected_ticks=None):
        result=v.verify_documents(*data,synthetic=True)
        assert result['status']==expected,(name,result)
        assert not result['qualified_real_dual_core'],name
        if expected_ticks is not None:assert result['different_core_overlap_ticks']==expected_ticks,(name,result)
        cases.append({'case':name,'expected':expected,'result':result})
    check('raw_record_dual_core_clipping_union_and_longest',fixture(),'pass',40)
    check('SMT_siblings_are_not_distinct_cores',fixture(cpu1=1),'fail')
    check('coexistence_without_running_overlap',fixture(s0=[(0,0,0),(30,1001,0),(60,0,1001)],s1=[(0,0,0),(80,2001,0),(100,0,2001)]),'fail')
    check('touching_run_endpoints_have_zero_overlap',fixture(s0=[(0,0,0),(30,1001,0),(70,0,1001)],s1=[(0,0,0),(70,2001,0),(100,0,2001)]),'fail')
    for key in('events_lost','buffers_lost'):
        d=fixture();d[0]['trace'][key]=1;check('nonzero_'+key,d,'fail')
    d=fixture();d[0]['trace']['loss_fields']['collector']=1;check('loss_aggregate_cannot_hide_collector_loss',d,'fail')
    d=fixture();d[0]['trace']['parse_errors']=['bad'];check('parse_error',d,'fail')
    d=fixture();d[0]['trace'].pop('loss_fields');check('unknown_loss_is_not_zero',d,'fail')
    d=fixture();d[1]['clock']['frequency_hz']=1;check('different_QPC_frequency',d,'fail')
    d=fixture();d[1]['tasks'][0]['end_qpc']=1001;check('task_crosses_trace_boundary',d,'fail')
    for kind in('start','end'):
        d=fixture();remove_lifecycle(d,kind);check('missing_worker_Thread'+kind,d,'fail')
    d=fixture();d[2].pop(2);check('normalized_switch_omission',d,'fail')
    d=fixture();d[1]['tasks'][0].pop('source_record');check('missing_task_boundary_source',d,'fail')
    d=fixture();d[0]['topology'][1]['physical_core_id']=1;check('fabricated_physical_sibling_map',d,'fail')
    d=fixture();d[0]['switch_source']='periodic_CPU_samples';check('samples_do_not_substitute',d,'fail')
    d=fixture();next(r for r in d[2]if r['new_tid']==1001)['new_pid']=999;check('PID_header_or_claim_does_not_override_lifecycle',d,'fail')
    d=fixture();d[1]['tasks'].pop();check('S2_missing_worker_is_not_S1',d,'fail')
    d=fixture();d[1]['tasks'][1]['task_id']='t0';check('duplicate_task_instance',d,'fail')
    for arm,label in(('A','A'),('S1','0')):
        d=fixture();d[1]['arm']=arm;d[1]['tasks']=d[1]['tasks'][:1];d[1]['tasks'][0]['worker_id']=label
        check('single_thread_'+arm+'_intervals_without_dual_gate',d,'pass',0)
    # Two adjacent tasks from one uninterrupted running interval are one
    # continuous overlap, not independent samples or duplicate durations.
    d=fixture(s0=[(0,0,0),(30,1001,0),(150,0,1001)],s1=[(0,0,0),(50,2001,0),(140,0,2001)])
    d[1]['tasks'][0]['end_qpc']=70
    d[1]['tasks'].append(dict(d[1]['tasks'][0],task_id='t0_next',start_qpc=70,end_qpc=100))
    check('adjacent_task_overlap_union_deduplicates',d,'pass',50)
    # A thread running on two processors at once exposes incomplete or
    # inconsistent scheduling state even when each CPU's chain is valid.
    d=fixture();extra=[]
    for qpc,new,old in[(0,0,0),(50,1001,0),(60,0,1001)]:
        row=record(qpc,4,36,struct.pack('<II',new,old)+bytes(16));row['record_index']=100+len(extra);extra.append(row)
    d[4].extend(extra);d[2].extend(dict(r,new_tid=struct.unpack_from('<I',bytes.fromhex(r['raw_user_data_hex']))[0],
                                     old_tid=struct.unpack_from('<I',bytes.fromhex(r['raw_user_data_hex']),4)[0],new_pid=None,old_pid=None)for r in extra)
    check('impossible_same_native_TID_parallel_state',d,'fail')
    d=fixture();own=[r for r in d[2]if r['cpu']==0 and r['qpc']<70];indices={r['record_index']for r in own}
    d[2][:]=[r for r in d[2]if r['record_index']not in indices];d[4][:]=[r for r in d[4]if r['record_index']not in indices]
    check('required_TID_unknown_left_prefix_is_not_backfilled',d,'fail')
    d=fixture();d[4][0]['raw_event_header_hex']='00'*80;check('source_header_time_provider_not_trusted_as_labels',d,'fail')
    d=fixture();r=d[2][2];source=next(x for x in d[4]if x['record_index']==r['record_index'])
    payload=struct.pack('<II',r['new_tid'],987654)+bytes(16)
    source['raw_user_data_hex']=r['raw_user_data_hex']=payload.hex();r['old_tid']=987654
    check('CPU_state_chain_gap_even_with_zero_loss_counter',d,'fail')
    d=fixture();d[0]['trace']['bounds_kind']='outer_start_before_enable';check('outer_trace_bracket_cannot_extend_coverage',d,'fail')
    d=fixture();d[3][0]['pid']=88888;check('header_PID_is_not_thread_owner',d,'fail')
    folder=v.OUT/'synthetic_01';folder.mkdir(parents=True,exist_ok=False)
    value={'status':'pass','case_count':len(cases),'cases':cases,'source':v.artifact(__file__),
           'verifier':v.artifact(v.__file__),'actual_ETW_sessions_started':0,'actual_qualification':False,
           'scope':'synthetic raw-header/payload and interval arithmetic only'}
    path=folder/'RESULTS.json'
    with path.open('x',encoding='utf8',newline='\n')as out:json.dump(value,out,ensure_ascii=False,indent=2);out.write('\n')
    return v.artifact(path)


if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False))
