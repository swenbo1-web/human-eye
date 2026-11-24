"""Sample current concurrent Windows working sets and actual child process CPU."""
from __future__ import annotations

import ctypes
from ctypes import wintypes as w
import os
import threading
import time


PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
KERNEL = ctypes.WinDLL("kernel32",use_last_error=True)
PSAPI = ctypes.WinDLL("psapi",use_last_error=True)
KERNEL.OpenProcess.argtypes=(w.DWORD,w.BOOL,w.DWORD)
KERNEL.OpenProcess.restype=w.HANDLE
KERNEL.CloseHandle.argtypes=(w.HANDLE,)
KERNEL.CloseHandle.restype=w.BOOL
KERNEL.GetProcessTimes.argtypes=(w.HANDLE,*([ctypes.POINTER(w.FILETIME)]*4))
KERNEL.GetProcessTimes.restype=w.BOOL
KERNEL.GetProcessAffinityMask.argtypes=(w.HANDLE,ctypes.POINTER(ctypes.c_size_t),ctypes.POINTER(ctypes.c_size_t))
KERNEL.GetProcessAffinityMask.restype=w.BOOL


class Memory(ctypes.Structure):
    _fields_=[("cb",w.DWORD),("PageFaultCount",w.DWORD),
              *[(key,ctypes.c_size_t) for key in (
              "PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage",
              "QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]]


PSAPI.GetProcessMemoryInfo.argtypes=(w.HANDLE,ctypes.POINTER(Memory),w.DWORD)
PSAPI.GetProcessMemoryInfo.restype=w.BOOL


def ticks(v):
    return ((v.dwHighDateTime<<32)|v.dwLowDateTime)*100


def cpu_from_handle(handle):
    h=w.HANDLE(handle)
    create,exit,kernel,user=[w.FILETIME() for _ in range(4)]
    if KERNEL.GetProcessTimes(h,*[ctypes.byref(v) for v in (create,exit,kernel,user)]):
        return ticks(kernel)+ticks(user)
    raise ctypes.WinError(ctypes.get_last_error())


def process_row(pid):
    handle=KERNEL.OpenProcess(PROCESS_QUERY_INFORMATION|PROCESS_VM_READ,False,pid)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        mem=Memory()
        mem.cb=ctypes.sizeof(Memory)
        if not PSAPI.GetProcessMemoryInfo(handle,ctypes.byref(mem),mem.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        allowed,system=ctypes.c_size_t(),ctypes.c_size_t()
        present=KERNEL.GetProcessAffinityMask(handle,ctypes.byref(allowed),ctypes.byref(system))
        return {"pid":pid,"working_set_bytes":mem.WorkingSetSize,"process_peak_working_set_bytes":mem.PeakWorkingSetSize,
                "process_cpu_ns":cpu_from_handle(handle),"affinity_mask":hex(allowed.value) if present else None,
                "active_logical_processors_allowed":allowed.value.bit_count() if present else None}
    finally:
        KERNEL.CloseHandle(handle)


class Sampler:
    def __init__(self, launcher_pid=None):
        self.parent=os.getpid()
        self.launcher_pid=launcher_pid
        self.worker=None
        self.phase="startup"
        self.gate=threading.Lock()
        self.done=threading.Event()
        self.rows=[]
        self.thread=threading.Thread(target=self._run,name="038-resource-sampling")
        self.thread.start()

    def set(self, *, worker=None, phase=None, change_worker=False):
        with self.gate:
            if change_worker:
                self.worker=worker
            if phase is not None:
                self.phase=phase

    def _run(self):
        while not self.done.is_set():
            with self.gate:
                owned=[self.parent]+([self.launcher_pid] if self.launcher_pid else [])+([self.worker] if self.worker else [])
                phase=self.phase
            opened=time.perf_counter_ns()
            data=[]
            errors=[]
            for pid in owned:
                try:
                    data.append(process_row(pid))
                except OSError as error:
                    errors.append({"pid":pid,"error":str(error)})
            close=time.perf_counter_ns()
            self.rows.append({"phase":phase,"opened_ns":opened,"closed_ns":close,
               "processes":data,"errors":errors,"pids_sampled":owned,
               "simultaneous_working_set_sample_bytes":sum(v["working_set_bytes"] for v in data) if not errors else None})
            self.done.wait(.01)

    def close(self):
        self.done.set()
        self.thread.join()
        return self.rows
