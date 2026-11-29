"""Score all frozen 008 cells from raw direct-client bytes without issuing requests."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from statistics import median
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality import evidence, interpret
from timeline import RAW, SOURCE, TOOLS, checked, pin, read, require, save, transport

PLAN = RAW / "inputs/PLAN.json"
TRUTH = RAW / "inputs/private_score/TRUTH.json"
STAGE = RAW / "runtime/formal_001"
SOL = "gpt-5.6-sol"
MODELS = (SOL, "gpt-5.6-terra", "gpt-5.6-luna")
STEPS = ("first_scene_attempt_ns", "first_successful_scene_read_ns", "sufficient_evidence_ns",
         "first_correct_visible_ns", "final_ns")


def rel(stamp, start):
    return stamp - start if stamp is not None and start is not None else None


def visible_geometry_valid(report):
    gui = report.get("GUI_closed") or {}
    return (report.get("geometry_unchanged") is True and gui.get("source_unchanged") is True
            and gui.get("owned_copy_unchanged") is True)


def read_slot(spec, announced, case, truth, catalog, review):
    row = dict(spec, allocation_status=(announced or {}).get("status", "unrun"),
               model=spec["model"], case_id=spec["case_id"],
               science_invocations=0, first_call_sufficient=False, correct_and_grounded_final=False,
               same_model_comparable=False, provider_fee=None, **dict.fromkeys(STEPS))
    if not announced or not announced.get("receipt"):
        return row
    path = checked(announced["receipt"])
    case_folder = path.parent
    r = read(path)
    trace = transport(case_folder, r, spec, case)
    require(not trace.get("write_audit_events"), "Write events in read-only study")
    px = r.get("effective") or {}
    p = px.get("account") or r.get("account") or {}
    account = p.get("account", p) or {}
    model_route_changes = [m for m in trace.get("routing_events", [])
                           if m["message"].get("method") in ("model/changed", "model/rerouted")]
    effective_same = (px.get("model") == spec["model"] and px.get("effort") == "medium"
                      and px.get("sandbox_mode") == "read-only" and px.get("approval_policy") == "never")
    if trace["turn_started"]:
        if r.get("catalog"):
            require(read(checked(r["catalog"])) == catalog, "Live tool definitions drifted")
            require(set(catalog) == TOOLS, "Actual startup did not expose exactly six definitions")
        else:
            require(not trace.get("calls"), "No verified catalog for actual call")
        require(r.get("science_invocations") == 1, "Formal request count inconsistent")
        require(effective_same, "Effective model/effort/sandbox/authority drifted")
        expected_assets = case["asset"]
        actual_assets = r["asset"]
        require(all(actual_assets[key] == expected_assets[key] for key in ("bytes", "sha256")),
                "Owned source asset diverges from frozen case")
        require(account.get("planType") == "pro", "Actual paid route differs from existing Pro")
        if r.get("thread_model") is not None:
            require(r["thread_model"] == spec["model"] and r["model_reasoning_effort"] == "medium",
                    "Actual model routing differed at readiness")
    captures = trace.get("calls", [])
    actual_source = [call["production"] for call in captures if call["production"]]
    actual_source += trace.get("unbound_production_traces", [])
    first = trace.get("first_scene_attempt") or {}
    successful = min((call for call in captures if call["successful_scene_read"]),
                     key=lambda call: call["app_completed_ns"], default=None)
    proof = evidence(captures, truth, SOURCE, visible_geometry_valid(r)) if captures else None
    content = interpret(trace, truth, proof, review)
    content_final = content["final_message"] or {}
    finish = content["first_correct_visible"] or {}
    started = trace.get("posted_ns")
    first_id = first.get("item_id")
    proof_first = bool(proof and proof["item_ids"] == [first_id])
    proc = r.get("app_closed") or {}
    gui = r.get("GUI_closed") or {}
    progress = trace.get("first_commentary") or {}
    first_any = trace.get("first_any_tool") or {}
    first_prose = trace.get("first_visible_prose") or {}
    trace_clocks = [line for line in actual_source if line.get("service_started_qpc_estimate_ns")]
    prod_first = min(trace_clocks, key=lambda row: row["service_started_qpc_estimate_ns"][0], default=None)
    prod_time = prod_first["service_started_qpc_estimate_ns"] if prod_first else None
    row.update({
        "receipt": pin(path), "run_status": r.get("status"), "science_invocations": int(trace["turn_started"]),
        "thread_id": trace.get("thread_id"), "turn_id": trace.get("turn_id"),
        "terminal_status": trace.get("terminal_status"), "actual_scene_read_endpoint": "private owned Blender",
        "terminal_observed_after_controller_end": trace.get("terminal_observed_after_controller_end"),
        "runtime_identity_verified": bool(trace.get("production_pids")),
        "effective_model": px.get("model"), "effective_effort": px.get("effort"),
        "effective_service_tier": r.get("service_tier", px.get("service_tier")),
        "account": {"planType": account.get("planType"),
                    "same_visible_account_hash": account.get("same_visible_account_hash")},
        "model_provider_readback": r.get("model_provider"),
        "routing_event_count": len(model_route_changes),
        "same_model_comparable": (effective_same and not model_route_changes and trace.get("terminal_status") == "completed"
                                  and visible_geometry_valid(r) and bool(trace.get("production_pids"))),
        "first_any_tool_ns": rel(first_any.get("at_ns"), started),
        "first_any_tool_name": first_any.get("item", {}).get("tool") or first_any.get("item", {}).get("type"),
        "first_scene_attempt_ns": rel(first.get("app_started_ns"), started),
        "first_scene_attempt_item_id": first_id, "first_scene_tool": first.get("tool"),
        "first_scene_start_arguments": first.get("start_arguments"), "first_scene_arguments": first.get("arguments"),
        "first_scene_attempt_error": first.get("application_error"),
        "first_successful_scene_read_ns": rel((successful or {}).get("app_completed_ns"), started),
        "first_successful_scene_read_tool": (successful or {}).get("tool"),
        "sufficient_evidence_ns": rel((proof or {}).get("at_ns"), started),
        "first_correct_visible_ns": rel(finish.get("at_ns"), started),
        "final_ns": rel(content_final.get("at_ns"), started),
        "turn_ack_ns": rel(trace.get("turn_ack_ns"), started),
        "turn_terminal_ns": rel(trace.get("terminal_ns"), started),
        "first_visible_prose_ns": rel(first_prose.get("started_ns"), started),
        "first_progress_start_ns": rel(progress.get("started_ns"), started),
        "first_progress_end_ns": rel(progress.get("completed_ns"), started),
        "first_progress_end_to_scene_attempt_ns": progress.get("end_to_first_scene_attempt_ns"),
        "progress_mentions_files_without_observed_file_operation": bool(
            progress.get("claims_file_or_docs") and not progress.get("actual_filesystem_tool_seen")),
        "scene_attempt_count": sum(bool(call["scene_tool"] and call["app_started_ns"] is not None) for call in captures),
        "current_scene_mcp_attempt_count_including_status": sum(call["app_started_ns"] is not None for call in captures),
        "scene_call_completed_count": sum(bool(call["scene_tool"] and call["app_completed_ns"] is not None)
                                          for call in captures),
        "successful_scene_reads": sum(call["successful_scene_read"] for call in captures),
        "argument_errors": sum(call["error_kind"] == "arguments" for call in captures),
        "permission_errors": sum(call["error_kind"] == "permission" for call in captures),
        "other_tool_errors": sum(call["error_kind"] == "other" for call in captures),
        "actual_production_calls": len(actual_source),
        "unbound_production_calls": len(trace.get("unbound_production_traces", [])),
        "production_wall_ns_sum": sum(t["production_wall_ns"] or 0 for t in actual_source),
        "host_capture_wall_ns_sum": sum(t["host_capture_wall_ns"] for t in actual_source),
        "host_capture_count": sum(t["host_capture_count"] for t in actual_source),
        "production_first_dispatch_estimate_ns": [rel(t, started) for t in prod_time]
        if prod_time and started is not None else None,
        "exact_production_inbound_transport_stamp_ns": None,
        "first_call_sufficient": proof_first,
        "correct_and_grounded_final": content["correct_and_grounded_final"],
        "first_evidence": proof, "answer": content, "usage": trace.get("token_usage"),
        "full_window_ns": rel(r.get("ended_ns"), r.get("began_ns")),
        "startup_to_ready_ns": rel(r.get("ready_ns"), r.get("began_ns")),
        "ready_to_submit_ns": rel(started, r.get("ready_ns")),
        "through_cleanup_after_terminal_ns": rel(r.get("ended_ns"), trace.get("terminal_ns")),
        "owned_blender_closed": gui.get("status") == "pass" and gui.get("process_reaped") is True
        and gui.get("released_port", {}).get("any_listener") is False if gui else None,
        "owned_app_closed": (proc.get("exit_code") == 0 and not proc.get("pids")
                             and not proc.get("forced") and proc.get("readers_joined") is True) if proc else None,
        "runtime_failures": r.get("failures", []), "timeline": trace,
    })
    return row


def stats(values):
    clean = [value for value in values if value is not None]
    return {"n": len(clean), "min": min(clean), "max": max(clean), "median": median(clean)} if clean else {
        "n": 0, "min": None, "max": None, "median": None}


def group_difference(a, b, key):
    left, right = a.get(key), b.get(key)
    return left - right if left is not None and right is not None else None


def paired(rows, other):
    by = {(row["group"], row["model"]): row for row in rows}
    results = []
    for group in range(1, 7):
        a, b = by[group, SOL], by[group, other]
        require(a["case_id"] == b["case_id"], "Incomparable group")
        eligible = all(row["same_model_comparable"] and row["sufficient_evidence_ns"] is not None for row in (a, b))
        equal_correct = eligible and all(row["correct_and_grounded_final"] for row in (a, b))
        raw = {key: group_difference(a, b, key) for key in STEPS}
        results.append({"group": group, "case_id": a["case_id"], "sol_slot": a["slot"],
                        "comparison_slot": b["slot"], "raw_gain_ns": raw,
                        "eligible_grounded_both": eligible, "same_correct_quality": equal_correct,
                        "comparable_first_call_gain_ns": raw["first_scene_attempt_ns"] if eligible else None,
                        "same_quality_visible_answer_gain_ns": raw["first_correct_visible_ns"]
                        if equal_correct else None,
                        "sol_first_call_sufficient": a["first_call_sufficient"],
                        "comparison_first_call_sufficient": b["first_call_sufficient"],
                        "sol_correct_and_grounded": a["correct_and_grounded_final"],
                        "comparison_correct_and_grounded": b["correct_and_grounded_final"]})
    first = stats([row["comparable_first_call_gain_ns"] for row in results])
    faster = sum((row["comparable_first_call_gain_ns"] or 0) > 0 for row in results)
    scene_stats = {case: stats([row["comparable_first_call_gain_ns"] for row in results if row["case_id"] == case])
                   for case in ("B02", "X3")}
    answer = stats([row["same_quality_visible_answer_gain_ns"] for row in results])
    num = lambda key: sum(row[key] for row in results)
    gates = {
        "all_six_comparable_first_call_pairs": first["n"] == 6,
        "median_first_call_gain_at_least_three_seconds": (first["median"] or 0) >= 3_000_000_000,
        "at_least_five_of_six_earlier": faster >= 5,
        "both_case_first_call_medians_positive": all(v["n"] == 3 and (v["median"] or 0) > 0
                                                    for v in scene_stats.values()),
        "first_call_sufficiency_not_worse": num("comparison_first_call_sufficient") >= num("sol_first_call_sufficient"),
        "grounded_accuracy_not_worse": num("comparison_correct_and_grounded") >= num("sol_correct_and_grounded"),
        "all_six_same_quality_answer_pairs_visible": answer["n"] == 6,
        "same_quality_visible_answer_median_gain_positive": (answer["median"] or 0) > 0,
    }
    return {"baseline": SOL, "comparison": other, "groups": results, "first_call_gain_ns": first,
            "first_call_positive_pairs": faster, "first_call_case_stats": scene_stats,
            "same_quality_visible_answer_gain_ns": answer, "gates": gates, "passes": all(gates.values())}


def by_model(rows):
    results = {}
    for model in MODELS:
        cases = {}
        for case in ("B02", "X3"):
            slots = [row for row in rows if row["model"] == model and row["case_id"] == case]
            require(len(slots) == 3, "Frozen case denominator changed")
            cases[case] = {"allocated": len(slots), "actual_turns": sum(row["science_invocations"] for row in slots),
                           "first_call_sufficient": sum(row["first_call_sufficient"] for row in slots),
                           "correct_and_grounded_final": sum(row["correct_and_grounded_final"] for row in slots),
                           "slot_ids": [row["slot"] for row in slots],
                           "timing_ns": {key: stats([row.get(key) for row in slots]) for key in STEPS}}
        results[model] = cases
    return results


def extremes(rows, key):
    valid = sorted((row for row in rows if row.get(key) is not None), key=lambda row: row[key])
    def phases(row):
        a, b, c = (row[key] for key in ("first_scene_attempt_ns", "sufficient_evidence_ns",
                                        "first_correct_visible_ns"))
        return {"slot": row["slot"], "case_id": row["case_id"], "model": row["model"],
                "submit_to_attempt_ns": a, "attempt_to_evidence_ns": rel(b, a),
                "evidence_to_answer_ns": rel(c, b), "host_capture_wall_ns_sum": row["host_capture_wall_ns_sum"],
                "first_visible_progress": row["timeline"]["first_commentary"]}
    return {"first": phases(valid[0]), "last": phases(valid[-1])} if valid else None


def aggregate(formal, plan_path=PLAN, truth_path=TRUTH, review=None):
    plan, truth = read(plan_path), read(truth_path)
    approved = plan.get("truth") or plan.get("private_truth")
    if isinstance(approved, dict) and "path" in approved:
        require(checked(approved) == truth_path.resolve(), "Scored truth differs from the frozen pin")
    official_catalog = read(checked(plan["catalog"]))
    scheduled = plan["slots"]
    require(len(scheduled) == 18, "Invalid nominal denominator")
    sealed = read(formal)
    announced = {row["slot"]: row for row in sealed["slots"]}
    require(set(announced) <= {row["slot"] for row in scheduled}, "Unexpected slot")
    overrides = {} if review is None else read(review)["slots"]
    rows = []
    for slot in scheduled:
        cid = slot["case_id"]
        try:
            row = read_slot(slot, announced.get(slot["slot"]), plan["cases"][cid], truth["cases"][cid],
                            official_catalog, overrides.get(slot["slot"]))
        except Exception:
            row = dict(slot, model=slot["model"], case_id=cid, allocation_status="audit_error",
                       science_invocations=int((announced.get(slot["slot"]) or {}).get("submitted", False)),
                       first_call_sufficient=False, correct_and_grounded_final=False,
                       same_model_comparable=False, audit_error=traceback.format_exc(), **dict.fromkeys(STEPS))
        rows.append(row)
    reviews_needed = [row["slot"] for row in rows if (row.get("answer") or {}).get("automatic_grade")
                      and row["answer"]["automatic_grade"]["ambiguous"] and row["slot"] not in overrides]
    nonnull_usage = [row["usage"] for row in rows if row.get("usage") is not None]
    tokens = {k: sum(row.get(k, 0) or 0 for row in nonnull_usage)
              for k in sorted({k for row in nonnull_usage for k in row})}
    return {
        "status": "audit_error" if any("audit_error" in row for row in rows)
        else "needs_semantic_review" if reviews_needed else "scored",
        "science_invocations": sum(row["science_invocations"] for row in rows),
        "nominal_denominator": 18, "review_slots": reviews_needed,
        "formal": pin(formal), "plan": pin(plan_path), "truth": pin(truth_path),
        "semantic_review": pin(review) if review else None, "slots": rows,
        "models": by_model(rows), "primary": paired(rows, MODELS[2]), "secondary": paired(rows, MODELS[1]),
        "first_call_extremes": extremes(rows, "first_scene_attempt_ns"),
        "correct_visible_extremes": extremes(rows, "first_correct_visible_ns"),
        "token_totals": tokens, "token_usage_observed_cells": len(nonnull_usage), "provider_fee": None,
        "provider_internal_queue_or_reasoning_breakdown": None,
        "quality_counts": {"fully_grounded": sum(row["correct_and_grounded_final"] for row in rows),
                           "first_attempt_sufficient": sum(row["first_call_sufficient"] for row in rows),
                           "missing_sufficient": sum(row["sufficient_evidence_ns"] is None for row in rows),
                           "no_final": sum(row["final_ns"] is None for row in rows),
                           "raw_answer_present_but_unqualified": sum(row["final_ns"] is not None
                               and not row["correct_and_grounded_final"] for row in rows)},
    }


def compact(out, result):
    columns = ("slot", "group", "position", "case_id", "model", "allocation_status", "terminal_status",
               "first_scene_tool", "first_scene_attempt_ns", "first_successful_scene_read_ns",
               "sufficient_evidence_ns", "first_correct_visible_ns", "final_ns", "first_call_sufficient",
               "correct_and_grounded_final", "scene_attempt_count", "argument_errors", "other_tool_errors",
               "host_capture_wall_ns_sum", "startup_to_ready_ns", "full_window_ns")
    with out.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(result["slots"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--formal", type=Path, default=STAGE / "RESULT.json")
    parser.add_argument("--review", type=Path)
    parser.add_argument("--out", type=Path, default=RAW / "score/RESULT.json")
    args = parser.parse_args()
    evidence_report = aggregate(args.formal, review=args.review)
    print(save(args.out, evidence_report))
    compact(args.out.with_suffix(".csv"), evidence_report)
