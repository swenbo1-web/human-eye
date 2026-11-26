"""Isolated 032 execution shell. Control runs never publish a query result."""
from __future__ import annotations

import argparse
from fractions import Fraction
import json
import multiprocessing as mp
from multiprocessing.connection import wait
import os
from pathlib import Path
import sys
import threading
from time import perf_counter_ns as monotonic_ns, process_time_ns, thread_time_ns, sleep
from recovery_clock import qpc, QPF
import traceback
from types import SimpleNamespace

from common import RAW, SOURCE, digest, encode, original, pin, read, save


class Terminal(Exception):
    pass


def mesh(row):
    return SimpleNamespace(vertices=row["vertices"],faces=row["faces"])


def checkpoint(deadline, fault, name):
    if monotonic_ns()>=deadline:
        raise Terminal("deadline:"+name)
    if fault=="kernel_failure":
        raise Terminal("injected_kernel_exception:"+name)
    if fault=="deadline":
        sleep(max(0.,(deadline-monotonic_ns())/1e9)+2.)
        raise Terminal("deadline:"+name)


def exact(exact_module, task, deadline, fault=None):
    left,right=mesh(task["left"]),mesh(task["right"])
    started=monotonic_ns()
    cpu=process_time_ns()
    thread_cpu=thread_time_ns()
    qpc_start=qpc()
    result=exact_module.measure_surface_proximity(
        left,right,lambda name:checkpoint(deadline,fault,name),**task["options"])
    qpc_end=qpc()
    return result,{"start_ns":started,"end_ns":monotonic_ns(),"cpu_ns":process_time_ns()-cpu,
                   "thread_cpu_ns":thread_time_ns()-thread_cpu,"start_qpc":qpc_start,"end_qpc":qpc_end,"qpf":QPF,
                   "pid":os.getpid(),"tid":threading.get_native_id()}


def send(pipe,message):
    body=encode(message)
    pipe.send_bytes(body)
    return len(body)


def receive(pipe):
    body=pipe.recv_bytes(16*1024*1024)
    return json.loads(body),len(body)


def worker(pipe,lane):
    entered=monotonic_ns()
    try:
        kernel,identity=original()
        send(pipe,{"kind":"ready","lane":lane,"identity":identity,"at_ns":monotonic_ns(),"entered_ns":entered,
                   "pid":os.getpid(),"tid":threading.get_native_id(),"parent_pid":mp.parent_process().pid,
                   "qpc":qpc(),"qpf":QPF,"start_method":mp.get_start_method()})
        while True:
            recv_start=monotonic_ns()
            command,rx=receive(pipe)
            decoded=monotonic_ns()
            if command["kind"]=="stop":
                send(pipe,{"kind":"closed","at_ns":monotonic_ns(),"pid":os.getpid()})
                return
            assert command["kind"]=="pair"
            binding=command["binding"]
            deadline=binding["deadline_ns"]
            fault=command.get("fault")
            task=command["task"]
            try:
                if (binding["source"]!=SOURCE or binding["task_id"]!=task["task_id"]
                        or binding["input_sha256"]!=digest(encode(task))):
                    raise Terminal("input_binding_rejected")
                if monotonic_ns()>=deadline:
                    raise Terminal("deadline_before_kernel")
                send(pipe,{"kind":"started","binding":binding,"at_ns":monotonic_ns(),
                           "pid":os.getpid(),"tid":threading.get_native_id(),"input_bytes":rx,"assembly_read_decode_window_ns":decoded-recv_start})
                if fault=="ipc_break":
                    pipe.send_bytes(b"\x00corrupt-frame")
                    return
                value,clock=exact(kernel,task,deadline,fault)
                if fault=="late_delivery":
                    sleep(.350)
                if fault=="source_mismatch":
                    binding={**binding,"source":"0"*64}
                send(pipe,{"kind":"result","binding":binding,"clock":clock,"payload":value,"sent_ns":monotonic_ns()})
            except Terminal as error:
                send(pipe,{"kind":"fault","binding":binding,"reason":str(error),"at_ns":monotonic_ns()})
    except (EOFError,OSError):
        pass
    finally:
        pipe.close()


class Log:
    def __init__(self,folder):
        self.file=(folder/"EVENTS.jsonl").open("xb")

    def add(self,event,**fields):
        row={"event":event,"at_ns":monotonic_ns(),**fields}
        self.file.write(encode(row)+b"\n")
        self.file.flush()
        return row

    def close(self):
        self.file.close()


def verify(task,value):
    assert value["measurement_valid"] is True
    if digest(encode(value))!=task["result_sha256"]:
        raise Terminal("frozen_original_full_result_mismatch:"+task["task_id"])
    assert value["work"]["narrow_phase_pairs"]<=16384 and value["work"]["work_units"]<=1179648


def ordered_merge(tasks,facts):
    rows=[]
    for task in tasks:
        result=facts[task["task_id"]]
        x,y,e=result["_exact_distance_sq"]
        rows.append((Fraction(x,y)*Fraction(2)**e,task["task_id"],digest(encode(result))))
    best=min(v[0] for v in rows)
    return {"ordered_output_sha256":digest(encode([(k,d) for _,k,d in rows])),
            "winner_task_ids":[k for k,v in [(k,s) for s,k,_ in rows] if v==best],
            "rank_m2_exact":str(best)}


def select(bundle,arm,purpose):
    rows=bundle["tasks"]
    assigned=bundle["S2"]["workers"]
    assert {task["task_id"] for task in rows}==set(assigned["0"]+assigned["1"])
    workers=2 if arm=="S2" else 1 if arm=="S1" else 0
    if purpose in ("controls","trace_preflight"):
        firsts={assigned["0"][0],assigned["1"][0]}
        rows=[t for t in rows if t["task_id"] in firsts]
        assert len(rows)==2
    ids={r["task_id"] for r in rows}
    by_id={r["task_id"]:r for r in rows}
    queues={i:[by_id[q] for q in assigned[str(i)] if q in ids] for i in range(2)} if workers==2 else {0:rows}
    return rows,queues,workers


def run_child(slot,plan_path,arm,t0,fault,trace_token):
    assert slot.resolve().is_relative_to(RAW.resolve())
    deadline=t0+30_000_000_000
    assert t0<=monotonic_ns()<deadline
    plan=read(plan_path)
    purpose=plan["purpose"]
    if purpose not in ("controls","trace_preflight","screening","formal","short"):
        raise Terminal("unrecognized execution purpose")
    if purpose!="controls":
        start=plan["trace_start"]
        assert pin(start["path"])==start and str(trace_token)==start["sha256"]
        assert plan["trace_label"]==slot.name and plan["clock"]["frequency_hz"]==QPF
    if purpose in ("screening","formal","short"):
        preflight=plan["qualified_trace_preflight"]
        assert pin(preflight["path"])==preflight and read(preflight["path"])["status"]=="pass"
        assert fault=="none"
    prep_start=monotonic_ns()
    bundle_ref=plan["bundle"]
    assert pin(bundle_ref["path"])==bundle_ref
    bundle=read(bundle_ref["path"])
    tasks,queue,worker_count=select(bundle,arm,purpose)
    logfile=Log(slot)
    processes={}
    connections={}
    outstanding={}
    receipt={}
    ready=set()
    cleanup=None
    ok=False
    error=None
    try:
        identity_start=monotonic_ns()
        kernel,identity=original()
        logfile.add("parent_ready",pid=os.getpid(),tid=threading.get_native_id(),identity=identity,
                    qpc=qpc(),qpf=QPF,bundle_read_and_validate_ns=identity_start-prep_start,
                    identity_import_ns=monotonic_ns()-identity_start)
        order={t["task_id"]:t for t in tasks}
        if not worker_count:
            for t in tasks:
                logfile.add("started",lane="A",task_id=t["task_id"],pid=os.getpid(),tid=threading.get_native_id())
                v,c=exact(kernel,t,deadline)
                verify(t,v)
                receipt[t["task_id"]]=v
                logfile.add("accepted",lane="A",task_id=t["task_id"],clock=c,result_sha256=digest(encode(v)))
        else:
            ctx=mp.get_context("spawn")
            for lane in range(worker_count):
                endpoint,child=ctx.Pipe(duplex=True)
                proc=ctx.Process(target=worker,args=(child,lane),name="039-lane-"+str(lane))
                proc.start()
                child.close()
                processes[lane],connections[lane]=proc,endpoint
                logfile.add("spawned",lane=lane,pid=proc.pid)
            by_pipe={endpoint:lane for lane,endpoint in connections.items()}
            pending={lane:iter(queue[lane]) for lane in queue}
            used=set()

            def dispatch(lane):
                if lane in outstanding:
                    raise Terminal("in_flight_limit")
                task=next(pending[lane],None)
                if task is None:
                    return
                checkpoint(deadline,None,"before_dispatch")
                module_fault=None
                if lane not in used:
                    if fault=="late":
                        module_fault="late_delivery" if lane==0 else "kernel_failure"
                    elif lane==0 and fault in ("kernel_failure","ipc_break","source_mismatch","deadline"):
                        module_fault=fault
                used.add(lane)
                binding={"request":slot.name,"lane":lane,"task_id":task["task_id"],"source":SOURCE,
                         "deadline_ns":deadline,"input_sha256":digest(encode(task))}
                if lane==0 and fault=="input_mismatch":
                    binding["input_sha256"]="0"*64
                outstanding[lane]=binding
                send_begin=monotonic_ns()
                bytes_=send(connections[lane],{"kind":"pair","binding":binding,"task":task,"fault":module_fault})
                logfile.add("dispatched",lane=lane,task_id=task["task_id"],binding=binding,bytes=bytes_,encode_and_send_ns=monotonic_ns()-send_begin)

            while len(receipt)<len(tasks):
                if (slot/"CANCEL_SIGNAL.json").exists():
                    raise Terminal("supervisor_parent_cancellation")
                checkpoint(deadline,None,"parent_collect")
                for endpoint in wait(list(by_pipe),timeout=.010):
                    lane=by_pipe[endpoint]
                    try:
                        recv_begin=monotonic_ns()
                        msg,n=receive(endpoint)
                        receive_and_decode_ns=monotonic_ns()-recv_begin
                    except (EOFError,OSError,ValueError) as exc:
                        raise Terminal("ipc_broken:"+type(exc).__name__) from exc
                    kind=msg["kind"]
                    if kind=="ready":
                        proc=processes[lane]
                        assert msg["pid"]==proc.pid and msg["start_method"]=="spawn" and msg["parent_pid"]==os.getpid()
                        assert msg["identity"]==identity and msg["qpf"]==QPF and t0<=msg["entered_ns"]<=msg["at_ns"]<=monotonic_ns()
                        logfile.add("ready",lane=lane,message=msg,bytes=n)
                        ready.add(lane)
                        if len(ready)==worker_count:
                            for i in sorted(ready):
                                dispatch(i)
                        continue
                    if msg.get("binding")!=outstanding.get(lane):
                        logfile.add("rejected",lane=lane,message_kind=kind,bytes=n,reason="receipt_binding")
                        raise Terminal("result_source_binding_rejected")
                    task_id=msg["binding"]["task_id"]
                    if kind=="started":
                        logfile.add("started",lane=lane,task_id=task_id,message=msg,bytes=n)
                        continue
                    if kind=="fault":
                        logfile.add("rejected",lane=lane,task_id=task_id,reason=msg["reason"],bytes=n)
                        raise Terminal(msg["reason"])
                    assert kind=="result"
                    logfile.add("completed",lane=lane,task_id=task_id,clock=msg["clock"],bytes=n,
                                result_sha256=digest(encode(msg["payload"])),receive_and_decode_ns=receive_and_decode_ns)
                    checkpoint(deadline,None,"before_accept")
                    if fault=="parent_cancel":
                        # Hold acceptance until the independent supervisor signals cancellation.
                        continue
                    verify(order[task_id],msg["payload"])
                    checkpoint(deadline,None,"after_accept_validation")
                    receipt[task_id]=msg["payload"]
                    del outstanding[lane]
                    logfile.add("accepted",lane=lane,task_id=task_id)
                    dispatch(lane)
        merge_start=monotonic_ns()
        diagnostic=purpose in ("controls","trace_preflight")
        if diagnostic:
            merged=ordered_merge(tasks,receipt)
        else:
            from freeze_merge import merge_results
            merged=merge_results(bundle,receipt)
        merge_end=monotonic_ns()
        checkpoint(deadline,None,"after_merge")
        save(slot/"MERGED_CANDIDATE.json",merged)
        checkpoint(deadline,None,"after_result_serialization")
        merged_ns=monotonic_ns()
        save(slot/"BATCH_STATE.json",{"status":"validated_before_cleanup","purpose":purpose,"arm":arm,
              "merged_ns":merged_ns,"diagnostic_only":diagnostic,"merged":pin(slot/"MERGED_CANDIDATE.json"),
              "merge_ns":merge_end-merge_start,"merge_serialization_and_hash_ns":merged_ns-merge_end,
              "solved":len(receipt),"publication":False,"cache_writes":0})
        ok=True
    except BaseException as exc:
        error=type(exc).__name__+":"+str(exc)
        logfile.add("terminal_detection",reason=error)
        cleanup=monotonic_ns()
        save(slot/"CLEANUP_START.json",{"at_ns":cleanup,"reason":error})
        save(slot/"BATCH_STATE.json",{"status":"failed","reason":error,"discarded_accepted_before_failure":sorted(receipt),
                                    "outstanding_at_failure":outstanding,"publication":False,"cache_writes":0,
                                    "retries":0,"traceback":traceback.format_exc()})
        if fault=="parent_cancel":
            # A blocked coordinator is the hard Job Object cancellation control.
            sleep(60.)
    finally:
        if cleanup is None:
            cleanup=monotonic_ns()
            save(slot/"CLEANUP_START.json",{"at_ns":cleanup,"reason":"normal_shutdown"})
        until=min(t0+35_000_000_000,cleanup+4_600_000_000)
        for lane,pipe in connections.items():
            try:
                send(pipe,{"kind":"stop"})
            except (EOFError,OSError):
                logfile.add("pipe_stop_unavailable",lane=lane)
        awake={p:lane for lane,p in connections.items()}
        while awake and monotonic_ns()<until:
            for pipe in wait(list(awake),timeout=.012):
                lane=awake[pipe]
                try:
                    msg,n=receive(pipe)
                    if msg["kind"]=="closed":
                        del awake[pipe]
                        logfile.add("closed_ack",lane=lane,pid=msg["pid"])
                    else:
                        logfile.add("discard_after_terminal",lane=lane,bytes=n,message_kind=msg["kind"],
                                    binding=msg.get("binding"),clock=msg.get("clock"))
                except (ValueError,OSError,EOFError) as exc:
                    del awake[pipe]
                    logfile.add("drain_end",lane=lane,reason=type(exc).__name__)
        for lane,pipe in connections.items():
            pipe.close()
            proc=processes[lane]
            proc.join(max(0.,(until-monotonic_ns())/1e9))
            logfile.add("parent_close",lane=lane,pid=proc.pid,pipe_closed=pipe.closed,alive=proc.is_alive(),exit=proc.exitcode)
            if not proc.is_alive():proc.close()
        logfile.close()
    return int(not ok)


if __name__=="__main__":
    mp.freeze_support()
    args=sys.argv[1:]
    assert len(args) in (6,7) and args[0]=="--child"
    raise SystemExit(run_child(Path(args[1]),Path(args[2]),args[3],int(args[4]),args[5],args[6] if len(args)==7 else None))
