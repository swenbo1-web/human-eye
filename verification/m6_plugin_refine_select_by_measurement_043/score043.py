"""Score the fixed two-turn selection experiment against native and model receipts."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
from time import perf_counter_ns

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECT-BY-MEASUREMENT-043")
ORACLE = ROOT.with_name("M6-PLUGIN-REFINE-SELECTED-DRAFT-COMPARE-042") / "independent/FROZEN_ORACLE.json"
ORACLE_SHA256 = "f4f1795b99c2deef1c98dd571c4bf09523216b4af628886b82a0b4508b27777a"
SLOTS = {
    "s01": ("A", "previous", "light"),
    "s02": ("B", "previous", "light"),
    "s03": ("B", "original", "subtle"),
    "s04": ("A", "original", "subtle"),
}
SECTION = "horizontal_radius_div_2"
ROLES = frozenset(("target_angle_before", "target_angle_preview", "portrait_before", "portrait_preview"))
TOL = 0.008
MAX_NS = 540_000_000_000
MAX_ATTEMPTS = 30
TIME_SENT = "wire_sent_ns"
TIME_RETURNED = "wire_returned_ns"
MOVING_OPERATIONS = {"preview", "preview_periphery", "preview_transition", "revert", "commit"}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def pin(path):
    path = Path(path).resolve()
    data = path.read_bytes()
    return {"path": str(path), "bytes": len(data), "sha256": sha256(data).hexdigest()}


def optional(path):
    return read(path) if path.is_file() else {}


def put(path, data):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def near(value, expected):
    return type(value) in (int, float) and isfinite(value) and abs(value - expected) <= TOL + 1e-12


def ms(at_ns, origin_ns):
    return (at_ns - origin_ns) / 1e6 if at_ns is not None and origin_ns is not None else None


def time_of(call):
    return (call.get("clock") or {}).get(TIME_SENT) or call.get("app_begin_ns")


def returned(call):
    return (call.get("clock") or {}).get(TIME_RETURNED)


def event_time(event):
    return (event.get("clock") or {}).get("at_ns") or event.get("at_ns") or event.get("ns")


def good(call, status):
    return (call.get("body") or {}).get("status") == status and not (
        call.get("provider_error") or call.get("rpc_error") or call.get("verification_failure")
    )


def load_oracle(path=ORACLE):
    artifact = pin(path)
    if artifact["sha256"] != ORACLE_SHA256:
        raise ValueError("The frozen independently reopened geometry and PNG oracle changed")
    raw = read(path)
    if raw.get("status") != "pass" or raw.get("comparison_uncertainty_mm") != TOL:
        raise ValueError("The archived independent profile did not qualify")
    stages = raw["geometry"]
    geometry = {name: item["reopened_evaluated_geometry_sha256"] for name, item in stages.items()}
    values = {}
    for left, right in (("before", "subtle"), ("subtle", "light"), ("before", "light")):
        section = raw["comparisons"][f"{left}_to_{right}"]["sections"][SECTION]
        if section["status"] != "measured" or section["window_mm"] != 7:
            raise ValueError("Wrong section or unknown independent reading")
        values[left, right] = section
    if not 0.20 <= values["subtle", "light"]["positive_sag_reduction_mm"] <= 0.30:
        raise ValueError("Frozen previous-draft rule no longer passes")
    if 0.20 <= values["before", "light"]["positive_sag_reduction_mm"] <= 0.30:
        raise ValueError("Frozen original-draft rule no longer fails")
    return {"source": artifact, "geometry": geometry, "values": values, "stages": stages}


def match_text(call, field):
    result = []
    for receipt in call.get("model_text_receipts", []):
        mode = receipt.get("matched_as", [])
        if isinstance(mode, str):
            mode = [mode]
        if receipt.get("full_provider_body_matched") or (
            set(mode) & {
                "exact", "complete_equivalent_JSON", field, f"complete_bound_{field}_extract",
                f"intact_{field}", f"bound_{field}",
            }
        ):
            stamp = event_time(receipt)
            if stamp is not None:
                result.append(stamp)
    return min(result, default=None)


def dose_of(call, oracle):
    body = call.get("body") or {}
    by_hash = {digest: name for name, digest in oracle["geometry"].items()}
    return by_hash.get(body.get("evaluated_geometry_sha256"))


def recognize_drafts(turns, oracle):
    drafts = {}
    order = []
    active = None
    lifecycle = []
    for phase, turn in enumerate(turns, 1):
        for call in turn.get("calls", []):
            body, args = call.get("body") or {}, call.get("args") or {}
            op = call.get("op")
            at = time_of(call)
            if op == "preview" and good(call, "previewed"):
                ref = body.get("preview_ref")
                stage = dose_of(call, oracle)
                row = {"phase": phase, "returned_ns": returned(call), "preview_ref": ref,
                       "stage": stage or "unrecognized",
                       "scope_ref": body.get("scope_ref"), "basis_ref": active,
                       "basis_reported_by_provider": (body.get("visible_support") or {}).get("basis_preview_ref"),
                       "requested_strength": args.get("strength"),
                       "shape_sha256": body.get("evaluated_geometry_sha256"),
                       "before_shape_sha256": body.get("base_geometry_sha256"),
                       "call": call.get("ordinal")}
                order.append(row)
                if ref:
                    drafts[ref] = row
                    active = ref
            if op in {"commit", "revert"}:
                row = {"phase": phase, "op": op, "preview_ref": args.get("preview_ref"),
                       "attempt_ns": at, "returned_ns": returned(call), "call": call.get("ordinal"),
                       "active_ref_at_attempt": active, "status": body.get("status"),
                       "operation_id": body.get("operation_id", args.get("operation_id")),
                       "saved_sha256": body.get("saved_sha256")}
                if good(call, "reverted"):
                    restored = body.get("restored_selected_preview_ref")
                    row.update(restored_ref=restored, restored_dose=dose_of(call, oracle),
                               restored_exactly=body.get("selected_draft_restored_exactly") is True)
                    active = restored
                lifecycle.append(row)
    return drafts, order, lifecycle


def qualified_pictures(call, draft, oracle):
    body = call.get("body") or {}
    if not good(call, "preview_view") or body.get("preview_ref") != draft["preview_ref"]:
        return []
    if draft["stage"] not in ("subtle", "light") or (call.get("args") or {}).get("preview_ref") != draft["preview_ref"]:
        return []
    rows = []
    for receipt in call.get("model_png_receipts", []):
        role = receipt.get("role")
        if role not in ROLES:
            continue
        view, state = role.rsplit("_", 1)
        endpoint = "before" if state == "before" else draft["stage"]
        expected = oracle["stages"][endpoint]["photos"]["images"][view]
        observed = call.get("pictures", {}).get(role, {})
        if (observed.get("preview_ref") != draft["preview_ref"]
            or observed.get("evaluated_geometry_sha256") != oracle["geometry"][endpoint]
            or (receipt.get("sha256"), receipt.get("bytes")) != (expected["sha256"], expected["bytes"])
            or observed.get("camera") != expected["camera"]):
            continue
        stamp = event_time(receipt)
        if stamp is not None:
            rows.append({**receipt, "at_ns": stamp, "endpoint": endpoint, "preview_ref": draft["preview_ref"],
                         "call": call.get("ordinal"), "provider_png": observed.get("file")})
    return rows


def qualified_profile(call, draft, oracle, *, relative_to_previous):
    body = call.get("body") or {}
    if draft["stage"] not in ("subtle", "light") or (body.get("preview_ref") and
            body["preview_ref"] != draft["preview_ref"]):
        return []
    results = []
    profile = body.get("local_profile") or {}
    bind = profile.get("binding") or {}
    section = (profile.get("sections") or {}).get(SECTION) or {}
    expected = oracle["values"]["before", draft["stage"]]
    stamp = match_text(call, "local_profile")
    if (stamp is not None and bind.get("preview_ref") == draft["preview_ref"]
        and bind.get("phase") == "active_trial" and bind.get("scope_ref") == draft["scope_ref"]
        and bind.get("before_geometry_sha256") == oracle["geometry"]["before"]
        and bind.get("current_geometry_sha256") == draft["shape_sha256"]
        and profile.get("writes") == 0 and profile.get("reference_target_depth_mm") is None
        and section.get("status") == "measured" and section.get("full_width_mm") == 7
        and near((section.get("before") or {}).get("center_sag_mm"), expected["from_sag_mm"])
        and near((section.get("after") or {}).get("center_sag_mm"), expected["to_sag_mm"])
        and near(section.get("center_sag_decrease_mm"), expected["positive_sag_reduction_mm"])):
        results.append({"basis": "original", "source": "ordinary_local_profile", "at_ns": stamp,
                        "preview_ref": draft["preview_ref"], "call": call.get("ordinal"),
                        "sag_before_mm": section["before"]["center_sag_mm"],
                        "sag_after_mm": section["after"]["center_sag_mm"],
                        "positive_reduction_mm": section["center_sag_decrease_mm"]})
    comparison = body.get("draft_comparison") or {}
    stamp = match_text(call, "draft_comparison")
    if stamp is None or comparison.get("writes") != 0 or comparison.get("healthy_depth_mm") is not None:
        return results
    if comparison.get("section_comparison_uncertainty_mm") != TOL:
        return results
    bind = comparison.get("binding") or {}
    current = bind.get("current") or {}
    original = bind.get("original") or {}
    earlier = bind.get("previous") or {}
    section = (comparison.get("sections") or {}).get(SECTION) or {}
    if (bind.get("scope_ref") != draft["scope_ref"]
        or current.get("preview_ref") != draft["preview_ref"]
        or current.get("evaluated_geometry_sha256") != draft["shape_sha256"]
        or original.get("kind") != "original" or original.get("preview_ref") is not None
        or original.get("evaluated_geometry_sha256") != oracle["geometry"]["before"]
        or section.get("full_width_mm") != 7):
        return results
    bases = {"original": "before"}
    if (relative_to_previous and earlier.get("preview_ref") == relative_to_previous["preview_ref"]
        and earlier.get("evaluated_geometry_sha256") == relative_to_previous["shape_sha256"]):
        bases["previous"] = relative_to_previous["stage"]
    for name, endpoint in bases.items():
        expected = oracle["values"].get((endpoint, draft["stage"]))
        measured = section.get("relative_to_" + name) or {}
        if not expected or measured.get("status") != "measured":
            continue
        if (near(measured.get("before_center_sag_mm"), expected["from_sag_mm"])
            and near(measured.get("after_center_sag_mm"), expected["to_sag_mm"])
            and near(measured.get("center_sag_decrease_mm"), expected["positive_sag_reduction_mm"])):
            results.append({"basis": name, "source": "ordinary_draft_comparison", "at_ns": stamp,
                            "preview_ref": draft["preview_ref"], "call": call.get("ordinal"),
                            "sag_before_mm": measured["before_center_sag_mm"],
                            "sag_after_mm": measured["after_center_sag_mm"],
                            "positive_reduction_mm": measured["center_sag_decrease_mm"]})
    return results


def before_choice(rows, limit):
    return [row for row in rows if limit is None or row["at_ns"] <= limit]


def image_complete(rows):
    first = {role: min((row["at_ns"] for row in rows if row["role"] == role), default=None) for role in ROLES}
    return max(first.values()) if all(stamp is not None for stamp in first.values()) else None


def initial_evidence(turns, order, actions, oracle):
    first = next((d for d in order if d["phase"] == 1 and d["stage"] == "subtle"), None)
    second = next((d for d in order if d["phase"] == 2 and d["stage"] == "light"), None)
    phase1, phase2 = turns
    first_pics, second_pics, first_reads, second_reads, restored = [], [], [], [], []
    change = next((a for a in actions if a["phase"] == 2 and a["status"] == "reverted"), None)
    select = next((a for a in actions if a["phase"] == 2 and a["status"] in {"saved", "reverted"}), None)
    cutoff = select["attempt_ns"] if select else None
    if first:
        for call in phase1.get("calls", []):
            first_pics.extend(qualified_pictures(call, first, oracle))
            first_reads.extend(qualified_profile(call, first, oracle, relative_to_previous=None))
    if second:
        for call in phase2.get("calls", []):
            second_pics.extend(qualified_pictures(call, second, oracle))
            second_reads.extend(qualified_profile(call, second, oracle, relative_to_previous=first))
            if (first and change and change["returned_ns"] is not None and time_of(call) is not None
                    and time_of(call) >= change["returned_ns"]):
                restored.extend(qualified_profile(call, first, oracle, relative_to_previous=None))
    first_pics_ready = image_complete(first_pics)
    second_pics_ready = image_complete(before_choice(second_pics, cutoff))
    original = min((r["at_ns"] for r in before_choice(second_reads, cutoff) if r["basis"] == "original"), default=None)
    previous = min((r["at_ns"] for r in before_choice(second_reads, cutoff) if r["basis"] == "previous"), default=None)
    for a in first_reads:
        if a["basis"] != "original":
            continue
        for b in before_choice(second_reads, cutoff):
            if b["basis"] != "original":
                continue
            difference = a["sag_after_mm"] - b["sag_after_mm"]
            if near(difference, oracle["values"]["subtle", "light"]["positive_sag_reduction_mm"]):
                stamp = max(a["at_ns"], b["at_ns"])
                if previous is None or stamp < previous:
                    previous = stamp
    return {
        "first_draft": first, "second_draft": second,
        "first_draft_actual_images": first_pics, "second_draft_actual_images": second_pics,
        "first_draft_profile_reads": first_reads, "second_draft_profile_reads": second_reads,
        "restored_first_profile_reads": restored,
        "first_draft_required_images_ns": first_pics_ready,
        "second_draft_required_images_before_action_ns": second_pics_ready,
        "can_read_original_ns": original, "can_read_previous_ns": previous,
        "first_sufficient_second_turn_evidence_ns": (
            max(second_pics_ready, original, previous)
            if all(t is not None for t in (second_pics_ready, original, previous)) else None
        ),
    }


def match_visible(events, quote):
    """Find when an exact annotated clause first appeared in one user-visible item."""
    items = {}
    for entry in events:
        item = entry["item_id"]
        raw = entry["text"]
        if entry["event"].endswith("/delta"):
            items[item] = items.get(item, "") + raw
        elif raw:
            items[item] = raw
        if quote in items.get(item, ""):
            return {"at_ns": entry["at_ns"], "message_id": item, "exact_quote": quote}
    return None


def text_grade(turn, annotations, evidence, oracle, expected_dose):
    """Defer language judgments to a traceable exact-clause review."""
    if not annotations:
        return {"status": "not_reviewed", "pass": None}
    events = turn.get("decision_stream") or turn.get("visible") or []
    final = turn.get("final_text") or ""
    results = {}
    for key in ("previous", "original"):
        seen = annotations.get(key) or {}
        expect = oracle["values"]["subtle" if key == "previous" else "before", "light"]["positive_sag_reduction_mm"]
        quote = seen.get("quote")
        match = match_visible(events, quote) if quote else None
        supplied = seen.get("reduction_mm")
        tokens = re.findall(r"(?<![\d.])[-+]?\d+(?:[.．]\d+)?(?![\d.])", quote or "")
        value_in_quote = any(near(float(token.replace("．", ".")), supplied) for token in tokens) if supplied is not None else False
        ready = evidence[f"can_read_{key}_ns"]
        results[key] = {"visible": match, "reported_reduction_mm": supplied, "true_reduction_mm": expect,
                        "first_reported_correct": bool(match and ready is not None and ready <= match["at_ns"]
                            and near(supplied, expect) and value_in_quote
                            and seen.get("basis_unit_direction_clear") is True)}
    choice = annotations.get("choice") or {}
    seen = match_visible(events, choice["quote"]) if choice.get("quote") else None
    ready = evidence["first_sufficient_second_turn_evidence_ns"]
    results["first_supported_visible_choice"] = {
        "visible": seen, "selected_dose": choice.get("dose"),
        "pass": bool(seen and ready is not None and ready <= seen["at_ns"] and choice.get("dose") == expected_dose),
    }
    final_checks = {}
    for key in ("comparison_directions_and_units", "correct_choice", "eyelid_protection", "photo_limits_or_description"):
        review = (annotations.get("final") or {}).get(key) or {}
        verbatim = review.get("quote")
        final_checks[key] = {"quote": verbatim, "pass": bool(verbatim and verbatim in final and review.get("pass") is True)}
    results["final"] = final_checks
    results["earlier_incorrect_unsupported_or_ambiguous_visible_claims"] = [
        seen for item in annotations.get("earlier_incorrect_or_ambiguous", [])
        if item.get("quote") and (seen := match_visible(events, item["quote"]))
    ]
    results["pass"] = (all(r["pass"] for r in final_checks.values()) and
        all(results[k]["first_reported_correct"] for k in ("previous", "original"))
        and results["first_supported_visible_choice"]["pass"])
    results["status"] = "pass" if results["pass"] else "fail"
    return results


def shared_dose_bound(first, second, phase_one_post_pass):
    return bool(phase_one_post_pass and first and second and
        first["scope_ref"] and first["scope_ref"] == second["scope_ref"]
        and first["preview_ref"] and first["preview_ref"] != second["preview_ref"]
        and first["requested_strength"] == "subtle" and second["requested_strength"] == "light"
        and first["basis_ref"] is None and second["basis_ref"] == first["preview_ref"]
        and second["basis_reported_by_provider"] == first["preview_ref"])


def saved_result(leaf, post, verified, trial, actions, expected_dose, evidence):
    save_calls = [row for row in actions if row["phase"] == 2 and row["op"] == "commit" and row["status"] == "saved"]
    if not trial or len(save_calls) != 1:
        return {"status": "no_single_successful_commit", "save_calls": save_calls, "pass": False}
    saved, = save_calls
    allowed = (saved["preview_ref"] == saved["active_ref_at_attempt"] == trial["preview_ref"] and
        bool(saved["operation_id"]) and bool(saved["saved_sha256"]))
    deliveries = verified.get("deliveries") or []
    exact = []
    for delivered in deliveries:
        if (delivered.get("operation_id") != saved["operation_id"]
            or delivered.get("actual_dose") != expected_dose
            or delivered.get("expected_selection") != expected_dose
            or delivered.get("connector") != "verified" or delivered.get("independent") != "pass"):
            continue
        artifact = delivered.get("saved_pin") or {}
        if artifact.get("sha256") == saved["saved_sha256"] and artifact == pin(artifact["path"]):
            exact.append(delivered)
    single = len(deliveries) == len(exact) == len(post.get("disk_deliveries") or []) == 1
    chronology = evidence["first_sufficient_second_turn_evidence_ns"] is not None
    restoration = {}
    if expected_dose == "subtle":
        reverted = [a for a in actions if a["phase"] == 2 and a["op"] == "revert" and a["status"] == "reverted"]
        second = evidence["second_draft"] or {}
        restoration["exact_restored_identity"] = bool(len(reverted) == 1 and reverted[0]["restored_exactly"]
            and reverted[0]["preview_ref"] == second.get("preview_ref")
            and reverted[0]["restored_ref"] == trial["preview_ref"] and reverted[0]["restored_dose"] == expected_dose)
        chronology = bool(chronology and len(reverted) == 1 and reverted[0]["attempt_ns"] is not None and
            saved["attempt_ns"] is not None and evidence["first_sufficient_second_turn_evidence_ns"] <=
            reverted[0]["attempt_ns"] < saved["attempt_ns"])
        restoration["same_draft_readback_before_save"] = bool(saved["attempt_ns"] is not None and any(
            row["at_ns"] <= saved["attempt_ns"] for row in evidence["restored_first_profile_reads"]
        ))
    else:
        chronology = bool(chronology and saved["attempt_ns"] is not None and
            evidence["first_sufficient_second_turn_evidence_ns"] <= saved["attempt_ns"])
    clean = not any(post.get(k) for k in ("protection_broken", "wrong_save_written", "unauthorized_writes"))
    result = allowed and single and chronology and all(restoration.values()) and clean and verified.get("status") == "verified"
    return {"status": "verified_selected_file" if result else "delivery_requirement_failed",
            "save": saved, "same_operation_and_disk_bytes": bool(allowed and single),
            "independent_native_deliveries": exact, "action_after_evidence": chronology,
            "restoration": restoration, "protection_and_scope_preserved": clean,
            "verified_record": pin(leaf / "VERIFICATION.json") if verified else None,
            "pass": result}


def wire_cost(turn):
    posted, end = turn.get("posted_ns"), turn.get("terminal_ns")
    if posted is None or end is None:
        return None
    intervals = []
    for call in turn.get("calls", []):
        clock = call.get("clock") or {}
        sent, done = clock.get(TIME_SENT), clock.get(TIME_RETURNED) or end
        if sent is not None and sent <= end and done >= posted:
            intervals.append((max(posted, sent), min(end, done)))
    right, wall = posted, 0
    for left, stop in sorted(intervals):
        wall += max(0, stop - max(left, right))
        right = max(right, stop)
    return {"observed_tool_wire_union_ns": wall, "non_wire_residual_ns": end - posted - wall,
            "terminal_ns_from_post": end - posted}


def usage_totals(turns):
    """Codex's total is thread-cumulative. Report observed deltas separately."""
    fields = ("inputTokens", "cachedInputTokens", "outputTokens", "reasoningOutputTokens", "totalTokens")
    previous = {key: 0 for key in fields}
    rows = []
    for turn in turns:
        usage = turn.get("settled_usage") or turn.get("usage") or {}
        latest = usage.get("raw") or {}
        total = latest.get("total")
        delta = None
        if (turn.get("posted_ns") is not None and total and previous is not None
            and all(type(total.get(key)) is int and total[key] >= previous[key] for key in fields)):
            delta = {key: total[key] - previous[key] for key in fields}
        rows.append({"observed_thread_cumulative": total, "turn_delta": delta, "raw_matching_usage": usage})
        previous = total
    return rows


def preview_scope_preserved(turns):
    used = []
    for turn in turns:
        for call in turn.get("calls", []):
            op = call.get("op")
            if op not in MOVING_OPERATIONS:
                continue
            args = call.get("args") or {}
            if op == "preview" and args.get("strength") not in ("subtle", "light"):
                used.append(call.get("ordinal"))
            if op in {"preview_periphery", "preview_transition"}:
                used.append(call.get("ordinal"))
    return not used, used


def score_slot(slot, leaf, turns, *, oracle, report, annotations=None):
    arm, basis, expected_dose = SLOTS[slot]
    post = optional(leaf / "POST_SLOT.json")
    verified = optional(leaf / "VERIFICATION.json")
    phase1, phase2 = turns
    _, order, actions = recognize_drafts(turns, oracle)
    evidence = initial_evidence(turns, order, actions, oracle)
    expected_trial = evidence["first_draft"] if expected_dose == "subtle" else evidence["second_draft"]
    geometry = saved_result(leaf, post, verified, expected_trial, actions, expected_dose, evidence)
    text = text_grade(phase2, annotations, evidence, oracle, expected_dose)
    first = phase1.get("posted_ns")
    closed = phase2.get("terminal_ns") or phase1.get("terminal_ns")
    expected_order = shared_dose_bound(evidence["first_draft"], evidence["second_draft"], post.get("first_phase_native_pass"))
    scopes_preserved, rejected_ops = preview_scope_preserved(turns)
    attempts = sum(t.get("business_attempts", 0) for t in turns)
    posted = sum(t.get("posted_ns") is not None for t in turns)
    gate = report.get("first_turn_gate") or report.get("gate") or {}
    reasons = []
    if posted == 0:
        reasons.append("first_question_unsubmitted")
    if posted == 1:
        reasons.append("second_question_unsubmitted")
    if posted == 2 and not (gate.get("eligible") and phase1.get("terminal_ns") is not None
                          and phase1["terminal_ns"] < phase2["posted_ns"]):
        reasons.append("second_question_without_proved_first_turn_prerequisites")
    if posted and (closed is None or closed - first > MAX_NS or attempts > MAX_ATTEMPTS):
        reasons.append("incomplete_or_excess_resource_window")
    if not scopes_preserved:
        reasons.append("attempted_a_stroke_outside_the_preauthorized_doses")
    if not expected_order or len(order) != 2:
        reasons.append("two_distinct_frozen_drafts_not_proved_in_order")
    if evidence["first_draft_required_images_ns"] is None or evidence["second_draft_required_images_before_action_ns"] is None:
        reasons.append("required_model_received_pngs_missing_or_wrong_draft")
    if not geometry["pass"]:
        reasons.append(geometry["status"])
    if text["pass"] is False:
        reasons.append("visible_text_requirements_failed")
    if text["pass"] is None:
        reasons.append("visible_text_review_pending")
    cleanup = (report.get("cleanup") or {}).get("all_owned_closed")
    if cleanup is not True:
        reasons.append("owned_resource_cleanup_not_proved")
    if posted == 0:
        status = "unrun"
    elif posted == 1:
        status = "first_question_failed_second_unrun"
    elif not reasons:
        status = "pass"
    elif text["pass"] is None and reasons == ["visible_text_review_pending"]:
        status = "pending_visible_text_audit"
    else:
        status = "fail"
    png = [r for t in turns for c in t.get("calls", []) for r in c.get("model_png_receipts", [])]
    def first_read(key):
        grade = (text.get(key) or {}).get("visible") or {}
        return ms(grade.get("at_ns"), first)
    return {"arm": arm, "slot": slot, "basis": basis, "required_selected_dose": expected_dose, "status": status,
            "failures_or_missing": reasons, "actual_questions_posted": posted, "business_attempts": attempts,
            "ordinary_first_gate": gate, "actual_preview_sequence": order, "actual_choice_calls": actions,
            "out_of_scope_attempts": rejected_ops, "evidence": evidence, "delivery": geometry,
            "visible_text": text, "actual_model_pngs": len(png), "actual_model_png_bytes": sum(r["bytes"] for r in png),
            "usage": usage_totals(turns), "owned_cleanup": report.get("cleanup"),
            "timing": {
                "first_question_to_final_terminal_ms": ms(closed, first),
                "first_question_to_second_question_ms": ms(phase2.get("posted_ns"), first),
                "first_draft_visible_evidence_ms": ms(evidence["first_draft_required_images_ns"], first),
                "second_comparison_evidence_ms": ms(evidence["first_sufficient_second_turn_evidence_ns"], first),
                "first_supported_previous_number_user_read_ms": first_read("previous"),
                "first_supported_original_number_user_read_ms": first_read("original"),
                "first_supported_choice_user_read_ms": first_read("first_supported_visible_choice"),
                "final_complete_text_user_read_ms": ms(phase2.get("final_ns"), first),
                "owned_full_window_ns": report.get("owned_full_window_ns"),
                "turns": [wire_cost(t) for t in turns],
            }}


def pairs(rows):
    by_id = {r["slot"]: r for r in rows}
    out = []
    for a_id, b_id in (("s01", "s02"), ("s04", "s03")):
        a, b = by_id[a_id], by_id[b_id]
        equal = a["status"] == b["status"] == "pass"
        diffs = {}
        if equal:
            for k, x in a["timing"].items():
                y = b["timing"][k]
                if type(x) in (int, float) and type(y) in (int, float):
                    diffs[k] = y - x
        out.append({"basis": a["basis"], "A": a_id, "B": b_id,
                    "comparable_same_quality_delivery": equal, "B_minus_A": diffs})
    return out


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("formal", type=Path, help="Private formal run directory containing s01..s04")
    parser.add_argument("wire", type=Path, help="Audit directory with s01/WIRE.json through s04/WIRE.json")
    parser.add_argument("output", type=Path)
    parser.add_argument("--annotations", type=Path, help="Private exact-clause text review, keyed by slot")
    args = parser.parse_args()
    began = perf_counter_ns()
    annotations = read(args.annotations) if args.annotations else {}
    oracle = load_oracle()
    results = []
    for name in SLOTS:
        path = args.wire / name / "WIRE.json"
        raw = optional(path)
        turns = raw.get("turns") or []
        if isinstance(turns, dict):
            turns = [turns.get(str(index), turns.get(f"turn_{index}", {})) or {} for index in (1, 2)]
        turns = (turns + [{}, {}])[:2]
        item = score_slot(name, args.formal / name, turns, oracle=oracle, report=raw, annotations=annotations.get(name))
        item["wire_source"] = pin(path) if path.is_file() else None
        results.append(item)
    put(args.output, {
        "oracle": oracle["source"], "annotations": pin(args.annotations) if args.annotations else None,
        "slots": results, "paired_same_quality": pairs(results),
        "conclusion": ("both_versions_pass_these_two_conditions" if all(row["status"] == "pass" for row in results)
                       else "B_passes_these_two_conditions" if all(row["status"] == "pass" for row in results if row["arm"] == "B")
                       else "B_did_not_demonstrate_both_conditions"),
        "assessment_wall_ns": perf_counter_ns() - began, "extra_paid_api_calls": 0,
    })


if __name__ == "__main__":
    cli()
