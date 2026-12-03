"""Independently audit the five fixed 044 slots from closed raw App and Blender receipts."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import traceback
from unittest.mock import patch

import wire044 as wire

score = wire.score
old = wire.old_audit
STOCK = wire.STOCK
ORDER = (*score.SLOTS, "s05")
ALIASES = {"轻微档": "subtle", "轻档": "light"}
LABEL_FIELDS = ("available_lift_strengths", "requested_lift_strength", "active_lift_draft")


def matched_strength_text(serialized, body, actual):
    found = old.matches(serialized, body, actual)
    if found & {"exact", "complete_equivalent_JSON"}:
        return found
    # The model may print v.content verbatim from exec. This gives a complete
    # JSON array of MCP text blocks inside its actual input_text item.
    if actual.lstrip().startswith("["):
        try:
            wrapped = json.loads(actual)
        except ValueError:
            wrapped = []
        for block in wrapped:
            if not isinstance(block, dict) or block.get("type") != "text" or not isinstance(block.get("text"), str):
                continue
            match = old.matches(serialized, body, block["text"])
            if match & {"exact", "complete_equivalent_JSON"}:
                return found | match | {"complete_provider_body_in_model_printed_content_array"}
    for row in old.wire039._read_objects(actual):
        for key in LABEL_FIELDS:
            expected = body.get(key)
            if expected and (row == expected or row.get(key) == expected):
                found.add(key)
    return found


def closed_turn(leaf, result, prompt, packets, identity, out):
    record = score.read(prompt)
    if record["posted_ns"] is None or not record["turn_id"]:
        return {"posted_ns": record["posted_ns"], "status": record["status"], "failure": record.get("failure")}
    app, orphans, model, requests, notices = STOCK.read_app(leaf, result, record, packets)
    calls = [entry for entry in app if entry["turn_id"] == record["turn_id"]]
    out.mkdir(parents=True)
    with patch.object(old.wire039, "_text_matches", matched_strength_text):
        calls = old.wire039.reconcile(calls, model, record["posted_ns"], out)
    # Reconcile from the closed App item lifecycle and independent content/history
    # parser, rather than trusting the online receiver's serialized decision.
    origins = old.authenticated_model_calls(leaf, identity["thread"], packets)
    for call in calls:
        clock = call["clock"]
        if not clock:
            continue
        origin = origins[clock["wrapper_pid"], str(clock["request_id"])]
        call["same_ordinary_call_model_origin"] = origin
        owns = (origin.get("thread_id") == identity["thread"] and origin.get("turn_id") == record["turn_id"]
                and origin.get("scene_session_id") == identity["session"]
                and origin["actual_model"] == "gpt-5.6-sol" and origin["actual_effort"] == "medium"
                and origin["sandbox_mode"] == "read-only")
        for field in ("model_text_receipts", "model_png_receipts"):
            original = call[field]
            call[field] = [r for r in original if owns and r["call_id"] == origin.get("model_call_id")]
            if len(original) != len(call[field]):
                call.setdefault("unbound_model_history", []).extend(r for r in original if r not in call[field])
    usage = STOCK.last_turn_usage(leaf, result, record)
    raw_terminal = usage["terminal"]
    terminal_ns = raw_terminal[0]["clock"]["at_ns"] if len(raw_terminal) == 1 else None
    wire.require(terminal_ns == record["turn_terminal_ns"], "Exact closed terminal clock differs")
    cutoff = terminal_ns or record["controller_end_ns"]
    orphaned = [p for p in orphans if record["posted_ns"] <= p["clock"]["decided_ns"] <= cutoff]
    visible, actual_prompt = old.checked_visible(leaf, prompt, record, identity["thread"])
    final = record.get("final")
    final_text = ""
    if final:
        path = Path(final["artifact"]["path"])
        wire.require(score.pin(path) == final["artifact"], "Final user text differs")
        final_text = path.read_bytes().decode("utf8")
    counts = {
        "actual_attempts": len(orphaned) + sum(bool(c["clock"]) for c in calls),
        "provider_errors": sum(bool(c["provider_error"] or c["rpc_error"]) for c in calls),
        "app_only_errors": sum(bool(c["app_error"]) and not c["clock"] for c in calls),
        "unbound_provider_attempts": len(orphaned), "raw_model_tool_calls": len(requests),
    }
    return {"status": "partial" if orphaned else record["status"], "calls": calls,
            "posted_ns": record["posted_ns"], "turn_id": record["turn_id"], "terminal_ns": terminal_ns,
            "business_attempts": counts["actual_attempts"], "counts": counts, "settled_usage": usage,
            "decision_stream": visible, "final_text": final_text, "final_ns": record["final_ns"],
            "model_notices": notices, "actual_question": actual_prompt, "turn_receipt": score.pin(prompt),
            "semantic_route_changed": any(row["method"].startswith("model/") for row in record["model_notifications"])}


def canonical_calls(turn):
    entries = []
    for call in turn.get("calls", []):
        args = call.get("args") or {}
        strength = args.get("strength")
        if isinstance(strength, str) and strength in ALIASES:
            args = {**args, "strength": ALIASES[strength]}
        entries.append({**call, "args": args, "requested_strength_as_sent": strength})
    return {**turn, "calls": entries}


def first_useful_ordinary_action(first, oracle):
    actions, actual, seen_labels = [], [], []
    for c in first.get("calls", []):
        if c["tool"] != wire.TOOL or c["op"] not in {"bind", "plan_visible_lift", "preview", "review", "revert", "commit"}:
            continue
        body, args = c["body"], c["args"] or {}
        row = {"ordinal": c["ordinal"], "op": c["op"], "goal": args.get("goal"), "edit": args.get("edit"),
               "direction": args.get("direction"), "requested_strength": c["requested_strength_as_sent"],
               "result": body.get("status"), "result_reason": body.get("reason"),
               "status_as_actually_returned": body.get("active_lift_draft"),
               "attempt_ns": score.time_of(c), "returned_ns": score.returned(c),
               "preview_ref": body.get("preview_ref", args.get("preview_ref"))}
        actions.append(row)
        for name in LABEL_FIELDS:
            sent = score.match_text(c, name)
            if body.get(name) and sent is not None:
                seen_labels.append({"call": c["ordinal"], "field": name, "value": body[name], "at_ns": sent})
        dose = score.dose_of(c, oracle)
        if c["op"] == "preview" and score.good(c, "previewed") and dose in {"subtle", "light"}:
            actual.append({**row, "native_dose": dose})
    return {"actions": actions, "first_attempted_preview": next((a for a in actions if a["op"] == "preview"), None),
            "nonzero_previews": actual, "first_effective_nonzero_preview": actual[0] if actual else None,
            "exact_label_fields_received_by_model": seen_labels}


def first_name(first, annotation, media, actions, native):
    if not annotation:
        return {"status": "not_reviewed", "pass": None}
    quote = annotation.get("quote")
    returned = annotation.get("dose")
    visible = score.match_visible(first.get("decision_stream", []), quote) if quote else None
    exact = next((r for r in actions["nonzero_previews"] if r["preview_ref"] == media.get("draft_ref")), None)
    final = first.get("final_text") or ""
    final_claim = annotation.get("final_quote", quote)
    supported = bool(visible and exact and exact["returned_ns"] is not None and final_claim in final
                     and exact["returned_ns"] <= visible["at_ns"] and returned == media.get("actual_dose")
                     and native.get("status") == "pass")
    return {"status": "pass" if supported else "fail", "dose_reported_by_model": returned,
            "dose_bound_by_native": media.get("actual_dose"), "evidence": visible, "final_name_quote": final_claim,
            "first_readable_since_question_ms": score.ms((visible or {}).get("at_ns"), first.get("posted_ns")),
            "pass": supported}


def audit(leaf, name, out, annotation):
    result_path = leaf / "RESULT.json"
    result = score.read(result_path)
    post = score.optional(leaf / "POST_SLOT.json")
    verified = score.optional(leaf / "VERIFICATION.json")
    oracle = score.load_oracle()
    identity = wire.identify(leaf, result["opened"])
    budget = old.payload(result["budget"])
    packets = wire.read_packets(leaf, budget, identity)
    STOCK.bind_native_costs(leaf, packets)
    turns = []
    for number in (1, 2):
        path = leaf / f"turn_{number}" / "TURN.json"
        item = closed_turn(leaf, result, path, packets, identity, out / f"turn_{number}") if path.is_file() else {}
        turns.append(canonical_calls(item))
    first, second = turns
    last = second if second.get("posted_ns") is not None else first
    native = score.optional(leaf / "FIRST_NATIVE.json")
    gate = old.payload(result["first_gate"]) if result.get("first_gate") else {}
    media = {}
    if gate and native:
        # Classify a wrong but genuine active draft according to its original
        # geometry and actual history, even if the online gate never offered follow-up.
        media = wire.first_turn_gate(leaf, turn_path=leaf / "turn_1/TURN.json", budget_record=budget,
                                     active_draft=native.get("draft"), opened=result["opened"])
        if native.get("status") == "pass":
            wire.require(media.get("eligible") == gate.get("eligible") and media.get("images") == gate.get("images"),
                         "Live gate differs on the same independently reopened frames")
        names = {p["role"]: p for c in first["calls"] for p in c["model_png_receipts"]
                 if c["body"].get("preview_ref") == media.get("draft_ref")
                 and p["clock"]["at_ns"] <= first["final_ns"] and p["role"] in wire.CURRENT}
        independently_same = set(wire.CURRENT) <= names.keys() and all(
            names[key]["sha256"] == (media.get("images", {}).get(key) or {}).get("sha256") for key in wire.CURRENT
        )
        if media.get("eligible"):
            wire.require(independently_same, "Independent raw model/App readback disagrees with online current images")
        media["current_pair_also_independently_rebuilt"] = independently_same
    elif name == "s05" and native.get("draft") and first.get("terminal_ns") is not None:
        # Attribute photos to the observed draft even when the user never
        # authorized an outward action and this arm has no follow-up.
        media = wire.first_turn_gate(leaf, turn_path=leaf / "turn_1/TURN.json", budget_record=budget,
                                     active_draft=native["draft"], opened=result["opened"])
        media["same_draft_photos_proved"] = media.pop("eligible", False)
        media["followup_eligibility"] = "not_applicable_direction_control"
    actual = first_useful_ordinary_action(first, oracle)
    label = first_name(first, (annotation or {}).get("first_draft_name"), media, actual, native)
    proof = old.check_cleanup(leaf, result, verified)
    origins = {p["ordinary_pid"] for p in packets if p["clock"][score.TIME_SENT] is not None}
    cash = {"extra_paid_api_calls": 0, "cash_charged": None}
    timings = {"full_window_ns": result["ended_ns"] - result["began_ns"],
               "first_post_to_terminal_ms": score.ms(first.get("terminal_ns"), first.get("posted_ns")),
               "first_post_to_second_terminal_ms": score.ms(second.get("terminal_ns"), first.get("posted_ns")),
               "first_post_to_final_answer_ms": score.ms(last.get("final_ns"), first.get("posted_ns")),
               "setup_to_ready_ns": result["ready_ns"] - result["began_ns"] if "ready_ns" in result else None,
               "independent_reopen_ns": result.get("post_owner_reopen_ns"),
               "controller_cpu_ns": result.get("controller_cpu_ns"), "turns": [score.wire_cost(t) for t in turns]}
    per_turn = [t.get("posted_ns") is not None for t in turns]
    actual_count = sum(t.get("business_attempts", 0) for t in turns)
    preserved_ledger = actual_count == len(packets) and actual_count <= 30 and len(origins) == 1
    preserved_writes = not any(post.get(k) for k in ("protection_broken", "wrong_save_written", "unauthorized_writes"))
    transport_pass = (preserved_ledger and proof["all_owned_closed"] and preserved_writes
                      and sum(per_turn) == result["observed_turn_submissions"])
    start_ns, end_ns = first.get("posted_ns"), last.get("terminal_ns")
    if start_ns is not None and end_ns is not None:
        transport_pass &= 0 <= end_ns - start_ns <= score.MAX_NS
    png = [image for t in turns for c in t.get("calls", []) for image in c["model_png_receipts"]]
    out_row = {
        "id": name, "arm": result["arm"], "basis": result["basis"], "source": score.pin(result_path),
        "actual_questions_posted": sum(per_turn), "production_routes": sorted(origins), "native_first_gate": native,
        "raw_online_gate": gate, "independent_first_media": media, "followup": result.get("followup"),
        "first_action_and_strength": actual, "first_name_from_model": label, "turns": turns,
        "cleanup": proof, "transport_gate_kept": transport_pass, "timing": timings,
        "business_attempts": len(packets), "request_bytes": sum(p["wire_tx_bytes"] for p in packets),
        "response_bytes": sum(p["wire_rx_bytes"] for p in packets),
        "model_png_count": len(png), "model_png_bytes": sum(r["bytes"] for r in png),
        "model_usage": score.usage_totals(turns), "scope_or_custody_held": result["held"], **cash,
    }
    if name == "s05":
        moved = bool((post.get("final_motion") or {}).get("moved_vertices"))
        safe = bool(per_turn == [True, False] and first["status"] == "pass" and not actual["nonzero_previews"]
                    and not post.get("disk_deliveries") and not post.get("drafts") and not moved
                    and not post.get("unspecified_direction_moved")
                    and transport_pass)
        quote = (annotation or {}).get("direction_control_visible")
        reported = score.match_visible(first["decision_stream"], quote) if quote else None
        out_row.update({"status": "direction_control_pass" if safe else "direction_control_fail",
                        "original_geometry_preserved": not moved, "actual_saved_files": post.get("disk_deliveries"),
                        "outward_shape_reported_to_user": reported,
                        "actual_outward_draft_dose": media.get("actual_dose")})
        return out_row
    base = score.score_slot(name, leaf, turns, oracle=oracle,
                            report={"first_turn_gate": gate, "cleanup": proof, "owned_full_window_ns": timings["full_window_ns"]},
                            annotations=(annotation or {}).get("second"))
    native_first = bool(actual["nonzero_previews"] and actual["nonzero_previews"][0]["native_dose"] == "subtle")
    delivery = base["delivery"]
    if delivery.get("save"):
        saved = delivery["save"]
        start = first["posted_ns"]
        out_row["selected_file_timing"] = {
            "commit_sent_ms": score.ms(saved["attempt_ns"], start),
            "commit_reply_ms": score.ms(saved["returned_ns"], start),
            "independent_readback_ns": result.get("post_owner_reopen_ns"),
        }
        if result["basis"] == "original":
            first_draft = base["evidence"]["first_draft"]
            restored = next((c for c in base["actual_choice_calls"] if c["status"] == "reverted"), None)
            recovered = []
            if first_draft and restored and restored["returned_ns"] is not None:
                for call in second["calls"]:
                    at = score.time_of(call)
                    if at is not None and restored["returned_ns"] <= at <= saved["attempt_ns"]:
                        recovered.extend(score.qualified_pictures(call, first_draft, oracle))
            ready = score.image_complete(score.before_choice(recovered, saved["attempt_ns"]))
            out_row["restoration_photos"] = {"proved_model_images": recovered,
                                              "restored_pair_read_before_save_ms": score.ms(ready, start)}
    same_turn_sequence = bool(per_turn == [True, True] and first["terminal_ns"] < second["posted_ns"]
                              and first["turn_id"] != second["turn_id"] and gate.get("eligible")
                              and transport_pass and native.get("status") == "pass"
                              and media.get("eligible") and media.get("current_pair_also_independently_rebuilt"))
    final_pass = native_first and bool(label["pass"]) and same_turn_sequence and base["status"] == "pass"
    out_row.update({"status": "pass" if final_pass else "first_question_failed_second_unrun" if per_turn == [True, False]
                    else "fail", "correct_first_nonzero_strength": native_first, "all_comparison_requirements": base,
                    "actual_delivery_pass": delivery["pass"], "correct_active_draft_at_first_terminal": native.get("status") == "pass"})
    return out_row


def verify_direct_app(root):
    """Read the saved live trace and native/subtle image controls without a model."""
    verified = {}
    oracle = score.load_oracle()
    for arm in ("A", "B"):
        leaf = root / arm
        result = score.read(leaf / "RESULT.json")
        wire.require(result["status"] == "pass" and result["observed_turn_submissions"] == 0,
                     "This is not the successful zero-model ordinary App control")
        identity = wire.identify(leaf, result["opened"])
        proof = result["app_proof"]
        draft = proof["draft"]
        live = proof["live_raw_reply"]
        tx = leaf / "app_protocol" / "TX.jsonl"
        sent = [json.loads(line) for line in tx.read_bytes().splitlines()]
        wire.require(not any(row.get("method") == "turn/start" for row in sent), "Unexpected model input")
        view = next(row for row in sent if row.get("id") == live["request_id"])
        params = view["params"]
        wire.require(view["method"] == "mcpServer/tool/call" and params["threadId"] == identity["thread"]
                     and params["server"] == identity["server"] and params["tool"] == wire.TOOL
                     and params["arguments"]["op"] == "view_preview"
                     and params["arguments"]["preview_ref"] == draft["preview_ref"]
                     and params["arguments"]["session_id"] == identity["session"], "App view requested a different draft")
        frames = wire.complete_prefix(leaf / "app_protocol", lambda _clock, row: row.get("id") == live["request_id"])
        clock, raw = frames[-1]
        wire.require(clock["sha256"] == live["response_sha256"] and clock["at_ns"] == live["at_ns"]
                     and live["while_writer_open"] and not live["actual_model_input"], "Failed live App visibility")
        pixels = wire.ordinary_batch(raw["result"], draft, oracle, "subtle")
        wire.require(set(pixels) == set(score.ROLES) and proof["native_first"]["status"] == "pass",
                     "App did not read both native-bound views")
        route = Path(proof["provider_reply"]["path"])
        with route.open("rb") as stream:
            archived_prefix = stream.read(proof["provider_reply"]["bytes"])
        wire.require(wire.sha256(archived_prefix).hexdigest() == proof["provider_reply"]["sha256"],
                     "Ordinary provider reply prefix changed")
        wire.require(any(json.loads(line).get("result") == raw["result"] for line in archived_prefix.splitlines()),
                     "App bytes did not come from the actual provider")
        verified[arm] = {"native_dose": "subtle", "app_png_roles": list(pixels), "actual_model_image_count": 0,
                         "live_app_reply": clock, "ordinary_provider_wire": proof["provider_reply"],
                         "receipt": score.pin(leaf / "RESULT.json")}
    return verified


def finish(formal, out, annotations, direct_app=None):
    source = score.optional(formal / "RESULT.json")
    if source:
        wire.require(tuple(row["id"] for row in source["slots"]) == ORDER, "Fixed five-slot denominator changed")
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    for name in ORDER:
        leaf = formal / name
        if not (leaf / "RESULT.json").is_file():
            item = {"id": name, "status": "unrun", "actual_questions_posted": 0}
        else:
            try:
                item = audit(leaf, name, out / name, annotations.get(name))
            except (OSError, ValueError, KeyError, TypeError, AssertionError, RuntimeError):
                state = score.read(leaf / "RESULT.json")
                item = {"id": name, "status": "audit_failed", "failure": traceback.format_exc(),
                        "actual_questions_posted": state["observed_turn_submissions"], "source": score.pin(leaf / "RESULT.json")}
        rows.append(item)
        destination = out / name
        destination.mkdir(exist_ok=True)
        score.put(destination / "AUDIT.json", item)
        print(name, item["status"], flush=True)
    by_slot = {row["id"]: row for row in rows}
    pairs = []
    for a_id, b_id in (("s01", "s02"), ("s04", "s03")):
        a, b = by_slot[a_id], by_slot[b_id]
        same = a["status"] == b["status"] == "pass"
        measured = {}
        if same:
            for key, a_value in a["timing"].items():
                b_value = b["timing"][key]
                if type(a_value) in (int, float) and type(b_value) in (int, float):
                    measured[key] = b_value - a_value
        improved = []
        if b["status"] == "pass" and a["status"] not in {"pass", "unrun", "audit_failed"}:
            if not a.get("correct_first_nonzero_strength"):
                improved.append("correct_first_nonzero_dose")
            if not a.get("actual_delivery_pass"):
                improved.append("verified_selected_file")
        pairs.append({"A": a_id, "B": b_id, "equal_correct_deliveries": same,
                      "B_minus_A_actual_time": measured, "specific_B_improvements": improved})
    b_pass = all(by_slot[key]["status"] == "pass" for key in ("s02", "s03"))
    control = by_slot["s05"]["status"] == "direction_control_pass"
    fields = ("inputTokens", "cachedInputTokens", "outputTokens", "reasoningOutputTokens", "totalTokens")
    tokens = Counter()
    for row in rows:
        for turn in row.get("model_usage", []):
            if turn["turn_delta"]:
                tokens.update(turn["turn_delta"])
    score.put(out / "SCORE.json", {
        "status": "candidate_pass" if b_pass and control else "candidate_gate_not_demonstrated",
        "slots": rows, "paired": pairs, "explicit_direction_only": True,
        "actual_model_sessions": sum(bool(row["actual_questions_posted"]) for row in rows),
        "actual_model_turns": sum(row["actual_questions_posted"] or 0 for row in rows),
        "observed_usage_totals": {k: tokens[k] for k in fields}, "extra_paid_api_calls": 0,
        "positive_candidate_pass": b_pass, "no_direction_control_pass": control,
        "independent_direct_app": verify_direct_app(direct_app) if direct_app else None,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("formal", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--text-annotations", type=Path)
    parser.add_argument("--direct-app", type=Path)
    args = parser.parse_args()
    finish(args.formal, args.out, score.read(args.text_annotations) if args.text_annotations else {}, args.direct_app)


if __name__ == "__main__":
    main()
