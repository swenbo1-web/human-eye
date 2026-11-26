"""Independent Windows Job ownership, hard deadline, and current group resources."""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import _winapi
import os
import subprocess
from time import monotonic_ns, sleep

from common import HERE, PYTHON, read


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


def supervise(slot, plan, arm, fault, trace_token=None):
    slot.mkdir(parents=True,exist_ok=False)
    assert plan.is_file()
    assert arm in ("A","S1","S2")
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(("PYTHON","HUMAN_EYE_"))}
    env.update({k:"1" for k in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS")})
    samples=[]
    handoff=None
    cleanup_start=None
    killed=None
    notice=None
    cancel_signal=None
    ph=None
    t0=monotonic_ns()
    job=Job()
    try:
        argv=[str(PYTHON),"-E","-s","-B","-X","utf8",str(HERE/"batch.py"),"--child",
              str(slot),str(plan),arm,str(t0),fault or "none"]
        if trace_token: argv.append(trace_token)
        ph,pid=job.launch(argv,env,slot)
        result_deadline=t0+30_000_000_000
        cleanup_limit=t0+35_000_000_000
        while True:
            tick=monotonic_ns()
            if fault=="parent_cancel" and cancel_signal is None:
                try:
                    count=(slot/"EVENTS.jsonl").read_bytes().count(b'"event":"dispatched"')
                except OSError:
                    count=0
                if count==2:
                    cancel_signal=monotonic_ns()
                    from common import save
                    save(slot/"CANCEL_SIGNAL.json",{"at_ns":cancel_signal,"reason":"independent_supervisor_control"})
                    cleanup_start=cancel_signal
                    cleanup_limit=min(cleanup_limit,cancel_signal+5_000_000_000)
            if notice is None and (slot/"CLEANUP_START.json").is_file():
                try:
                    notice=read(slot/"CLEANUP_START.json")
                except (OSError,ValueError):
                    pass
                if notice:
                    cleanup_start=min(notice["at_ns"],cancel_signal) if cancel_signal else notice["at_ns"]
                    cleanup_limit=min(cleanup_limit,cleanup_start+5_000_000_000)
            if handoff is None and (slot/"BATCH_STATE.json").is_file():
                try:
                    handoff=read(slot/"BATCH_STATE.json")
                except (OSError,ValueError):
                    pass
            if not job.accounting()["active_processes"]:
                break
            if (tick>=result_deadline and cleanup_start is None and handoff is None) or (
                tick>=cleanup_limit-100_000_000
            ):
                killed=tick
                job.kill()
                break
            samples.append(job.sample())
            sleep(.010)
        while job.accounting()["active_processes"] and monotonic_ns()<min(
            t0+35_000_000_000,(cleanup_start or result_deadline)+5_000_000_000
        ):
            sleep(.005)
        ended=monotonic_ns()
        totals=job.accounting()
        assert totals["active_processes"]==0 and not job.pids()
        if handoff is None and (slot/"BATCH_STATE.json").is_file():
            handoff=read(slot/"BATCH_STATE.json")
        if notice is None and (slot/"CLEANUP_START.json").is_file():
            notice=read(slot/"CLEANUP_START.json")
            cleanup_start=min(notice["at_ns"],cancel_signal) if cancel_signal else notice["at_ns"]
        code=_winapi.GetExitCodeProcess(ph)
        assert code!=259
    finally:
        if ph is not None:
            _winapi.CloseHandle(ph)
        job.close()
    ended=monotonic_ns()
    valid=handoff is not None and handoff["status"]=="validated_before_cleanup" and killed is None and code==0
    if valid:
        valid=handoff["merged_ns"]<t0+30_000_000_000 and cleanup_start is not None
    if cleanup_start is None: cleanup_start=result_deadline if killed is not None else ended
    cleanup_ok=ended<=min(t0+35_000_000_000,cleanup_start+5_000_000_000)
    return {"t0_ns":t0,"end_ns":ended,"T_ns":ended-t0,"deadline_ns":result_deadline,
         "cleanup_start_ns":cleanup_start,"cleanup_ns":ended-cleanup_start,"cleanup_ok":cleanup_ok,
         "job_zero_processes":totals["active_processes"]==0,"job_final_accounting":totals,
         "force_terminate_job_ns":killed,"venv_launcher_pid":pid,"exit_code":code,
         "batch_state":handoff,"cleanup_notice":notice,"parent_cancel_signal_ns":cancel_signal,"valid":valid and cleanup_ok,"samples":samples}
