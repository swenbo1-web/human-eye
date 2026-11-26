"""QPC-based recovery supervisor using the original owned Job API."""
import os
from time import perf_counter_ns as monotonic_ns, sleep
import _winapi

from common import HERE, PYTHON, read
from job import Job
from recovery_clock import qpc, QPF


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
    begin_qpc=qpc()
    try:
        argv=[str(PYTHON),"-E","-s","-B","-X","utf8",str(HERE/"recovery_batch.py"),"--child",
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
            if (tick>=result_deadline and
                (handoff is None or handoff.get("merged_ns",result_deadline)>=result_deadline)
                and cleanup_start is None) or (
                tick>=cleanup_limit-100_000_000
            ):
                killed=tick
                job.kill()
                break
            sample_open=qpc()
            sample=job.sample()
            samples.append({**sample,"open_qpc":sample_open,"end_qpc":qpc()})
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
    return {"t0_ns":t0,"end_ns":ended,"first_qpc_after_job_create":begin_qpc,"end_qpc":qpc(),"qpf":QPF,"T_ns":ended-t0,"deadline_ns":result_deadline,
         "cleanup_start_ns":cleanup_start,"cleanup_ns":ended-cleanup_start,"cleanup_ok":cleanup_ok,
         "job_zero_processes":totals["active_processes"]==0,"job_final_accounting":totals,
         "force_terminate_job_ns":killed,"venv_launcher_pid":pid,"exit_code":code,
         "batch_state":handoff,"cleanup_notice":notice,"parent_cancel_signal_ns":cancel_signal,"valid":valid and cleanup_ok,"samples":samples}
