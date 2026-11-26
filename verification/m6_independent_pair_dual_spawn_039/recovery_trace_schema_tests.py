"""Focused synthetic v5/loss-provider controls, never starts or replays work."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import uuid

HERE=Path(__file__).resolve().parent
OUT=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/recovery/repair/interface/decoder_compat_001')

def load(name):
    spec=importlib.util.spec_from_file_location('_schema_'+name,HERE/(name+'.py'))
    module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module);return module

def main():
    source=load('recovery_verify_trace_tests');v=source.v;reader=load('recovery_trace_etl');results=[]
    def run(name,data,expect):
        answer=v.verify_documents(*data,synthetic=True)
        assert answer['status']==expect,(name,answer)
        assert answer['qualified_real_dual_core']is False
        results.append({'case':name,'status':'pass','expected':expect,'verification':answer})
    def v5_fixture(length=28,version=5):
        data=source.fixture()
        for rows in(data[2],data[4]):
            for row in rows:
                if row['opcode']!=36:continue
                row['version']=version;header=bytearray.fromhex(row['raw_event_header_hex']);header[42]=version
                row['raw_event_header_hex']=header.hex()
                body=bytes.fromhex(row['raw_user_data_hex']);row['raw_user_data_hex']=(body+bytes(max(0,length-len(body))))[:length].hex()
        return data
    run('legacy_versions_unchanged',source.fixture(),'pass')
    good=v5_fixture();run('Thread_GUID_opcode36_v5_exact28',good,'pass')
    for row in good[2]:
        kind,value=reader.decode_row(row);assert kind=='switch'and(value['new_tid'],value['old_tid'])==(row['new_tid'],row['old_tid'])
        assert value['raw_user_data_hex']==row['raw_user_data_hex']
    results.append({'case':'decoder_v5_exact28_preserves_raw_payload_and_nativeIDs','status':'pass'})
    for length in(24,27,29):
        data=v5_fixture(length);run('v5_length_'+str(length)+'_reject',data,'fail')
        try:reader.decode_row(data[2][0])
        except ValueError:pass
        else:raise AssertionError('decoder accepted unsupported v5 length')
    run('unknown_CSwitch_version6_still_reject',v5_fixture(28,6),'fail')
    d=source.fixture()
    for rows in(d[3],d[4]):
        for row in rows:
            if row['opcode']not in(1,2,3,4):continue
            row['version']=5;h=bytearray.fromhex(row['raw_event_header_hex']);h[42]=5;row['raw_event_header_hex']=h.hex()
    run('Thread_lifecycle_v5_not_silently_enabled',d,'fail')
    def marker(provider,opcode):
        row=source.record(200,0,opcode,bytes(36),version=2);row['record_index']=10000
        row['provider']=provider;header=bytearray.fromhex(row['raw_event_header_hex']);header[24:40]=uuid.UUID(provider).bytes_le
        row['raw_event_header_hex']=header.hex();return row
    for provider in('68fdd900-4a3e-11d1-84f4-0000f80464e3','9e814aad-3204-11d2-9a82-006008a86939'):
        d=source.fixture();d[4].append(marker(provider,32));run('metadata_opcode32_is_not_lost_'+provider,d,'pass')
    for opcode in(32,33,34):
        d=source.fixture();d[4].append(marker(v.LOST_EVENT_GUID,opcode));run('actual_Lost_Event_opcode_'+str(opcode),d,'fail')
    d=source.fixture();row=marker(v.LOST_EVENT_GUID,32);row['provider']='68fdd900-4a3e-11d1-84f4-0000f80464e3';d[4].append(row)
    run('lost_native_header_cannot_be_hidden_by_metadata_label',d,'fail')
    d=source.fixture();row=marker('68fdd900-4a3e-11d1-84f4-0000f80464e3',32);row['provider']=v.LOST_EVENT_GUID;d[4].append(row)
    run('metadata_native_header_cannot_fabricate_lost_label',d,'fail')
    for field in('events_lost','buffers_lost'):
        d=source.fixture();d[0]['trace'][field]=1;run('numeric_'+field+'_still_reject',d,'fail')
    d=source.fixture();d[0]['trace']['loss_fields']['collector']=1;run('collector_loss_still_reject',d,'fail')
    d=source.fixture();d[0]['trace'].pop('loss_fields');run('unknown_loss_still_reject',d,'fail')
    d=v5_fixture();d[2].pop();run('v5_relevant_source_omission_still_reject',d,'fail')
    d=v5_fixture();d[4][2]['raw_event_header_hex']='00'*80;run('v5_raw_header_source_still_checked',d,'fail')
    run('v5_complete_chain_check_still_active',v5_fixture(),'pass')
    result={'status':'pass','case_count':len(results),'cases':results,
        'source_refs':{name:v.artifact(HERE/name)for name in('recovery_trace_etl.py','recovery_verify_trace.py','recovery_trace_schema_tests.py')},
        'new_ETW_or_UAC':False,'actual_workload_run':False,'actual_qualification':False,
        'scope':'pure synthetic schema, loss-source and existing interval checks; actual v5 qualification requires authenticated schema and full captured-chain verification'}
    path=OUT/'SCHEMA_TESTS.json'
    with path.open('x',encoding='utf8')as file:json.dump(result,file,indent=2)
    print(json.dumps(v.artifact(path)))

if __name__=='__main__':main()
