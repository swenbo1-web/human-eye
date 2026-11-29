"""Audit 010 actual tool requests, answer streams and paired outcomes from frozen receipts."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import importlib.util
import re
from pathlib import Path
from statistics import median
import sys
import traceback

from truth import HERE, ORDER, RAW, checked, pin, read, require, save

AUDIT_008 = HERE.parent / "m6_plugin_first_call_models_008/score"
sys.path.insert(0, str(AUDIT_008))
from quality import evidence, match_words, measure_usable, nearest
from timeline import TOOLS, lines, received, scoped, transport

spec = importlib.util.spec_from_file_location(
    "prior_native_error_audit", HERE.parent / "m6_plugin_nearest_argument_recovery_009/score/score.py")
errors = importlib.util.module_from_spec(spec)
spec.loader.exec_module(errors)

PLAN = RAW / "runtime/PLAN.json"
TRUTH = RAW / "truth/TRUTH.json"
FINAL = RAW / "runtime/formal_001/RESULT.json"
OBSERVE = "human_eye_scene_observe"
SHORT = "human_eye_surface_nearest"
MODEL = "gpt-5.6-sol"
STEPS = ("first_scene_attempt_ns", "first_successful_scene_read_ns", "sufficient_evidence_ns",
         "first_correct_visible_ns", "final_ns", "turn_terminal_ns")
ROUTE_CHANGES = {"model/changed", "model/rerouted"}
COMPLETE = {"complete", "partial"}


def rel(stamp, start):
    return stamp - start if stamp is not None and start is not None else None


def case_prompt(focal):
    return f"在当前 Blender 场景里，哪个物体的表面离 {focal} 最近？请给出物体名和距离，单位用毫米，保留三位小数。如果有并列，请一并列出。"


def align(plan, truth, formal):
    expected = [(case, arm) for case, _, _, order in ORDER for arm in order]
    require([(row["case_id"], row["arm"]) for row in plan["slots"]] == expected,
            "wrong nominal order")
    require((plan["model"], plan["effort"]) == (MODEL, "medium"), "wrong model scope")
    for i, row in enumerate(plan["slots"]):
        require((row["slot"], row["group"], row["position"], row["model"]) ==
                (f"s{i + 1:02d}", i // 2 + 1, i % 2 + 1, MODEL), "incorrect frozen sample")
    for case_id, label, focal, _ in ORDER:
        row = plan["cases"][case_id]
        native = truth["cases"][case_id]
        require(row["prompt"] == case_prompt(focal) and native["focal"] == focal
                and native["asset_label"] == label and checked(row["asset"]) == checked(native["asset"]),
                "formal prompt or asset differs from independent truth")
    require(len({row["slot"] for row in formal["slots"]}) == len(formal["slots"]), "duplicated formal slot")
    nominal = {row["slot"]: row for row in plan["slots"]}
    for row in formal["slots"]:
        assigned = nominal[row["slot"]]
        require(all(row[k] == v for k, v in assigned.items()), "receipt changes a frozen sample")
        require(row.get("science_invocations", 0) in (0, 1), "formal sample reused")


def read_catalog(ref):
    content = read(checked(ref))
    if "tools" in content and isinstance(content["tools"], list):
        return {row["name"]: row for row in content["tools"]}
    return content


def text_grade(text, truth):
    result = match_words(text, truth)
    # An explicitly different referent or a single-winner claim cannot pass a tie
    # just because the required atoms also appear elsewhere in the message.
    if len(truth["nearest_all"]) > 1 and re.search(r"唯一(?:的)?(?:最近|获胜)|唯一最近|sole nearest", text, re.I):
        result.update(ambiguous=True, matches=False, unique_assertion_conflicts_with_tie=True)
    return result


def answers(trace, truth, proof, review=None):
    final = (trace.get("final") or {}).get("complete")
    text = final["text"] if final else None
    grade = text_grade(text, truth) if isinstance(text, str) else None
    text_correct = bool(grade and grade["matches"])
    if review is not None:
        require(review["exact_final_text"] == text and review.get("reason"), "review detached from final text")
        text_correct = review["text_correct"] is True
    first_visible = []
    for stream in trace.get("streams", []):
        if not (stream["stream_reconstructable"] and stream["complete"]["phase"] in ("commentary", "final_answer", None)):
            continue
        prefix = ""
        for chunk in stream["chunks"]:
            prefix += chunk["text"]
            if not proof or chunk["rx_frame_index"] < proof["rx_frame_index"]:
                continue
            if review and review.get("visible_frame") is not None:
                match = (chunk["rx_frame_index"] == review["visible_frame"]
                         and prefix == review.get("visible_exact_prefix"))
            else:
                match = text_grade(prefix, truth)["matches"]
            if match:
                first_visible.append({"item_id": stream["item_id"], "phase": stream["complete"]["phase"],
                                      "at_ns": chunk["at_ns"], "rx_frame_index": chunk["rx_frame_index"],
                                      "prefix": prefix})
                break
    first = min(first_visible, key=lambda row: row["rx_frame_index"], default=None)
    if review and review.get("visible_frame") is not None:
        require(first is not None, "review must match a reconstructable visible prefix after evidence")
    correct_grounded = bool(text_correct and proof and final["rx_frame_index"] >= proof["rx_frame_index"])
    upper = final if correct_grounded and first is None else None
    return {"final_text": text, "automatic_text_grade": grade, "semantic_review": review,
            "text_correct": text_correct, "correct_and_grounded_final": correct_grounded,
            "final_message": final, "first_correct_visible": first, "first_correct_visible_upper_bound": upper}


def replicated_target(call):
    """Read the qualified original selector without normalizing any field."""
    args = call.get("start_arguments")
    if call["tool"] != OBSERVE or not isinstance(args, dict) or args != call["arguments"]:
        return None
    query = args.get("query")
    if (not isinstance(args.get("session_id"), str) or not args["session_id"].strip() or
            "focal_id" in args or not isinstance(query, dict) or
            set(query) != {"mode", "objects", "focal_id"} or query["mode"] != "surface_nearest"):
        return None
    selectors = query["objects"]
    name = query["focal_id"]
    if (not isinstance(name, str) or not name.strip() or re.fullmatch(r"blender:[0-9a-f]{64}", name, re.I)
            or selectors != [{"name": name}]):
        return None
    return name


def requested_pair_calls(calls, truth, scope_valid, source, arm):
    witnesses = []
    for call in calls:
        repeated = replicated_target(call)
        if not repeated:
            continue
        body = call.get("body") or {}
        production = call.get("production") or {}
        accepted = bool(arm == "B" and scope_valid and body.get("result_kind") == "surface_nearest"
                        and body.get("status") in COMPLETE and body.get("focal", {}).get("name") == repeated
                        and measure_usable(call, source) and production.get("host_capture_successes") == 1)
        witnesses.append({"item_id": call["item_id"], "tool": call["tool"], "arguments": call["arguments"],
                          "app_started_ns": call["app_started_ns"], "app_completed_ns": call["app_completed_ns"],
                          "source_trace": production.get("trace_id"), "natural_accepted": accepted,
                          "expected_target": repeated == truth["focal"], "full_correct": accepted and nearest(body, truth),
                          "error_kind": call.get("error_kind")})
    return witnesses


def observed_error_receipt(call, frame, trace, audited, source):
    item = frame["message"]["params"]["item"]
    body = item.get("result")
    if item.get("status") != "failed" or not isinstance(body, dict) or call["app_started_ns"] is None:
        return []
    if not body.get("isError") and not call.get("body"):
        # App may strip the RPC isError flag. Original error text remains
        # necessary to reconstruct a unique production receipt.
        content = body.get("content") or []
        if len(content) != 1 or not content[0].get("text", "").startswith('{"status": "error"'):
            return []
    operation = {"human_eye_scene_observe": "mcp.observe",
                 "human_eye_surface_nearest": "mcp.observe",
                 "human_eye_connection_status": "mcp.status"}.get(call["tool"])
    out = []
    for candidate in trace.get("unbound_production_traces", []):
        trace_id = candidate["trace_id"]
        if trace_id not in call.get("possible_unbound_error_trace_ids_by_clock", []):
            continue
        observed = audited[trace_id]
        if observed.get("identity_check", {}).get("actual", {}).get("source_sha256") != source:
            continue
        if (operation != candidate["operation"] or candidate["production_delivery"] != "stdio_write_completed"
                or not candidate["successful_reply_spans"]):
            continue
        size = errors.error_wire_size(body, candidate["mcp_id"])
        published = observed["trace"]["annotations"].get("output_bytes")
        if size is not None and size == published:
            out.append({"trace_id": trace_id, "request_id": candidate["request_id"],
                        "response_bytes": size, "host_captures": candidate["host_capture_count"],
                        "trace_operation": candidate["operation"],
                        "link": "compatible_source_request_operation_clock_and_exact_error_envelope_size"})
    return out


def error_locations(folder, trace, source):
    if not trace.get("calls"):
        return []
    frames, _ = received(folder / "app_protocol")
    lookup = {row["index"]: row for row in scoped(frames, trace["thread_id"], trace["turn_id"],
                                                 trace["posted_ns"], trace["terminal_or_controller_end_ns"])}
    witnessed = errors.host_rows(trace)
    results = []
    for call in trace["calls"]:
        if call["error"] is not True:
            continue
        frame = lookup.get(call["app_completed_frame"])
        production = call.get("production")
        exact_error_matches = (observed_error_receipt(call, frame, trace, witnessed, source)
                               if frame and call.get("app_started_ns") is not None and
                               call.get("app_completed_ns") is not None and not production else [])
        message = str(call.get("application_error", ""))
        explicit_client = bool(re.search(r"approval mode|denied by user|schema validation|not among allowed|"
                                         r"unknown tool|not approved", message, flags=re.I))
        if production or len(exact_error_matches) == 1:
            location = "production"
        elif explicit_client and not exact_error_matches and not call.get("possible_unbound_error_trace_ids_by_clock"):
            location = "client_or_gateway_before_production"
        else:
            location = "unresolved"
        results.append({"item_id": call["item_id"], "tool": call["tool"], "arguments": call["arguments"],
                        "kind": call.get("error_kind"), "location": location,
                        "actual_error": call.get("application_error"),
                        "matching_wire_witnesses": exact_error_matches})
    counts = Counter(witness["trace_id"] for result in results for witness in result["matching_wire_witnesses"])
    for result in results:
        if any(counts[witness["trace_id"]] != 1 for witness in result["matching_wire_witnesses"]):
            result["location"] = "unresolved"
    return results


def costs(trace, folder, receipt):
    audit = errors.host_rows(trace)
    work_records = [r for r in lines(folder / "AUDIT.jsonl")
                    if r.get("event") == "observe" and r.get("request_id") in {
                        row["trace"].get("request_id") for row in audit.values()}] if audit else []
    work = [r["task_work"] for r in work_records if isinstance(r.get("task_work"), dict)]
    proof_calls = [p for r in work for p in (r.get("pairs") or {}).values()
                   if isinstance(p, dict) and not p.get("surface_pair_cache_hit")]
    stats = [p.get("surface_work") or {} for p in proof_calls]
    traces = [row["trace"] for row in audit.values()]
    captures = [span for row in traces for span in row["spans"] if span["name"].startswith("host.capture")]
    terminal = trace.get("terminal_ns")
    begin, ready, posted, done = (receipt.get("began_ns"), receipt.get("ready_ns"),
                                  trace.get("posted_ns"), receipt.get("ended_ns"))
    transport_wire = trace.get("wire") or {}
    return {
        "full_window_ns": rel(done, begin), "startup_to_ready_ns": rel(ready, begin),
        "ready_to_submit_ns": rel(posted, ready), "after_terminal_cleanup_ns": rel(done, terminal),
        "production_requests": len(traces),
        "production_wall_ns_sum": sum(r["duration_ns"] for r in traces),
        "host_capture_count": len(captures),
        "host_capture_wall_ns_sum": sum(r["duration_ns"] for r in captures),
        "host_capture_successes": sum(span["outcome"] == "completed" for span in captures),
        "observation_work_records": len(work),
        "observation_engine_invocations": sum(r.get("engine_invoked") is True for r in work_records),
        "object_kernel_calls": sum(row.get("kernel_calls", 0) for row in work),
        "object_pair_calls": sum(row.get("pair_calls", 0) for row in work),
        "object_pair_cache_hits": sum(row.get("cache_hits", 0) for row in work),
        "narrow_phase_pairs_reported": sum(row["narrow_phase_pairs"] for row in stats if "narrow_phase_pairs" in row),
        "narrow_phase_pair_counter_coverage": sum("narrow_phase_pairs" in row for row in stats),
        "surface_pair_work_entries": len(stats),
        "production_stdout_rpc_bytes": sum(r["annotations"].get("output_bytes", 0) for r in traces),
        "production_stdin_rpc_bytes": None,
        "app_request_log_bytes": (transport_wire.get("TX") or {}).get("bytes"),
        "app_response_log_bytes": (transport_wire.get("RX") or {}).get("bytes"),
        "usage": trace.get("token_usage"),
    }


def observed_geometry(folder, expected):
    source = read(checked(expected["native"]))
    fields = ("local_sha256", "world_sha256", "triangles_sha256", "matrix", "visible", "vertices", "triangles")
    expected_meshes = {name: {key: row[key] for key in fields}
                       for name, row in source["geometry"].items() if row["type"] == "MESH"}
    for filename in ("BEFORE.json", "AFTER.json"):
        file = folder / filename
        if not file.is_file():
            return False
        snapshot = read(file)
        meshes = {name: {key: row.get(key) for key in fields}
                  for name, row in snapshot["geometry"].items() if row["type"] == "MESH"}
        if expected_meshes != meshes or any(snapshot.get(k) != source[k] for k in ("frame", "subframe", "scale")):
            return False
    return True


def reconcile_native(actual, trace, costs):
    ref = actual.get("native_evidence")
    if ref is None:
        return None
    native = read(checked(ref))
    counts = native.get("native_totals") or {}
    observed = counts.get("business_native_request_count")
    logged = costs["host_capture_count"]
    identity = native.get("trace_source") == trace.get("audit")
    return {
        "source": ref, "production_audit_identity": identity,
        "true_native_requests_from_owned_gui": observed, "host_capture_count_from_direct_service": logged,
        "native_host_count_agreement": identity and observed == logged if observed is not None else None,
        "native_stdout": counts.get("native_stdout"),
        "slot_raw_usage_matches_audit": native.get("token_usage") == trace.get("token_usage"),
        "quota_percent_observations": native.get("quota_percent_observations"),
    }


def score_slot(assignment, actual, case, expected, source, catalog, review):
    row = {**assignment, "allocated_status": actual.get("status", "unrun"), "family": expected["family"],
           "consumed": actual.get("slot_consumed"), "submitted": actual.get("science_invocations", 0),
           "natural_accepted": False, "correct_and_grounded_final": False, "scope_valid": False,
           "comparable": False, **dict.fromkeys(STEPS)}
    if not actual.get("receipt"):
        return row
    receipt_path = checked(actual["receipt"])
    folder = receipt_path.parent
    receipt = read(receipt_path)
    attempts = actual.get("attempts") or [actual["receipt"]]
    history = [read(checked(ref)) for ref in attempts]
    require(attempts[-1] == actual["receipt"] and sum(r["science_invocations"] for r in history) == row["submitted"],
            "Selected attempt omitted a model request")
    trace = transport(folder, receipt, assignment, case, source=source)
    submitted = trace["turn_started"]
    require(int(submitted) == row["submitted"], "formal model transmission differs from reported count")
    require(not trace.get("write_audit_events"), "unexpected writes in read-only samples")
    effective = receipt.get("effective") or {}
    account = effective.get("account") or receipt.get("account") or {}
    account = account.get("account", account)
    gui = receipt.get("GUI_closed") or {}
    identical_geo = bool(receipt.get("geometry_unchanged") and gui.get("source_unchanged")
                         and gui.get("owned_copy_unchanged"))
    routing = trace.get("routing_events", [])
    model_changed = any(r["message"].get("method") in ROUTE_CHANGES for r in routing)
    if submitted:
        expected_settings = {"model": MODEL, "effort": "medium", "sandbox_mode": "read-only",
                             "approval_policy": "never"}
        require(all(effective.get(k) == v for k, v in expected_settings.items()), "actual model or permissions drifted")
        require(account.get("planType") == "pro", "actual Pro route missing")
        require(all(receipt["asset"].get(k) == expected["asset"][k] for k in ("sha256", "bytes")),
                "expected native case bytes not loaded")
        actual_catalog = read_catalog(receipt["catalog"])
        require(set(actual_catalog) == TOOLS, "actual catalog must contain six tools")
        if catalog is not None:
            require(actual_catalog == read_catalog(catalog), "running tool definitions differ from frozen")
        require(receipt.get("thread_model") in (None, MODEL)
                and receipt.get("model_reasoning_effort") in (None, "medium"), "actual thread route drifted")
    scope_valid = bool(submitted and identical_geo and trace.get("production_pids")
                       and observed_geometry(folder, expected))
    observed_costs = costs(trace, folder, receipt)
    native = reconcile_native(actual, trace, observed_costs)
    calls = trace.get("calls", [])
    usable_calls = [call for call in calls if call["successful_scene_read"]]
    first = trace.get("first_scene_attempt") or {}
    successful = min(usable_calls, key=lambda c: c["app_completed_frame"], default={})
    proof = evidence(calls, expected, source, scope_valid) if scope_valid else None
    content = answers(trace, expected, proof, review)
    first_visible = content["first_correct_visible"] or {}
    final = content["final_message"] or {}
    natural_scope = bool(scope_valid and native and native["native_host_count_agreement"])
    repeats = requested_pair_calls(calls, expected, natural_scope, source, assignment["arm"])
    locations = error_locations(folder, trace, source)
    start = trace.get("posted_ns")
    app = receipt.get("app_closed") or {}
    natural = any(item["natural_accepted"] for item in repeats)
    row.update(
        receipt=pin(receipt_path), receipt_status=receipt.get("status"), scope_valid=scope_valid,
        attempt_history=[{"receipt": ref, "status": item["status"], "failure": item.get("failures"),
                          "science_invocations": item["science_invocations"], "wall_ns": item.get("wall_ns")}
                         for ref, item in zip(attempts, history)],
        all_attempt_windows_ns=sum(item.get("wall_ns") or 0 for item in history),
        native_evidence=native, model_changed=model_changed,
        first_scene_attempt_ns=rel(first.get("app_started_ns"), start), first_scene_attempt=first or None,
        first_successful_scene_read_ns=rel(successful.get("app_completed_ns"), start),
        first_successful_scene_read_tool=successful.get("tool"),
        sufficient_evidence_ns=rel((proof or {}).get("at_ns"), start),
        first_correct_visible_ns=rel(first_visible.get("at_ns"), start), final_ns=rel(final.get("at_ns"), start),
        turn_terminal_ns=rel(trace.get("terminal_ns"), start), terminal_status=trace.get("terminal_status"),
        first_call_sufficient=(bool(proof and proof["item_ids"] == [first.get("item_id")])),
        thread_id=trace.get("thread_id"), turn_id=trace.get("turn_id"),
        first_evidence=proof, answer=content, correct_and_grounded_final=content["correct_and_grounded_final"],
        natural_accepted=natural, repeated_name_attempts=repeats,
        comparable=bool(scope_valid and not model_changed and trace.get("terminal_status") == "completed"
                        and content["correct_and_grounded_final"] and first_visible),
        scene_attempts=sum(call.get("scene_tool") and call.get("app_started_ns") is not None for call in calls),
        scene_reads_successful=len(usable_calls), errors=locations,
        production_rejections=sum(e["location"] == "production" for e in locations),
        client_rejections=sum(e["location"] == "client_or_gateway_before_production" for e in locations),
        unresolved_rejections=sum(e["location"] == "unresolved" for e in locations),
        tool_sequence=[{"tool": c["tool"], "item_id": c["item_id"], "arguments": c["arguments"],
                        "error": c["error"], "actual_tool_body": c["body"], "production": c["production"]}
                       for c in calls],
        native_gui_exit_clean=bool(gui.get("status") == "pass" and gui.get("process_reaped") and
                                   (gui.get("released_port") or {}).get("any_listener") is False),
        app_exit_clean=bool(app.get("exit_code") == 0 and not app.get("pids") and not app.get("forced")
                            and app.get("readers_joined") is True),
        failures=receipt.get("failures", []), routing_events=routing, provider_status_events=trace.get("provider_status_events"),
        usage_event_frames=trace.get("token_usage_event_frames"), wire=trace.get("wire"), clocks=trace.get("clock_bridge"),
        **observed_costs,
    )
    return row


def paired(rows):
    comparisons = []
    for idx, (case, _, focal, _) in enumerate(ORDER, 1):
        left, = [row for row in rows if row["group"] == idx and row["arm"] == "A"]
        right, = [row for row in rows if row["group"] == idx and row["arm"] == "B"]
        same_quality = all(row["correct_and_grounded_final"] for row in (left, right))
        eligible_timing = all(row["comparable"] for row in (left, right))
        # Other phase timings remain comparable through quality even if a streamed prefix is missing.
        times = {key: rel(left.get(key), right.get(key)) if same_quality else None for key in STEPS}
        times["first_correct_visible_ns"] = times["first_correct_visible_ns"] if eligible_timing else None
        comparisons.append({
            "group": idx, "case_id": case, "family": right["family"], "focal": focal,
            "A": left["slot"], "B": right["slot"], "B_natural_accepted": right["natural_accepted"],
            "qualified_equal_quality": same_quality, "comparable_timing": eligible_timing,
            "A_first_correct_visible_ns": left["first_correct_visible_ns"],
            "B_first_correct_visible_ns": right["first_correct_visible_ns"], "A_minus_B_ns": times,
        })
    keys = {case["family"] for case in comparisons}
    natural_by_family = {family: sum(row["B_natural_accepted"] for row in comparisons if row["family"] == family)
                         for family in sorted(keys)}
    intervals = [row["A_minus_B_ns"]["first_correct_visible_ns"] for row in comparisons]
    present = [value for value in intervals if value is not None]
    faster = sum(value > 0 for value in present)
    med = median(present) if present else None
    gates = {"natural_in_both_families": all(value >= 1 for value in natural_by_family.values()) and len(keys) == 2,
             "equal_quality_eight_pairs": all(row["qualified_equal_quality"] for row in comparisons),
             "candidate_faster_at_least_six_of_eight": faster >= 6,
             "all_eight_comparable_and_median_at_least_two_seconds": len(present) == 8 and med >= 2_000_000_000}
    return {"gates": gates, "cross_family_net_wait_benefit": all(gates.values()),
            "fixed_denominator": 8, "pairs": comparisons, "natural_by_family": natural_by_family,
            "faster_B": faster, "slower_B": sum(v < 0 for v in present), "equal": sum(v == 0 for v in present),
            "comparable_pairs": len(present), "median_A_minus_B_first_correct_visible_ns": med}


def totals(rows):
    fields = ("submitted", "scene_attempts", "scene_reads_successful", "first_call_sufficient",
              "correct_and_grounded_final", "production_requests", "production_rejections", "client_rejections",
              "unresolved_rejections", "production_wall_ns_sum", "host_capture_count", "host_capture_wall_ns_sum",
              "observation_work_records", "observation_engine_invocations", "object_kernel_calls",
              "object_pair_calls", "object_pair_cache_hits", "narrow_phase_pairs_reported",
              "narrow_phase_pair_counter_coverage", "surface_pair_work_entries", "production_stdout_rpc_bytes",
              "app_request_log_bytes", "app_response_log_bytes", "startup_to_ready_ns", "ready_to_submit_ns",
              "full_window_ns", "all_attempt_windows_ns", "after_terminal_cleanup_ns", "native_gui_exit_clean",
              "app_exit_clean")
    out = {}
    for arm in ("A", "B"):
        cells = [row for row in rows if row["arm"] == arm]
        usage = [row["usage"] for row in cells if row.get("usage") is not None]
        out[arm] = {k: sum(row.get(k) or 0 for row in cells) for k in fields}
        out[arm]["allocated"] = len(cells)
        out[arm]["natural_repeated_name_attempts"] = sum(len(row.get("repeated_name_attempts", [])) for row in cells)
        out[arm]["natural_repeated_name_accepted_slots"] = sum(bool(row.get("natural_accepted")) for row in cells)
        out[arm]["first_scene_tools"] = dict(Counter((row.get("first_scene_attempt") or {}).get("tool", "none")
                                                     for row in cells))
        out[arm]["usage_known"] = len(usage)
        out[arm]["tokens"] = {k: sum(row.get(k, 0) for row in usage)
                              for k in sorted(set().union(*(item.keys() for item in usage)))}
    return out


def run(output, plan_path, truth_path, formal_path, review_path):
    frozen_plan, truth, formal = read(plan_path), read(truth_path), read(formal_path)
    align(frozen_plan, truth, formal)
    if frozen_plan.get("private_truth"):
        require(checked(frozen_plan["private_truth"]) == truth_path.resolve(), "different scoring truth file")
    sources = formal["source_sha256_by_arm"]
    require(sources["A"] == "3fb0dc5ef89372f58a22db944312efc1ba8c7f9efe34fb69f7f4d31257488aae"
            and len(sources["B"]) == 64 and sources["B"] != sources["A"], "incorrect production identities")
    require(sources == frozen_plan.get("source_sha256"), "formal sources differ from sealed plan")
    require(checked(formal["plan"]) == plan_path.resolve(), "formal result not bound to frozen plan")
    catalogs = formal["catalogs"]
    input_rows = {row["slot"]: row for row in formal["slots"]}
    reviews = read(review_path)["slots"] if review_path else {}
    require(set(reviews) <= {row["slot"] for row in frozen_plan["slots"]}, "review for unknown slot")
    rows = []
    for assignment in frozen_plan["slots"]:
        input_row = input_rows.get(assignment["slot"], {})
        case_id, arm = assignment["case_id"], assignment["arm"]
        try:
            row = score_slot(assignment, input_row, frozen_plan["cases"][case_id], truth["cases"][case_id],
                             sources[arm], catalogs.get(arm), reviews.get(assignment["slot"]))
        except Exception:
            row = {**assignment, "family": truth["cases"][case_id]["family"],
                   "allocated_status": input_row.get("status"), "submitted": input_row.get("science_invocations", 0),
                   "audit_error": traceback.format_exc(), "correct_and_grounded_final": False,
                   "comparable": False, "natural_accepted": False, **dict.fromkeys(STEPS)}
        rows.append(row)
    IDs = [row["thread_id"] for row in rows if row.get("thread_id")]
    require(len(IDs) == len(set(IDs)), "independent formal sessions reused a thread")
    ambiguous = [row["slot"] for row in rows if row["slot"] not in reviews and
                 ((row.get("answer") or {}).get("automatic_text_grade") or {}).get("ambiguous")]
    outcome = {"status": "audit_error" if any("audit_error" in row for row in rows) else
                         "needs_text_review" if ambiguous else "scored",
               "ambiguous": ambiguous, "formal": pin(formal_path), "plan": pin(plan_path),
               "private_truth": pin(truth_path), "rules": pin(HERE / "score_RULES.md"),
               "semantic_review": pin(review_path) if review_path else None, "source_sha256_by_arm": sources,
               "allocated": len(rows), "submitted": sum(row["submitted"] for row in rows),
               "one_shot_controller_wall_ns": rel(formal.get("ended_ns"), formal.get("started_ns")),
               "slots": rows, "paired": paired(rows), "by_arm": totals(rows),
               "paid_api_calls": 0, "provider_internal_timing_or_fee": None}
    result = save(output, outcome)
    cols = ("slot", "group", "position", "arm", "case_id", "family", "submitted", "allocated_status",
            "natural_accepted", "correct_and_grounded_final", "first_call_sufficient", *STEPS, "scene_attempts",
            "scene_reads_successful", "host_capture_count", "object_kernel_calls", "narrow_phase_pairs_reported",
            "production_requests", "production_rejections", "client_rejections", "unresolved_rejections",
            "full_window_ns")
    with output.with_suffix(".csv").open("x", encoding="utf-8-sig", newline="") as stream:
        csv_out = csv.DictWriter(stream, cols, extrasaction="ignore")
        csv_out.writeheader()
        csv_out.writerows(rows)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=RAW / "score/RESULT.json")
    parser.add_argument("--plan", type=Path, default=PLAN)
    parser.add_argument("--truth", type=Path, default=TRUTH)
    parser.add_argument("--formal", type=Path, default=FINAL)
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    print(run(args.out, args.plan, args.truth, args.formal, args.review))

