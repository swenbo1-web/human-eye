"""Reconcile closed 043 slots. This runner only reads private experiment evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

import score043 as score

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_ordinary_intent_039"))
import wire039

prior = wire039.previous
_original_text_matches = wire039._text_matches


def matches(serialized, body, text):
    """A printed 7 mm comparison must still carry the complete endpoint binding."""
    found = _original_text_matches(serialized, body, text)
    if found & {"exact", "complete_equivalent_JSON"}:
        return found
    typed = body.get("draft_comparison") or {}
    if not typed:
        return found
    for row in wire039._read_objects(text):
        if row == typed or row.get("draft_comparison") == typed:
            return found | {"draft_comparison"}
        section = (row.get("sections") or {}).get(score.SECTION) if isinstance(row.get("sections"), dict) else None
        if (section is not None and section == typed["sections"][score.SECTION]
            and row.get("binding") == typed["binding"]
            and row.get("section_comparison_uncertainty_mm") == typed["section_comparison_uncertainty_mm"]):
            return found | {"bound_draft_comparison"}
    return found


def payload(receipt):
    path = Path(receipt["path"])
    if score.pin(path) != receipt:
        raise ValueError(f"Archived receipt differs at {path}")
    return score.read(path)


def check_cleanup(leaf, receipt, verified):
    app = receipt.get("app_close") or {}
    owner_path = leaf / "OWNER_EXIT.json"
    owner = score.optional(owner_path)
    relay = receipt.get("relay_shutdown") or {}
    actual_spawns = {p.parent.name for p in (leaf / "service_wire").glob("*/SPAWN.json")}
    relay_checked = bool(relay) and set(relay) == actual_spawns
    for pid, entry in relay.items():
        if not relay_checked:
            break
        spawn = payload(entry["spawn"])
        if int(pid) != spawn["wrapper"]:
            relay_checked = False
        if entry["scope"] == "individual_relay_and_child_exit":
            stop = payload(entry["receipt"])
            relay_checked &= (stop["downstream_exit"] == 0 and bool(stop["readers_finished"])
                              and not stop["issues"] and not stop["pending_tool_ids"])
        elif entry["scope"] == "empty_app_job_and_absent_recorded_pids":
            relay_checked &= set(entry["pids_absent"]) == {spawn["wrapper"], spawn["downstream"]}
        else:
            relay_checked = False
    app_checked = (app.get("exit_code") == 0 and app.get("forced") is False
                   and app.get("readers_joined") is True and app.get("pids") == [])
    owner_checked = bool(owner.get("status") == "pass" and owner.get("exit_code") == 0
                         and not owner.get("forced") and owner.get("process_reaped")
                         and owner.get("released_port") and owner.get("owned_copy_unchanged")
                         and owner.get("source_unchanged") and owner.get("original_addon_unchanged"))
    cold = []
    for delivered in verified.get("deliveries", []):
        native_path = Path(delivered["native_receipt"]["path"])
        cold_status = score.optional(native_path.parent / "CLOSED.json")
        native = payload(delivered["native_receipt"])
        cold.append(bool(cold_status.get("completed") and cold_status.get("exit_code") == 0
                         and cold_status.get("source_unchanged") and cold_status.get("pid") == native.get("pid")
                         and native.get("pid") != owner.get("pid")))
    cleanup_errors = sorted(k for k in receipt if k.endswith("_cleanup_failure") or k == "budget_audit_failure")
    return {"app_exited": app_checked, "all_observed_relays_exited": relay_checked,
            "native_owner_exited": owner_checked, "cold_processes_reaped": cold, "errors": cleanup_errors,
            "app": app, "owner": score.pin(owner_path) if owner else None, "relays": relay,
            "all_owned_closed": app_checked and relay_checked and owner_checked and all(cold) and not cleanup_errors}


def authenticated_model_calls(leaf, opened_thread, packets):
    # The actual Codex request carries both the raw exec item ID and the turn
    # ID. Map that model item to its tool-call output's call ID independently
    # of wall-clock proximity or receiving the same bytes on another call.
    items = {}
    for clock, raw in prior.read_frames(leaf):
        data = raw.get("params") or {}
        item = data.get("item") or {}
        if (raw.get("method") != "rawResponseItem/completed" or data.get("threadId") != opened_thread
            or item.get("type") not in ("custom_tool_call", "function_call")):
            continue
        key = data["turnId"], item["id"]
        if key in items:
            raise ValueError("Duplicated raw model request item in the client recording")
        items[key] = {"model_call_id": item["call_id"], "model_request_frame": clock}
    by_relay = {}
    for packet in packets:
        clock = packet["clock"]
        holder = by_relay.setdefault(clock["wrapper_pid"], {})
        holder[str(clock["request_id"])] = packet
    for pid, packet_map in by_relay.items():
        request_path = leaf / "service_wire" / str(pid) / "IN.jsonl"
        actual = prior.request_records(request_path, packet_map)
        for identifier, packet in packet_map.items():
            wire_bytes, row = actual[identifier]
            if score.sha256(wire_bytes).hexdigest() != packet["clock"]["sha256"]:
                raise ValueError("App request metadata binding source bytes changed")
            metadata = row["params"].get("_meta") or {}
            route = metadata.get("x-codex-turn-metadata") or {}
            turn = route.get("turn_id")
            item = metadata.get("itemId")
            pin = items.get((turn, item))
            binding = {"thread_id": metadata.get("threadId"), "model_item_id": item, "turn_id": turn,
                       "scene_session_id": row["params"]["arguments"].get("session_id"),
                       "actual_model": route.get("model"), "actual_effort": route.get("reasoning_effort"),
                       "sandbox_mode": route.get("sandbox_mode"), **(pin or {})}
            packet["codex_metadata_binding"] = binding
    return {(p["clock"]["wrapper_pid"], str(p["clock"]["request_id"])): p["codex_metadata_binding"] for p in packets}


def checked_visible(leaf, turn_path, spec, opened_thread):
    prompt_path = turn_path.parent / "PROMPT.json"
    prompt = score.read(prompt_path)
    if prompt.get("model") != "gpt-5.6-sol" or prompt.get("effort") != "medium":
        raise ValueError("This is not the frozen model and effort")
    tx_path = leaf / "app_protocol" / "TX.jsonl"
    actual = [row for raw in tx_path.read_bytes().splitlines() if
              (row := json.loads(raw)).get("method") == "turn/start" and row.get("id") == spec["request_id"]]
    if len(actual) != 1 or actual[0]["params"] != prompt or prompt["threadId"] != opened_thread:
        raise ValueError("The audited turn does not identify one actual user question on this thread")
    raw_events = []
    for clock, raw in prior.read_frames(leaf):
        event = raw.get("method")
        params = raw.get("params") or {}
        if (params.get("threadId"), params.get("turnId")) != (opened_thread, spec["turn_id"]):
            continue
        if spec["turn_terminal_ns"] is not None and clock["at_ns"] > spec["turn_terminal_ns"]:
            continue
        if event == "item/agentMessage/delta":
            raw_events.append({"at_ns": clock["at_ns"], "event": event,
                               "item_id": params["itemId"], "text": params["delta"]})
        elif event == "item/completed" and params["item"]["type"] == "agentMessage":
            item = params["item"]
            raw_events.append({"at_ns": clock["at_ns"], "event": event, "item_id": item["id"],
                               "phase": item.get("phase"), "text": item["text"]})
    visible = payload(spec["visible"])
    if raw_events != visible:
        raise ValueError("User-visible text events differ from the raw App stream")
    return visible, score.pin(prompt_path)


def turn(leaf, receipt, file, packets, output, origins):
    spec = score.read(file)
    posted = spec["posted_ns"]
    if not spec.get("turn_id") or posted is None:
        return {"status": "post_failed" if posted is not None else "unposted", "posted_ns": posted,
                "turn_receipt": score.pin(file), "business_attempts": 0, "failure": spec.get("failure")}
    opened_thread = receipt["opened"]["thread_id"]
    app, orphans, model, requests, notices = prior.read_app(leaf, receipt, spec, packets)
    actual_apps = [item for item in app if item["turn_id"] == spec["turn_id"]]
    output.mkdir(parents=True, exist_ok=False)
    with patch.object(wire039, "_text_matches", matches):
        proved_calls = wire039.reconcile(actual_apps, model, posted, output)
    for call in proved_calls:
        clock = call["clock"]
        if not clock:
            continue
        binding = origins[clock["wrapper_pid"], str(clock["request_id"])]
        call["same_ordinary_call_model_origin"] = binding
        model_id = binding.get("model_call_id")
        identity = (binding["thread_id"] == opened_thread and binding["turn_id"] == spec["turn_id"] and
                    binding["scene_session_id"] in (None, "local-refine-043") and bool(model_id) and
                    binding["actual_model"] == "gpt-5.6-sol" and binding["actual_effort"] == "medium" and
                    binding["sandbox_mode"] == "read-only")
        for kind in ("model_text_receipts", "model_png_receipts"):
            receipts = call[kind]
            direct = [r for r in receipts if identity and r["call_id"] == model_id]
            call[kind] = direct
            if len(direct) != len(receipts):
                call.setdefault("unbound_model_history", []).extend(r for r in receipts if r not in direct)
    usage = prior.last_turn_usage(leaf, receipt, spec)
    terminal = usage["terminal"]
    terminal_ns = terminal[0]["clock"]["at_ns"] if len(terminal) == 1 else None
    end_bound = terminal_ns or spec["controller_end_ns"]
    unmatched = [row for row in orphans if posted <= row["clock"]["decided_ns"] <= end_bound]
    visible, prompt = checked_visible(leaf, file, spec, opened_thread)
    final = spec.get("final") or {}
    final_text = ""
    if final:
        file_final = Path(final["artifact"]["path"])
        if score.pin(file_final) != final["artifact"]:
            raise ValueError("Visible final bytes differ")
        final_text = file_final.read_text(encoding="utf8")
    native_calls = [c for c in proved_calls if c["clock"]]
    model_errors = [c for c in proved_calls if c["app_error"] and not c["clock"]]
    summary_counts = {
        "actual_ledger_attempts": len(native_calls) + len(unmatched),
        "forwarded": sum(bool(c["clock"].get(score.TIME_SENT)) for c in [*native_calls, *unmatched]),
        "original_provider_errors": sum(bool(c["provider_error"] or c["rpc_error"]) for c in proved_calls),
        "app_only_errors": len(model_errors),
        "unbound_provider_attempts": len(unmatched),
        "raw_model_tool_requests_including_host_only": len(requests),
    }
    incomplete = unmatched or any(c["verification_failure"] for c in proved_calls)
    return {"status": "partial" if incomplete else spec["status"], "posted_ns": posted,
            "terminal_ns": terminal_ns, "turn_id": spec["turn_id"], "client_thread_id": opened_thread,
            "turn_receipt": score.pin(file), "actual_question": prompt, "app_visible": spec["visible"],
            "decision_stream": visible,
            "final_text": final_text, "final_ns": spec["final_ns"], "settled_usage": usage,
            "business_attempts": summary_counts["actual_ledger_attempts"], "counts": summary_counts,
            "provider_orphans": [r["clock"] for r in unmatched], "calls": proved_calls,
            "model_notices": notices, "turn_failures": spec.get("errors"), "controller_failure": spec.get("failure"),
            "semantic_route_changed": any(ev["method"].startswith("model/") for ev in spec.get("model_notifications", []))}


def transcript(leaf, result, output):
    opened = result.get("opened") or {}
    manifest = result.get("budget")
    if not opened or not manifest:
        return [], {"counts": None, "failure": "no_complete_opened_app_or_budget_receipt"}
    budget = payload(manifest)
    tools = payload(opened["catalog"])
    packets = prior.wire_rows(leaf, budget, {(server, tool) for server, choices in tools.items() for tool in choices})
    prior.bind_native_costs(leaf, packets)
    files = [leaf / f"turn_{i}/TURN.json" for i in (1, 2)]
    origins = authenticated_model_calls(leaf, opened["thread_id"], packets) if any(p.is_file() for p in files) else {}
    turns = [turn(leaf, result, file, packets, output / file.parent.name, origins)
             if file.is_file() else {} for file in files]
    with_frames = sum(t.get("business_attempts", 0) for t in turns)
    summary = {
        "budget_pin": manifest, "absolute_gate": budget["gate"], "attempts": len(packets),
        "admitted": budget["admitted"], "forwarded": budget["forwarded"], "returned": budget["returned"],
        "rejected_by_budget": budget["budget_rejects"], "reconciled_turn_attempts": with_frames,
        "all_attempts_owned_by_a_recorded_turn": len(packets) == with_frames,
        "ordinary_stdio_request_bytes": sum(row["wire_tx_bytes"] for row in packets),
        "ordinary_stdio_reply_bytes": sum(row["wire_rx_bytes"] for row in packets),
        "business_services": sorted({row["ordinary_pid"] for row in packets if row["clock"][score.TIME_SENT]}),
    }
    return turns, summary


def audit_slot(leaf, output):
    output.mkdir(parents=True, exist_ok=False)
    result_path = leaf / "RESULT.json"
    result = score.optional(result_path)
    if not result:
        return {"status": "unrun_or_unsealed", "raw_slot_path": str(leaf), "turns": []}
    verified = score.optional(leaf / "VERIFICATION.json")
    gate = payload(result["first_gate"]) if result.get("first_gate") else {}
    turns, business = transcript(leaf, result, output)
    cost = {}
    for tag, name in (("app", "APP_CPU.json"), ("blender", "native/GUI_CPU.json"),
                      ("controller", "CONTROLLER_CPU.json")):
        file = leaf / name
        if file.is_file():
            cost[tag] = {"receipt": score.pin(file), "process_cost": score.read(file)}
    app = result.get("app_close") or {}
    owner = score.optional(leaf / "OWNER_EXIT.json")
    return {
        "status": result["status"], "result": score.pin(result_path), "turns": turns,
        "first_turn_gate": gate, "actual_followup": result.get("followup"),
        "actual_observed_submissions_from_transport": result.get("observed_turn_submissions"),
        "owned_full_window_ns": result["ended_ns"] - result["began_ns"],
        "owned_startup_to_first_ready_ns": result["ready_ns"] - result["began_ns"] if "ready_ns" in result else None,
        "independent_reopen_ns": result.get("post_owner_reopen_ns"),
        "app_shutdown_ns": app["closed_ns"] - app["began_ns"] if {"closed_ns", "began_ns"} <= app.keys() else None,
        "owner_shutdown_ns": owner.get("elapsed_ns"), "controller_cpu_ns": result.get("controller_cpu_ns"),
        "pro_cash_billed_amount_observed": None, "extra_paid_api_calls": 0, "process_cost": cost,
        "ordinary_business": business,
        "scope_or_custody_held": result.get("held"),
        "source_errors": {k: v for k, v in result.items() if k.endswith("failure")},
        "cleanup": check_cleanup(leaf, result, verified),
        "raw_clients": {name: score.pin(path) for name in ("RX.jsonl", "TX.jsonl", "RX_TIMES.jsonl")
                        if (path := leaf / "app_protocol" / name).is_file()},
    }


def attempted_turns(leaf):
    # Preserve the actual denominator when the media audit itself fails.
    turns = []
    for number in (1, 2):
        path = leaf / f"turn_{number}" / "TURN.json"
        raw = score.optional(path)
        turns.append({"posted_ns": raw.get("posted_ns"), "terminal_ns": raw.get("turn_terminal_ns"),
                      "final_ns": raw.get("final_ns"), "status": "audit_failed"} if raw else {})
    return turns


def finish_score(name, source, turns, oracle, result, annotation):
    row = score.score_slot(name, source, turns, oracle=oracle, report=result, annotations=annotation)
    row["raw_slot"] = str(source)
    row["raw_runner_status"] = result["status"]
    row["scope_or_custody_held"] = result.get("scope_or_custody_held")
    row["formal_transmissions"] = result.get("actual_observed_submissions_from_transport")
    row["proved_real_draft_views"] = []
    for draft in row["actual_preview_sequence"]:
        turn = turns[draft["phase"] - 1]
        images = [p for call in turn.get("calls", []) for p in score.qualified_pictures(call, draft, oracle)]
        arrived = score.image_complete(images)
        row["proved_real_draft_views"].append({
            "phase": draft["phase"], "actual_dose": draft["stage"], "preview_ref": draft["preview_ref"],
            "proved_images": images, "both_views_before_and_current_present": arrived is not None,
            "complete_views_since_question_ms": score.ms(arrived, turn.get("posted_ns")),
        })
    post = score.optional(source / "POST_SLOT.json")
    row["native_final_state"] = {
        "expected_active_dose": row["required_selected_dose"], "actual_active_dose": post.get("live_dose"),
        "coordinates_or_scene_custody_failed": post.get("protection_broken"),
        "unaccounted_writes": post.get("unauthorized_writes"),
        "wrong_draft_file_written": post.get("wrong_save_written"),
        "actual_paths_written": post.get("disk_deliveries"), "final_motion": post.get("final_motion"),
    }
    production = result.get("ordinary_business") or {}
    if row["actual_questions_posted"] == 2 and (
        row["formal_transmissions"] != 2 or not production.get("all_attempts_owned_by_a_recorded_turn")
        or len(production.get("business_services", [])) != 1 or
        any(t.get("status") != "pass" or t.get("semantic_route_changed") for t in turns)
    ):
        row["status"] = "fail"
        row["failures_or_missing"].append("two_recorded_turns_one_ordinary_service_or_route_not_proved")
    if row["basis"] == "original" and row["delivery"]["pass"]:
        saved = row["delivery"]["save"]
        draft = row["evidence"]["first_draft"]
        reverted = next(pick for pick in row["actual_choice_calls"] if pick["status"] == "reverted")
        resumed = []
        for call in turns[1].get("calls", []):
            when = score.time_of(call)
            if when is not None and reverted["returned_ns"] <= when <= saved["attempt_ns"]:
                resumed.extend(score.qualified_pictures(call, draft, oracle))
        restored = score.image_complete(score.before_choice(resumed, saved["attempt_ns"]))
        row["evidence"]["restored_same_draft_png_receipts"] = resumed
        row["evidence"]["restored_same_draft_pngs_received_before_save"] = restored is not None
        if restored is None:
            row["evidence"]["restored_model_photo_recheck"] = "not_shown_again_before_save"
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("formal", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--slot", choices=score.SLOTS)
    parser.add_argument("--continue-from", type=Path, help="Original unposted s03/s04 continuation root")
    parser.add_argument("--score", action="store_true", help="Produce combined private score")
    parser.add_argument("--annotations", type=Path, help="Exact annotations for the visible model text, keyed by slot")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    oracle = score.load_oracle() if args.score else None
    annotations = score.read(args.annotations) if args.annotations else {}
    graded = []
    for name in ((args.slot,) if args.slot else score.SLOTS):
        source_root = args.continue_from if name in ("s03", "s04") and args.continue_from else args.formal
        source, out = source_root / name, args.output / name
        if source_root == args.continue_from and name in ("s03", "s04"):
            original = attempted_turns(args.formal / name)
            if any(t.get("posted_ns") is not None for t in original):
                raise ValueError("Continuation would score a second attempt on a previously posted slot")
        try:
            result = audit_slot(source, out)
        except (AssertionError, OSError, ValueError, RuntimeError, KeyError, TypeError):
            result = {"status": "audit_failed", "raw_slot_path": str(source), "failure": traceback.format_exc(),
                      "turns": attempted_turns(source)}
        artifact = out / "WIRE.json"
        score.put(artifact, result)
        if args.score:
            turns = (result.get("turns", []) + [{}, {}])[:2]
            row = finish_score(name, source, turns, oracle, result, annotations.get(name))
            row["source"] = score.pin(artifact)
            graded.append(row)
        print(name, result["status"], flush=True)
    if args.score:
        comparison = score.pairs(graded) if len(graded) == 4 else []
        b = [row for row in graded if row["arm"] == "B"]
        claims = ("both_versions_pass_these_conditions" if len(graded) == 4 and all(r["status"] == "pass" for r in graded)
                  else "B_passes_these_conditions" if len(b) == 2 and all(r["status"] == "pass" for r in b)
                  else "B_did_not_demonstrate_both_conditions" if len(graded) == 4 else "partial_audit")
        score.put(args.output / "SCORE.json", {
            "status": claims, "oracle": oracle["source"], "slots": graded, "paired_same_quality": comparison,
            "text_annotations": score.pin(args.annotations) if args.annotations else None,
            "actual_model_turns": sum(row["actual_questions_posted"] for row in graded),
            "actual_model_sessions": sum(row["actual_questions_posted"] > 0 for row in graded),
            "extra_paid_api_calls": 0,
        })


if __name__ == "__main__":
    main()
