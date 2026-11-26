"""Unprivileged recovery runner, correctness controls and formal arm attestations."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
from common import HERE, RAW, SOURCE, digest, module, pin, read, save
from recovery_clock import qpc, QPF
from recovery_job import supervise

RECOVERY=RAW/"recovery"


def check_prior():
    archive=read(RAW/"sealed/RAW_EVIDENCE.json")
    assert archive["count"]==87
    for row in archive["files"]:
        actual=pin(RAW/row["relative_path"])
        assert (actual["bytes"],actual["sha256"])==(row["bytes"],row["sha256"])


def bundle_for(name):
    pinned=read(RAW/"freeze/INPUTS.json")
    actual=pin(RAW/"freeze"/(name+".json"))
    assert actual["sha256"] in json.dumps(pinned)
    value=read(actual["path"])
    assert value["source_sha256"]==SOURCE and value["name"]==name
    return actual,value


def control_state():
    old=read(RAW/"freeze/SECOND_ASSET.json")
    assert old["status"]=="no_eligible_second_asset"
    old_merge=read(RAW/"review/FULL_MERGE_FROM_OBSERVED_A.json")
    ref,bundle=bundle_for("D48")
    evidence=read(RAW/"witness/attempt_001/CANONICAL_MAP.json")
    assert evidence["status"]=="pass" and len(evidence["tasks"])==47
    verify=module("_039_recovery_merge",HERE/"freeze_merge.py")
    observed={}
    for task,row in zip(bundle["tasks"],evidence["tasks"],strict=True):
        assert task["right_id"]==row["right"]
        assert task["result_sha256"]==row["actual_payload_sha256"]
        observed[task["task_id"]]=row["original_result"]
    merged=verify.merge_results(bundle,observed)
    assert merged==old_merge
    return {"frozen_D48":ref,"fixed_options_replayed":False,"entire_merge_from_existing_47_actual_calls":True,
            "published_coverage":merged["coverage"],"no_eligible_second_asset":True,"qpf":QPF}


def event_rows(slot):
    return [json.loads(line) for line in (slot/"EVENTS.jsonl").read_bytes().splitlines()]


def tasks_ledger(slot,arm,destination=None):
    rows=event_rows(slot)
    raw=pin(slot/"EVENTS.jsonl")
    keeps=[]
    for index,e in enumerate(rows):
        if not (e["event"]=="completed" or (arm=="A" and e["event"]=="accepted")):
            continue
        clock=e["clock"]
        assert clock["qpf"]==QPF and clock["start_qpc"]<clock["end_qpc"]
        keeps.append({"task_id":e["task_id"],"worker_id":e["lane"],"pid":clock["pid"],"tid":clock["tid"],
                      "start_qpc":clock["start_qpc"],"end_qpc":clock["end_qpc"],"cpu_ns":clock["thread_cpu_ns"],
                      "source_record":{"line":index+1,"source_ref":raw}})
    assert len({r["task_id"] for r in keeps})==len(keeps)
    dest=destination if destination is not None else slot/"TASKS.json"
    save(dest,{"slot_id":slot.name,"arm":arm,"clock":{"kind":"QPC","frequency_hz":QPF,"raw_timestamp":True},
               "tasks":keeps,"events":raw,"source_refs":[raw]})
    return dest,keeps


def from_supervisor(slot,s,expected,arm):
    assert s["job_zero_processes"] and s["cleanup_ok"]
    assert s["valid"] and s["batch_state"]["solved"]==expected
    assert not s["batch_state"]["publication"] and not s["batch_state"]["cache_writes"]
    assert s["force_terminate_job_ns"] is None
    merged=s["batch_state"]["merged"]
    assert pin(merged["path"])==merged
    rows=event_rows(slot)
    worker_count={"A":0,"S1":1,"S2":2}[arm]
    assert len({x["pid"] for x in rows if x["event"]=="spawned"})==worker_count
    assert sum(e["event"]=="accepted" for e in rows)==expected
    assert sum(e["event"]=="started" for e in rows)==expected
    assert sum(e["event"]=="dispatched" for e in rows)==(expected if worker_count else 0)
    assert sum(e["event"]=="parent_close" and e["pipe_closed"] and not e["alive"] for e in rows)==worker_count
    assert not list(slot.glob("*.tmp"))
    if any(row["event"]=="terminal_detection" for row in rows):
        raise ValueError("unexpected_terminal_detection")
    return merged


def qa(tag,cases):
    check_prior()
    parent=RECOVERY/"controls"/tag
    parent.mkdir(parents=True,exist_ok=False)
    refs=control_state()
    plan=save(parent/"PLAN.json",{"purpose":"controls","bundle":refs["frozen_D48"],"cases":cases,"original_freeze_intact":True})
    passed={}
    for case in cases:
        arm=case if case in ("A","S1","S2") else "S2"
        fault=None if case==arm else case
        slot=parent/case
        result=supervise(slot,Path(plan["path"]),arm,fault)
        raw=save(slot/"SUPERVISOR.json",result)
        if fault:
            from controls import validate
            validated=validate(slot,result,fault)
        else:
            merged=from_supervisor(slot,result,2,arm)
            task_ref,each=tasks_ledger(slot,arm)
            validated={"merged":merged,"kernel_markers":pin(task_ref),"num_tasks":len(each)}
        passed[case]={"status":"pass","raw":raw,**validated}
        print(case,"pass",flush=True)
    if {"A","S1","S2"}<=set(passed):
        raw=[read(passed[arm]["merged"]["path"]) for arm in ("A","S1","S2")]
        assert raw[0]==raw[1]==raw[2]
    return save(parent/"RESULT.json",{"status":"pass","scope":"two frozen lane-first calls only; no performance or physical-core conclusion",
                    "cases":passed,"full_existing_merge_regression":refs})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qa",required=True)
    parser.add_argument("--cases",nargs="+",default=("A","S1","S2","kernel_failure","input_mismatch","source_mismatch","ipc_break","late","parent_cancel","deadline"),
        choices=("A","S1","S2","kernel_failure","input_mismatch","source_mismatch","ipc_break","late","parent_cancel","deadline"))
    args=parser.parse_args()
    assert Path(args.qa).name==args.qa
    print(qa(args.qa,args.cases))


if __name__=="__main__":
    main()
