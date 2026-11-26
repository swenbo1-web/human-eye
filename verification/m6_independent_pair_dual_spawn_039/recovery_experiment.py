"""039 trace-bound preflight and frozen A/S1/S2 scheduler."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import ctypes as C
from ctypes import wintypes as W
import msvcrt
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns

from common import RAW, encode, pin, read, save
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


def error_text(exc):
    return type(exc).__name__ + ":" + str(exc)


def persist(path, value):
    """Publish a flushed, write-once journal record on the evidence volume."""
    assert path.resolve().is_relative_to(RAW.resolve())
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    with pending.open("xb") as stream:
        stream.write(encode(value) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    pending.rename(path)  # Windows rename fails if the destination exists.
    return pin(path)


@contextmanager
def experiment_lock():
    with (RECOVERY / ".experiment.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def preserve_unpublished(path):
    pending = path.with_suffix(path.suffix + ".pending")
    if pending.exists():
        number = len(list(pending.parent.glob(pending.name + ".retained-*")))
        pending.rename(pending.with_name(pending.name + f".retained-{number:03d}"))


def optional_pin(path):
    return pin(path) if path.is_file() else None


def execution_data(folder, supervised, marks, exported, reason):
    supervised = supervised or {}
    all_samples = supervised.get("samples", [])
    samples = [item for item in all_samples if item["group_working_bytes"] is not None]
    return {
        "T_ns": supervised.get("T_ns"),
        "valid": reason is None and bool(samples),
        "supervisor": optional_pin(folder / "SUPERVISOR.json"),
        "raw_execution_events": optional_pin(folder / "EVENTS.jsonl"),
        "task_markers": pin(marks) if marks else None,
        "merged": exported,
        "code_error": reason,
        "sampling_complete": len(samples),
        "sampling_gaps": len(all_samples) - len(samples),
        "group_peak_working_set_bytes": max((i["group_working_bytes"] for i in samples), default=None),
        "group_peak_private_bytes": max((i["group_private_bytes"] for i in samples), default=None),
        "group_cpu_ns": supervised.get("job_final_accounting", {}).get("cpu_ns"),
    }


def read_execution(path, identity):
    record = read(path)
    assert record["journal_identity"] == identity, "execution journal identity changed"
    return record["data"]


def slot_run(spec, purpose, trace_preflight=None):
    """Retrieve the existing slot, seal an interrupted attempt, or run once."""
    label = spec["slot_id"].replace("/", "-")
    assert label.isascii()
    folder = SLOTS / label
    plan_path = RECOVERY / "plans" / (label + ".json")
    proof = RECOVERY / "receipts"
    terminal = proof / (label + ".json")
    attempt = proof / (label + "-attempt.json")
    fence = proof / (label + "-consumed.json")
    execution_path = proof / (label + "-execution.json")
    trace_start_path = proof / (label + "-trace-start.json")
    trace_stop_path = proof / (label + "-trace-stop.json")
    identity = {"slot": spec, "contract": pin(CONTEXT), "purpose": purpose}
    if trace_preflight:
        identity["qualified_trace_preflight"] = pin(trace_preflight)
    if terminal.exists():
        existing = read(terminal)
        assert existing["journal_identity"] == identity, "slot identity changed"
        assert existing["consumed"] == fence.exists(), "slot consumption disagrees with journal"
        for field, path in (("attempt", attempt), ("consumption_fence", fence), ("execution", execution_path)):
            assert existing[field] == optional_pin(path), f"slot journal changed: {field}"
        return pin(terminal)

    def finish(execution, **details):
        return persist(terminal, {
            **spec, **execution, **details, "schema": "m6-039-recovery-slot-v1",
            "purpose": purpose, "journal_identity": identity, "consumed": fence.exists(),
            "attempt": optional_pin(attempt), "consumption_fence": optional_pin(fence),
            "execution": optional_pin(execution_path), "control_status": "pass",
            "no_trace_cost_subtracted_from_T": True,
        })

    journal_paths = (attempt, fence, execution_path, trace_start_path, trace_stop_path, terminal)
    if (folder.exists() or plan_path.exists() or (proof / (label + "-no-start.json")).exists()
            or any(path.exists() or path.with_suffix(".json.pending").exists() for path in journal_paths)):
        for path in (attempt, fence):
            if path.exists():
                assert read(path) == identity, "interrupted slot identity changed"
        preserve_unpublished(terminal)
        completed = read_execution(execution_path, identity) if execution_path.exists() else execution_data(
            folder, None, None, None, "interrupted_before_execution_receipt")
        if not fence.exists():
            completed["valid"] = False
        start = read(trace_start_path) if trace_start_path.exists() else {}
        stop = read(trace_stop_path) if trace_stop_path.exists() else {}
        return finish(
            completed, execution_started=(True if completed["raw_execution_events"] else
                                           None if fence.exists() or folder.exists() else False),
            controller_failure="interrupted_or_existing_slot", trace_status="unavailable",
            async_physical_distinct_overlap_ns=None, trace_start=start.get("raw"),
            trace_stop=stop.get("raw"), trace_start_error=start.get("error"),
            trace_stop_error=stop.get("error"), trace_cleanup_required=not stop.get("ok", False),
            trace_error="slot preserved after interrupted orchestration",
            trace_start_diagnostic=start.get("diagnostic"), trace_stop_diagnostic=stop.get("diagnostic"),
        )

    persist(attempt, identity)
    supervised = exported = marks = None
    execution_started = False
    trace_invoked = False
    start = {"raw": None, "error": None, "ok": False, "wall_ns": None}
    stop = start.copy()
    system_before = system_after = None
    setup_error = execution_error = controller_failure = None
    try:
        import recovery_trace_client as traces
        bundle, original = bundle_for(spec["workload"])
        system_before = system_context()
        trace_invoked = True
        trace_command(traces, "start", label, "trace_ready", start)
        persist(trace_start_path, start)
        if start["ok"]:
            receipt = {**identity, "bundle": bundle, "clock": {"frequency_hz": QPF},
                       "trace_label": label, "trace_start": start["raw"]}
            record = save(plan_path, receipt)
            arm = spec["arm"]
            persist(fence, identity)
            execution_started = None
            supervised = supervise(folder, Path(record["path"]), arm, None, start["raw"]["sha256"])
            execution_started = True
            save(folder / "SUPERVISOR.json", supervised)
            calls = 2 if purpose == "trace_preflight" else original["call_count"]
            exported = from_supervisor(folder, supervised, calls, arm)
            markers, rows = tasks_ledger(folder, arm)
            assert len(rows) == calls
            marks = markers
        else:
            controller_failure = "trace_start_failed"
    except Exception as exc:
        if fence.exists():
            execution_error = error_text(exc)
        else:
            setup_error = error_text(exc)
            controller_failure = "slot_setup_failed"
    finally:
        # Keep the execution result even if STOP or trace verification subsequently fails.
        try:
            execution = execution_data(folder, supervised, marks, exported, execution_error)
            if fence.exists():
                persist(execution_path, {"journal_identity": identity, "data": execution})
        finally:
            if start["ok"]:
                trace_command(traces, "stop", label, "trace_stopped", stop)
                persist(trace_stop_path, stop)

    if trace_invoked and not stop["ok"]:
        controller_failure = controller_failure or "trace_stop_failed"
    evaluation_start = perf_counter_ns()
    trace_status = "unavailable"
    fused_ref = total_overlap = fusion_failure = system_error = None
    try:
        system_after = system_context()
    except Exception as exc:
        system_error = error_text(exc)
    if execution["valid"] and stop["ok"]:
        try:
            from recovery_verify_trace import verify
            parsed = traces.parse(label)
            fuse_path = RECOVERY / "verify/slots" / label / "FUSED.json"
            fused = verify(parsed, marks, fuse_path)
            if not isinstance(fused, dict) or "path" in fused:
                fused = read(fused["path"] if isinstance(fused, dict) else fused)
            fused_ref = pin(fuse_path)
            if (fused["status"] != "pass" or fused["evidence_kind"] != "actual_raw_ETW_QPC"
                    or (arm == "S2" and not fused["qualified_real_dual_core"])):
                trace_status = "fail"
            else:
                trace_status = "pass"
                total_overlap = fused["different_core_overlap_ns"]
        except Exception as exc:
            fusion_failure = error_text(exc)
    return finish(
        execution, execution_started=execution_started, controller_failure=controller_failure,
        trace_cleanup_required=trace_invoked and not stop["ok"], trace_status=trace_status,
        async_physical_distinct_overlap_ns=total_overlap, fusion=fused_ref, trace_error=fusion_failure,
        setup_error=setup_error, trace_start_error=start["error"], trace_stop_error=stop["error"],
        trace_start=start["raw"], trace_stop=stop["raw"],
        trace_start_diagnostic=start.get("diagnostic"), trace_stop_diagnostic=stop.get("diagnostic"),
        trace_start_wall_ns=start["wall_ns"], trace_stop_and_flush_wall_ns=stop["wall_ns"],
        post_trace_analysis_wall_ns=perf_counter_ns() - evaluation_start, system_counters_error=system_error,
        system_counters_before=system_before, system_counters_after=system_after,
    )


def trace_command(traces, action, label, expected, result):
    start = perf_counter_ns()
    try:
        path = traces.request(action, label)
        result["raw"] = pin(path)
        value = read(path)
        if value["status"] != expected:
            raise RuntimeError(f"{action} returned {value['status']}")
        result["ok"] = True
    except Exception as exc:
        result["error"] = error_text(exc)
        if getattr(exc, "receipt_path", None):
            result["diagnostic"] = optional_pin(Path(exc.receipt_path))
    finally:
        result["wall_ns"] = perf_counter_ns() - start


def close_failed_trace(evidence):
    """Attempt owned-service cleanup once and preserve its separate outcome."""
    got = read(evidence["path"])
    if not got["trace_cleanup_required"]:
        return None
    label = got["slot_id"].replace("/", "-")
    intent = RECOVERY / "receipts" / (label + "-trace-close-intent.json")
    result = RECOVERY / "receipts" / (label + "-trace-close.json")
    if result.exists():
        return pin(result)
    preserve_unpublished(result)
    if intent.exists() or intent.with_suffix(".json.pending").exists():
        return persist(result, {"status": "interrupted", "intent": optional_pin(intent),
                                "partial_intent": optional_pin(intent.with_suffix(".json.pending"))})
    receipt = persist(intent, {"slot_receipt": evidence})
    try:
        import recovery_trace_client as traces
        closed = traces.close()
        closure = pin(closed)
        result_status = read(closed)["status"]
        outcome = {"status": result_status, "result": closure}
    except Exception as exc:
        outcome = {"status": "exit_unverified", "error": error_text(exc)}
    return persist(result, {**outcome, "intent": receipt})


def preflight():
    with experiment_lock():
        if PRE.exists():
            return pin(PRE)
        spec = {"workload": "D48", "phase": "trace_preflight", "group": 1,
                "arm": "S2", "slot_id": "trace-preflight-S2"}
        run = slot_run(spec, "trace_preflight")
        got = read(run["path"])
        overlap = got["async_physical_distinct_overlap_ns"]
        good = got["valid"] and got["trace_status"] == "pass" and isinstance(overlap, int) and overlap > 0
        preserve_unpublished(PRE)
        return persist(PRE, {"status": "pass" if good else "fail", "observed": run,
                             "formal_slots_consumed": 0, "trace_cleanup": close_failed_trace(run)})


def science():
    with experiment_lock():
        final = RECOVERY / "SCIENCE_DECISION.json"
        if final.exists():
            return pin(final)
        assert read(PRE)["status"] == "pass"
        pre = {"frozen_inputs": True, "controls_passed": True, "trace_qualified": True,
               "second_asset_status": "no_eligible_second_asset"}
        sequence = []
        checked = decide(sequence, prerequisites=pre)
        while checked["next_slot"]:
            spec = checked["next_slot"]
            purpose = {"screen": "screening", "supplement": "screening",
                       "formal": "formal", "short": "short"}[spec["phase"]]
            evidence = slot_run(spec, purpose, PRE)
            got = read(evidence["path"])
            if got["consumed"]:
                sequence.append(got)
                checked = decide(sequence, prerequisites=pre)
                snapshot = RECOVERY / "decisions" / f"after_{len(sequence):02d}.json"
                if snapshot.exists():
                    assert read(snapshot) == checked, "existing decision differs from ordered prefix"
                else:
                    preserve_unpublished(snapshot)
                    persist(snapshot, checked)
                print(spec["slot_id"], "receipt sealed", flush=True)
            if got["controller_failure"]:
                checked = {
                    **checked, "status": "controller_stop", "stop_kind": "controller", "next_slot": None,
                    "controller_failure": got["controller_failure"], "controller_slot": evidence,
                    "scheduler_before_controller_stop": checked,
                    "trace_cleanup": close_failed_trace(evidence),
                }
                break
            assert got["consumed"]
        preserve_unpublished(final)
        return persist(final, checked)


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
