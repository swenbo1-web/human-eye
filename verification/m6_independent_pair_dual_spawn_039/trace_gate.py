"""039 owned-session ETW capability preflight. Never changes token/session ACLs."""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import struct
import subprocess
import sys
import time
import uuid

RAW = Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/trace')
SESSION = 'HumanEye039SchedulingPreflight'
SYSTEM_MODE = 0x02000000

class GUID(C.Structure):
    _fields_ = [('Data1',W.DWORD),('Data2',W.WORD),('Data3',W.WORD),('Data4',C.c_ubyte*8)]
    @classmethod
    def of(cls,value):
        return cls.from_buffer_copy(uuid.UUID(value).bytes_le)

class WNODE(C.Structure):
    _fields_=[('BufferSize',W.ULONG),('ProviderId',W.ULONG),('HistoricalContext',C.c_ulonglong),
        ('TimeStamp',C.c_longlong),('Guid',GUID),('ClientContext',W.ULONG),('Flags',W.ULONG)]

class PROPERTIES(C.Structure):
    _fields_=[('Wnode',WNODE)]+[(name,W.ULONG) for name in
        ('BufferSize','MinimumBuffers','MaximumBuffers','MaximumFileSize','LogFileMode','FlushTimer',
         'EnableFlags','AgeLimit','NumberOfBuffers','FreeBuffers','EventsLost','BuffersWritten',
         'LogBuffersLost','RealTimeBuffersLost')]+[('LoggerThreadId',W.HANDLE),
         ('LogFileNameOffset',W.ULONG),('LoggerNameOffset',W.ULONG)]

K=C.WinDLL('kernel32',use_last_error=True)
A=C.WinDLL('advapi32',use_last_error=True)
A.StartTraceW.argtypes=[C.POINTER(C.c_ulonglong),W.LPCWSTR,C.POINTER(PROPERTIES)]
A.StartTraceW.restype=W.ULONG
A.ControlTraceW.argtypes=[C.c_ulonglong,W.LPCWSTR,C.POINTER(PROPERTIES),W.ULONG]
A.ControlTraceW.restype=W.ULONG
A.EnableTraceEx2.argtypes=[C.c_ulonglong,C.POINTER(GUID),W.ULONG,C.c_ubyte,C.c_ulonglong,C.c_ulonglong,W.ULONG,C.c_void_p]
A.EnableTraceEx2.restype=W.ULONG

def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    body=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf8')
    with path.open('xb') as stream:stream.write(body)
    return {'path':str(path),'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()}

def command(folder,label,argv):
    started=time.perf_counter_ns()
    done=subprocess.run(argv,capture_output=True,timeout=15)
    for suffix,body in (('stdout.bin',done.stdout),('stderr.bin',done.stderr)):
        with (folder/(label+'.'+suffix)).open('xb') as stream:stream.write(body)
    return {'argv':argv,'returncode':done.returncode,'wall_ns':time.perf_counter_ns()-started,
        'stdout_path':str(folder/(label+'.stdout.bin')),'stderr_path':str(folder/(label+'.stderr.bin')),
        'stdout_text':done.stdout.decode('utf8',errors='replace'),'stderr_text':done.stderr.decode('utf8',errors='replace')}

def topology(folder):
    f=K.GetLogicalProcessorInformationEx;f.argtypes=[C.c_int,C.c_void_p,C.POINTER(W.DWORD)];f.restype=W.BOOL
    size=W.DWORD();assert not f(0,None,C.byref(size)) and C.get_last_error()==122
    buf=C.create_string_buffer(size.value);assert f(0,buf,C.byref(size))
    raw=buf.raw[:size.value];(folder/'topology.bin').write_bytes(raw)
    rows=[];offset=0
    while offset<len(raw):
        rel,length=struct.unpack_from('<II',raw,offset);assert rel==0 and length>=48
        count=struct.unpack_from('<H',raw,offset+30)[0]
        groups=[]
        for k in range(count):
            mask,group=struct.unpack_from('<QH',raw,offset+32+16*k)
            groups.append({'group':group,'mask':mask,'logical_processors':[i for i in range(64) if mask>>i&1]})
        rows.append({'physical_core_index':len(rows),'flags':raw[offset+8],
            'efficiency_class':raw[offset+9],'groups':groups});offset+=length
    freq=C.c_longlong();qpc=C.c_longlong();assert K.QueryPerformanceFrequency(C.byref(freq));assert K.QueryPerformanceCounter(C.byref(qpc))
    return {'api':'GetLogicalProcessorInformationEx(RelationProcessorCore)','raw_bytes':len(raw),
        'raw_sha256':hashlib.sha256(raw).hexdigest(),'cores':rows,'qpc_frequency':freq.value,
        'qpc_now':qpc.value,'perf_counter_ns_now':time.perf_counter_ns(),
        'clock':time.get_clock_info('perf_counter')._asdict() if hasattr(time.get_clock_info('perf_counter'),'_asdict') else str(time.get_clock_info('perf_counter'))}

def props(name,path,system):
    size=C.sizeof(PROPERTIES)+4096
    buf=C.create_string_buffer(size);p=C.cast(buf,C.POINTER(PROPERTIES));v=p.contents
    v.Wnode.BufferSize=size;v.Wnode.Guid=GUID.of('8da6cf58-cfca-4c30-9b77-e03903903901' if system else '8da6cf58-cfca-4c30-9b77-e03903903902')
    v.Wnode.ClientContext=1;v.Wnode.Flags=0x00020000
    v.BufferSize=64;v.MinimumBuffers=16;v.MaximumBuffers=32;v.MaximumFileSize=16
    v.LogFileMode=1|(SYSTEM_MODE if system else 0);v.EnableFlags=0x13 if system else 0
    v.LogFileNameOffset=C.sizeof(PROPERTIES);v.LoggerNameOffset=C.sizeof(PROPERTIES)+2048
    for offset,text in ((v.LogFileNameOffset,str(path)),(v.LoggerNameOffset,name)):
        encoded=(text+'\0').encode('utf-16-le');assert len(encoded)<=2048;C.memmove(C.addressof(buf)+offset,encoded,len(encoded))
    return buf,p

def stats(p):
    return {key:getattr(p.contents,key) for key in ('NumberOfBuffers','FreeBuffers','EventsLost','BuffersWritten','LogBuffersLost','RealTimeBuffersLost')}

def raw_trial(folder,system):
    name=SESSION+('System' if system else 'ManifestAlternative');etl=folder/(name+'.etl')
    buf,p=props(name,etl,system);handle=C.c_ulonglong()
    start=int(A.StartTraceW(C.byref(handle),name,p))
    row={'name':name,'system_logger':system,'StartTraceW':start,'error':C.FormatError(start),
        'handle':handle.value,'file':str(etl),'qpc_clock_requested':True,'EnableFlags':p.contents.EnableFlags,
        'LogFileMode':p.contents.LogFileMode,'properties_size':C.sizeof(PROPERTIES),'stopped_owned_session':False}
    if start:return row
    try:
        if not system:
            provider=GUID.of('599a2a76-4d91-4910-9ac7-7d33f2e97a6c')
            code=int(A.EnableTraceEx2(handle.value,C.byref(provider),1,5,0xffffffffffffffff,0,0,None))
            row['SystemSchedulerProvider_EnableTraceEx2']={'code':code,'error':C.FormatError(code),
                'guid':'599a2a76-4d91-4910-9ac7-7d33f2e97a6c','match_any_keyword':'0xffffffffffffffff'}
        # StartTrace/ControlTrace may overwrite the supplied size. Restore the
        # allocation size before each control operation; attempt001 raw errors
        # are preserved separately under trace/attempt_001.
        p.contents.Wnode.BufferSize=C.sizeof(buf)
        row['query_code']=int(A.ControlTraceW(handle.value,name,p,0));row['before_stats']=stats(p)
    finally:
        p.contents.Wnode.BufferSize=C.sizeof(buf)
        row['stop_code']=int(A.ControlTraceW(handle.value,name,p,1));row['stop_stats']=stats(p)
        # Microsoft explicitly documents ERROR_MORE_DATA after STOP as already
        # stopped. Independent exact-name absence check remains authoritative.
        row['stopped_owned_session']=row['stop_code'] in (0,234)
    return row

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--attempt',default='attempt_002')
    args=parser.parse_args();folder=(RAW/args.attempt).resolve()
    assert folder.is_relative_to(RAW.resolve()) and folder!=RAW.resolve()
    folder.mkdir(parents=True,exist_ok=False)
    env={'python':sys.executable,'version':sys.version,'os':platform.platform(),'pid':os.getpid(),
        'pointer_bits':C.sizeof(C.c_void_p)*8,'changed_privileges':False,'changed_permissions':False,
        'borrowed_existing_session':False}
    env['whoami']=command(folder,'whoami',['whoami.exe','/all'])
    env['power']=command(folder,'power',['powercfg.exe','/getactivescheme'])
    env['sessions_before']=command(folder,'sessions_before',['logman.exe','query','-ets'])
    env['topology']=topology(folder)
    save(folder/'ENVIRONMENT.json',env)
    profile=folder/'trace.wprp'
    profile.write_text('''<?xml version="1.0" encoding="utf-8"?>
<WindowsPerformanceRecorder Version="1.0"><Profiles>
<SystemCollector Id="HE039Collector" Name="HumanEye039SchedulingPreflightWPR"><BufferSize Value="64"/><Buffers Value="32"/></SystemCollector>
<SystemProvider Id="HE039Provider"><Keywords><Keyword Value="ProcessThread"/><Keyword Value="CSwitch"/></Keywords></SystemProvider>
<Profile Id="HE039.Verbose.File" Name="HE039" Description="Owned 039 scheduling capability preflight" LoggingMode="File" DetailLevel="Verbose">
<Collectors><SystemCollectorId Value="HE039Collector"><SystemProviderId Value="HE039Provider"/></SystemCollectorId></Collectors></Profile>
</Profiles></WindowsPerformanceRecorder>''',encoding='utf8')
    wpr=command(folder,'wpr_start',['wpr.exe','-start',str(profile)+'!HE039','-filemode','-recordtempto',str(folder),'-instancename',SESSION+'WPR'])
    if wpr['returncode']==0:
        # Stop only the explicitly-owned instance, never default WPR/global logger.
        wpr['stop']=command(folder,'wpr_stop',['wpr.exe','-stop',str(folder/'wpr.etl'),'-instancename',SESSION+'WPR'])
    native=raw_trial(folder,True)
    alternative=raw_trial(folder,False)
    after=command(folder,'sessions_after',['logman.exe','query','-ets'])
    unexpected=(wpr['returncode']==0 or native['StartTraceW']==0 or
        alternative.get('SystemSchedulerProvider_EnableTraceEx2',{}).get('code')==0)
    result={'schema':'039-scheduling-capability-v1',
        'status':'unqualified_requires_event_consumer' if unexpected else 'blocked_no_verified_context_switch_intervals',
        'wpr':wpr,'raw_system':native,'raw_manifest_alternative':alternative,'sessions_after':after,
        'formal_runs_executed':False,'tiny_compute_executed':False,'event_intervals_available':False,
        'drops':'not_assessable_without_successful_scheduler_capture','environment':str(folder/'ENVIRONMENT.json'),
        'owned_session_cleanup_ok':all(r['StartTraceW']!=0 or r['stopped_owned_session'] for r in (native,alternative)),
        'next':'If any scheduler enable succeeds, do not accept blocked result; implement real event consumer and tiny QPC/PID/TID interval qualification before formal runs.'}
    ref=save(folder/'RESULT.json',result);print(json.dumps(ref))

if __name__=='__main__':main()
