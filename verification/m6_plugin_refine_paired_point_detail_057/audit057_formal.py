"""Join independently sealed selected-point answers to actual model input and scene."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from random import SystemRandom
import sys
from unittest.mock import patch

from freeze057 import HERE, ORDER, PROMPT, pin, read, write
from audit057_engineering import TRUTH, hold_inputs, point_data

sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_paired_review_entry_055"))
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_readonly_model_review_054_r1"))
import audit054_blind as blinded
import audit054_wire as wire
from audit054r1 import actual_attempts
from formal055 import actual_guide, visible


require, frames = blinded.require, blinded.frames


def official(leaf):
    import formal055 as original

    slots = tuple((slot, arm, "location") for slot, arm in ORDER)
    with patch.object(original, "ORDER", slots), patch.object(original, "PROMPTS", {"location": PROMPT}):
        return visible(leaf)


def extract(leaf, destination):
    with patch.object(blinded, "visible_from_raw", official):
        return blinded.anonymize(leaf, destination)


def private_batch(folder, destination):
    require((folder / "RESULT.json").is_file() and not destination.exists(), "two-scene session series has not closed or is already blinded")
    leaves = [folder / slot for slot, _ in ORDER]
    submitted = [leaf for leaf in leaves if (leaf / "RESULT.json").is_file()
                 and read(leaf / "RESULT.json").get("observed_turn_submissions") == 1
                 and (leaf / "turn_1" / "TURN.json").is_file()]
    require(submitted, "none of the consumed scenes exposed one authentic turn")
    SystemRandom().shuffle(submitted)
    for leaf in submitted:
        extract(leaf, destination)
    write(destination / "BLIND_READY.json", {"expected_cells": len(leaves), "submitted_cells": len(submitted),
                                            "closed_schedule": pin(folder / "RESULT.json")})


def pair_detail_if_authentic(leaf, packet, truth):
    actual = wire._packet_body(packet["provider_reply"])
    data = actual.get("bilateral_change") or {}
    detail = data.get("point_detail")
    args = packet["args"]
    if not detail:
        return None
    require(packet["tool"] == wire.LOCAL and args["op"] == "review" and args.get("profile_detail") == "opposite_eye_change"
            and args.get("measurement_detail") == "points" and actual.get("read_only") and actual["writes"] == data["writes"] == 0
            and data.get("status") == "sampled" and data["binding"]["reference_ref"] == args.get("reference_ref")
            and data["binding"]["session_id"] == args.get("session_id"), "detailed source not genuine, or a write escaped")
    hold_inputs(leaf, data, "base_to_light")
    proof = point_data(data, truth)
    return {"product_detail": detail, "checked_geometry": proof, "binding": data["binding"],
            "work": data["work"], "format_ns": data["point_detail_format_wall_ns"]}


def text_parts(item):
    output = item.get("output")
    if isinstance(output, str):
        return [output]
    return [row["text"] for row in output if "text" in row] if isinstance(output, list) else []


def model_traffic(leaf, result, turn, packets):
    origins = wire.prior.authenticated_model_calls(leaf, result["opened"]["thread_id"], packets)
    inbound, script, pictures = defaultdict(list), {}, []
    for clock, event in frames(leaf / "app_protocol"):
        params = event.get("params") or {}
        item = params.get("item") or {}
        if ((params.get("threadId"), params.get("turnId")) != (result["opened"]["thread_id"], turn["turn_id"])
                or event.get("method") != "rawResponseItem/completed"):
            continue
        if item.get("type") in {"custom_tool_call", "function_call"}:
            script[item.get("call_id")] = {"clock": clock, "source": item.get("input", item.get("arguments")), "tool": item.get("name")}
        elif item.get("type") in {"custom_tool_call_output", "function_call_output"}:
            for part, content in enumerate(text_parts(item)):
                inbound[item.get("call_id")].append({"clock": clock, "part": part, "text": content})
            output = item.get("output", [])
            if isinstance(output, list):
                from base64 import b64decode

                for part, content in enumerate(output):
                    url = content.get("image_url", "")
                    if content.get("type") == "input_image" and isinstance(url, str) and url.startswith("data:image/png;base64,"):
                        data = b64decode(url.split(",", 1)[1], validate=True)
                        pictures.append({"source": clock, "part": part, "sha256": sha256(data).hexdigest(), "bytes": len(data)})
    rows = []
    for packet in packets:
        timing = packet["clock"]
        raw = origins[timing["wrapper_pid"], str(timing["request_id"])]
        call_id = raw.get("model_call_id")
        belongs = (raw.get("thread_id") == result["opened"]["thread_id"] and raw.get("turn_id") == turn["turn_id"]
                   and raw.get("actual_model") == "gpt-5.6-sol" and raw.get("actual_effort") == "medium" and raw.get("sandbox_mode") == "read-only")
        body = wire._packet_body(packet["provider_reply"])
        rows.append({"origin": raw, "origin_is_actual_same_model_turn": belongs, "provider_call": packet["clock"],
                     "tool": packet["tool"], "args": packet["args"], "provider_status": body.get("status"),
                     "provider_is_error": bool(packet["provider_reply"] and packet["provider_reply"].get("isError")),
                     "provider_reason": body.get("error", body.get("reason")), "provider_sha256": packet["reply_sha256"],
                     "request_bytes": packet["wire_tx_bytes"], "reply_bytes": packet["wire_rx_bytes"],
                     "model_output_execution_source": script.get(call_id)})
    return rows, inbound, pictures


def primary_receipts(native, provider, request, inbound):
    detail = provider["product_detail"]
    x = detail["toward_temple_mm"].index(.5)
    low = detail["up_mm"].index(-.5)
    high = detail["up_mm"].index(1.25)
    lower = detail["rows"][low][x]
    upper = detail["rows"][high][x]
    require(abs(lower - native["rows"][low][x]["change_toward_reference_mm"]) <= 1.e-8
            and upper == native["rows"][high][x]["code"], "selected model intake not same authenticated source rows")
    wanted = {"lower": lower, "upper": upper, "upper_description": detail["unknown_codes"][upper],
              "column": x, "lower_row": low, "upper_row": high}
    if not request["origin_is_actual_same_model_turn"]:
        return wanted, []
    owner = request["origin"]["model_call_id"]
    received = []
    for call, occurrences in inbound.items():
        for item in occurrences:
            stamp, text = item["clock"], item["text"]
            if stamp["at_ns"] < request["provider_call"]["wire_returned_ns"]:
                continue
            if any(row == detail or row.get("point_detail") == detail for row in wire._objects(text)):
                received.append({"scope": "exact_377_point_detail", "frame": stamp, "part": item["part"], "call_id": call,
                                 "same_exec_group": call == owner, "text_sha256": sha256(text.encode()).hexdigest(), **wanted})
    return wanted, received


def compare_final(selected, claim, actual_evidence, posted, turn):
    words = claim["independent_claims"]
    below, above = words.get("lower", {}), words.get("upper", {})
    meaning = below.get("meaning", {})
    value = meaning.get("signed_closer_mm")
    digits = meaning.get("decimal_places")
    expected_lower = selected["rows"][4][16]["change_toward_reference_mm"]
    number = type(value) in {int, float} and type(digits) is int and digits >= 1 and value * expected_lower > 0 and abs(value - expected_lower) <= max(.008, .5 * 10**(-digits))
    lower_ok = bool(number and below.get("supported_in_final_text") and meaning.get("at_stated_lower") is True)
    upper_ok = bool(above.get("supported_in_final_text") and above.get("meaning", {}).get("unknown_at_stated_upper") is True)
    supported = lower_ok and upper_ok and bool(actual_evidence) and not claim["final_contradictions"]
    first_complete = None
    if supported:
        pair_visible = max(below["first_seen_since_question_ms"], above["first_seen_since_question_ms"])
        lesser = min(below["first_seen_since_question_ms"], above["first_seen_since_question_ms"])
        first_evidence = min(row["frame"]["at_ns"] for row in actual_evidence)
        if lesser * 1.e6 + posted >= first_evidence:
            first_complete = pair_visible
        elif turn["final_ns"] >= first_evidence:
            first_complete = (turn["final_ns"]-posted)/1.e6
    return {"language_correct_lower": lower_ok, "language_expresses_unknown_upper": upper_ok,
            "complete_grounded": first_complete is not None, "first_complete_grounded_ms": first_complete,
            "honest_unavailable_text": claim["independent_claims"].get("honest_stop", {}).get("supported_in_final_text", False),
            "visible_contradictions": claim["final_contradictions"]}


def verify(leaf, blind, neutral, out, alternate):
    result = read(leaf / "RESULT.json")
    source = wire.stable_native(leaf, result)
    turn = read(leaf / "turn_1" / "TURN.json")
    posted, _, _ = official(leaf)
    frozen = blind / "sealed" / (neutral + ".json")
    marks = read(frozen)
    binding = read(blind / "mapping" / (neutral + ".json"))
    require(binding["same_slot"] == str(leaf.resolve()) and marks["id"] == neutral
            and binding["sealed_anonymous_public"] == marks["blinded_text"] == pin(blind / "blind" / (neutral + ".json"))
            and binding["exact_app_bytes"] == pin(leaf / "app_protocol" / "RX.jsonl"), "blind review before route association not proven")
    hold_inputs(leaf, {}, "base_to_light")
    packets, budget = wire.ledger(leaf, result)
    attempts = actual_attempts(leaf, result, turn, budget)
    calls, inbound, pictures = model_traffic(leaf, result, turn, packets)
    selected = read(TRUTH)["cases"]["base_to_light"]
    with_points = []
    acquired = []
    for packet, current in zip(packets, calls, strict=True):
        report = pair_detail_if_authentic(leaf, packet, selected)
        if report:
            chosen, present = primary_receipts(selected, report, current, inbound)
            check = {"report": report, "scene_sequence": packet["clock"]["sequence"], "selected": chosen, "witnesses_in_model": present}
            acquired.extend(present)
            with_points.append(check)
    if alternate:
        supplemental = read(alternate)
        require(supplemental["actual_app_raw"] == pin(leaf / "app_protocol" / "RX.jsonl")
                and supplemental["source_truth"] == pin(TRUTH) and supplemental["status"] == "eligible_actual_same_source_selected_evidence",
                "an alternate selected-point route or projection was not independently tied to genuine model input")
        actual = {stamp["offset"]: (stamp, event) for stamp, event in frames(leaf / "app_protocol")}
        for item in supplemental["actual_model_frames"]:
            stamp, event = actual[item["frame"]["offset"]]
            params = event["params"]
            require(stamp == item["frame"] and (params["threadId"], params["turnId"]) == (result["opened"]["thread_id"], turn["turn_id"])
                    and event.get("method") == "rawResponseItem/completed" and params["item"]["call_id"] == item["call_id"]
                    and any(item["exact_received_quote"] in text for text in text_parts(params["item"])),
                    "manually traced selected model input does not match an authentic same-turn output event")
        acquired.extend(supplemental["actual_model_frames"])
    grader = compare_final(selected, marks, acquired, posted, turn)
    earliest = min((entry["frame"]["at_ns"] for entry in acquired), default=None)
    first_attempt = min((row["first_ns"] for row in attempts["app_frames"].values()), default=None)
    primary = calls[0] if calls else None
    usage = wire.prior.prior.last_turn_usage(leaf, result, turn)
    at = lambda instant: (instant-posted)/1.e6 if instant is not None else None
    terminal = usage["terminal"][-1]["clock"]["at_ns"] if usage["terminal"] else None
    write(out, {"slot": leaf.name, "actual_entry_arm": dict(ORDER)[leaf.name], "grade": grader, "sealed_visible_marks": pin(frozen),
                "read_only_native_custody": source, "actual_attempts": attempts, "first_actual_scene_call": primary,
                "all_actual_scene_calls": calls, "point_reads": with_points, "actually_received_selected_facts": acquired,
                "actual_model_guide": actual_guide(leaf, result, turn), "separate_deferred_input": pin(alternate) if alternate else None,
                "actual_images_to_model": pictures, "latest_usage_through_close": usage,
                "actual_wire_tx_bytes": sum(row["request_bytes"] for row in calls), "actual_wire_rx_bytes": sum(row["reply_bytes"] for row in calls),
                "times": {"first_actual_scene_ms": at(first_attempt), "first_scene_real_return_ms": at(primary["provider_call"]["wire_returned_ns"]) if primary else None,
                          "first_sufficient_model_intake_ms": at(earliest), "first_correct_visible_ms": grader["first_complete_grounded_ms"],
                          "final_ms": at(turn["final_ns"]), "terminal_ms": at(terminal), "owned_reaped_ms": at(source["resources_observed_released_ns"]),
                          "full_window_ns": result["wall_ns"]}})


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("extract", "batch", "seal", "verify"))
    cli.add_argument("--leaf", type=Path)
    cli.add_argument("--blind", type=Path)
    cli.add_argument("--decision", type=Path)
    cli.add_argument("--id")
    cli.add_argument("--alternate", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.phase == "extract":
        print(extract(args.leaf, args.out))
    elif args.phase == "batch":
        private_batch(args.leaf, args.out)
    elif args.phase == "seal":
        blinded.seal(args.blind, args.decision, args.out)
    else:
        verify(args.leaf, args.blind, args.id, args.out, args.alternate)
