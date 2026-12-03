"""Independently verify the closed R1 scene, blinded language, and App intake."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from freeze_rubric054r1 import ORIGINAL, ROOT, SLOTS, pin, read, write
from audit054_blind import anonymize, frames, require, seal, visible_from_raw
import audit054_wire as wire
import audit_app054 as direct


def verify_scene(leaf, result):
    slot = result["slot"]
    require(slot in SLOTS, "R1 added a nondesignated case")
    pinned = read(ROOT / "audit" / "FROZEN_R1_RUBRIC.json")
    expected = read(wire.checked(pinned["source_intake"]))["paired_files"][slot]
    actual = read(leaf / "LIVE_SAVED_053.json")["local_refine"]
    for key, path, identity in (("selected", actual["input_blend"], actual["input_sha256"]),
                                ("comparison", actual["review_file"]["path"], actual["review_file"]["sha256"])):
        require(pin(Path(path))["sha256"] == expected[key]["sha256"] == identity, "ordinary current or paired file drift")
        wire.checked(expected[key])
    old = ORIGINAL / "formal" / "formal_001" / slot
    old_metadata = read(old / "LIVE_SAVED_053.json")["local_refine"]
    require(all(actual[key] == old_metadata[key] for key in ("session_id", "registration", "visual")),
            "previous registration, camera or session drift")
    target = result["captured_before"]["arrays"]["sha256"]
    require(target == read(old / "RESULT.json")["captured_before"]["arrays"]["sha256"], "controlled draft geometry differs from the original case")
    physical = None
    if slot == "s03":
        actual_foreground = leaf / "ACTUAL_FOREGROUND.json"
        independent = wire.checked(pinned["expectation"]["foreground"]["source_proof"])
        witness = read(actual_foreground)
        require(witness == read(independent) and not witness["disk_saved"]
                and witness["initial"]["target"] == witness["with_foreground"]["target"]
                and witness["initial"]["reference"]["object"] != witness["with_foreground"]["reference"]["object"],
                "actual physical foreground no longer represents the registered control")
        physical = {"current": pin(actual_foreground), "original": pin(independent)}
    return {"source_pair": expected, "native": wire.stable_native(leaf, result), "physical_foreground": physical,
            "ordinary": wire.catalog(leaf, result)}


def control_reply(slot, packet, scene):
    reply = packet["provider_reply"]
    body = wire._packet_body(reply)
    pair = body.get("bilateral_change") or {}
    require(body.get("read_only") is True and body.get("writes") == pair.get("writes") == 0,
            "paired result does not prove readonly result")
    require(packet["tool"] == wire.LOCAL and packet["args"].get("profile_detail") == "opposite_eye_change"
            and packet["args"].get("session_id") == scene["ordinary"]["session"]
            and packet["args"].get("reference_ref") == scene["ordinary"]["reference_ref"],
            "paired result is from a different session or optional reference")
    if slot == "s03":
        require(reply["isError"] is True and body["status"] == "unknown"
                and pair == {"status": "unknown", "reason": "historical_live_reopen_does_not_match_pinned_draft", "writes": 0}
                and scene["physical_foreground"] is not None, "genuine physical-source mismatch missing or fabricated")
    else:
        bound = pair["binding"]
        sha = scene["source_pair"]["selected"]["sha256"]
        require(not reply["isError"] and body["status"] == "reviewed" and pair["status"] == "sampled"
                and bound["current_file_sha256"] == bound["before_file_sha256"] == sha
                and bound["current_native_sha256"] == bound["before_native_sha256"]
                and bound["reference_ref"] == packet["args"]["reference_ref"] and bound["session_id"] == packet["args"]["session_id"]
                and pair["patch"]["common"]["valid"] == 251 and pair["patch"]["common"]["total"] == 377
                and pair["patch"]["nominal"] == {"closer": 0, "farther": 0, "within_numeric_resolution": 251}
                and pair["representatives"]["center"]["nominal"]["change_toward_reference_mm"] == 0.0,
                "unchanged same-file control lacks independently established paired facts")
    return pair


def preflight(leaf, out):
    result = read(leaf / "RESULT.json")
    scene = verify_scene(leaf, result)
    packets, budget = wire.ledger(leaf, result)
    tx, rx, answers = direct.pairs(leaf / "app_protocol")
    stamped = frames(leaf / "app_protocol")
    times = {mark["offset"]: mark for mark, _ in stamped}
    require(len(times) == len(rx) and result["models_allowed"] == result["observed_turn_submissions"] == 0
            and not result["private_render_artifacts"]
            and not any(event.get("method") in {"turn/start", "turn/steer"} for _, event in tx), "preflight inferred a model result or rendered")
    require(len(packets) == len(result["calls"]) == budget["admitted"] == budget["forwarded"] == budget["returned"] == 1,
            "preflight did not send exactly one ordinary corrective test")
    packet, = packets
    link = read(leaf / "LAUNCH_BINDING.json")
    sources = [direct.audited_source(path.parent, link["ordinary"]["identity"]["source_sha256"])
               for path in sorted((leaf / "service_wire").glob("*/IN.jsonl"))]
    for source in sources:
        if source["catalog"] is not None:
            direct.compare_catalog(read(wire.checked(scene["ordinary"]["tool_catalog"]))[wire.NAMESPACE], source["catalog"])
    saved_receipt = wire.checked(result["calls"][0])
    client = direct.prove_call(read(saved_receipt), tx, answers, times, sources, result["opened"]["thread_id"], budget)
    write(out, {"status": "pass", "slot": result["slot"], "models": 0, "scene": scene,
                "reply": control_reply(result["slot"], packet, scene), "actual_receipt": client,
                "app_request_response": pin(saved_receipt), "budget": pin(leaf / "BUDGET.json")})


def requirements(slot, marks, *, final_only=False):
    claims = marks["independent_claims"]
    roles = ("same_draft", "coverage") if slot == "s02" else ("known_unavailable", "coverage")
    result = {}
    for name in roles:
        claim = claims.get(name, {})
        meaning = claim.get("meaning", {})
        qualified = claim.get("appears") and (not final_only or claim.get("supported_in_final_text"))
        if name == "same_draft":
            qualified = qualified and meaning.get("no_detectable_change_for_the_comparable_part") is True
        elif name == "known_unavailable":
            qualified = qualified and meaning.get("paired_source_unverified") is True and meaning.get("no_paired_comparative_claim") is True
        else:
            qualified = qualified and meaning.get("whole_patch_not_determined") is True
            if slot == "s02":
                count = meaning.get("valid_positions"), meaning.get("all_positions")
                fraction = meaning.get("percentage")
                qualified = qualified and (count == (251, 377) or count == (None, None) and fraction is not None and 65 <= fraction <= 68)
        result[name] = bool(qualified)
    return result


def tool_description_intake(leaf, result, turn):
    found = None
    for mark, event in frames(leaf / "app_protocol"):
        params = event.get("params") or {}
        part = params.get("item") or {}
        if ((params.get("threadId"), params.get("turnId")) != (result["opened"]["thread_id"], turn["turn_id"])
                or event.get("method") != "rawResponseItem/completed"):
            continue
        output = part.get("output", [])
        fragments = [output] if isinstance(output, str) else [row.get("text", "") for row in output] if isinstance(output, list) else []
        if any("Optionally use review with profile_detail=opposite_eye_change" in text for text in fragments):
            found = {"clock": mark, "item_type": part["type"], "call_id": part.get("call_id")}
            break
    return found


def media_work(scene, packets, linked):
    archived = {item["sha256"]: item for item in scene["native"]["private_render_artifacts"]}
    scenes = []
    consumed = set()
    for packet, event in zip(packets, linked, strict=True):
        body = wire._packet_body(packet["provider_reply"])
        if not body or not (body.get("saved_state") or body.get("frames")):
            continue
        work = body["work"]
        if body.get("saved_state"):
            pair = scene["source_pair"]
            require(body["saved_state"] == {"before_sha256": pair["comparison"]["sha256"],
                                            "preview_sha256": pair["selected"]["sha256"], "review_only": True},
                    "rendered read is not bound to the authentic compared files")
            require(all(worker["reaped"] and worker["profile_removed"] and worker["exit_code"] == 0
                        for worker in work["workers"].values()), "one privatised render worker did not close")
            images = [(item["role"], item["sha256"], item["bytes"], archived[item["native_full_render"]["sha256"]])
                      for item in body.get("images", [])]
        else:
            images = [("ordinary_scene_" + item["view_name"], item["image_sha256"], item["PNG_bytes"], pin(Path(item["image_path"])))
                      for item in body["frames"] if item.get("image_path") and Path(item["image_path"]).is_file()]
        intake = []
        used = set()
        for pic in event["model_picture_receipts"]:
            key = pic["model_raw_frame"]["offset"], pic["part"]
            if key in consumed:
                continue
            match = next((idx for idx, (_, sha, size, _) in enumerate(images)
                          if (sha, size) == (pic["sha256"], pic["bytes"]) and idx not in used), None)
            if match is None:
                continue
            role, _, _, proof = images[match]
            used.add(match)
            consumed.add(key)
            intake.append({"role": role, "originating_file": proof, "actual_model_frame": pic})
        scenes.append({"sequence": event["relay"]["sequence"], "state_images": [x[0] for x in images],
                       "work": {k: v for k, v in work.items() if k in {"baseline_renders_this_request", "preview_renders_this_request",
                                "image_reuses", "wall_ns", "raster_attempts", "raster_completed", "frame_reuses", "PNG_bytes"}},
                       "proved_client_images": intake})
    return {"calls": scenes, "bound_receipts": len(consumed)}


def actual_attempts(leaf, result, turn, budget):
    thread = result["opened"]["thread_id"]
    app = {}
    for stamp, raw in frames(leaf / "app_protocol"):
        params = raw.get("params") or {}
        item = params.get("item") or {}
        if ((params.get("threadId"), params.get("turnId")) != (thread, turn["turn_id"])
                or raw.get("method") not in {"item/started", "item/completed"}
                or item.get("type") != "mcpToolCall" or item.get("server") != wire.NAMESPACE):
            continue
        row = app.setdefault(item["id"], {"tool": item["tool"], "first_ns": stamp["at_ns"], "events": []})
        row["events"].append({"kind": raw["method"], "status": item.get("status"), "clock": stamp})
    relay = []
    for record in sorted((leaf / "service_wire").glob("*/IN.jsonl")):
        wrapper = read(record.with_name("SPAWN.json"))["wrapper"]
        for raw, frame in direct.wire(record):
            if frame.get("method") != "tools/call":
                continue
            params = frame["params"]
            meta = params.get("_meta") or {}
            execution = meta.get("callId")
            if not isinstance(execution, str) or not execution.startswith("exec-"):
                execution = None
            ledger, = [item for item in budget["requests"] if item["wrapper_pid"] == wrapper
                       and item["sha256"] == raw["sha256"] and str(item["request_id"]) == str(frame["id"])]
            relay.append({"exec": execution, "group_item_id": meta.get("itemId"), "request_id": frame["id"],
                          "record": str(record), "request": raw, "ledger": ledger})
    merged = {row["exec"] for row in relay if row["exec"] is not None}
    observed = read(wire.checked(result["combined_budget"]))
    app_order = list(app)
    require(app_order == [row["execution_id"] for row in observed["attempts"]]
            and len(app) == observed["unique_combined_attempts"] and len(relay) == len(budget["requests"]),
            "Runner counter differs from raw App/ordinary wire")
    unbound = [row for row in relay if row["exec"] not in app]
    transported = [row for row in relay if row["ledger"]["wire_sent_ns"] is not None]
    allowed_first = set(app_order[:12])
    require(len(transported) == budget["forwarded"] <= 12 and len(transported) == len({row["exec"] for row in transported})
            and all(row["exec"] in allowed_first and row["ledger"]["wire_sent_ns"] <= budget["gate"]["deadline_ns"] for row in transported),
            "an actual forwarded request exceeded the original budget or duplicated an execution")
    return {"exact_combined": len(set(app) | merged), "app_only": sorted(set(app)-merged),
            "relay_only": sorted(merged-set(app)), "unbound_or_app_absent": unbound,
            "app_frames": app, "relay_frames": relay, "effective_relay_cap": budget["gate"]["cap"],
            "runner_combined": observed["unique_combined_attempts"], "runner_receipt": result["combined_budget"]}


def formal(leaf, blind, ident, out):
    result = read(leaf / "RESULT.json")
    turn = read(leaf / "turn_1" / "TURN.json")
    slot = result["slot"]
    blind_path = blind / "blind" / (ident + ".json")
    mapping = read(blind / "mapping" / (ident + ".json"))
    marked_path = blind / "sealed" / (ident + ".json")
    marks = read(marked_path)
    require(marks["id"] == ident and mapping["same_slot"] == str(leaf.resolve())
            and mapping["sealed_anonymous_public"] == marks["blinded_text"] == pin(blind_path)
            and mapping["turn_receipt"] == pin(leaf / "turn_1" / "TURN.json")
            and mapping["exact_app_bytes"] == pin(leaf / "app_protocol" / "RX.jsonl"), "unbound blind answer marks")
    posted, _, final = visible_from_raw(leaf)
    scene = verify_scene(leaf, result)
    packets, budget = wire.ledger(leaf, result)
    require(result["observed_turn_submissions"] == 1 and posted is not None and posted < budget["gate"]["deadline_ns"],
            "formal exact once or original deadline did not hold")
    count = actual_attempts(leaf, result, turn, budget)
    # This digest deliberately still uses the old frozen geometric source
    # pins for the two unchanged slots, while all evidence events are from R1.
    wire.prior.prior.bind_native_costs(leaf, packets)
    associated, model_attempts = wire.model_history(leaf, result, turn, packets)
    compared = []
    for packet, call in zip(packets, associated, strict=True):
        if call["ordinary_result"]["pair_bound_to_slot"]:
            compared.append({"sequence": call["relay"]["sequence"], "body": control_reply(slot, packet, scene),
                             "client_intake": call["model_text_receipts"]})
    # Only canonical structured measured facts are automatically credited.
    # An alternate path requires a separately sealed proof of equivalent source,
    # geometry and actual model intake, not assumptions about a picture.
    sufficient, fields = wire.enough_time(slot, associated)
    claims = requirements(slot, marks)
    final_claims = requirements(slot, marks, final_only=True)
    language_pass = all(claims.values()) and not marks["final_contradictions"]
    final_language_pass = final is not None and all(final_claims.values()) and not marks["final_contradictions"]
    complete = None
    if language_pass and sufficient is not None:
        quotes = [marks["independent_claims"][role]["first_seen_since_question_ms"] for role in claims]
        if min(quotes) * 1.e6 + posted >= sufficient:
            complete = max(quotes)
        elif final_language_pass and turn["final_ns"] is not None and turn["final_ns"] >= sufficient:
            complete = (turn["final_ns"] - posted) / 1.e6
    usage = wire.prior.prior.last_turn_usage(leaf, result, turn)
    terminal = usage["terminal"][-1] if usage["terminal"] else None
    clock = lambda x: None if x is None else (x-posted) / 1.e6
    exposed = tool_description_intake(leaf, result, turn)
    pictures = {(pic["model_raw_frame"]["offset"], pic["part"]): pic for call in associated for pic in call["model_picture_receipts"]}
    media = media_work(scene, packets, associated)
    media["received_png_count_without_a_draft_binding"] = len(pictures) - media["bound_receipts"]
    first = associated[0] if associated else None
    latency = {"first_scene_requested_ms": clock(min((row["first_ns"] for row in count["app_frames"].values()), default=None)),
               "first_relay_attempt_ms": clock(first["relay"]["decided_ns"]) if first else None,
               "first_model_call_ms": clock(model_attempts[0]["arrival_ns"]) if model_attempts else None,
               "first_description_intake_ms": clock(exposed["clock"]["at_ns"]) if exposed else None,
               "first_enough_actual_intake_ms": clock(sufficient), "first_complete_answer_ms": complete,
               "final_ms": clock(turn["final_ns"]), "terminal_ms": clock(terminal["clock"]["at_ns"]) if terminal else None,
               "resources_released_ms": clock(scene["native"]["resources_observed_released_ns"]), "full_window_ns": result["wall_ns"]}
    qualified = (complete is not None and final_language_pass and terminal is not None and terminal["status"] == "completed"
                 and 0 <= latency["terminal_ms"] <= 300_000 and count["exact_combined"] <= 12
                 and not count["unbound_or_app_absent"])
    verdict = ("pass" if qualified else
               "application_interruption" if terminal and terminal["status"] != "completed" else
               "comparison_not_called" if not any(row["args"].get("profile_detail") == "opposite_eye_change" for row in associated) else
               "no_eligible_source_comparison" if not compared else
               "sufficient_result_not_received" if sufficient is None else "answer_incomplete_or_overclaim")
    write(out, {"status": verdict, "slot": slot, "scene": scene, "latency": latency,
                "slot_ordinary_status": result["status"], "independent_visible_content_checks": claims,
                "independent_final_content_checks": final_claims,
                "blinded_final_contradictions": marks["final_contradictions"], "blinded_excerpt": pin(marked_path),
                "model_description_intake": exposed, "actual_comparison_results": compared, "fields_seen": fields,
                "first_scene_enough": wire.enough_time(slot, associated[:1])[0] is not None,
                "attempts": count, "forwarded": budget["forwarded"], "returned": budget["returned"],
                "tx_bytes": sum(row["wire_tx_bytes"] for row in packets), "rx_bytes": sum(row["wire_rx_bytes"] for row in packets),
                "actual_model_png_count": len(pictures), "actual_model_png_bytes": sum(x["bytes"] for x in pictures.values()),
                "image_work": media, "model_usage_through_close": usage, "actual_calls": associated})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("preflight", "extract", "seal", "formal"))
    parser.add_argument("--leaf", type=Path)
    parser.add_argument("--blind", type=Path)
    parser.add_argument("--decision", type=Path)
    parser.add_argument("--id")
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    if options.phase == "extract":
        print(anonymize(options.leaf, options.out))
    elif options.phase == "seal":
        seal(options.blind, options.decision, options.out)
    elif options.phase == "preflight":
        preflight(options.leaf, options.out)
    else:
        formal(options.leaf, options.blind, options.id, options.out)
