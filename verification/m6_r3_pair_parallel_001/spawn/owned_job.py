"""Independent Windows Job ownership, hard deadline, and current group resources."""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import _winapi
import os
import subprocess
from time import monotonic_ns, sleep

from common import PYTHON


K = C.WinDLL("kernel32", use_last_error=True)
P = C.WinDLL("psapi", use_last_error=True)
H = W.HANDLE
U = C.c_size_t
D = W.DWORD
Q = C.c_int64
Z = C.c_void_p


def bind(lib, name, restype, *args):
    method = getattr(lib,name)
    method.restype,method.argtypes=restype,args
    return method


close = bind(K,"CloseHandle",W.BOOL,H)
new = bind(K,"CreateJobObjectW",H,Z,W.LPCWSTR)
set_info = bind(K,"SetInformationJobObject",W.BOOL,H,C.c_int,Z,D)
get_info = bind(K,"QueryInformationJobObject",W.BOOL,H,C.c_int,Z,D,Z)
assign = bind(K,"AssignProcessToJobObject",W.BOOL,H,H)
terminate = bind(K,"TerminateJobObject",W.BOOL,H,D)
resume = bind(K,"ResumeThread",D,H)
open_process = bind(K,"OpenProcess",H,D,W.BOOL,D)
mem_info = bind(P,"GetProcessMemoryInfo",W.BOOL,H,Z,D)


class Basic(C.Structure):
    _fields_=[("process_time",Q),("job_time",Q),("flags",D),("min_work",U),("max_work",U),
              ("active_count",D),("affinity",U),("priority",D),("schedule",D)]


class Extended(C.Structure):
    _fields_=[("basic",Basic),("io",C.c_uint64*6),("proc_limit",U),("job_limit",U),
              ("proc_peak",U),("job_peak",U)]


class Ids(C.Structure):
    _fields_=[("total",D),("num",D),("pids",U*20)]


class Accounting(C.Structure):
    _fields_=[("user",Q),("kernel",Q),("period_user",Q),("period_kernel",Q),
              ("faults",D),("total",D),("active",D),("terminated",D)]


class Memory(C.Structure):
    _fields_=[("size",D),("page_faults",D),("peak",U),("working",U),("peak_pool",U),("pool",U),
              ("peak_nonpage",U),("nonpage",U),("page",U),("peak_page",U),("private",U)]


def checked(result):
    if not result:
        raise C.WinError(C.get_last_error())
    return result


class Job:
    def __init__(self):
        self.handle=checked(new(None,None))
        data=Extended()
        data.basic.flags=0x2000  # kill owned processes when the job handle closes
        try:
            checked(set_info(self.handle,9,C.byref(data),C.sizeof(data)))
        except BaseException:
            close(self.handle)
            raise

    def query(self,typ,kind):
        data=typ()
        checked(get_info(self.handle,kind,C.byref(data),C.sizeof(data),None))
        return data

    def pids(self):
        data=self.query(Ids,3)
        return list(data.pids[:data.num])

    def accounting(self):
        data=self.query(Accounting,1)
        return {"cpu_ns":(data.user+data.kernel)*100,"total_processes":data.total,
                "active_processes":data.active,"terminated_processes_os":data.terminated}

    def sample(self):
        a=monotonic_ns()
        pids=self.pids()
        values=[]
        absent=[]
        for pid in pids:
            handle=open_process(0x0400|0x0010,False,pid)
            if not handle:
                absent.append(pid)
                continue
            try:
                data=Memory()
                data.size=C.sizeof(data)
                if mem_info(handle,C.byref(data),C.sizeof(data)):
                    values.append({"pid":pid,"working_bytes":data.working,"private_bytes":data.private})
                else:
                    absent.append(pid)
            finally:
                close(handle)
        return {"open_ns":a,"closed_ns":monotonic_ns(),"pids":pids,"rows":values,"missing":absent,
                "group_working_bytes":None if absent else sum(x["working_bytes"] for x in values),
                "group_private_bytes":None if absent else sum(x["private_bytes"] for x in values)}

    def launch(self,argv,env,cwd):
        command=subprocess.list2cmdline(argv)
        ph,th,pid,tid=_winapi.CreateProcess(str(PYTHON),command,None,None,False,
                                            0x4|0x08000000,env,str(cwd),subprocess.STARTUPINFO())
        try:
            checked(assign(self.handle,int(ph)))   # before even the venv launcher may run
            if resume(int(th))==0xffffffff:
                raise C.WinError(C.get_last_error())
        except BaseException:
            _winapi.TerminateProcess(ph,126)
            _winapi.WaitForSingleObject(ph,5000)
            _winapi.CloseHandle(ph)
            raise
        finally:
            _winapi.CloseHandle(th)
        return ph,pid

    def kill(self):
        checked(terminate(self.handle,124))

    def close(self):
        checked(close(self.handle))

