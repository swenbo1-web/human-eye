"""039 trace-bound preflight and frozen A/S1/S2 scheduler."""
from __future__ import annotations
import argparse
import ctypes as C
from ctypes import wintypes as W
import json
from pathlib import Path
import subprocess
from time import perf_counter_ns

from common import HERE, RAW, pin, read, save
from recovery_clock import qpc, QPF
from recovery_job import supervise
from recovery_run import RECOVERY, bundle_for, check_prior, control_state, from_supervisor, tasks_ledger
from recovery_schedule import decide, plan as frozen_schedule

CONTROL=RECOVERY/"controls/recovery_01/RESULT.json"
SLOTS=RECOVERY/"slots"
CONTEXT=RECOVERY/"source/EXECUTION_CONTEXT.json"
PRE=RECOVERY/"preflight/PREFLIGHT.json"


def system_context():
    k=C.WinDLL("kernel32",use_last_error=True)
    system_times=k.GetSystemTimes
    system_times.argtypes=[C.POINTER(W.FILETIME)]*3
    system_times.restype=W.BOOL
    values=[W.FILETIME() for _ in range(3)]
    assert system_times(*(C.byref(v) for v in values))
    data=[((v.dwHighDateTime<<32)|v.dwLowDateTime)*100 for v in values]
    return dict(zip(("idle_ns","kernel_includes_idle_ns","user_ns"),data),qpc=qpc())


def context():
    check_prior()
    assert read(CONTROL)["status"]=="pass"
    assert read(RAW/"freeze/SECOND_ASSET.json")["status"]=="no_eligible_second_asset"
    policy=frozen_schedule()
    source=control_state()
    receipt={"status":"prepared","schedule":policy,"controls":pin(CONTROL),"same_47_merge":source,
             "qpf":QPF,"system_clock":"raw QueryPerformanceCounter for task/event alignment; perf_counter_ns for deadlines",
             "same_trace_configuration_for_all_arms":True,"working_set_sample_period_target_s":.010,
             "power_scheme":subprocess.check_output(["powercfg","/getactivescheme"]).decode(errors="replace").strip(),
             "affinity_modified":False,"screening_consumed":0,"formal_consumed":0,
             "old_evidence":pin(RAW/"sealed/RAW_EVIDENCE.json")}
    if CONTEXT.exists():
        existing=read(CONTEXT)
        assert existing==receipt,"frozen recovery context changed"
        return pin(CONTEXT)
    return save(CONTEXT,receipt)


def slot_run(spec,purpose,trace_preflight=None):
    import recovery_trace_client as traces
    label=spec["slot_id"].replace("/","-")
    assert label.isascii()
    folder=SLOTS/label
    envelope=RECOVERY/"plans"
    proof=RECOVERY/"receipts"
    assert not folder.exists() and not (proof/(label+".json")).exists()
    bundle,original=bundle_for(spec["workload"])
    mark=perf_counter_ns()
    system_before=system_context()
    start_path=traces.request("start",label)
    start=read(start_path)
    if start["status"]!="trace_ready":
        save(proof/(label+"-no-start.json"),{"slot":spec,"start":pin(start_path),"status":"trace_start_failed","execution_started":False})
        raise RuntimeError("trace_start_failed:"+label)
    begin_cost=perf_counter_ns()-mark
    receipt={"purpose":purpose,"bundle":bundle,"clock":{"frequency_hz":QPF},"trace_label":label,
             "trace_start":pin(start_path),"slot":spec,"contract":pin(CONTEXT)}
    if trace_preflight:
        receipt["qualified_trace_preflight"]=pin(trace_preflight)
    arm=spec["arm"]
    supervised=None
    passed=False
    exported=None
    reason=None
    try:
        record=save(envelope/(label+".json"),receipt)
        supervised=supervise(folder,Path(record["path"]),arm,None,receipt["trace_start"]["sha256"])
        save(folder/"SUPERVISOR.json",supervised)
        calls=2 if purpose=="trace_preflight" else original["call_count"]
        exported=from_supervisor(folder,supervised,calls,arm)
        marks,rows=tasks_ledger(folder,arm)
        assert len(rows)==calls
        passed=True
    except Exception as exc:
        reason=type(exc).__name__+":"+str(exc)
    finally:
        stop_start=perf_counter_ns()
        stop_path=traces.request("stop",label)
        stop_cost=perf_counter_ns()-stop_start
    system_after=system_context()
    evaluation_start=perf_counter_ns()
    trace_status="unavailable"
    fused_ref=None
    total_overlap=None
    fusion_failure=None
    if passed:
        try:
            from recovery_verify_trace import verify
            parsed=traces.parse(label)
            fuse_path=RECOVERY/"verify/slots"/label/"FUSED.json"
            fused=verify(parsed,marks,fuse_path)
            if isinstance(fused,dict):
                if "path" in fused:
                    fused=read(fused["path"])
            else:
                fused=read(fused)
            fused_ref=pin(fuse_path)
            if (fused["status"]!="pass" or fused["evidence_kind"]!="actual_raw_ETW_QPC"
                    or (arm=="S2" and not fused["qualified_real_dual_core"])):
                trace_status="fail"
            else:
                trace_status="pass"
                total_overlap=fused["different_core_overlap_ns"]
        except Exception as error:
            fusion_failure=type(error).__name__+":"+str(error)
    samples=[i for i in (supervised or {}).get("samples",[]) if i["group_working_bytes"] is not None]
    elapsed=(supervised or {}).get("T_ns")
    valid=passed and bool(samples)
    return save(proof/(label+".json"),{**spec,"schema":"m6-039-recovery-slot-v1",
         "purpose":purpose,"T_ns":elapsed,"valid":valid,"trace_status":trace_status,"control_status":"pass",
         "async_physical_distinct_overlap_ns":total_overlap,"supervisor":pin(folder/"SUPERVISOR.json") if supervised else None,
         "raw_execution_events":pin(folder/"EVENTS.jsonl") if (folder/"EVENTS.jsonl").exists() else None,
         "task_markers":pin(marks) if passed else None,"merged":exported,"fusion":fused_ref,
         "code_error":reason,"trace_error":fusion_failure,"trace_start":pin(start_path),"trace_stop":pin(stop_path),
         "trace_start_wall_ns":begin_cost,"trace_stop_and_flush_wall_ns":stop_cost,
         "post_trace_analysis_wall_ns":perf_counter_ns()-evaluation_start,"sampling_complete":len(samples),
         "sampling_gaps":len((supervised or {}).get("samples",[]))-len(samples),
         "group_peak_working_set_bytes":max((i["group_working_bytes"] for i in samples),default=None),
         "group_peak_private_bytes":max((i["group_private_bytes"] for i in samples),default=None),
         "group_cpu_ns":(supervised or {}).get("job_final_accounting",{}).get("cpu_ns"),
         "system_counters_before":system_before,"system_counters_after":system_after,
         "no_trace_cost_subtracted_from_T":True})


def preflight():
    assert not PRE.exists()
    spec={"workload":"D48","phase":"trace_preflight","group":1,"arm":"S2","slot_id":"trace-preflight-S2"}
    run=slot_run(spec,"trace_preflight")
    got=read(run["path"])
    overlap=got["async_physical_distinct_overlap_ns"]
    good=got["valid"] and got["trace_status"]=="pass" and isinstance(overlap,int) and overlap>0
    return save(PRE,{"status":"pass" if good else "fail","observed":run,"formal_slots_consumed":0})


def science():
    assert read(PRE)["status"]=="pass"
    pre={"frozen_inputs":True,"controls_passed":True,"trace_qualified":True,
         "second_asset_status":"no_eligible_second_asset"}
    sequence=[]
    while True:
        checked=decide(sequence,prerequisites=pre)
        if not checked["next_slot"]:
            return save(RECOVERY/"SCIENCE_DECISION.json",checked)
        spec=checked["next_slot"]
        purpose={"screen":"screening","supplement":"screening","formal":"formal","short":"short"}[spec["phase"]]
        evidence=slot_run(spec,purpose,PRE)
        sequence.append(read(evidence["path"]))
        print(spec["slot_id"],"executed",flush=True)
        save(RECOVERY/"decisions"/f"after_{len(sequence):02d}.json",decide(sequence,prerequisites=pre))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("context","preflight","science"))
    action=cli.parse_args().action
    context()
    if action=="context":
        print(pin(CONTEXT))
    else:
        print({"preflight":preflight,"science":science}[action]())


if __name__=="__main__":
    main()
