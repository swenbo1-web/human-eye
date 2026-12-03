"""Reconcile a scored visible 055 outcome to real scene and model receipt clocks."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from random import SystemRandom
import sys

from freeze055 import HERE, ORDER, PAIRS, PROMPTS, ROOT, SOURCE, pin, read, write
from audit054_blind import frames, require, seal
import audit054_wire as wire
from audit055_images import audit_app_media

sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_readonly_model_review_054_r1"))
from audit054r1 import actual_attempts


def visible(leaf):
    turn = read(leaf / "turn_1" / "TURN.json")
    question = read(leaf / "turn_1" / "PROMPT.json")
    slot = leaf.name
    task = next(task for key, _, task in ORDER if key == slot)
    actual = [row for line in (leaf / "app_protocol" / "TX.jsonl").read_bytes().splitlines()
              if (row := json.loads(line)).get("method") == "turn/start"]
    require(len(actual) == 1 and actual[0]["params"] == question
            and question["input"] == [{"type": "text", "text": PROMPTS[task], "text_elements": []}]
            and (question["model"], question["effort"]) == ("gpt-5.6-sol", "medium"), "formal prompt/model or attempt differs")
    public = []
    for clock, event in frames(leaf / "app_protocol"):
        params = event.get("params") or {}
        item = params.get("item") or {}
        if (params.get("threadId"), params.get("turnId")) != (question["threadId"], turn["turn_id"]):
            continue
        if turn["turn_terminal_ns"] is not None and clock["at_ns"] > turn["turn_terminal_ns"]:
            continue
        if event.get("method") == "item/agentMessage/delta":
            public.append({"at_ns": clock["at_ns"], "event": event["method"], "item_id": params["itemId"], "text": params["delta"]})
        elif event.get("method") == "item/completed" and item.get("type") == "agentMessage":
            public.append({"at_ns": clock["at_ns"], "event": event["method"], "item_id": item["id"],
                           "phase": item.get("phase"), "text": item["text"]})
    require(public == read(wire.checked(turn["visible"])), "the declared visible text does not match raw App events")
    final = wire.checked(turn["final"]["artifact"]).read_text("utf-8") if turn.get("final") else None
    require(final is None or any(row["text"] == final and row["at_ns"] == turn["final_ns"] and row.get("phase") == "final_answer"
                                 for row in public), "candidate final unbound to actual user text")
    return turn["posted_ns"], public, final


def blind_extract(leaf, out):
    from unittest.mock import patch
    import audit054_blind

    with patch.object(audit054_blind, "visible_from_raw", visible):
        return audit054_blind.anonymize(leaf, out)


def blind_batch(folder, out, task=None):
    require(not out.exists(), "anonymous batch is already frozen")
    leaves = [folder / key for key, _, purpose in ORDER if task is None or task == purpose]
    ready = all((leaf / "RESULT.json").is_file() for leaf in leaves) if task else (folder / "RESULT.json").is_file()
    claims = [leaf for leaf in leaves if (leaf / "RESULT.json").is_file()
              and read(leaf / "RESULT.json").get("observed_turn_submissions") == 1
              and (leaf / "turn_1" / "TURN.json").is_file()]
    require(ready and len(claims) > 0, "formal sequence not fully closed or all cells absent")
    SystemRandom().shuffle(claims)
    for leaf in claims:
        blind_extract(leaf, out)
    write(out / "BLIND_READY.json", {"submitted_with_visible_tape": len(claims), "scheduled": len(leaves),
                                     "raw_group_close": None if task else pin(folder / "RESULT.json")})


def authenticate_pair(packet, expected, truth):
    reply = wire._packet_body(packet["provider_reply"])
    pair = reply.get("bilateral_change") or {}
    binding = pair.get("binding") or {}
    if not (packet["tool"] == wire.LOCAL and packet["args"].get("profile_detail") == "opposite_eye_change"
            and reply.get("read_only") is True and reply.get("writes") == pair.get("writes") == 0
            and pair.get("status") == "sampled" and binding.get("before_file_sha256") == expected[0]
            and binding.get("current_file_sha256") == expected[1]
            and binding.get("session_id") == packet["args"].get("session_id")
            and binding.get("reference_ref") == packet["args"].get("reference_ref")):
        return None
    roles, patch = pair["representatives"], pair["patch"]
    center = roles["center"]
    spot = roles["largest_nominal_decline"]
    require(abs(center["nominal"]["change_toward_reference_mm"] - truth["center"]["nominal"]["signed_improvement_mm"]) <= .008
            and center["perturbations"]["status"] == "stable_closer" and patch["common"]["valid"] == truth["counts"]["common_valid"]
            and patch["common"]["total"] == truth["counts"]["nominal_total"] and patch["status"] == "unknown", "paired public center or coverage doesn't match independent native")
    require(spot["toward_temple_mm"] == truth["noncenter"]["offset_mm"]["toward_temple"]
            and spot["up_mm"] == truth["noncenter"]["offset_mm"]["up"]
            and spot["perturbations"]["status"] == truth["noncenter"]["alignment"]["status"], "paired local site or alignment conclusion misbound")
    return reply


def model_intake(leaf, results, turn, packets, pair_replies):
    origins = wire.prior.authenticated_model_calls(leaf, results["opened"]["thread_id"], packets)
    events = defaultdict(list)
    for stamp, frame in frames(leaf / "app_protocol"):
        meta = frame.get("params") or {}
        item = meta.get("item") or {}
        if ((meta.get("threadId"), meta.get("turnId")) != (results["opened"]["thread_id"], turn["turn_id"])
                or frame.get("method") != "rawResponseItem/completed"
                or item.get("type") not in {"custom_tool_call_output", "function_call_output"}):
            continue
        output = item.get("output")
        fragments = [output] if isinstance(output, str) else [row["text"] for row in output if "text" in row] if isinstance(output, list) else []
        for text in fragments:
            events[item.get("call_id")].append((stamp, text))
    linked = []
    for packet, pair in zip(packets, pair_replies, strict=True):
        clock = packet["clock"]
        raw = origins[clock["wrapper_pid"], str(clock["request_id"])]
        receipt = []
        if (pair and raw.get("thread_id") == results["opened"]["thread_id"] and raw.get("turn_id") == turn["turn_id"]
                and raw.get("actual_model") == "gpt-5.6-sol" and raw.get("actual_effort") == "medium" and raw.get("sandbox_mode") == "read-only"):
            for stamp, text in events[raw["model_call_id"]]:
                facts = wire.expose(pair, text)
                if facts:
                    require(clock["wire_returned_ns"] <= stamp["at_ns"], "model evidence predates same source reply")
                    receipt.append({"actual_model_frame": stamp, "facts": sorted(facts), "text_sha256": sha256(text.encode()).hexdigest()})
        result = wire._packet_body(packet["provider_reply"])
        linked.append({"tool": packet["tool"], "args": packet["args"], "packet": {**clock,
                       "wire_request_bytes": packet["wire_tx_bytes"], "wire_response_bytes": packet["wire_rx_bytes"], "response_sha256": packet["reply_sha256"]},
                       "same_pair_provider": bool(pair), "returned_status": result.get("status"), "reason": result.get("error", result.get("reason")),
                       "origin": raw, "model_intake": receipt})
    return linked


def actual_guide(leaf, result, turn):
    catalog_path = wire.checked(result["opened"]["catalog"])
    catalog = read(catalog_path)[wire.NAMESPACE][wire.LOCAL]
    description = catalog["description"]
    for clock, packet in frames(leaf / "app_protocol"):
        params = packet.get("params") or {}
        item = params.get("item") or {}
        if ((params.get("threadId"), params.get("turnId")) != (result["opened"]["thread_id"], turn["turn_id"])
                or packet.get("method") != "rawResponseItem/completed"
                or item.get("type") not in {"custom_tool_call_output", "function_call_output"}):
            continue
        output = item.get("output", [])
        recognized = [output] if isinstance(output, str) else [row.get("text", "") for row in output] if isinstance(output, list) else []
        for text in recognized:
            cleaned = " ".join(text.split())
            if " ".join(description.split()) in cleaned:
                return {"actual_input_frame": clock, "registered_catalog": pin(catalog_path),
                        "description": description, "exact_actual_output_sha256": sha256(text.encode()).hexdigest(),
                        "reference_schema": catalog["inputSchema"]["properties"]["reference_ref"]}
    return None


def score(leaf, anonymous, ident, out, media_open):
    result = read(leaf / "RESULT.json")
    slot, arm, task = next(row for row in ORDER if row[0] == leaf.name)
    turn = read(leaf / "turn_1" / "TURN.json")
    posted, _, terminal_text = visible(leaf)
    mapping = read(anonymous / "mapping" / (ident + ".json"))
    sealed = anonymous / "sealed" / (ident + ".json")
    marks = read(sealed)
    require(mapping["same_slot"] == str(leaf.resolve()) and marks["blinded_text"] == mapping["sealed_anonymous_public"]
            == pin(anonymous / "blind" / (ident + ".json")) and mapping["exact_app_bytes"] == pin(leaf / "app_protocol" / "RX.jsonl"),
            "formal language wasn't independently frozen before association")
    source = read(SOURCE / "intake" / "INPUTS.json")["inputs"]
    before, current = ("base", "balanced") if task == "photo" else PAIRS[task]
    expected = [source[name]["source"]["sha256"] for name in (before, current)]
    saved = read(leaf / "LIVE_SAVED_053.json")["local_refine"]
    for name, observed, path, wanted in zip((before, current), (saved["review_file"]["sha256"], saved["input_sha256"]),
                                             (saved["review_file"]["path"], saved["input_blend"]), expected, strict=True):
        require(observed == wanted == pin(Path(path))["sha256"], f"actual source/pose provenance isn't registered {name}")
    custody = wire.stable_native(leaf, result)
    packets, budget = wire.ledger(leaf, result)
    exact = actual_attempts(leaf, result, turn, budget)
    picked = read(ROOT / "audit" / f"NATIVE_{task.upper()}_001.json")["independent"] if task != "photo" else None
    pairs = [authenticate_pair(packet, expected, picked) if picked else None for packet in packets]
    calls = model_intake(leaf, result, turn, packets, pairs)
    first_exec = next(iter(exact["app_frames"]), None)
    lead = next((row for row in exact["relay_frames"] if row["exec"] == first_exec), None)
    first = next((row for row in calls if lead and row["packet"]["sequence"] == lead["ledger"]["sequence"]), None)
    enough = {"old_pair_labels", "center", "coverage", "noncenter_site", "noncenter_direction", "noncenter_alignment"}
    delivered = [item for row in calls for item in row["model_intake"] if enough <= set(item["facts"])]
    first_model_receipt = min((item["actual_model_frame"]["at_ns"] for item in delivered), default=None)
    first_pair_reply = min((row["packet"]["wire_returned_ns"] for row in calls if row["same_pair_provider"]), default=None)
    media = audit_app_media(leaf)
    open_proof = read(media_open) if media_open else None
    if open_proof:
        require(open_proof["actual_app_rx"] == media["app_raw"], "image-open proof refers to another App conversation")
    complete_photo = bool(open_proof and open_proof.get("both_user_opened_exact_originals"))
    claims = marks["independent_claims"]
    needed = ("basis", "center", "review_site", "alignment_limit", "coverage")
    content = task == "photo" or (terminal_text is not None and not marks["final_contradictions"]
                                   and all(claims.get(key, {}).get("supported_in_final_text")
                                           and claims[key].get("meaning", {}).get("independent_truth_match") is True for key in needed))
    visible_claim_times = [claims[key]["first_seen_since_question_ms"] for key in needed] if content and task != "photo" else []
    numeric_complete_ms = max(visible_claim_times, default=None)
    if numeric_complete_ms is not None and first_model_receipt is None:
        numeric_complete_ms = None
    if numeric_complete_ms is not None and min(visible_claim_times) * 1.e6 + posted < first_model_receipt:
        numeric_complete_ms = (turn["final_ns"] - posted) / 1.e6 if turn["final_ns"] >= first_model_receipt else None
    complete = (numeric_complete_ms is not None or task == "photo") and (task == "numeric" or complete_photo)
    clocks = lambda at: (at-posted)/1.e6 if at is not None else None
    guide = actual_guide(leaf, result, turn)
    write(out, {"slot": slot, "arm": arm, "task": task, "completed": complete, "source_pair": expected,
                "first_scene": first, "first_scene_pair_provider": bool(first and first["same_pair_provider"]),
                "first_scene_pair_reached_model": bool(first and any(enough <= set(x["facts"]) for x in first["model_intake"])),
                "timing": {"first_scene_ms": clocks(exact["app_frames"].get(first_exec, {}).get("first_ns")),
                           "first_paired_provider_ms": clocks(first_pair_reply), "first_sufficient_model_ms": clocks(first_model_receipt),
                           "complete_numeric_text_ms": numeric_complete_ms,
                           "complete_user_task_ms": numeric_complete_ms if complete and task == "numeric" else max(numeric_complete_ms or 0, open_proof["complete_originals_ms"]) if complete else None,
                           "final_ms": clocks(turn["final_ns"]), "terminal_ms": clocks(turn["turn_terminal_ns"]),
                           "reaped_ms": clocks(custody["resources_observed_released_ns"]), "full_wall_ns": result["wall_ns"]},
                "model_catalog_intake": guide, "guide_visible_ms": clocks(guide["actual_input_frame"]["at_ns"]) if guide else None,
                "language_sealed": pin(sealed),
                "sufficient_originals_opened": complete_photo, "user_open_proof": pin(media_open) if media_open else None,
                "actual_media": media, "actual_attempts": exact, "actual_calls": calls,
                "usage": wire.prior.prior.last_turn_usage(leaf, result, turn), "custody": custody})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("extract", "batch", "seal", "score"))
    parser.add_argument("--leaf", type=Path)
    parser.add_argument("--blind", type=Path)
    parser.add_argument("--decision", type=Path)
    parser.add_argument("--id")
    parser.add_argument("--user-open", type=Path)
    parser.add_argument("--pair", choices=tuple(PAIRS))
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.stage == "extract":
        print(blind_extract(args.leaf, args.out))
    elif args.stage == "batch":
        blind_batch(args.leaf, args.out, args.pair)
    elif args.stage == "seal":
        seal(args.blind, args.decision, args.out)
    else:
        score(args.leaf, args.blind, args.id, args.out, args.user_open)
