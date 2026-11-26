"""Post-run readiness checks over frozen inputs and existing QA logs only."""
from __future__ import annotations
from common import RAW, pin, read, save
from recovery_batch import select
from recovery_run import RECOVERY, bundle_for, check_prior, control_state, tasks_ledger
from recovery_schedule import decide
from recovery_trace_client import prepare


def main():
    check_prior()
    freeze=prepare()
    expected=control_state()
    plan=read(RECOVERY/"source/EXECUTION_CONTEXT.json")
    assert plan["same_47_merge"]==expected
    assert plan["screening_consumed"]==plan["formal_consumed"]==0
    dest=RECOVERY/"verify"/"runner_binding"
    dest.mkdir(parents=True,exist_ok=False)
    qa=RECOVERY/"controls"/"recovery_01"
    assert len(read(qa/"RESULT.json")["cases"])==10
    mapped={}
    for arm,worker_total in (("A",0),("S1",1),("S2",2)):
        marker,rows=tasks_ledger(qa/arm,arm,dest/(arm+"_TASKS.json"))
        assert len(rows)==2
        value=read(marker)
        assert value["source_refs"]==[value["events"]]
        assert len({(row["pid"],row["tid"]) for row in rows})==max(worker_total,1)
        for item in rows:
            ref=item["source_record"]["source_ref"]
            assert ref==value["events"] and pin(ref["path"])==ref
        mapped[arm]=pin(marker)
    plans={}
    for label,n in (("D48",47),("Assembly",10)):
        bundle,body=bundle_for(label)
        for arm,workers in (("A",0),("S1",1),("S2",2)):
            tasks,lanes,count=select(body,arm,"formal")
            assert len(tasks)==n and count==workers
            assert [t["task_id"] for t in tasks]==body["merge_order"]
            if workers==2:
                assert all([task["task_id"] for task in items]==body["S2"]["workers"][str(lane)]
                           for lane,items in lanes.items())
                assert sorted(len(x) for x in lanes.values())==([23,24] if n==47 else [5,5])
        plans[label]=bundle
    # The helper did not become ready after the only actual OS request.
    trace=RECOVERY/"trace"
    launch=read(trace/"RUNAS_LAUNCH_RESULT.json")
    assert launch["status"]=="standard_runas_failed"
    assert not (trace/"control/SERVICE_READY.json").exists()
    assert read(trace/"POST_CANCEL.txt")["owned_or_consent_processes"]==[]
    blocked=decide([],prerequisites={"frozen_inputs":True,"controls_passed":True,"trace_qualified":False,
                    "second_asset_status":"no_eligible_second_asset"})
    assert blocked["next_slot"] is None
    result=save(dest/"RESULT.json",{"status":"prepared_but_uac_cancelled","qpc_markers_from_existing_QA":mapped,
          "formal_full_task_plans_checked_without_execution":plans,"source_config":freeze,"original_merge":expected,
          "runas":pin(trace/"RUNAS_LAUNCH_RESULT.json"),"no_job_or_consent_pid_after":pin(trace/"POST_CANCEL.txt"),
          "schedule":blocked,"new_kernel_calls":0,"scientific_slots":0})
    print(result)


if __name__=="__main__":
    main()
