"""Join blind text grades to truthful live response receipts."""
from __future__ import annotations

import argparse
from math import isclose
from pathlib import Path
import re

from blind import key
from prepare import RAW, TRIAL, checked, pin, read, require, save

NEAREST = "human_eye_surface_nearest"


def same_distance(left, right):
    return isinstance(left, (float, int)) and isclose(left, right, rel_tol=1e-12, abs_tol=1e-14)


def nearest(body, truth):
    if not body or body.get("result_kind") != "surface_nearest" or body.get("status") != "complete":
        return False
    coverage = body["coverage"]
    return (body.get("unit") == "m" and body["focal"]["name"] == truth["focal"]
            and sorted(obj["name"] for obj in body["nearest_objects"]) == truth["nearest_all"]
            and coverage["unresolved"] == 0
            and coverage["targets_excluding_focal"] == truth["expected_other_objects"]
            and coverage["distance_valid"] + coverage["strictly_excluded"] == truth["expected_other_objects"]
            and same_distance(body["distance_m"], truth["distance_m"]))


def selectors(arguments, resolved):
    query = arguments.get("query") or {}
    if "objects" in query:
        entries = query["objects"]
    elif "target" in query and "candidates" in query:
        entries = [query["target"], *query["candidates"]]
    else:
        return set()
    return {entry.get("name") or resolved.get(entry.get("id")) for entry in entries if isinstance(entry, dict)}


def exact_pair(call, truth, directory_names):
    expected = {truth["focal"], truth["pair_other"]}
    if selectors(call["arguments"], directory_names) != expected:
        return False
    body = call["reply_body"] or {}
    proximity = (body.get("facts") or {}).get("surface_proximity") or {}
    return (body.get("result_kind") == "task_query" and proximity.get("status") == "measured"
            and "world_metres" in (proximity.get("semantics") or "")
            and same_distance((proximity.get("value") or {}).get("distance_m"), truth["distance_m"]))


def find_times(slot, truth, manual):
    source_witnesses = []
    directory_names = {}
    calls = slot["calls"]
    for call in sorted(calls, key=lambda r: r["client_received_ns"] or (1 << 70)):
        if not call["scope_confirmed"] or call["client_received_ns"] is None:
            continue
        body = call["reply_body"] or {}
        if body.get("result_kind") == "scene_directory":
            directory_names.update({row["object_id"]: row["name"] for row in body["objects"]})
        sufficient = (exact_pair(call, truth, directory_names) if truth["kind"] == "pair"
                      else nearest(body, truth))
        if sufficient:
            source_witnesses.append((call["client_received_ns"], [call["request_id"]], call["request_id"]))
    composite = manual.get("sufficient_request_ids", [])
    if composite:
        require(bool(manual.get("alternate_proof")), "composite claim missing proof")
        lookup = {call["request_id"]: call for call in calls}
        covered = [lookup[r] for r in composite]
        require(all(c["scope_confirmed"] and c["client_received_ns"] is not None for c in covered),
                "composite claim missing live scope or client receipt")
        delivered = max(covered, key=lambda c: c["client_received_ns"])
        source_witnesses.append((delivered["client_received_ns"], composite, delivered["request_id"]))
    return min(source_witnesses, default=(None, [], None))


def contains_answer_atoms(text, truth):
    plain = text.replace("**", "").replace(chr(96), "")
    names = ({truth["focal"], truth["pair_other"]} if truth["kind"] == "pair" else truth["nearest_all"])
    return (all(re.search(r"(?<![A-Za-z0-9_])" + re.escape(n) + r"(?![A-Za-z0-9_])", plain) for n in names)
            and bool(re.search(r"(?<![\d.])" + re.escape(truth["display_mm"]) + r"\s*(?:mm|毫米)(?![A-Za-z0-9_])",
                               plain, re.IGNORECASE)))


def visible(slot, truth, earliest_evidence, manual):
    expected_frame = manual.get("visible_rx_frame")
    if expected_frame is not None:
        require(bool(manual.get("visible_reason")), "manual streaming boundary needs an explanation")
    choices = []
    for stream in slot["streams"]:
        if not stream["stream_reconstructable"] or stream["complete"]["phase"] not in ("commentary", "final_answer", None):
            continue
        prefix = ""
        for chunk in stream["chunks"]:
            prefix += chunk["text"]
            if not earliest_evidence <= chunk["at_ns"] <= slot["final_answer_ns"]:
                continue
            if expected_frame is not None:
                if chunk["rx_frame_index"] != expected_frame:
                    continue
            elif not contains_answer_atoms(prefix, truth):
                continue
            choices.append((chunk["at_ns"], chunk["rx_frame_index"], prefix))
            break
    require(expected_frame is None or len(choices) == 1, "explicit visible boundary does not bind exact stream")
    return min(choices, default=(None, None, None))


def grade(transport, blind_grade, manual_file):
    plan = read(TRIAL)
    score_path = RAW / "private_score" / "TRUTH.json"
    require(pin(score_path)["sha256"] == plan["truth_sha256"], "frozen native oracle changed")
    truth = {row["case_id"]: row for row in read(score_path)["cases"]}
    blind_text = read(blind_grade)
    current = read(transport)["slots"]
    verdicts = {row["blind_id"]: row for row in blind_text["slots"]}
    manual = read(manual_file) if manual_file else {}
    output = {}
    for row in plan["slots"]:
        slot_id = row["slot"]
        spec = truth[row["case_id"]]
        cell = current.get(slot_id)
        text_result = verdicts[key(slot_id)]
        override = manual.get(slot_id, {})
        where, chain, final_needed = find_times(cell, spec, override) if cell else (None, [], None)
        correct = (bool(cell and cell["final_answer_ns"] is not None and where is not None
                        and where <= cell["final_answer_ns"] and text_result["text_correct"]))
        shown = (visible(cell, spec, where, override)
                 if correct and not override.get("visible_unmeasured") else (None, None, None))
        misdirected = bool(spec["kind"] == "pair" and cell and any(
            call["tool"] == NEAREST or call.get("ordinary_query_mode") == "surface_nearest" for call in cell["calls"]))
        output[slot_id] = {"correct_and_grounded_final": correct,
                           "first_sufficient_request_id": final_needed, "sufficient_request_ids": chain,
                           "first_readable_correct_ns": shown[0], "visible_rx_frame": shown[1],
                           "verified_visible_prefix": shown[2], "misdirected_global_nearest": misdirected,
                           "blind_text_assessment": text_result}
    return save(RAW / "audit" / "GRADE.json", {
        "transport": pin(transport), "private_truth": pin(score_path), "blind_review": pin(blind_grade),
        "individual_semantic_checks": pin(manual_file) if manual_file else None, "slots": output,
    })


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--transport", type=Path, default=RAW / "audit" / "TRANSPORT.json")
    cli.add_argument("--blind-grade", type=Path, default=RAW / "audit" / "BLIND_TEXT_REVIEW.json")
    cli.add_argument("--manual", type=Path)
    args = cli.parse_args()
    print(grade(args.transport, args.blind_grade, args.manual))
