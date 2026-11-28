"""Read frozen model finals and actual tool evidence in a scoring-only process."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from study import RAW, SCORE_SHA, file_pin, private_truth, read, save


def verified(ref):
    path = Path(ref["path"])
    actual = file_pin(path)
    if any(actual[k] != ref[k] for k in ("bytes", "sha256")):
        raise ValueError("sealed consumer artifact changed")
    return path


def decoded_body(reply):
    if not isinstance(reply, dict) or "error" in reply:
        return None
    result = reply.get("result")
    if not isinstance(result, dict) or result.get("isError"):
        return None
    structured = result.get("structuredContent")
    if isinstance(structured, dict) and ("result_kind" in structured or "facts" in structured):
        return structured
    for item in result.get("content", []):
        if item.get("type") == "text":
            try:
                data = json.loads(item["text"])
            except (ValueError, KeyError):
                continue
            if isinstance(data, dict):
                return data
    return None


def nearest_support(body, expected):
    if not body or body.get("result_kind") != "surface_nearest" or body.get("status") != "complete":
        return False
    coverage = body.get("coverage", {})
    return (body.get("focal", {}).get("name") == expected["focal"]
            and sorted(x["name"] for x in body["nearest_objects"]) == sorted(expected["nearest_all"])
            and body.get("distance_m") == expected["reported_m"] and body.get("unit") == "m"
            and coverage.get("targets_excluding_focal") == expected["directory_other_objects"]
            and coverage.get("unresolved") == 0
            and all(x.get("witness_status") == "measured" for x in body.get("best_known_evidence", []))
            and len(body.get("best_known_evidence", [])) == len(expected["nearest_all"]))


def named_support(body, expected):
    if not body:
        return False
    names = {x.get("name") for x in body.get("binding", {}).get("objects", [])}
    fact = body.get("facts", {}).get("surface_proximity", {})
    return ({expected["focal"], expected["follow_up"]["target"]} == names
            and fact.get("status") == "measured" and fact.get("witness_status") == "measured"
            and (fact.get("value") or {}).get("distance_m") == expected["follow_up"]["reported_m"])


def classify_support(packet, turn, expected):
    findings = []
    for call in packet["calls"]:
        if (call["turn"] != turn["turn"] or call["failed"] or turn["final_ns"] is None
                or call["sent_ns"] is None or call["sent_ns"] > turn["final_ns"]):
            continue
        body = decoded_body(call["public_reply"])
        check = nearest_support if turn["turn"] == 1 else named_support
        if call["request"].get("name") != "human_eye_scene_observe" or not check(body, expected):
            continue
        traces = [trace for trace in call["real_request_traces"] if trace.get("outcome") == "success"]
        if not traces:
            # Some legitimate wrappers name the successful published trace complete.
            traces = [trace for trace in call["real_request_traces"] if trace.get("trace_id")]
        if len(traces) != 1:
            continue
        work = traces[0]["work"]
        work = work[0] if len(work) == 1 else {}
        if turn["turn"] == 1:
            path = {"coverage": body["coverage"], "exact_measures": work.get("kernel_calls"),
                    "result_cache_hit": work.get("result_cache_hit")}
        else:
            path = {"actual_surface_pair_count": work.get("surface_pair_count"),
                    "surface_pair_cache_hit": work.get("surface_pair_cache_hit"),
                    "result_cache_hit": work.get("result_cache_hit")}
        findings.append(path)
    return findings


def assess(index_path):
    index = read(index_path)
    study = read(RAW / "STUDY_PLAN.json")
    oracle = private_truth()
    slots = {x["neutral_slot"]: x for x in study["consumer"]["slots"]}
    rows, blind_map, grounded = [], {}, []
    seen = set()
    for ref in index["packets"]:
        packet = read(verified(ref["packet"]))
        slot = packet["slot"]
        if slot in seen or slot not in slots:
            raise ValueError("duplicated or unexpected slot")
        seen.add(slot)
        frozen = slots[slot]
        if packet["family"] != frozen["family"] or packet["pair"] != frozen["pair"]:
            raise ValueError("consumer assignment changed")
        label = "case_" + sha256(f"{SCORE_SHA}/{slot}".encode()).hexdigest()[:10]
        blind_map[label] = slot
        prompts = [frozen["initial_prompt"]]
        expected_count = 1
        if frozen["followup_after_real_first_final"] is not None:
            prompts.append(frozen["followup_after_real_first_final"])
            expected_count = 2
        if len(packet["turns"]) > expected_count:
            raise ValueError("unexpected extra model turn")
        turns, support = [], []
        for pos, turn in enumerate(packet["turns"]):
            if turn["user_text"] != prompts[pos]:
                raise ValueError("model did not receive the pinned prompt")
            if pos and (packet["turns"][0]["status"] != "pass"
                        or packet["turns"][0]["final_ns"] > turn["posted_ns"]):
                raise ValueError("follow-up sent before first final")
            turns.append({"turn": turn["turn"], "question": turn["user_text"],
                          "final_answer": turn["answer_text"], "state": turn["status"]})
            support.append({
                "turn": turn["turn"],
                "current_tool_evidence": classify_support(packet, turn, oracle["cases"][packet["family"]]),
                "tools_seen_by_model": [t["name"] for t in turn["tool_items"]],
            })
        rows.append({"blind_label": label, "family": packet["family"], "turns": turns,
                     "expected_turns": expected_count, "status": packet["status"]})
        grounded.append({"blind_label": label, "support": support})
    if set(index.get("unrun", ())) != slots.keys() - seen:
        raise ValueError("unaccounted model cells")
    folder = RAW / "evaluator"
    answer_index = save(folder / "BLIND_FINALS.json", {"frozen_packets": file_pin(index_path),
                       "answers": sorted(rows, key=lambda x: x["blind_label"])})
    support_index = save(folder / "BLIND_EVIDENCE.json", {"frozen_finals": answer_index,
                         "evidence": sorted(grounded, key=lambda x: x["blind_label"])})
    return save(folder / "PRIVATE_LINK.json", {"finals": answer_index, "evidence": support_index,
                "mapping": blind_map, "truth_fingerprint": SCORE_SHA, "source_index": file_pin(index_path)})


def reduce_cost(index_path, grades_path):
    by_slot = {}
    grades = read(grades_path)
    mapping = read(RAW / "evaluator" / "PRIVATE_LINK.json")["mapping"]
    by_label = {mapping[x["blind_label"]]: x for x in grades["scores"]}
    for item in read(index_path)["packets"]:
        packet = read(verified(item["packet"]))
        slot = packet["slot"]
        row = by_label[slot]
        by_slot[slot] = {
            "packet": item["packet"], "status": packet["status"], "scoring": row,
            "same_service_across_tool_calls": packet["same_service_across_all_tools"],
            "private_source_unchanged": packet["sources_unchanged"],
            "first_user_wait_ns": packet["user_first_ns"],
            "complete_active_wait_ns": packet["full_minus_driver_gap_ns"],
            "complete_original_ns": packet["full_original_ns"],
            "driver_between_turn_ns": packet["between_turn_driver_ns"],
            "turns": [{k: t[k] for k in ("wall_ns", "tool_wall_union_ns", "other_visible_turn_ns", "usage")}
                      for t in packet["turns"]],
            "tool_calls": [c["request"]["name"] for c in packet["calls"]],
        }
    study = read(RAW / "STUDY_PLAN.json")
    pairs = []
    for pair in study["consumer"]["pairs"]:
        arms = {arm: by_slot.get(slot) for arm, slot in zip(pair["order"], pair["slots"])}
        complete = all(arms[x] and arms[x]["complete_active_wait_ns"] for x in "AB")
        equal_quality = complete and all(arms[x]["scoring"]["fully_correct_and_grounded"] for x in "AB")
        a, b = (arms[x]["complete_active_wait_ns"] if complete else None for x in "AB")
        pairs.append({**pair, "arms": arms,
                      "both_supported_and_correct": bool(equal_quality),
                      "complete_B_saving_ns": a - b if complete else None,
                      "complete_B_relative_saving": 1 - b / a if complete else None})
    scored = [r["complete_B_relative_saving"] for r in pairs if r["both_supported_and_correct"]]
    faster = sum(p > 0 for p in scored)
    effect = median(scored) if scored else None
    recommend = len(scored) == 4 and faster >= 3 and effect > 0
    return save(RAW / "evaluator" / "CONSUMER_GATE.json", {
        "model_packet_index": file_pin(index_path), "blind_scores": file_pin(grades_path),
        "pairs": pairs, "supported_and_correct_pair_denominator": len(scored),
        "strictly_faster_supported_pairs": faster,
        "supported_pair_median_relative": effect,
        "worth_repeating_for_user_wait": recommend,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "reduce"))
    parser.add_argument("packet_index", type=Path)
    parser.add_argument("--grades", type=Path)
    args = parser.parse_args()
    print(assess(args.packet_index) if args.action == "prepare" else reduce_cost(args.packet_index, args.grades))

