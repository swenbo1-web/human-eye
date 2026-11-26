"""Original-QPC ETL extraction using Windows OpenTraceW/ProcessTrace, no trace starts."""
from __future__ import annotations
import argparse
import collections
import ctypes as C
from ctypes import wintypes as W
import importlib.util
import json
from pathlib import Path
import struct

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_039_recovery_trace_api',HERE/'recovery_trace_api.py')
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)

class EVENT_DESCRIPTOR(C.Structure):
    _fields_=[('Id',W.USHORT),('Version',C.c_ubyte),('Channel',C.c_ubyte),('Level',C.c_ubyte),
        ('Opcode',C.c_ubyte),('Task',W.USHORT),('Keyword',C.c_ulonglong)]

class EVENT_HEADER(C.Structure):
    _fields_=[('Size',W.USHORT),('HeaderType',W.USHORT),('Flags',W.USHORT),('EventProperty',W.USHORT),
        ('ThreadId',W.ULONG),('ProcessId',W.ULONG),('TimeStamp',C.c_longlong),('ProviderId',api.GUID),
        ('EventDescriptor',EVENT_DESCRIPTOR),('ProcessorTime',C.c_ulonglong),('ActivityId',api.GUID)]

class EVENT_RECORD(C.Structure):
    _fields_=[('EventHeader',EVENT_HEADER),('BufferContext',C.c_ubyte*4),('ExtendedDataCount',W.USHORT),
        ('UserDataLength',W.USHORT),('ExtendedData',C.c_void_p),('UserData',C.c_void_p),('UserContext',C.c_void_p)]

class TIME_ZONE_INFORMATION(C.Structure):
    _fields_=[('Bias',W.LONG),('StandardName',W.WCHAR*32),('StandardDate',W.WORD*8),('StandardBias',W.LONG),
        ('DaylightName',W.WCHAR*32),('DaylightDate',W.WORD*8),('DaylightBias',W.LONG)]

class TRACE_LOGFILE_HEADER(C.Structure):
    _fields_=[('BufferSize',W.ULONG),('Version',W.ULONG),('ProviderVersion',W.ULONG),('NumberOfProcessors',W.ULONG),
        ('EndTime',C.c_longlong),('TimerResolution',W.ULONG),('MaximumFileSize',W.ULONG),('LogFileMode',W.ULONG),
        ('BuffersWritten',W.ULONG),('StartBuffers',W.ULONG),('PointerSize',W.ULONG),('EventsLost',W.ULONG),
        ('CpuSpeedInMHz',W.ULONG),('LoggerName',W.LPWSTR),('LogFileName',W.LPWSTR),('TimeZone',TIME_ZONE_INFORMATION),
        ('BootTime',C.c_longlong),('PerfFreq',C.c_longlong),('StartTime',C.c_longlong),('ReservedFlags',W.ULONG),('BuffersLost',W.ULONG)]

class EVENT_TRACE_LOGFILEW(C.Structure):
    _fields_=[('LogFileName',W.LPWSTR),('LoggerName',W.LPWSTR),('CurrentTime',C.c_longlong),('BuffersRead',W.ULONG),
        ('ProcessTraceMode',W.ULONG),('CurrentEvent',C.c_ubyte*88),('LogfileHeader',TRACE_LOGFILE_HEADER),
        ('BufferCallback',C.c_void_p),('BufferSize',W.ULONG),('Filled',W.ULONG),('EventsLost',W.ULONG),
        ('EventRecordCallback',C.c_void_p),('IsKernelTrace',W.ULONG),('Context',C.c_void_p)]

CALLBACK=C.WINFUNCTYPE(None,C.POINTER(EVENT_RECORD))
BUFFER_CALLBACK=C.WINFUNCTYPE(W.ULONG,C.POINTER(EVENT_TRACE_LOGFILEW))
E=C.WinDLL('advapi32',use_last_error=True)
E.OpenTraceW.argtypes=[C.POINTER(EVENT_TRACE_LOGFILEW)];E.OpenTraceW.restype=C.c_ulonglong
E.ProcessTrace.argtypes=[C.POINTER(C.c_ulonglong),W.ULONG,C.c_void_p,C.c_void_p];E.ProcessTrace.restype=W.ULONG
E.CloseTrace.argtypes=[C.c_ulonglong];E.CloseTrace.restype=W.ULONG
THREAD_GUID='3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c'
LOST_EVENT_GUID='6a399ae0-4bc6-4de9-870b-3657f8947e7e'

def decode_row(row):
    """Version-gated stable payload prefix. PID is never inferred from CSwitch header."""
    provider=row['provider'];op=row['opcode'];body=bytes.fromhex(row['raw_user_data_hex'])
    if provider!=THREAD_GUID:return None,None
    if op==36:
        valid=(row['version'] in (2,3,4) and len(body)>=24) or (row['version']==5 and len(body)==28)
        if not valid:raise ValueError('unsupported CSwitch version/length')
        new,old=struct.unpack_from('<II',body)
        return 'switch',dict(row,new_tid=new,old_tid=old,new_pid=None,old_pid=None)
    if op in (1,2,3,4):
        if row['version'] not in (2,3,4) or len(body)<8:raise ValueError('unsupported Thread lifecycle version/length')
        pid,tid=struct.unpack_from('<II',body)
        return 'thread',dict(row,pid=pid,tid=tid,kind={1:'start',2:'end',3:'dcstart',4:'dcend'}[op])
    if op==50:
        if len(body)<4:raise ValueError('short ReadyThread payload')
        return 'ready',dict(row,tid=struct.unpack_from('<I',body)[0])
    return None,None

def parse(etl,output,*,collector=None):
    etl=Path(etl).resolve(strict=True);output=Path(output).resolve()
    assert etl.is_relative_to(api.RAW) or etl.is_relative_to(api.RAW.parents[1]/'trace')
    assert output.is_relative_to(api.RAW);output.mkdir(parents=True,exist_ok=False)
    if collector:
        collector=Path(collector).resolve(strict=True);closed=json.loads(collector.read_bytes())
        api.verify(closed['etl']);assert Path(closed['etl']['path']).resolve()==etl
        topo=json.loads(Path(closed['topology_path']).read_bytes());api.verify(topo['raw'])
        assert {r['group'] for r in topo['topology']}=={0},'this fixed reader supports the qualified single-group host only'
    else:closed=None;topo={'topology':[]}
    files={name:(output/name).open('x',encoding='utf8',buffering=1024*1024) for name in
        ('RECORDS.jsonl','SWITCHES.jsonl','THREADS.jsonl','READY_THREADS.jsonl','BUFFERS.jsonl')}
    counts=collections.Counter();errors=[];lost_events=[];first=None;last=None;buffer_stats=[]
    def emit(name,row):files[name].write(json.dumps(row,separators=(',',':'))+'\n')
    def on_event(pointer):
        nonlocal first,last
        try:
            event=pointer.contents;h=event.EventHeader;desc=h.EventDescriptor
            context=bytes(event.BufferContext);cpu=struct.unpack_from('<H',context)[0] if h.Flags&0x200 else context[0]
            data=C.string_at(event.UserData,event.UserDataLength) if event.UserDataLength else b''
            row={'record_index':counts['records'],'qpc':int(h.TimeStamp),'group':0,'cpu':cpu,
                'provider':h.ProviderId.text(),'version':int(desc.Version),'opcode':int(desc.Opcode),'event_id':int(desc.Id),
                'header_pid_untrusted_for_switch':int(h.ProcessId),'header_tid_untrusted_for_switch':int(h.ThreadId),
                'flags':int(h.Flags),'buffer_context_hex':context.hex(),'raw_event_header_hex':bytes(h).hex(),
                'raw_user_data_hex':data.hex()}
            counts['records']+=1;emit('RECORDS.jsonl',row)
            first=row['qpc'] if first is None else min(first,row['qpc']);last=row['qpc'] if last is None else max(last,row['qpc'])
            kind,decoded=decode_row(row)
            if kind:
                counts[kind]+=1;emit({'switch':'SWITCHES.jsonl','thread':'THREADS.jsonl','ready':'READY_THREADS.jsonl'}[kind],decoded)
            if row['provider']==LOST_EVENT_GUID and row['opcode'] in (32,33,34):lost_events.append(row)
        except BaseException as exc:errors.append({'callback':'event','type':type(exc).__name__,'message':str(exc),'record_index':counts['records']})
    def on_buffer(pointer):
        try:
            item=pointer.contents
            row={'buffers_read':int(item.BuffersRead),'events_lost':int(item.EventsLost),
                'buffer_size':int(item.BufferSize),'filled':int(item.Filled),'current_time_raw':int(item.CurrentTime)}
            buffer_stats.append(row);emit('BUFFERS.jsonl',row)
            return 1
        except BaseException as exc:errors.append({'callback':'buffer','message':str(exc)});return 0
    cb=CALLBACK(on_event);bcb=BUFFER_CALLBACK(on_buffer)
    log=EVENT_TRACE_LOGFILEW();log.LogFileName=str(etl)
    requested_mode=0x10000000|0x1000
    log.ProcessTraceMode=requested_mode # EVENT_RECORD + RAW_TIMESTAMP, never wall-clock converted
    log.EventRecordCallback=C.cast(cb,C.c_void_p);log.BufferCallback=C.cast(bcb,C.c_void_p)
    handle=int(E.OpenTraceW(C.byref(log)));assert handle!=0xffffffffffffffff,('OpenTraceW',C.get_last_error())
    h=log.LogfileHeader
    header={name:int(getattr(h,name)) for name in ('BufferSize','Version','ProviderVersion','NumberOfProcessors','EndTime',
        'TimerResolution','MaximumFileSize','LogFileMode','BuffersWritten','StartBuffers','PointerSize','EventsLost',
        'CpuSpeedInMHz','BootTime','PerfFreq','StartTime','ReservedFlags','BuffersLost')}
    try:
        native_handle=C.c_ulonglong(handle);code=int(E.ProcessTrace(C.byref(native_handle),1,None,None))
    finally:
        close=int(E.CloseTrace(handle))
        for stream in files.values():stream.close()
    loss={'events_lost_header':header['EventsLost'],'buffers_lost_header':header['BuffersLost'],
        'events_lost_buffer_callbacks':max((r['events_lost'] for r in buffer_stats),default=0),'lost_event_records':len(lost_events)}
    if closed:
        assert header['PerfFreq']==closed['qpc_frequency_hz']
        loss['collector_events_lost']=closed['stop']['EventsLost'];loss['collector_log_buffers_lost']=closed['stop']['LogBuffersLost']
        loss['collector_realtime_buffers_lost']=closed['stop']['RealTimeBuffersLost']
    zero_loss=all(v==0 for v in loss.values())
    raw_qpc_confirmed=header['ReservedFlags']==1 and header['PerfFreq']>0
    clean=code==0 and close==0 and not errors and zero_loss and raw_qpc_confirmed
    summary={'schema':'039-raw-qpc-etl-v1','status':'parsed_complete' if clean else 'parse_or_loss_failure',
        'clock':{'kind':'QPC' if raw_qpc_confirmed else 'unconfirmed','frequency_hz':header['PerfFreq'],
            'raw_timestamp':True,'header_clock_type':header['ReservedFlags'],'raw_qpc_confirmed':raw_qpc_confirmed},
        'trace':{'start_qpc':closed['active_start_qpc'] if closed else None,
            'end_qpc':closed['active_end_qpc'] if closed else None,
            'active_start_qpc':closed['active_start_qpc'] if closed else None,
            'active_end_qpc':closed['active_end_qpc'] if closed else None,
            'first_record_qpc':first,'last_record_qpc':last,'events_lost':max(loss.values()),
            'buffers_lost':max((loss['buffers_lost_header'],loss.get('collector_log_buffers_lost',0))),
            'loss_fields':loss,'parse_errors':errors,'all_losses_zero':zero_loss},
        'initial_cpu_state':[],'initial_state_scope':'unknown before first CSwitch perCPU; never extend backwards',
        'topology':topo['topology'],'topology_raw_ref':topo.get('raw'),'topology_ref':topo.get('raw'),'header':header,
        'ProcessTraceMode':hex(requested_mode),'ProcessTraceMode_returned_union':hex(log.ProcessTraceMode),
        'ProcessTrace_returncode':code,'CloseTrace_returncode':close,
        'counts':dict(counts),'switches_ref':api.pin(output/'SWITCHES.jsonl'),
        'threads_ref':api.pin(output/'THREADS.jsonl'),'ready_threads_ref':api.pin(output/'READY_THREADS.jsonl'),
        'records_ref':api.pin(output/'RECORDS.jsonl'),'buffers_ref':api.pin(output/'BUFFERS.jsonl'),
        'etl_ref':api.pin(etl),'collector_ref':api.pin(collector) if collector else None,
        'reader_source':api.pin(__file__),'PID_resolution':'only Thread lifecycle; CSwitch header PID/TID never interpreted as subjects'}
    return api.save(output/'PARSE.json',summary)

def main():
    p=argparse.ArgumentParser();p.add_argument('--etl',required=True);p.add_argument('--output',required=True);p.add_argument('--collector')
    args=p.parse_args();print(json.dumps(parse(args.etl,args.output,collector=args.collector)))

assert C.sizeof(EVENT_HEADER)==80 and C.sizeof(EVENT_RECORD)==112
assert C.sizeof(TRACE_LOGFILE_HEADER)==280 and C.sizeof(EVENT_TRACE_LOGFILEW)==448
assert EVENT_TRACE_LOGFILEW.EventRecordCallback.offset==424
if __name__=='__main__':main()
