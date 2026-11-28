"""Independently reconcile the sealed R2 model and ordinary observation chain."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import re
from statistics import median

HERE = Path(__file__).resolve().parent
PRIOR_AUDIT = HERE.parents[1] / "m6_r3_nearest_answer_002_r1" / "audit" / "recompute.py"
loader = importlib.util.spec_from_file_location("_frozen_r1_audit", PRIOR_AUDIT)
prior = importlib.util.module_from_spec(loader)
loader.loader.exec_module(prior)

R1 = prior.R1
R2 = R1.with_name(R1.name.removesuffix("-R1") + "-R2")
OBSERVE = prior.OBSERVE
DENIED = "MCP tool call requires approval, but approval policy is never"
INVALID = re.compile(r"invalid (?:tool )?(?:params|parameters|arguments)|additional propert|"
                     r"unknown (?:field|parameter)|unexpected (?:field|argument)|"
                     r"unrecognized (?:field|key)|missing (?:required |field)|"
                     r"validation (?:failed|error)|input schema|query accepts only|query requires|invalid object selector", re.IGNORECASE)
PINS = {
    prior.OLD / "RAW_INVENTORY.json": "14b5032d48eb2f9d2b821e7b6f5362ca0e0935fcac1eeb1e8bd9983111cb4d15",
    prior.OLD / "STUDY_PLAN.json": prior.STUDY_SHA,
    R1 / "RAW_INVENTORY.json": "2ac7e05ff1c50f4fd94b0334a16a49c7858d0ae9b6a08428d62ac4337a8ff088",
    R1 / "audit" / "FINAL_RECOMPUTE.json": "bbc52cda611ec83b977121a458e150aa90eab2d2dd5bf9f27ff23df3a89bae45",
    R1 / "fixture" / "FREEZE.json": "312b408892ffdb4ffd4a547c1fab2b4a4d0d62d364feddf541be479b9fc31db8",
}

require, read, pin, checked = prior.require, prior.read, prior.pin, prior.checked


def compare_history_refs(recomputed, inventories):
    # Check newly hashed sources and raw replies against the historical seals.
    # Root-relative paths stay portable across the unchanged workspace junction.
    seen = set()
    pending = [recomputed]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            if {"path", "bytes", "sha256"}.issubset(value):
                path = Path(value["path"]).resolve()
                for root, inv in inventories.items():
                    if path.is_relative_to(root):
                        key = path.relative_to(root).as_posix()
                        require(inv.get(key) == {k: value[k] for k in ("bytes", "sha256")},
                                f"recomputed reference disagrees with historical inventory: {path}")
                        seen.add(str(path))
                        break
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
    return len(seen)


def verify_history():
    inputs = []
    for path, expected in PINS.items():
        ref = pin(path)
        require(ref["sha256"] == expected, f"frozen input changed: {path}")
        inputs.append(ref)
    rerun = prior.run()
    historical = read(R1 / "audit" / "FINAL_RECOMPUTE.json")
    for field in ("old_002_totals", "preflight_totals", "accumulated_totals"):
        require(rerun[field] == historical[field], f"historical recomputation disagrees: {field}")
    roots = {path.resolve(): read(path / "RAW_INVENTORY.json")["files"] for path in (prior.OLD, R1)}
    return rerun, inputs, compare_history_refs(rerun, roots)


def mcp_items(folder, thread_id, turn_id):
    by_id = {}
    rx = folder / "app_protocol" / "RX.jsonl"
    for number, packet in enumerate(prior.lines(rx), 1):
        params = packet.get("params") or {}
        item = params.get("item") or {}
        event = packet.get("method")
        if (event not in {"item/started", "item/completed"} or params.get("threadId") != thread_id
                or params.get("turnId") != turn_id or item.get("type") != "mcpToolCall"):
            continue
        prior_item = by_id.get(item["id"], {})
        key = "app_RX_completed_line" if event == "item/completed" else "app_RX_started_line"
        require(key not in prior_item, "duplicate app MCP item event")
        by_id[item["id"]] = {**prior_item, key: number, "item_id": item["id"],
                             "server": item.get("server"), "tool": item.get("tool"),
                             "arguments": item.get("arguments"), "status": item.get("status"),
                             "error_message": (item.get("error") or {}).get("message"),
                             "result_present": item.get("result") is not None,
                             "duration_ms": item.get("durationMs")}
    return list(by_id.values())


def packet_errors(packet):
    errors = []
    if isinstance(packet.get("error"), dict):
        errors.append(packet["error"].get("message") or str(packet["error"].get("code")))
    body = packet.get("result")
    if isinstance(body, dict) and body.get("isError"):
        errors.extend(row.get("text", "") for row in body.get("content", []) if row.get("type") == "text")
    return errors


def fresh_or_cached(body, work):
    state = body.get("status")
    if body.get("result_kind") == "surface_nearest":
        measured = (
            state == "complete" and body.get("distance_m") is not None
            and bool(body.get("nearest_objects")) and bool(body.get("best_known_evidence"))
            and all(v.get("witness_status") == "measured" for v in body["best_known_evidence"])
        )
    else:
        surface = body.get("facts", {}).get("surface_proximity") or {}
        measured = (surface.get("status") == "measured" and surface.get("witness_status") == "measured"
                    and (surface.get("value") or {}).get("distance_m") is not None)
    if not measured:
        return "none"
    if work.get("surface_pair_cache_hit") is True or work.get("result_cache_hit") is True:
        return "lawful_cache_attested"
    if (work.get("kernel_calls") or 0) > 0 or (work.get("surface_pair_count") or 0) > 0:
        return "fresh_measurement_attested"
    return "measured_reply_solver_vs_cache_unverified"


def classify_call(call):
    folder = checked(call["wire"]).parent
    membership = {}
    for tag, filename in (("relay_tx", "RELAY_TX.bin"), ("relay_rx", "RELAY_RX.bin"),
                          ("ordinary_tx", "ORDINARY_TX.bin"), ("ordinary_rx", "ORDINARY_RX.bin"),
                          ("native_tx", "BLENDER_TX.bin"), ("native_rx", "BLENDER_RX.bin")):
        path = folder / filename
        membership[tag] = pin(path) if path.is_file() else None
    ordinary_packet = prior.read_packet(folder / "ORDINARY_RX.bin")
    errors = packet_errors(ordinary_packet) + packet_errors(prior.read_packet(folder / "RELAY_RX.bin"))
    body = prior.response_body(ordinary_packet) or {}
    trace = call["trace"] or {}
    work = trace.get("actual_work", {})
    arguments = call["model_requested_arguments"]
    queried = arguments.get("query") if isinstance(arguments, dict) else None
    requested_mode = queried.get("mode") if isinstance(queried, dict) else None
    parameter_error = (ordinary_packet.get("error") or {}).get("code") == -32602 or any(
        INVALID.search(message) is not None for message in errors)
    result = {
        "tool": call["name"], "allowed_name": call["allowed_name"],
        "arguments": call["model_requested_arguments"], "session_link": call["relay_process_folder"],
        "request_id": call["request_id"], "relay_reached": membership["relay_tx"] is not None,
        "ordinary_reached": membership["ordinary_tx"] is not None,
        "ordinary_reply_received": bool(ordinary_packet),
        "native_reached": membership["native_tx"] is not None,
        "native_read_success": prior.read_packet(folder / "BLENDER_RX.bin").get("status") == "success",
        "wire": membership,
        "returned_before_final": call["returned_before_final"],
        "relay_failed": call["relay_failed"], "wire_error": call["reply_returned_error"],
        "parameter_rejection_confirmed": bool(parameter_error),
        "wire_error_text": errors, "ordinary_bound_to_current_identity": call["bound_ordinary_observation"],
        "measurement": fresh_or_cached(body, work) if call["bound_ordinary_observation"] else "none",
        "solver_wrapper_elapsed_ns": trace.get("solver_wrapper_elapsed_ns"),
        "host_capture_elapsed_ns": trace.get("host_capture_elapsed_ns"),
        "ordinary_pid": trace.get("pid"), "trace_id": trace.get("trace_id"), "work": work,
        "binding": body.get("binding"), "requested_mode": requested_mode,
    }
    if result["measurement"] != "none":
        result["measured_ordinary_geo_reply"] = membership["ordinary_rx"]
    return result


def view_unchanged(slot):
    paths = slot["real_native_snapshots"]
    if len(paths) != 2:
        return None
    a, b = [read(checked(ref)) for ref in paths]
    return all(a[key] == b[key] for key in ("pid", "frame", "subframe", "scale", "geometry", "scene"))


def exact_grants(folder, required_value):
    rx = prior.lines(folder / "app_protocol" / "RX.jsonl")
    tx = prior.lines(folder / "app_protocol" / "TX.jsonl")
    ids = {row.get("id") for row in tx if row.get("method") == "config/read"}
    echoed = [row["result"]["config"] for row in rx if row.get("id") in ids and "result" in row]
    if not echoed:
        return {"observed": False, "scope_exact": None}
    cfg = echoed[-1]
    scene = cfg["mcp_servers"]["current_scene"]
    values = {name: row.get("approval_mode") for name, row in (scene.get("tools") or {}).items()}
    others = [name for name, row in cfg["mcp_servers"].items() if name != "current_scene" and row.get("enabled")]
    require_values = all(value == required_value for value in values.values()) if required_value else None
    exact = (set(scene["enabled_tools"]) == prior.TOOLS and set(values) == prior.TOOLS
             and scene.get("default_tools_approval_mode") in (None, "auto") and not others and cfg["approval_policy"] == "never" and cfg["sandbox_mode"] == "read-only"
             and cfg["features"]["code_mode_host"] is True and cfg["features"]["code_mode"] is False
             and require_values is not False)
    return {"observed": True, "scope_exact": exact, "other_enabled_servers": others,
            "tool_approval_mode_echo": values, "enabled_tools": scene["enabled_tools"],
            "approval_policy": cfg["approval_policy"], "sandbox_mode": cfg["sandbox_mode"]}


def audit_turn(folder, thread_id, turn):
    items = mcp_items(folder, thread_id, turn["turn_id"])
    approval = [item for item in items if item["error_message"] == DENIED]
    app_invalid = [item for item in items if item["error_message"]
                   and INVALID.search(item["error_message"]) is not None]
    calls = [classify_call(call) for call in turn["tool_calls"]]
    all_measured = [row for row in calls if row["measurement"] != "none" and row["returned_before_final"]]
    return {
        "turn": turn["turn"], "thread_id": thread_id, "turn_id": turn["turn_id"],
        "app_mcp_items": items, "app_mcp_observed_attempts": len(items),
        "app_mcp_completed_count": sum("app_RX_completed_line" in item for item in items),
        "embedded_presentation_events": turn.get("embedded_tool_notifications"),
        "approval_denials_observed_count": len(approval),
        "gateway_parameter_rejections": len(app_invalid),
        "relayed_parameter_rejections": sum(row["parameter_rejection_confirmed"] for row in calls),
        "relayed_other_task_errors": sum(row["wire_error"] and row["ordinary_reached"]
                                         and not row["parameter_rejection_confirmed"] and not row["relay_failed"]
                                         for row in calls),
        "relay_reaches": sum(row["relay_reached"] for row in calls),
        "ordinary_reaches": sum(row["ordinary_reached"] for row in calls),
        "native_reaches": sum(row["native_reached"] for row in calls),
        "native_read_replies": sum(row["native_read_success"] and row["returned_before_final"] for row in calls),
        "confirmed_measured_replies_before_final": len(all_measured),
        "fresh_measurements": sum(row["measurement"] == "fresh_measurement_attested" for row in all_measured),
        "legal_cache_reads": sum(row["measurement"] == "lawful_cache_attested" for row in all_measured),
        "tools": calls, "answer": turn["final_artifact"],
        "assistant_wait_ns": turn["reply_wait_ns"], "relay_wait_union_ns": turn["relay_wait_interval_union_ns"],
        "remaining_visible_wait_ns": turn["remaining_visible_wait_ns"],
        "thread_cumulative_reported_tokens": turn["thread_cumulative_reported_tokens"],
    }


def paired_continuity(folder, turns, scene_unchanged):
    if len(turns) != 2 or not scene_unchanged:
        return []
    observed = []
    for turn in turns:
        observed.append({(row["session_link"], row["ordinary_pid"]) for row in turn["tools"]
                         if row["measurement"] != "none" and row["returned_before_final"]
                         and row["ordinary_pid"] is not None})
    matches = observed[0].intersection(observed[1])
    if not matches:
        return []
    ready_path = folder / "native" / "READY.json"
    ownership_path = folder / "native" / "OWNERSHIP.json"
    terminal_path = folder / "native" / "TERMINAL_OWNERSHIP.json"
    ready, owner, terminal = [read(path) for path in (ready_path, ownership_path, terminal_path)]
    endpoint = owner["port_ownership"]
    same_gui = (ready["pid"] == endpoint["expected_pid"] == terminal["pid"]
                and ready["host"] == endpoint["host"] == "127.0.0.1"
                and ready["port"] == endpoint["port"] and endpoint["owned_listener"]
                and terminal["process_reaped"] and terminal["source_unchanged"]
                and terminal["owned_copy_unchanged"])
    proof = []
    for link, pid in sorted(matches):
        startup = read(folder / link / "SPAWN.json")
        config_path = checked(startup["config"], folder / link / "service.json")
        private = read(config_path)["blender"]
        if same_gui and private["host"] == endpoint["host"] and private["port"] == endpoint["port"]:
            facts = [row["binding"] for turn in turns for row in turn["tools"]
                     if row["measurement"] != "none" and row["returned_before_final"]
                     and row["ordinary_pid"] == pid and row["session_link"] == link]
            proof.append({"relay_link": link, "ordinary_application_pid": pid,
                          "same_session_backend_config": pin(config_path), "same_Blender_pid": ready["pid"],
                          "same_private_endpoint": {"host": ready["host"], "port": ready["port"]},
                          "original_capture_revisions": [item.get("scene_revision") for item in facts],
                          "original_capture_fingerprints": [item.get("scene_fingerprint") for item in facts],
                          "same_full_geometry_before_after": scene_unchanged,
                          "capture_scope_note": "A one-object directory capture and named-pair task capture have separately scoped fingerprints.",
                          "native_ownership": pin(ownership_path), "native_cleanup": pin(terminal_path)})
    return proof


def stage_chain(stage, approval_mode):
    rows = []
    for cell in stage["slots"]:
        folder = Path(cell["receipt"]["path"]).parent
        turns = [audit_turn(folder, cell["thread_id"], row) for row in cell["turns"]]
        same_scene = view_unchanged(cell)
        retained = paired_continuity(folder, turns, same_scene)
        rows.append({
            "slot": cell["slot"], "core": cell, "turns": turns,
            "geometry_unchanged_from_same_process_snapshots": same_scene,
            "literal_grant_check": exact_grants(folder, approval_mode),
            "same_measured_original_service_scene_two_turns": retained,
        })
    keys = ("app_mcp_observed_attempts", "app_mcp_completed_count", "approval_denials_observed_count", "gateway_parameter_rejections",
            "relayed_parameter_rejections", "relayed_other_task_errors", "relay_reaches", "ordinary_reaches",
            "native_reaches", "native_read_replies",
            "confirmed_measured_replies_before_final", "fresh_measurements", "legal_cache_reads")
    turns = [turn for row in rows for turn in row["turns"]]
    traces = {row["trace_id"]: row for turn in turns for row in turn["tools"] if row["trace_id"]}
    return {
        "by_slot": rows, "unrun": stage["unrun"], "stage_seal": stage["seal"],
        "counts": {key: sum(turn[key] for turn in turns) for key in keys},
        "separate_elapsed_ns": {
            "turn_relay_wall_union_sum": sum(t["relay_wait_union_ns"] for t in turns
                                             if t["relay_wait_union_ns"] is not None),
            "turn_visible_wait_outside_relay_sum": sum(t["remaining_visible_wait_ns"] for t in turns
                                                        if t["remaining_visible_wait_ns"] is not None),
            "ordinary_solver_wrapper_unique_trace_sum": sum(t["solver_wrapper_elapsed_ns"] for t in traces.values()
                                                              if t["solver_wrapper_elapsed_ns"] is not None),
            "ordinary_host_capture_unique_trace_sum": sum(t["host_capture_elapsed_ns"] for t in traces.values()
                                                            if t["host_capture_elapsed_ns"] is not None),
            "terminating_turns_with_wall_measurement": sum(t["assistant_wait_ns"] is not None for t in turns),
            "traces_with_solver_wrapper_clock": sum(t["solver_wrapper_elapsed_ns"] is not None
                                                     for t in traces.values()),
        },
    }


def audit_zero_qualification(folder):
    details, catalogs = [], []
    for name, arm in (("p01", "A"), ("p02", "B")):
        slot = folder / name
        receipt = slot / "RESULT.json"
        if not receipt.is_file():
            continue
        observed = read(receipt)
        events = prior.process_events(slot)
        cells = sorted(slot.glob("scene_link_*"))
        identities = [prior.identity_for_relay(cell, arm) for cell in cells]
        calls, _ = prior.tool_audit(slot, arm)
        catalog = slot / "VISIBLE_CATALOG.json"
        if catalog.is_file():
            catalogs.append(read(catalog))
        details.append({"slot": name, "arm": arm, "receipt": pin(receipt),
                        "literal_grant_check": exact_grants(slot, "approve"),
                        "effective_isolation": prior.isolation_policy(slot, events, True),
                        "known_original_service_identities": [ref for ref in identities if ref],
                        "actual_relay_tools_call_count": len(calls),
                        "catalog": pin(catalog) if catalog.is_file() else None,
                        "cleanup": observed.get("cleanup")})
    return {"slots": details, "two_catalogs_match_exactly": len(catalogs) == 2 and catalogs[0] == catalogs[1]}


def audit_zero_relay(result):
    doc = read(result)
    if doc.get("status") != "pass" or "arms" not in doc:
        return {"positive": False, "status": doc.get("status"), "raw_abort_retained": True}
    _, _, truth, best = prior.exact_fixture_oracle(read(R1 / "fixture" / "FREEZE.json"))
    rows = []
    for arm, entry in doc["arms"].items():
        ref = entry["receipt"]
        cell = read(checked(ref))
        source = read(checked(cell["wire_check"]["identity"]))
        require(source["source_sha256"] == prior.SOURCE[arm] and source["production_mode"] is True,
                "zero-model relay handshake has wrong installed source")
        wire = cell["wire_check"]["wire"]

        def packet(stage, side):
            return read(checked(wire[stage][side]))

        valid = packet("surface_nearest_minimal", "ordinary_rx")
        body = prior.response_body(valid)
        require(body is not None and body["status"] == "complete"
                and body["distance_m"] == float(best)
                and sorted(v["name"] for v in body["nearest_objects"]) == sorted(truth["nearest_all"]),
                "zero-model minimum query disagrees with saved geometry")
        invalid = packet("surface_nearest_extra_focal_id", "ordinary_rx")
        invalid_args = packet("surface_nearest_extra_focal_id", "ordinary_tx")["params"]["arguments"]
        require("focal_id" in invalid_args["query"] and invalid.get("result", {}).get("isError") is True,
                "zero-model malformed request was not rejected by ordinary service")
        for name in ("get_scene_info", "get_object_info"):
            native_request = packet(name, "blender_tx")
            native_reply = packet(name, "blender_rx")
            require(native_request["type"] == name and native_reply["status"] == "success",
                    "zero-model native route absent")
        forbidden = packet("disallowed", "rx")
        require(forbidden.get("result", {}).get("isError") is True
                and not {"ordinary_tx", "blender_tx"}.intersection(wire["disallowed"]),
                "zero-model tool scope allowed an extra call")
        require(cell["model_turns"] == 0 and cell["native_bound_and_unchanged"]
                and cell["relay_close"]["owned_remaining"] == []
                and cell["GUI_close"]["status"] == "pass", "zero-model resources not fully released")
        rows.append({"arm": arm, "result": ref, "state": "pass",
                     "minimal_ordinary_reply": wire["surface_nearest_minimal"]["ordinary_rx"],
                     "extra_nested_field_rejection": wire["surface_nearest_extra_focal_id"]["ordinary_rx"],
                     "readonly_native_tools": ["get_scene_info", "get_object_info"],
                     "disallowed_tool_blocked_before_backend": True,
                     "owned_process_cleanup_observed": True})
    return {"positive": True, "arms": rows}


def seek_zero_steps():
    steps = []
    directories = list((R2 / "runtime").glob("qualification_*"))
    relay = R2 / "relay_check"
    if relay.is_dir():
        directories.extend([relay, *relay.glob("settled_*")])
    for path in sorted(directories):
        result = path / "RESULT.json"
        if not result.is_file():
            continue
        app_tx = sorted(path.rglob("app_protocol/TX.jsonl"))
        require(not any(row.get("method") == "turn/start" for file in app_tx for row in prior.lines(file)),
                "zero-model qualification contains a prompt submission")
        steps.append({"result": pin(result), "confirmed_zero_turns_requested": True,
                      "checked_app_TX": [pin(file) for file in app_tx],
                      "independent_config_checks": audit_zero_qualification(path)
                      if path.name.startswith("qualification_") else None,
                      "independent_relay_checks": audit_zero_relay(result)
                      if path == relay or relay in path.parents else None})
    return steps


def compare_blind_scores(formal, pairs, grade_path, blind_map):
    if grade_path is None:
        return {"status": "ungraded", "technical_validity_only": True}
    require(formal["seal"], "a formal seal is required before reviewing answers")
    grade = read(grade_path)
    if "scores" in grade:
        require(blind_map is not None, "the blind score format requires its private label map")
        labels = read(blind_map)
        formal_record = read(checked(formal["seal"]))
        index = checked(formal_record["blind_index"])
        checked(labels["source_index"], index)
        checked(grade.get("finals", grade.get("input")), Path(labels["finals"]["path"]))
        checked(grade.get("evidence", grade.get("measurement_support")), Path(labels["evidence"]["path"]))
        score_sha = read(prior.OLD / "STUDY_PLAN.json")["evaluator_score_sha256"]
        require(labels["truth_fingerprint"] == score_sha and grade.get("private_score_sha256", score_sha) == score_sha,
                "blinded review used a different answer key")
        mapped = {labels["mapping"][row["blind_label"]]: {
                    "correct": row["fully_correct_and_grounded"], "grounded": row["fully_correct_and_grounded"]
                  } for row in grade["scores"]}
    else:
        checked(grade["formal_seal"], Path(formal["seal"]["path"]))
        mapped = grade["slots"]
    eligible = {row["slot"] for row in formal["slots"]}
    require(set(mapped) == eligible, "grades disagree with the actual formal denominator")
    rows = []
    for pair in pairs:
        quality = all(
            mapped.get(key, {}).get("correct") is True
            and mapped.get(key, {}).get("grounded") is True for key in pair["slots"]
        )
        rows.append({**pair, "two_arms_graded_correct_and_grounded": quality})
    values = [pair["B_relative_saving_before_quality_check"] for pair in rows
              if pair["two_arms_graded_correct_and_grounded"]
              and pair["B_relative_saving_before_quality_check"] is not None]
    med = median(values) if values else None
    faster = sum(x > 0 for x in values)
    return {"status": "graded_against_sealed_slots", "blinded_verdict_receipt": pin(grade_path),
            "pairs": rows, "same_quality_pairs": len(values), "faster_B_at_same_quality_pairs": faster,
            "median_B_saving_at_same_quality": med,
            "confirmed_wait_saving_signal": len(values) == 4 and faster >= 3 and med > 0}


def run(prompt_path, qualification_only, approval_mode, grade_path, blind_map):
    old, refs, checked_known = verify_history()
    steps = seek_zero_steps()
    base = {"historical_inputs": refs, "recomputed_refs_checked_against_old_inventories": checked_known, "ordinary_blender_matrix_reused": True, "zero_model_checks": steps,
            "old_002_totals": old["old_002_totals"], "old_R1_live_preflight_totals": old["preflight_totals"],
            "old_002_and_R1_cumulative": old["accumulated_totals"],
            "old_R1_formal_unrun": old["formal"]["unrun"], "original_answer_score_opened": False}
    if qualification_only:
        return base
    study = read(prior.OLD / "STUDY_PLAN.json")
    plan = study["consumer"]
    fixture = read(R1 / "fixture" / "FREEZE.json")
    public = read(checked(fixture["public_spec"]))
    preflight_seal = R2 / "runtime" / "preflight_001" / "SEALED_ANSWERS.json"
    if prompt_path is None and (R2 / "PREFLIGHT_PROMPT.json").is_file():
        prompt_path = R2 / "PREFLIGHT_PROMPT.json"
    if preflight_seal.is_file():
        require(prompt_path and prompt_path.is_file(), "pass the frozen public R2 preflight prompt")
    prompt = public["prompt"]
    if prompt_path:
        if prompt_path.suffix == ".json":
            frozen_prompt = read(prompt_path)
            require(frozen_prompt["asset"]["sha256"] == fixture["asset"]["sha256"]
                    and frozen_prompt["focal"] == public["focal"], "frozen R2 prompt has a different fixture")
            prompt = frozen_prompt["prompt"]
        else:
            prompt = prompt_path.read_text(encoding="utf-8")
    preflight_specs = [{"neutral_slot": f"p{number:02d}", "arm": arm, "pair": 0,
                        "family": "preflight", "initial_prompt": prompt,
                        "asset_sha256": fixture["asset"]["sha256"]} for number, arm in enumerate("AB", 1)]
    formal_specs = [dict(spec, asset_sha256=study["ordinary"]["families"][spec["family"]]["asset_sha256"])
                    for spec in plan["slots"]]
    prior.R1 = R2
    preflight = prior.stage(R2 / "runtime" / "preflight_001", preflight_specs)
    formal = prior.stage(R2 / "runtime" / "formal_001", formal_specs)
    if formal["slots"]:
        require(len(preflight["slots"]) == 2 and preflight.get("qualification_pass") is True,
                "formal attempts bypassed both-live-arm qualification")
    all_stages = [old["old_002"], old["preflight"], preflight, formal]
    threads = [row["thread_id"] for stage in all_stages for row in stage["slots"] if row["model_requested"]]
    require(len(threads) == len(set(threads)), "model thread was reused across an independent sample")
    before = stage_chain(preflight, approval_mode)
    stage_formal = stage_chain(formal, approval_mode)
    blockers = [row["slot"] for row in before["by_slot"] if any(
        t["approval_denials_observed_count"] for t in row["turns"])]
    if blockers:
        require(before["by_slot"][-1]["slot"] == blockers[0] and not stage_formal["by_slot"],
                "another arm was attempted after an actual app approval blocker")
    inside_formal = [row["slot"] for row in stage_formal["by_slot"] if any(
        t["approval_denials_observed_count"] for t in row["turns"])]
    if inside_formal:
        require(stage_formal["by_slot"][-1]["slot"] == inside_formal[0],
                "another formal slot was attempted after an actual app approval blocker")
    geometry = prior.preflight_check(preflight, fixture)
    pairs = prior.compare_pairs(formal, plan)
    if prompt_path:
        base["frozen_public_R2_prompt"] = pin(prompt_path)
    return {**base, "R2_preflight": before, "R2_formal": stage_formal,
            "independent_R2_preflight_geometry": geometry,
            "R2_preflight_cost": prior.totals([preflight]), "R2_formal_cost": prior.totals([formal]),
            "all_pro_experiment_cumulative_cost": prior.totals(all_stages),
            "R2_pairs_before_answer_quality_check": pairs,
            "R2_answer_quality_gate": compare_blind_scores(formal, pairs, grade_path, blind_map)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--preflight-prompt", type=Path)
    parser.add_argument("--approval-mode", help="Exact supported per-tool approval_mode from the frozen invocation")
    parser.add_argument("--grades", type=Path, help="Optional independent blinded verdicts for sealed formal slots")
    parser.add_argument("--blind-map", type=Path, help="Map retained outside model workdirs by the original blind grader")
    parser.add_argument("--qualification-only", action="store_true")
    args = parser.parse_args()
    result = run(args.preflight_prompt, args.qualification_only, args.approval_mode, args.grades, args.blind_map)
    prior.R1 = R2
    print(json.dumps(prior.save(args.output, result)))

