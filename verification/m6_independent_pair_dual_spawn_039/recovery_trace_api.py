"""Native x64 ETW declarations shared by the bounded collector and ETL reader."""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
from pathlib import Path
import struct
import uuid

HERE=Path(__file__).resolve().parent
RAW=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/recovery/trace').resolve()
PYTHON=Path('D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe').resolve()
GENERATION='repair_002'
GENERATION_ROOT=RAW/'generations'/GENERATION
SESSION='HumanEye039RecoverySchedulingRepair002'
SESSION_GUID='d301dc39-dca0-4f02-9ab9-039039039002'
K=C.WinDLL('kernel32',use_last_error=True)
A=C.WinDLL('advapi32',use_last_error=True)

class GUID(C.Structure):
    _fields_=[('Data1',W.DWORD),('Data2',W.WORD),('Data3',W.WORD),('Data4',C.c_ubyte*8)]
    @classmethod
    def of(cls,value):return cls.from_buffer_copy(uuid.UUID(value).bytes_le)
    def text(self):return str(uuid.UUID(bytes_le=bytes(self)))

class WNODE(C.Structure):
    _fields_=[('BufferSize',W.ULONG),('ProviderId',W.ULONG),('HistoricalContext',C.c_ulonglong),
        ('TimeStamp',C.c_longlong),('Guid',GUID),('ClientContext',W.ULONG),('Flags',W.ULONG)]

class PROPERTIES(C.Structure):
    _fields_=[('Wnode',WNODE)]+[(name,W.ULONG) for name in
        ('BufferSize','MinimumBuffers','MaximumBuffers','MaximumFileSize','LogFileMode','FlushTimer',
         'EnableFlags','AgeLimit','NumberOfBuffers','FreeBuffers','EventsLost','BuffersWritten',
         'LogBuffersLost','RealTimeBuffersLost')]+[('LoggerThreadId',W.HANDLE),
         ('LogFileNameOffset',W.ULONG),('LoggerNameOffset',W.ULONG)]

A.StartTraceW.argtypes=[C.POINTER(C.c_ulonglong),W.LPCWSTR,C.POINTER(PROPERTIES)]
A.StartTraceW.restype=W.ULONG
A.ControlTraceW.argtypes=[C.c_ulonglong,W.LPCWSTR,C.POINTER(PROPERTIES),W.ULONG]
A.ControlTraceW.restype=W.ULONG
K.QueryPerformanceCounter.argtypes=[C.POINTER(C.c_longlong)];K.QueryPerformanceCounter.restype=W.BOOL
K.QueryPerformanceFrequency.argtypes=[C.POINTER(C.c_longlong)];K.QueryPerformanceFrequency.restype=W.BOOL

def qpc():
    value=C.c_longlong();assert K.QueryPerformanceCounter(C.byref(value));return value.value

def qpf():
    value=C.c_longlong();assert K.QueryPerformanceFrequency(C.byref(value));return value.value

def pin(path):
    path=Path(path).resolve(strict=True);body=path.read_bytes()
    return {'path':str(path),'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()}

def verify(ref):
    now=pin(ref['path']);assert now==ref,(now,ref);return now

def save(path,value):
    path=Path(path).resolve();assert path.is_relative_to(RAW)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.tmp')
    with tmp.open('xb') as stream:stream.write((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf8'))
    assert not path.exists();tmp.rename(path);return pin(path)

def properties(etl):
    buf=C.create_string_buffer(C.sizeof(PROPERTIES)+8192)
    p=C.cast(buf,C.POINTER(PROPERTIES));v=p.contents
    v.Wnode.BufferSize=C.sizeof(buf);v.Wnode.Guid=GUID.of(SESSION_GUID)
    v.Wnode.ClientContext=1;v.Wnode.Flags=0x00020000
    v.BufferSize=256;v.MinimumBuffers=64;v.MaximumBuffers=256
    # Bounded sequential file: at its cap ETW stops, which fails the proof gate.
    v.MaximumFileSize=256;v.LogFileMode=0x02000001;v.FlushTimer=1
    v.EnableFlags=0x813 # process, thread, context switch, dispatcher/ready-thread
    v.LogFileNameOffset=C.sizeof(PROPERTIES);v.LoggerNameOffset=C.sizeof(PROPERTIES)+4096
    for offset,text in ((v.LogFileNameOffset,str(etl)),(v.LoggerNameOffset,SESSION)):
        encoded=(text+'\0').encode('utf-16-le');assert len(encoded)<4096
        C.memmove(C.addressof(buf)+offset,encoded,len(encoded))
    return buf,p

def control_properties():
    """Fresh zeroed native output buffer, with room for both returned strings."""
    buf=C.create_string_buffer(C.sizeof(PROPERTIES)+8192)
    p=C.cast(buf,C.POINTER(PROPERTIES));v=p.contents
    v.Wnode.BufferSize=C.sizeof(buf);v.Wnode.Guid=GUID.of(SESSION_GUID);v.Wnode.Flags=0x00020000
    v.LoggerNameOffset=C.sizeof(PROPERTIES);v.LogFileNameOffset=C.sizeof(PROPERTIES)+4096
    # String regions stay zero-filled. QUERY/STOP receive no proposed filename.
    return buf,p

def control(handle,code):
    # STOP is permitted only by the successful StartTrace handle. A logger name
    # is never supplied alongside that handle and is never a STOP fallback.
    assert isinstance(handle,int) and handle>0 and code in (0,1)
    buf,p=control_properties()
    rc=int(A.ControlTraceW(handle,None,p,code))
    row={key:int(getattr(p.contents,key)) for key in ('NumberOfBuffers','FreeBuffers','EventsLost',
        'BuffersWritten','LogBuffersLost','RealTimeBuffersLost')}
    row.update(code=rc,error=C.FormatError(rc),owned_handle=handle,lookup='successful_StartTrace_handle_only',
        output_logger_offset=int(p.contents.LoggerNameOffset),output_filename_offset=int(p.contents.LogFileNameOffset));return row

def query_name():
    """Independent read-only absence check. This never acquires ownership."""
    buf,p=control_properties()
    rc=int(A.ControlTraceW(0,SESSION,p,0))
    return {'code':rc,'error':C.FormatError(rc),'lookup':'name_QUERY_only','name':SESSION}

def process_identity(pid,*,image_hash=True):
    """Read native PID/create-time/image identity without mutating a process."""
    K.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD];K.OpenProcess.restype=W.HANDLE
    K.GetProcessTimes.argtypes=[W.HANDLE]+[C.POINTER(W.FILETIME)]*4;K.GetProcessTimes.restype=W.BOOL
    K.QueryFullProcessImageNameW.argtypes=[W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)];K.QueryFullProcessImageNameW.restype=W.BOOL
    K.WaitForSingleObject.argtypes=[W.HANDLE,W.DWORD];K.WaitForSingleObject.restype=W.DWORD
    K.CloseHandle.argtypes=[W.HANDLE];K.CloseHandle.restype=W.BOOL
    handle=K.OpenProcess(0x1000|0x100000,False,pid)
    if not handle:
        error=C.get_last_error()
        return {'pid':pid,'status':'absent' if error in (87,1168) else 'unknown','error':error}
    try:
        created,ended,kernel,user=[W.FILETIME() for _ in range(4)]
        if not K.GetProcessTimes(handle,C.byref(created),C.byref(ended),C.byref(kernel),C.byref(user)):
            return {'pid':pid,'status':'unknown','error':C.get_last_error()}
        size=W.DWORD(32768);name=C.create_unicode_buffer(size.value)
        if not K.QueryFullProcessImageNameW(handle,0,name,C.byref(size)):
            return {'pid':pid,'status':'unknown','error':C.get_last_error()}
        wait=int(K.WaitForSingleObject(handle,0))
        result={'pid':pid,'status':'running' if wait==258 else 'exited' if wait==0 else 'unknown',
            'creation_time_100ns':(created.dwHighDateTime<<32)|created.dwLowDateTime,
            'image_path':str(Path(name.value).resolve()),'native_wait_result':wait}
        if image_hash:result['image_ref']=pin(name.value)
        return result
    finally:K.CloseHandle(handle)

def topology(folder):
    f=K.GetLogicalProcessorInformationEx;f.argtypes=[C.c_int,C.c_void_p,C.POINTER(W.DWORD)];f.restype=W.BOOL
    size=W.DWORD();assert not f(0,None,C.byref(size)) and C.get_last_error()==122
    buf=C.create_string_buffer(size.value);assert f(0,buf,C.byref(size))
    raw=buf.raw[:size.value];path=Path(folder)/'topology.bin'
    with path.open('xb') as stream:stream.write(raw)
    cores=[];flat=[];offset=0
    while offset<len(raw):
        rel,length=struct.unpack_from('<II',raw,offset);assert rel==0 and length>=48
        count=struct.unpack_from('<H',raw,offset+30)[0];groups=[]
        for k in range(count):
            mask,group=struct.unpack_from('<QH',raw,offset+32+16*k)
            groups.append({'group':group,'mask':mask})
            for logical in range(64):
                if mask>>logical&1:flat.append({'group':group,'logical_processor':logical,'physical_core_id':len(cores)})
        cores.append({'physical_core_id':len(cores),'flags':raw[offset+8],'efficiency_class':raw[offset+9],'groups':groups})
        offset+=length
    assert offset==len(raw)
    return {'raw':pin(path),'cores':cores,'topology':flat}

assert C.sizeof(C.c_void_p)==8 and C.sizeof(WNODE)==48 and C.sizeof(PROPERTIES)==120
