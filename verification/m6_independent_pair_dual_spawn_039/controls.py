"""Run bounded two-task QA on the frozen allocation. No screening or speed comparison."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from common import RAW, pin, read, save
from job import supervise


def events(path):
    import json
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def validate(slot,result,fault):
    rows=events(slot/"EVENTS.jsonl")
    counts=Counter(x["event"] for x in rows)
    assert result["cleanup_ok"] and result["job_zero_processes"],result
    assert len({x["pid"] for x in rows if x["event"]=="spawned"})==2
    assert counts["dispatched"]==2
    assert all(x["binding"]["deadline_ns"]==result["deadline_ns"] for x in rows if x["event"]=="dispatched")
    assert max((v.get("lane",-1) for v in rows if isinstance(v.get("lane"),int)),default=-1)<=1
    state=result["batch_state"]
    if fault=="none":
        assert result["valid"] and counts["started"]==counts["completed"]==counts["accepted"]==2
        assert state["diagnostic_only"] and result["force_terminate_job_ns"] is None
    else:
        assert not result["valid"]
        if state:
            assert state["retries"]==0 and not state["publication"] and not state["cache_writes"]
    if fault=="late":
        late=[x for x in rows if x["event"]=="discard_after_terminal" and x["message_kind"]=="result"]
        assert late,"deferred sibling result must reach cleanup after a sibling fails"
    if fault=="parent_cancel":
        assert result["force_terminate_job_ns"] is not None
        assert state["reason"].endswith("supervisor_parent_cancellation")
    if fault=="deadline":
        assert result["end_ns"]<=result["deadline_ns"]+5_000_000_000
        assert (state and "deadline:" in state["reason"]) or (result["force_terminate_job_ns"]>=result["deadline_ns"])
    if state:
        assert not state["publication"] and not state["cache_writes"]
    tmp=list(slot.glob("*.tmp"))
    assert not tmp
    normal_closed=[row for row in rows if row["event"]=="parent_close"]
    if result["force_terminate_job_ns"] is None:
        assert len(normal_closed)==2 and all(row["pipe_closed"] and not row["alive"] for row in normal_closed)
    return {"assertions":"pass","fault":fault,"events":pin(slot/"EVENTS.jsonl"),"counts":dict(counts),
          "cleared_owned_tree":True,"ipc_closure":"OS job termination closes owned handles" if result["force_terminate_job_ns"] else "explicit parent close and reaped child",
          "temporary_execution_files_left":len(tmp),"cleanup_ns":result["cleanup_ns"],
          "force_terminated":result["force_terminate_job_ns"] is not None}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle",required=True,type=Path)
    parser.add_argument("--tag",default="initial")
    parser.add_argument("--cases",nargs="+",default=("none","kernel_failure","input_mismatch","source_mismatch","ipc_break","late","parent_cancel","deadline"),
        choices=("none","kernel_failure","input_mismatch","source_mismatch","ipc_break","late","parent_cancel","deadline"))
    args=parser.parse_args()
    assert Path(args.tag).name==args.tag
    root=RAW/"controls"/args.tag
    root.mkdir(parents=True,exist_ok=False)
    assert [args.bundle.resolve().is_relative_to(RAW.resolve()),args.bundle.is_file()]==[True,True]
    allocation=read(args.bundle)["S2"]["workers"]
    plan=save(root/"PLAN.json",{"purpose":"controls","trace_status":"unqualified_no_performance_runs",
           "bundle":pin(args.bundle),"frozen_first_per_lane":[allocation[k][0] for k in ("0","1")],
           "S2_cases":args.cases,"screening_rounds":0,"formal_rounds":0,"deadline_s":30,"cleanup_s":5})
    rows=[]
    for fault in args.cases:
        slot=root/fault
        result=supervise(slot,Path(plan["path"]),"S2",None if fault=="none" else fault)
        raw=save(slot/"SUPERVISOR.json",result)
        outcome=validate(slot,result,fault)
        rows.append({"quality":outcome,"raw":raw})
        print(fault,"pass",flush=True)
    print(save(root/"RESULT.json",{"status":"pass","cases":rows,"purpose":"isolated fixed two-task correctness and failure controls; no dual-core qualification","plan":plan}))


if __name__=="__main__":
    raise SystemExit(main())
