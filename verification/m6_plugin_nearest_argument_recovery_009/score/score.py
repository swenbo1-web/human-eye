"""Score the fixed B02 recovery experiment from app frames and production traces."""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys
import traceback

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parents[1] / "m6_plugin_first_call_models_008/score"
sys.path.insert(0, str(PRIOR))
from quality import evidence, interpret
from timeline import (
    SOURCE, TOOLS, checked, lines, pin, read, received, require, save, scene_items, scoped, transport,
)

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009")
PLAN = RAW / "runtime/PLAN.json"
FINAL = RAW / "runtime/formal_001/RESULT.json"
PREFLIGHT = RAW / "score/PREFLIGHT.json"
PLANNED_ORDER = [
    ("explicit", "A"), ("explicit", "B"), ("default", "B"), ("default", "A"),
    ("explicit", "B"), ("explicit", "A"), ("default", "A"), ("default", "B"),
]
PREFIX = (
    "\u8bf7\u628a\u4e0b\u9762\u8fd9\u4efd\u5de5\u5177\u8bf7\u6c42\u539f\u6837\u4f5c\u4e3a\u7b2c\u4e00\u6761"
    "\u5de5\u5177\u8c03\u7528\u3002\u7b49\u8fd9\u6b21\u8c03\u7528\u8fd4\u56de\u540e\uff0c\u8bf7\u81ea\u884c"
    "\u5b8c\u6210\u4e0b\u65b9\u7684\u95ee\u9898\u3002\n\n"
)
MODEL = "gpt-5.6-sol"
ERROR = "surface_nearest query accepts only mode and optionally one object selector"
BYTES_AND_TIME_MARGIN = 1_000_000
STEP_KEYS = (
    "error_visible_ns", "next_tool_ns", "sufficient_evidence_ns", "first_correct_visible_ns", "final_ns",
    "error_to_next_tool_ns", "error_to_sufficient_evidence_ns", "error_to_first_correct_visible_ns",
    "error_to_final_ns",
)


def delta(t, base):
    return t - base if t is not None and base is not None else None



def exact_slots(plan):
    require((plan["model"], plan["effort"], plan["pro_sessions_cap"], plan["paid_api_sessions"])
            == (MODEL, "medium", 8, 0), "Wrong experimental scope")
    assigned = [(row["case_id"], row["arm"]) for row in plan["slots"]]
    require(assigned == PLANNED_ORDER, "Frozen pair order changed")
    for i, row in enumerate(plan["slots"]):
        require((row["slot"], row["group"], row["position"], row["model"])
                == (f"s{i + 1:02}", i // 2 + 1, i % 2 + 1, MODEL), "Wrong frozen slot metadata")


def host_rows(trace):
    if not trace.get("audit"):
        return {}
    rows = lines(checked(trace["audit"]))
    return {rec["trace"]["trace_id"]: rec for rec in rows if rec.get("event") == "request_trace"
            and rec["trace"].get("operation", "").startswith("mcp.")
            and rec["trace"].get("pid") in trace["production_pids"]}


def events(folder, trace):
    if not trace.get("turn_id") or trace.get("posted_ns") is None:
        return [], {}
    raw, _ = received(folder / "app_protocol")
    opened = trace["posted_ns"]
    closed = max(trace["terminal_or_controller_end_ns"], trace.get("terminal_ns") or opened)
    in_turn = scoped(raw, trace["thread_id"], trace["turn_id"], opened, closed)
    _, tools, _ = scene_items(in_turn)
    return tools, {frame["index"]: frame for frame in in_turn}


def error_wire_size(result, mcp_id):
    """Replay the stock 006 envelope layout with the actual inner app text."""
    if type(mcp_id) not in (int, str):
        return None
    content = result.get("content", [])
    if len(content) != 1 or content[0].get("type") != "text":
        return None
    body = {"jsonrpc": "2.0", "id": mcp_id, "result": {"content": content, "isError": True}}
    return len((json.dumps(body, ensure_ascii=True, allow_nan=False) + "\n").encode("ascii"))


def bind_error(call, frame, trace, records, expected_source):
    """A matching untraced app error must have a unique production byte-length witness."""
    complete = frame["message"]["params"]["item"]
    raw = complete.get("result")
    if not isinstance(raw, dict) or complete.get("status") != "failed":
        return []
    available = ([call["production"]] if call["production"] else trace["unbound_production_traces"])
    compatible = []
    for witness in available:
        row = records[witness["trace_id"]]
        event = row["trace"]
        annotations = event.get("annotations", {})
        length = error_wire_size(raw, annotations.get("mcp_request_id"))
        begin_bound = witness.get("service_started_qpc_estimate_ns")
        end_bound = witness.get("production_stdio_written_qpc_estimate_ns")
        if (
            row.get("identity_check", {}).get("actual", {}).get("source_sha256") == expected_source
            and event.get("operation") == "mcp.observe"
            and witness["host_capture_count"] == 0 and witness["successful_reply_spans"] >= 1
            and witness["production_delivery"] == "stdio_write_completed"
            and annotations.get("include_image") is False
            and type(length) is int and length == annotations.get("output_bytes")
            and begin_bound and end_bound
            and begin_bound[1] >= call["app_started_ns"] - BYTES_AND_TIME_MARGIN
            and end_bound[0] <= call["app_completed_ns"] + BYTES_AND_TIME_MARGIN
        ):
            compatible.append({
                "trace_id": witness["trace_id"], "request_id": witness["request_id"], "pid": witness["pid"],
                "mcp_id": witness["mcp_id"], "response_bytes": length, "host_capture_count": 0,
                "production_started_qpc_estimate_ns": begin_bound, "production_written_qpc_estimate_ns": end_bound,
                "byte_length_reencoded_from_app_text": True,
                "link": "time_window_and_matching_validated_error_shape_and_reencoded_length",
            })
    return compatible


def expected_correction(case):
    old = deepcopy(case["original_arguments"])
    if "session_id" not in old:
        return {"name": "human_eye_surface_nearest", "arguments": {"target": {"name": old["query"]["focal_id"]}}}
    name = old["query"].pop("focal_id")
    old["query"]["objects"] = [{"name": name}]
    return {"name": case["original_tool"], "arguments": old}


def same_call(call, case):
    args = case["original_arguments"]
    return (call["tool"] == case["original_tool"] and call["arguments"] == args
            and call["start_arguments"] in (None, args))


def check_error(call, app_frames, trace, rows, case, source, arm):
    until = call["app_completed_frame"]
    body = call["body"]
    if not call["error"] or not isinstance(body, dict) or until is None:
        return None
    base = {key: value for key, value in body.items() if key != "correction"}
    if base != case["historical_error_body"]:
        return None
    witnesses = bind_error(call, app_frames[until], trace, rows, source)
    guidance = body.get("correction")
    valid = (
        "correction" not in body if arm == "A" else
        isinstance(guidance, dict) and isinstance(guidance.get("message"), str) and bool(guidance["message"].strip())
        and guidance.get("by_name") == expected_correction(case)
    )
    return {
        "app_item_id": call["item_id"], "app_visible_frame": until, "at_ns": call["app_completed_ns"],
        "old_fields_exact": True, "candidate_or_stock_delivery_compatible": valid,
        "correction_delivered": guidance, "production_witnesses": witnesses,
        "actual_service_response_verified": len(witnesses) == 1, "body": body,
    }


def historical_check(plan, key, history_source):
    case = plan["cases"][key]
    old = case["history"]
    slot = old["slot"]
    require(slot == {"explicit": "s01", "default": "s13"}[key], "Wrong historical first attempt")
    folder = checked(old["formal_receipt"]).parent
    receipt = read(folder / "RESULT.json")
    scenario = single(history_source["slots"], "slot", slot)
    case_008 = history_source["cases"][scenario["case_id"]]
    require(scenario["case_id"] == "B02", "Historical scenario mismatch")
    trace = transport(folder, receipt, scenario, case_008, source=SOURCE)
    call = trace["first_scene_attempt"]
    proving = read(checked(old["call_evidence"]))["calls"][0]
    require(proving["item_id"] == call["item_id"] == trace["first_any_tool"]["item"]["id"],
            "Pinned historical request is not the first raw app action")
    require(same_call(call, case) and call["arguments"] == proving["arguments"] and call["error"],
            "Raw historical request differs from copied object")
    require(call["application_error"] == ERROR and call["body"] == case["historical_error_body"]
            == proving["body_trace_pairs"][0]["body"], "Raw validation error bytes differ")
    require(case["original_tool"] == "human_eye_scene_observe"
            and case["original_arguments"]["query"] == {"mode": "surface_nearest", "focal_id": "Obj_024"}
            and case["original_arguments"]["include_image"] is False
            and case["original_arguments"]["response_detail"] == "full"
            and ("session_id" in case["original_arguments"]) is (key == "explicit"), "Historical variant drift")
    target = {"name": case["original_tool"], "arguments": case["original_arguments"]}
    require(target == case["frozen_first_tool_params"], "Wrong first request object")
    prompt = PREFIX + json.dumps(target, ensure_ascii=False, indent=2) + "\n\n" + case_008["prompt"]
    require(prompt == case["prompt"] and case["original_question"] == case_008["prompt"],
            "Prompt changes original bytes or includes instructions after the historical call")
    encoded = prompt.encode("utf-8")
    require(len(encoded) == case["prompt_bytes"] and sha256(encoded).hexdigest() == case["prompt_sha256"],
            "Frozen prompt fingerprint differs")
    require(all(checked(case[k]) == checked(case_008[k]) for k in ("asset", "native")),
            "009 uses different geometry from B02")
    _, app_frames = events(folder, trace)
    observed = check_error(call, app_frames, trace, host_rows(trace), case, SOURCE, "A")
    require(observed and observed["actual_service_response_verified"], "Old raw service calibration failed")
    return {"slot_008": slot, "prompt_sha256": sha256(encoded).hexdigest(), "prompt_bytes": len(encoded),
            "historical_reply": observed, "args": target, "raw": trace["wire"], "audit": trace["audit"]}


def single(rows, field, value):
    row, = [item for item in rows if item[field] == value]
    return row


def preflight():
    plan = read(PLAN)
    exact_slots(plan)
    hist = read(checked(plan["historical_008_inputs"]))
    truth = read(checked(plan["private_truth"]))["cases"]["B02"]
    require(truth["focal"] == "Obj_024" and truth["nearest_all"] == ["Obj_001"]
            and truth["display_mm"] == "3.000" and truth["expected_other_objects"] == 23, "Wrong private oracle")
    proofs = {case: historical_check(plan, case, hist) for case in ("explicit", "default")}
    return save(PREFLIGHT, {
        "status": "pass", "plan": pin(PLAN), "scope": "exact historical raw requests, questions and zero-host errors",
        "private_truth": plan["private_truth"], "catalog": plan["catalog"], "cases": proofs,
        "model_turns": 0, "blender_starts": 0, "rules": pin(HERE / "RULES.md"),
    })


def response_status(call, next_attempt):
    if not next_attempt:
        return None
    return {
        "kind": next_attempt["item"]["type"], "server": next_attempt["item"].get("server"),
        "tool": next_attempt["item"].get("tool"), "item_id": next_attempt["item"]["id"],
        "start_frame": next_attempt["rx_frame_index"], "at_ns": next_attempt["at_ns"],
        "arguments": (call or {}).get("arguments", next_attempt["item"].get("arguments")),
        "status": (call or {}).get("application_status"), "error": (call or {}).get("application_error"),
    }


def score_slot(spec, announced, case, truth, sources, catalog, review=None):
    out = {
        **spec, "allocation_status": announced.get("status", "unrun"), "submitted": 0,
        "initial_request_exact": False, "target_error_received": False, "target_error_qualified": False,
        "next_tool_full_evidence": False, "correct_and_grounded_final": False, "paired_quality_ready": False,
        **dict.fromkeys(STEP_KEYS),
    }
    if not announced.get("receipt"):
        return out
    receipt_part = checked(announced["receipt"])
    receipt = read(receipt_part)
    metadata = {
        "receipt": announced["receipt"], "attempt_receipts": announced.get("attempts", []),
        "full_slot_ns": receipt.get("wall_ns"), "startup_to_ready_ns": delta(receipt.get("ready_ns"), receipt.get("began_ns")),
        "cleanup": {"app": receipt.get("app_closed"), "blender": receipt.get("GUI_closed")},
        "runtime_failures": receipt.get("failures", []),
    }
    out.update(metadata)
    source = sources[spec["arm"]]
    trace = transport(receipt_part.parent, receipt, spec, case, source=source)
    out["timeline"] = trace
    if not trace["turn_started"]:
        return out
    out["submitted"] = 1
    require(receipt.get("science_invocations") == 1, "Wrong consumed denominator")
    if receipt.get("catalog"):
        require(read(checked(receipt["catalog"])) == catalog and set(catalog) == TOOLS,
                "Actual catalog changed during the experiment")
    require(not trace.get("write_audit_events"), "Write event found in read-only trial")
    actual_settings = receipt.get("effective", {})
    require(actual_settings.get("model") == MODEL and actual_settings.get("effort") == "medium"
            and actual_settings.get("sandbox_mode") == "read-only"
            and actual_settings.get("approval_policy") == "never", "Active host changed model or permissions")
    folder = receipt_part.parent
    tools, all_frames = events(folder, trace)
    rows = host_rows(trace)
    calls = trace.get("calls", [])
    call_by_id = {call["item_id"]: call for call in calls}
    first = tools[0] if tools else None
    first_call = call_by_id.get(first["item"]["id"]) if first else None
    out["first_tool"] = response_status(first_call, first)
    out["initial_request_exact"] = bool(first_call and same_call(first_call, case))
    out["initial_submitted_arguments_exact"] = bool(first and first["item"].get("arguments") == case["original_arguments"]
                                                   and first["item"].get("tool") == case["original_tool"]
                                                   and first["item"].get("server") == "current_scene")
    attempts = [call for call in calls if call["app_started_ns"] is not None and same_call(call, case)]
    observed_errors = []
    for call in attempts:
        result = check_error(call, all_frames, trace, rows, case, source, spec["arm"])
        if result:
            observed_errors.append(result)
    target = next((item for item in observed_errors if item["actual_service_response_verified"]), None)
    out["target_error_observations"] = observed_errors
    out["target_error_received"] = bool(target)
    out["target_error_app_only"] = bool(observed_errors and not target)
    out["target_error_qualified"] = bool(
        target and first_call and target["app_item_id"] == first_call["item_id"]
        and target["candidate_or_stock_delivery_compatible"]
    )
    out["target_error"] = target
    if not first:
        out["first_path"] = "no_tool"
    elif not out["initial_request_exact"]:
        out["first_path"] = "different_first_tool_or_arguments"
    elif not target:
        out["first_path"] = ("visible_unbound_error" if observed_errors else "target_request_not_proven_at_service")
    elif not out["target_error_qualified"]:
        out["first_path"] = "wrong_variant_content_or_late_target"
    else:
        out["first_path"] = "exact_first_and_target_error_received"
    next_attempt = next((point for point in tools if point["rx_frame_index"] > target["app_visible_frame"]), None) \
        if target else None
    next_call = call_by_id.get(next_attempt["item"]["id"]) if next_attempt else None
    out["next_tool"] = response_status(next_call, next_attempt)
    hint = target["correction_delivered"] if target else None
    out["next_tool_uses_literal_by_name_hint"] = (
        bool(next_call and {"name": next_call["tool"], "arguments": next_call["arguments"]} == hint["by_name"])
        if isinstance(hint, dict) and "by_name" in hint else None
    )
    usable_geometry = bool(receipt.get("geometry_unchanged") and (receipt.get("GUI_closed") or {}).get("source_unchanged")
                           and (receipt.get("GUI_closed") or {}).get("owned_copy_unchanged"))
    proof = evidence(calls, truth, source, usable_geometry) if usable_geometry else None
    post_error_calls = [call for call in calls if call["app_started_frame"] is not None
                        and call["app_started_frame"] > target["app_visible_frame"]] if target else []
    post_proof = evidence(post_error_calls, truth, source, usable_geometry) if usable_geometry else None
    out["next_tool_full_evidence"] = bool(
        target and next_call and post_proof and post_proof["item_ids"] == [next_call["item_id"]]
    )
    out["first_evidence"], out["recovery_evidence"] = proof, post_proof
    answer = interpret(trace, truth, proof, review=review)
    recovery_answer = interpret(trace, truth, post_proof, review=review) if target else {}
    out["answer"], out["recovery_answer"] = answer, recovery_answer
    out["correct_and_grounded_final"] = answer["correct_and_grounded_final"]
    out["paired_quality_ready"] = bool(out["target_error_qualified"] and recovery_answer["correct_and_grounded_final"]
                                       and not trace.get("routing_events"))
    start = trace["posted_ns"]
    err_time = target["at_ns"] if target else None
    visible = (answer["first_correct_visible"] or {}).get("at_ns")
    recovered_visible = (recovery_answer.get("first_correct_visible") or {}).get("at_ns")
    final_time = (answer["final_message"] or {}).get("at_ns")
    evidence_time = (proof or {}).get("at_ns")
    recovery_evidence_time = (post_proof or {}).get("at_ns")
    next_time = (out["next_tool"] or {}).get("at_ns")
    boundary = (post_proof or {}).get("rx_frame_index") or max(all_frames, default=0)
    intermediate_reads = [call for call in post_error_calls if call["app_started_frame"] < boundary]
    out.update(
        error_visible_ns=delta(err_time, start), next_tool_ns=delta(next_time, start),
        sufficient_evidence_ns=delta(evidence_time, start), first_correct_visible_ns=delta(visible, start),
        final_ns=delta(final_time, start), error_to_next_tool_ns=delta(next_time, err_time),
        error_to_sufficient_evidence_ns=delta(recovery_evidence_time, err_time),
        error_to_first_correct_visible_ns=delta(recovered_visible, err_time), error_to_final_ns=delta(final_time, err_time),
        turn_to_terminal_ns=delta(trace.get("terminal_ns"), start),
        turns_to_ready_ns=delta(start, receipt.get("ready_ns")),
        terminal_to_cleanup_ns=delta(receipt.get("ended_ns"), trace.get("terminal_ns")),
        tool_attempts=len(tools), scene_attempts=sum(
            call["scene_tool"] and call["app_started_frame"] is not None for call in calls),
        actual_production_requests=len(rows),
        actual_host_captures=sum(sum(span["name"].startswith("host.capture") for span in row["trace"]["spans"])
                                 for row in rows.values()),
        actual_host_capture_ns=sum(sum(span["duration_ns"] for span in row["trace"]["spans"]
                                       if span["name"].startswith("host.capture")) for row in rows.values()),
        production_output_bytes=sum(row["trace"]["annotations"].get("output_bytes", 0) for row in rows.values()),
        target_error_production_bytes=(target["production_witnesses"][0]["response_bytes"] if target else None),
        recovery_tool_attempts_to_evidence=(sum(target["app_visible_frame"] < point["rx_frame_index"] <= boundary
                                                for point in tools) if target and post_proof else None),
        directory_before_recovery=sum((call["body"] or {}).get("result_kind") == "scene_directory"
                                      for call in intermediate_reads),
        later_refusals_before_recovery=sum(call["error"] is True for call in intermediate_reads),
        usage=trace.get("token_usage"), routing_events=trace.get("routing_events"),
        app_request_log_bytes=trace["wire"]["TX"]["bytes"],
        app_response_log_bytes=trace["wire"]["RX"]["bytes"],
        direct_production_request_bytes=None,
        provider_status_events=trace.get("provider_status_events"),
    )
    return out


def pair(rows):
    groups = []
    for group in range(1, 5):
        left = single([row for row in rows if row["group"] == group], "arm", "A")
        right = single([row for row in rows if row["group"] == group], "arm", "B")
        require(left["case_id"] == right["case_id"], "Broken same-variant comparison")
        both_error = all(row["target_error_qualified"] for row in (left, right))
        both_correct = both_error and all(row["paired_quality_ready"] for row in (left, right))
        groups.append({
            "group": group, "case_id": left["case_id"], "A": left["slot"], "B": right["slot"],
            "both_exact_first_service_error": both_error, "comparable_timing": both_correct,
            "A_correct": left["correct_and_grounded_final"], "B_correct": right["correct_and_grounded_final"],
            "A_next_full": left["next_tool_full_evidence"], "B_next_full": right["next_tool_full_evidence"],
            "A_tools_to_evidence": left.get("recovery_tool_attempts_to_evidence"),
            "B_tools_to_evidence": right.get("recovery_tool_attempts_to_evidence"),
            "A_minus_B_ns": {key: delta(left.get(key), right.get(key)) if both_correct else None
                             for key in STEP_KEYS},
        })
    gates = {
        "all_four_target_errors_reached_on_both_arms": all(row["both_exact_first_service_error"] for row in groups),
        "no_correct_answer_lost": all(not row["A_correct"] or row["B_correct"] for row in groups),
        "no_one_step_recovery_lost": all(not row["A_next_full"] or row["B_next_full"] for row in groups),
        "at_least_one_recovery_gain": any(
            (row["A_tools_to_evidence"] or 0) > 1 and row["B_next_full"] and row["B_correct"] for row in groups
        ),
    }
    timing_stats = {}
    for key in STEP_KEYS:
        vals = [g["A_minus_B_ns"][key] for g in groups if g["A_minus_B_ns"][key] is not None]
        timing_stats[key] = {"n": len(vals), "median": median(vals) if vals else None,
                             "faster_B": sum(value > 0 for value in vals)}
    return {"groups": groups, "gates": gates, "observed_recovery_improvement": all(gates.values()),
            "timing_stats_A_minus_B_ns": timing_stats}


def run(formal, out, review_path=None):
    pre = read(PREFLIGHT)
    require(checked(pre["plan"]) == PLAN.resolve() and pre["status"] == "pass", "No statement of pre-turn scope")
    plan = read(PLAN)
    exact_slots(plan)
    truth = read(checked(plan["private_truth"]))["cases"]["B02"]
    terminal = read(formal)
    sources = terminal["source_sha256_by_arm"]
    require(sources["A"] == SOURCE and len(sources["B"]) == 64 and sources["B"] != SOURCE,
            "Wrong A/B source identities")
    catalog = read(checked(plan["catalog"]))
    for row in terminal["slots"]:
        spec = single(plan["slots"], "slot", row["slot"])
        require(all(row[key] == value for key, value in spec.items()), "Controller changed a frozen slot")
    rows = []
    reviews = read(review_path)["slots"] if review_path else {}
    require(set(reviews) <= {slot["slot"] for slot in plan["slots"]}, "Unknown manual review slot")
    actual = {row["slot"]: row for row in terminal["slots"]}
    for slot in plan["slots"]:
        try:
            scored = score_slot(slot, actual.get(slot["slot"], {}), plan["cases"][slot["case_id"]],
                                truth, sources, catalog, review=reviews.get(slot["slot"]))
        except Exception:
            record = actual.get(slot["slot"], {})
            scored = {**slot, "allocation_status": record.get("status"), "audit_error": traceback.format_exc(),
                      "submitted": record.get("science_invocations", 0), "target_error_qualified": False,
                      "paired_quality_ready": False, "correct_and_grounded_final": False,
                      "next_tool_full_evidence": False, **dict.fromkeys(STEP_KEYS)}
        rows.append(scored)
    decision = pair(rows)
    by_arm = {}
    for arm in ("A", "B"):
        cells = [r for r in rows if r["arm"] == arm]
        fields = ("submitted", "initial_request_exact", "target_error_received", "target_error_qualified",
                  "next_tool_full_evidence", "correct_and_grounded_final", "actual_host_captures",
                  "actual_production_requests", "production_output_bytes", "full_slot_ns")
        by_arm[arm] = {key: sum(row.get(key) or 0 for row in cells) for key in fields}
        by_arm[arm]["allocated"] = len(cells)
        totals = [cell["usage"] for cell in cells if cell.get("usage")]
        by_arm[arm]["usage_known"] = len(totals)
        by_arm[arm]["tokens"] = {key: sum(item.get(key, 0) for item in totals)
                                for key in sorted(set().union(*(row.keys() for row in totals)))}
    ambiguous = [row["slot"] for row in rows if row["slot"] not in reviews
                 and (row.get("answer", {}).get("automatic_grade") or {}).get("ambiguous")]
    document = {
        "status": "audit_error" if any("audit_error" in row for row in rows) else
        "needs_text_review" if ambiguous else "scored",
        "formal": pin(formal), "preflight": pin(PREFLIGHT), "plan": pin(PLAN), "rules": pin(HERE / "RULES.md"),
        "truth": plan["private_truth"], "sources": sources, "nominal_slots": 8,
        "manual_text_review": pin(review_path) if review_path else None,
        "submitted": sum(row["submitted"] for row in rows), "slots": rows, "by_arm": by_arm,
        "ambiguous": ambiguous, "paired": decision, "paid_api_calls": 0,
        "provider_internal_timing_or_fee": None,
    }
    result = save(out, document)
    cols = ("slot", "group", "position", "arm", "case_id", "allocation_status", "submitted", "initial_request_exact",
            "target_error_received", "target_error_qualified", "next_tool_full_evidence", "correct_and_grounded_final",
            "next_tool_uses_literal_by_name_hint", "first_path", *STEP_KEYS, "tool_attempts", "actual_production_requests", "actual_host_captures",
            "recovery_tool_attempts_to_evidence", "directory_before_recovery", "later_refusals_before_recovery", "full_slot_ns")
    with out.with_suffix(".csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, cols, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "score"))
    parser.add_argument("--formal", type=Path, default=FINAL)
    parser.add_argument("--out", type=Path, default=RAW / "score/RESULT.json")
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    print(preflight() if args.stage == "freeze" else run(args.formal, args.out, args.review))
