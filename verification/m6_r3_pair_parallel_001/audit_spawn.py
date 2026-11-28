"""Recompute the measured one-group spawn evidence from the frozen and raw receipts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from residual_screen import RAW, read, reference


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def canonical(value):
    # JSON encoding distinguishes, for example, negative and positive zero.
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def audit_slot(folder, outer, bundle):
    sup_path, events_path = folder / "SUPERVISOR.json", folder / "EVENTS.jsonl"
    sup = read(sup_path)
    events = [json.loads(row) for row in events_path.read_bytes().splitlines()]
    state = sup["batch_state"]
    clocks = state["clocks"]
    tasks = bundle["tasks"]
    expected_order = [t["task_id"] for t in tasks]
    need(sup["status"] == outer["status"] == "pass" and sup["cleanup_ok"]
         and sup["job_zero_processes"] and sup["job_final_pids"] == []
         and sup["force_termination_ns"] is None and not sup["publication"]
         and sup["cache_writes"] == sup["retries"] == 0 and not outer["outer_timeout"],
         "expected clean unpublished arm")
    need(sup["absolute_deadline_ns"] == sup["t0_ns"] + 30_000_000_000
         and state["merged_ns"] < sup["absolute_deadline_ns"]
         and sup["end_ns"] <= min(sup["t0_ns"] + 35_000_000_000, sup["cleanup_start_ns"] + 5_000_000_000),
         "budget or cleanup changed")
    need(expected_order == [t["task_id"] for t in state["ordered_results"]],
         "partial/reordered result")
    need(canonical(state["merged"]) == canonical(bundle["expected_rank"]), "rank or tie changed")
    for original, tested in zip(tasks, state["ordered_results"]):
        tid = original["task_id"]
        need(canonical(tested["result"]) == canonical(original["expected_result"]),
             "complete result or Work changed")
        expected_native = [{k: row[k] for k in ("native_pair", "integer_best")}
                           for row in original["expected_native_returns"]]
        need(canonical(clocks[tid]["native_returns"]) == canonical(expected_native),
             "native pair or exact descriptor changed")
    sent, accepted, max_inflight = {}, {}, 0
    for event in events:
        if event["event"] == "dispatched":
            lane, task = event["lane"], event["task_id"]
            need(lane not in sent, "more than one outstanding task in a lane")
            need(event["binding"]["deadline_ns"] == sup["absolute_deadline_ns"], "different worker deadline")
            sent[lane] = task
            max_inflight = max(max_inflight, len(sent))
        if event["event"] == "accepted":
            lane, task = event["lane"], event["task_id"]
            need(event["at_ns"] < sup["absolute_deadline_ns"], "late acceptance")
            if lane != "A":
                need(sent.pop(lane) == task, "acceptance crosses lanes")
            accepted.setdefault(str(lane), []).append(task)
    arm = folder.name
    expected_lanes = {"A": expected_order} if arm == "A" else (
        {"0": expected_order} if arm == "S1" else bundle["S2"]["workers"])
    need(not sent and accepted == expected_lanes, "missing or extra work")
    parent_ready = next(e["at_ns"] for e in events if e["event"] == "parent_ready")
    both_ready = max((e["at_ns"] for e in events if e["event"] == "ready"), default=parent_ready)
    first = min(c["start_ns"] for c in clocks.values())
    last = max(c["end_ns"] for c in clocks.values())
    merge = next(e for e in events if e["event"] == "merged")
    solve_ns = sum(c["kernel_ns"] for c in clocks.values())
    phases = {
        "outer_start_to_inner_t0": sup["t0_ns"] - outer["mark_ns"],
        "inner_t0_to_parent_ready": parent_ready - sup["t0_ns"],
        "parent_ready_to_first_task": first - parent_ready,
        "first_through_last_task": last - first,
        "last_task_to_cleanup": sup["cleanup_start_ns"] - last,
        "inner_cleanup": sup["end_ns"] - sup["cleanup_start_ns"],
        "inner_end_to_outer_exit": outer["end_ns"] - sup["end_ns"],
    }
    need(sum(phases.values()) == outer["inclusive_outer_ns"] and min(phases.values()) >= 0,
         "critical path does not reconcile")
    detail = {
        "refs": [reference(p) for p in (sup_path, events_path)], "arm": arm,
        "pair_count": len(tasks), "max_inflight_worker_tasks": max_inflight,
        "full_outer_ns": outer["inclusive_outer_ns"], "phases_ns": phases,
        "parent_ready_to_all_workers_ready_ns": both_ready - parent_ready,
        "sum_kernel_ns": solve_ns, "merge_ns": merge["merge_ns"],
        "sum_execution_thread_cpu_ns": sum(c["execution_thread_cpu_ns"] for c in clocks.values()),
        "job_CPU_ns": sup["job_accounting"]["cpu_ns"],
        "outside_supervisor_CPU_during_guard_ns": sup["supervisor_CPU_ns"],
        "external_windows_redirector_CPU_observed_ns": outer["outside_supervisor_OS_CPU_ns"],
        "job_peak_working_bytes_sampled": sup["sampled_group_peak_working_bytes"],
        "job_peak_private_bytes_sampled": sup["sampled_group_peak_private_bytes"],
        "request_pair_IPC_bytes": sum(e["tx"]["bytes"] for e in events if e["event"] == "dispatched"),
        "result_pair_IPC_bytes": sum(e.get("rx", {}).get("bytes", 0)
                                     for e in events if e["event"] == "accepted"),
        "job_remaining": sup["job_final_pids"], "withdrawal_or_retry": False,
    }
    if arm == "S2":
        proof = state["physical_overlap_proof"]
        topo = read(Path(bundle["topology"]["path"]))
        affinity = state["affinities"]
        lanes = [affinity[str(i)] for i in (0, 1)]
        need(topo["lanes"]["0"]["physical_core_id"] != topo["lanes"]["1"]["physical_core_id"],
             "shared physical core")
        for i, lane in enumerate(lanes):
            expected = topo["lanes"][str(i)]
            need(lane["requested"] == expected
                 and lane["after"]["process_mask"] == lane["actual_thread_mask"] == expected["mask"]
                 and lane["actual_thread_group"] == 0, "unverified worker affinity")
        for lane, ids in expected_lanes.items():
            pairs = [clocks[t] for t in ids]
            need(len({(p["pid"], p["tid"]) for p in pairs}) == 1, "unexpected native thread in lane")
            need(all(a["end_qpc"] <= b["start_qpc"] for a, b in zip(pairs, pairs[1:])),
                 "overlapping tasks within one lane")
        lower, sensitive = 0, 0
        for a in (clocks[t] for t in expected_lanes["0"]):
            for b in (clocks[t] for t in expected_lanes["1"]):
                freq = a["qpf"]
                need(freq == b["qpf"] and a["pid"] != b["pid"], "native clocks or processes differ")
                overlap = min(a["end_qpc"], b["end_qpc"]) - max(a["start_qpc"], b["start_qpc"])
                if overlap <= 0:
                    continue
                nsec = lambda ticks: (ticks * 1_000_000_000 + freq - 1) // freq
                outside_left = nsec(a["end_qpc"] - a["start_qpc"] - overlap)
                outside_right = nsec(b["end_qpc"] - b["start_qpc"] - overlap)
                def bound(pad):
                    ca = max(0, a["execution_thread_cpu_ns"] - pad - outside_left)
                    cb = max(0, b["execution_thread_cpu_ns"] - pad - outside_right)
                    return max(0, ca + cb - nsec(overlap))
                lower += bound(0)
                sensitive += bound(31_250_000)
        need(lower == proof["different_physical_core_overlap_lower_ns"], "overlap bound does not reconcile")
        detail["QPC_CPU_overlap"] = {
            "native_reported_lower_ns": lower,
            "sensitivity_ns_with_31_25ms_removed_from_each_thread_interval": sensitive,
            "topology": topo["lanes"],
        }
    return detail


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    need(out.is_relative_to(RAW.resolve()), "output outside the experiment")
    summary = read(args.run / "INDEX.json")
    first = read(args.run / "A" / "SUPERVISOR.json")
    plan = read(Path(first["plan"]["path"]))
    bundle = read(Path(plan["bundle"]["path"]))
    rows = {o["arm"]: audit_slot(args.run / o["arm"], o, bundle) for o in summary["arms"]}
    a, s2 = rows["A"], rows["S2"]
    d48 = next(v for v in read(RAW / "SCREEN_D48.json")["requests"] if v["request_label"] == "nearest")
    headroom = d48["comparison"]["static_extra_ns_headroom_at_twenty_percent"]
    startup_delta = s2["phases_ns"]["parent_ready_to_first_task"] - a["phases_ns"]["parent_ready_to_first_task"]
    result = {
        "status": "pass",
        "references": [reference(p) for p in (args.run / "INDEX.json", Path(plan["bundle"]["path"]))],
        "arms": rows, "S2_saving_fraction": 1 - s2["full_outer_ns"] / a["full_outer_ns"],
        "S2_peak_working_set_increase_bytes": s2["job_peak_working_bytes_sampled"] - a["job_peak_working_bytes_sampled"],
        "actual_S2_added_parent_ready_to_first_task_ns": startup_delta,
        "D48_headroom_at_twenty_percent_ns": headroom,
        "D48_measured_strategy_startup_alone_exceeds_headroom": startup_delta > headroom,
        "D48_scope": "measure of the actual fresh-process strategy on G508, no D48 dual-core claim",
    }
    with out.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(result, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")
    print(reference(out))


if __name__ == "__main__":
    main()

