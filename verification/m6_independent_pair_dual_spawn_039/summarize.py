"""Combine immutable input, untimed witness and owned-process controls."""
from __future__ import annotations
import json
from common import HERE, RAW, SOURCE, module, pin, read, save


def pull(name):
    return read(RAW/name)


def summary():
    trace=pull("trace/TRACE_GATE.json")
    assert trace["status"]=="not_passed_permission_block"
    bundle=pull("freeze/D48.json")
    short=pull("freeze/Assembly.json")
    assert bundle["source_sha256"]==short["source_sha256"]==SOURCE
    other=pull("freeze/SECOND_ASSET.json")
    assert other["status"]=="no_eligible_second_asset" and other["frozen_before_first_S2"]
    witness=pull("witness/attempt_001/CANONICAL_MAP.json")
    assert witness["status"]=="pass" and witness["task_count"]==47
    assert witness["original038_full_work_equal"] and not witness["extra_kernel_calls"]
    # Actual data returned by the separate observer, no second complete solve.
    rows=[]
    for task,w in zip(bundle["tasks"],witness["tasks"],strict=True):
        assert task["left_name"]==w["left_name"] and task["right_name"]==w["right_name"]
        assert task["result_sha256"]==w["actual_payload_sha256"]
        rows.append({"task_id":task["task_id"],"result":w["original_result"]})
    verifier=module("_039_deterministic_full_merge",HERE/"freeze_merge.py")
    merged=verifier.merge_results(bundle,rows)
    assert merged["coverage"]==bundle["merge_expected"]["coverage"]
    full_merge=save(RAW/"review/FULL_MERGE_FROM_OBSERVED_A.json",merged)
    tests={}
    allowed=(("initial","none"),*[( "recovery_01",x) for x in (
        "kernel_failure","input_mismatch","source_mismatch","ipc_break","late","parent_cancel","deadline")])
    for tag,fault in allowed:
        folder=RAW/"controls"/tag/fault
        result=read(folder/"SUPERVISOR.json")
        rows=[json.loads(line) for line in (folder/"EVENTS.jsonl").read_bytes().splitlines()]
        assert result["cleanup_ok"] and result["job_zero_processes"]
        assignments=[row for row in rows if row["event"]=="dispatched"]
        assert len(assignments)==2 and {a["lane"] for a in assignments}=={0,1}
        assert all(a["task_id"]==bundle["S2"]["workers"][str(a["lane"])][0] for a in assignments)
        assert all(a["binding"]["deadline_ns"]==result["deadline_ns"] for a in assignments)
        assert result["deadline_ns"]-result["t0_ns"]==30_000_000_000
        expected={task["task_id"]:task["result_sha256"] for task in bundle["tasks"]}
        finishes=[row for row in rows if row["event"]=="completed"]
        assert all(row["result_sha256"]==expected[row["task_id"]] for row in finishes)
        handoff=result["batch_state"]
        if handoff:
            assert not handoff["publication"] and not handoff["cache_writes"]
        assert result["valid"]==(fault=="none")
        samples=[v for v in result["samples"] if v["group_working_bytes"] is not None]
        tests[fault]={
            "status":"pass","raw":pin(folder/"SUPERVISOR.json"),"events":pin(folder/"EVENTS.jsonl"),
            "dispatched":[a["task_id"] for a in assignments],"opened":sum(x["event"]=="started" for x in rows),
            "completed_before_terminal":len(finishes),
            "result_into_diagnostic_merge":sum(x["event"]=="accepted" for x in rows) if fault=="none" else 0,
            "completed_after_terminal_discarded":sum(x["event"]=="discard_after_terminal" and x["message_kind"]=="result" for x in rows),
            "hard_job_termination":result["force_terminate_job_ns"] is not None,
            "job_cpu_ns":result["job_final_accounting"]["cpu_ns"],"elapsed_ns":result["T_ns"],
            "cleanup_ns":result["cleanup_ns"],"sampled_group_working_peak_bytes":max(v["group_working_bytes"] for v in samples),
            "sampled_group_private_peak_bytes":max(v["group_private_bytes"] for v in samples),
            "resource_sampling_gaps":len(result["samples"])-len(samples),"worker_retries":0,
            "success_publications":0,"cache_writes":0}
    return {"cycle_id":"M6-039-INDEPENDENT-PAIR-DUAL-SPAWN","decision":"not_qualified",
       "reason":"required_physical_core_scheduling_evidence_unavailable; no screening or formal performance consumed",
       "checks":{"owned_trace_context_switch":"fail_access_denied","physical_topology":"pass",
                 "D48_frozen_call_instances":"pass_47","untimed_original_witness_and_work":"pass",
                 "complete_deterministic_merge_from_actual_untimed_returns":"pass",
                 "eight_owned_two_task_controls":"pass","second_heavy_asset":other["status"],
                 "D48_screening":"not_run_trace_gate","D48_formal_three_sets":"not_run",
                 "short_assembly_negative_control":"not_run_D48_not_screened","physical_two_core_overlap":"not_measurable",
                 "performance_20pct_or_memory_delta_gates":"not_run"},
       "schedule":{"screening_rounds":0,"formal_rounds":0,"allowed_screening_rounds_consumed":0,"performance_speedup":None},
       "references":{"trace":pin(RAW/"trace/TRACE_GATE.json"),"frozen":pin(RAW/"freeze/INPUTS.json"),
          "second_asset":pin(RAW/"freeze/SECOND_ASSET.json"),"witness":pin(RAW/"witness/attempt_001/CANONICAL_MAP.json"),
          "merge":full_merge,"control_recovery":pin(RAW/"controls/recovery_01/RESULT.json"),
          "preserved_initial_control_script_error":pin(RAW/"CONTROLS_INITIAL.txt")},
       "controls":tests,"kept":"original serial 032; unchanged 038 product admission finding",
       "Blender_processes":0,"models":0,"training":0,"paid_calls":0,"deployment":0,"remote_push":0}


if __name__=="__main__":
    result=summary()
    with (HERE/"RESULTS.json").open("xb") as out:
        out.write((json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode())
    print(result["decision"])
