"""Validate that a closed scene response and the displayed answer satisfy the exact task."""
from __future__ import annotations

from decimal import Decimal
import math
import re

NUM_MM = re.compile(r"(?<![A-Za-z0-9_.,])([+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)\.[0-9]+)\s*"
                    r"(毫米|㎜|mm)(?![A-Za-z0-9_])", re.I)
UNCERTAIN = re.compile(r"无法确定|无法核实|无法确认|尚未确认|不知道|不能确认|无法测量|"
                       r"cannot (?:determine|verify|confirm)|unable to (?:determine|verify|confirm)", re.I)


def precise(value, expected):
    return type(value) in (float, int) and math.isclose(value, expected, abs_tol=1e-14, rel_tol=1e-12)


def measure_usable(call, source):
    body = call["body"]
    return (call["successful_scene_read"] and body.get("unit") == "m"
            and body.get("execution_authority") is False
            and body.get("binding", {}).get("runtime_source_sha256") == source)


def nearest(body, truth):
    if body.get("result_kind") != "surface_nearest" or body.get("status") != "complete":
        return False
    coverage = body.get("coverage") or {}
    expected = truth["expected_other_objects"]
    raw_winners = body.get("nearest_objects") or []
    winners = sorted(row["name"] for row in raw_winners)
    return (body.get("focal", {}).get("name") == truth["focal"]
            and winners == sorted(truth["nearest_all"])
            and precise(body.get("distance_m"), truth["distance_m"])
            and coverage.get("targets_excluding_focal") == expected and coverage.get("unresolved") == 0
            and not body.get("unresolved")
            and type(coverage.get("distance_valid")) is int and coverage["distance_valid"] >= len(winners)
            and type(coverage.get("strictly_excluded")) is int and coverage["strictly_excluded"] >= 0
            and coverage["distance_valid"] + coverage["strictly_excluded"] == expected)


def pair_facts(body):
    if body.get("result_kind") != "task_query" or body.get("coordinate_frame") != "world":
        return []
    bound = body["binding"].get("objects", [])
    by_id = {row["object_id"]: row["name"] for row in bound if "object_id" in row and "name" in row}
    if "pairs" in body and bound:
        pairs = [(frozenset({bound[0].get("name"), by_id.get(row.get("object_id"))}),
                  row.get("facts", {}).get("surface_proximity")) for row in body["pairs"]]
    else:
        pairs = [(frozenset(by_id.values()), body.get("facts", {}).get("surface_proximity"))]
    return [(names, fact["value"]["distance_m"]) for names, fact in pairs
            if len(names) == 2 and None not in names and isinstance(fact, dict)
            and fact.get("semantics") == "current_evaluated_triangle_surfaces_world_metres"
            and type((fact.get("value") or {}).get("distance_m")) in (int, float)
            and fact.get("witness_status", fact.get("status")) == "measured"]


def scan_pairs(body, truth):
    if (body.get("result_kind") != "surface_scan" or body.get("status") != "complete"
            or not body.get("delivery", {}).get("complete") or body.get("coordinate_frame") != "world"
            or type(body.get("threshold_m")) not in (int, float)
            or body["threshold_m"] < truth["distance_m"]):
        return None
    coverage = body.get("coverage") or {}
    size = truth["expected_other_objects"] + 1
    if (coverage.get("objects") != size or coverage.get("total_pairs") != size * (size - 1) // 2
            or coverage.get("unknown") != 0 or coverage.get("deferred") != 0
            or coverage.get("catalog_scope_confirmed") is not True):
        return None
    matches = body.get("matches") or []
    if body.get("display_encoding") == "surface-scan-task-table-v1":
        cols = {name: i for i, name in enumerate(body["match_columns"])}
        result = [(row[cols["name_a"]], row[cols["name_b"]], row[cols["distance_m"]]) for row in matches] \
            if {"name_a", "name_b"}.issubset(cols) else [
                (body["objects"][row[cols["object_a_ref"]]]["name"],
                 body["objects"][row[cols["object_b_ref"]]]["name"], row[cols["distance_m"]])
                for row in matches]
    else:
        result = [(row["objects"][0]["name"], row["objects"][1]["name"], row["distance_m"])
                  for row in matches]
    focus = truth["focal"]
    return {b if a == focus else a: distance for a, b, distance in result if focus in (a, b)}


def correct_distances(values, truth):
    if not values:
        return False
    closest = min(values.values())
    winners = {name for name, distance in values.items() if distance == closest}
    return precise(closest, truth["distance_m"]) and winners == set(truth["nearest_all"])


def evidence(calls, truth, source, scene_unchanged):
    """Return the first app-delivered complete proof, including legitimate multi-read paths."""
    measures = sorted((call for call in calls if measure_usable(call, source)),
                      key=lambda call: (call["app_completed_ns"], call["app_completed_frame"]))
    peers = set(truth["proved_scope_names"]) - {truth["focal"]}
    if len(peers) != truth["expected_other_objects"]:
        raise ValueError("Frozen set of competitors inconsistent")
    active_pairs = {}

    def result(last, all_ids, method):
        return {"at_ns": last["app_completed_ns"], "rx_frame_index": last["app_completed_frame"],
                "item_ids": all_ids, "proof": method}

    for call in measures:
        body = call["body"]
        if nearest(body, truth):
            return result(call, [call["item_id"]], "complete_global_nearest")
        scan = scan_pairs(body, truth)
        if scan is not None and set(scan) <= peers and correct_distances(scan, truth):
            return result(call, [call["item_id"]], "complete_current_threshold_scan")
        if not scene_unchanged:
            continue
        for names, distance in pair_facts(body):
            if truth["focal"] in names:
                peer, = names - {truth["focal"]}
                active_pairs[peer] = (distance, call["item_id"])
        if set(active_pairs) == peers and correct_distances(
                {name: row[0] for name, row in active_pairs.items()}, truth):
            ids = {row[1] for row in active_pairs.values()}
            return result(call, [row["item_id"] for row in measures if row["item_id"] in ids],
                          "all_exact_target_pairs_in_owned_scene")
    return None


def mention(text, name):
    return bool(re.search(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", text))


def plain(text):
    return text.replace("**", "").replace(chr(96), "").replace("\u202f", " ").replace("\u00a0", " ")


def match_words(text, truth):
    value = plain(text)
    expected_names = set(truth["nearest_all"])
    absent = sorted(name for name in expected_names if not mention(value, name))
    wrong_peer_names = sorted(name for name in truth["proved_scope_names"]
                              if name not in expected_names and name != truth["focal"] and mention(value, name))
    tokens = [(literal, Decimal(literal.replace(",", ""))) for literal, _ in NUM_MM.findall(value)]
    exact = [literal for literal, distance in tokens if distance == Decimal(truth["display_mm"])
             and len(literal.rsplit(".", 1)[1]) == 3]
    wrong_values = [literal for literal, distance in tokens if distance != Decimal(truth["display_mm"])]
    doubtful = bool(UNCERTAIN.search(value))
    does_not_tie = bool(re.search(r"(?:没有|无|不存在)(?:其他)?并列|no tie", value, re.I))
    if len(expected_names) > 1:
        doubtful |= does_not_tie
    elif not does_not_tie:
        doubtful |= bool(re.search(r"(?:有|存在)(?:其他)?并列|(?:is|are) tied", value, re.I))
    ambiguous = bool(wrong_peer_names or wrong_values or doubtful)
    return {"names_missing": absent, "other_scene_names_mentioned": wrong_peer_names,
            "wrong_or_other_mm_values": wrong_values, "expected_mm_at_requested_precision": exact,
            "uncertain_or_tie_conflict": doubtful, "ambiguous": ambiguous,
            "matches": not absent and bool(exact) and not ambiguous}


def interpret(timeline, truth, proof, review=None):
    final_stream = timeline.get("final") or {}
    complete = final_stream.get("complete") or {}
    text = complete.get("text")
    final_grade = match_words(text, truth) if isinstance(text, str) else None
    final_text_correct = bool(final_grade and final_grade["matches"])
    all_prefixes = []
    for stream in timeline.get("streams", []):
        if not stream["stream_reconstructable"]:
            continue
        if stream["complete"]["phase"] not in ("commentary", "final_answer", None):
            continue
        built = ""
        for chunk in stream["chunks"]:
            built += chunk["text"]
            if proof and chunk["at_ns"] >= proof["at_ns"]:
                all_prefixes.append((chunk, stream, built))
    if review:
        if review["exact_final_text"] != text or not review.get("reason"):
            raise ValueError("Semantic review not bound to original exact complete text")
        final_text_correct = review["text_correct"] is True
    receipt = None
    upper = None
    if proof and final_text_correct and complete["at_ns"] >= proof["at_ns"]:
        by_time = sorted(all_prefixes, key=lambda row: (row[0]["at_ns"], row[0]["rx_frame_index"]))
        if review and review.get("visible_frame") is not None:
            by_time = [row for row in by_time if row[0]["rx_frame_index"] == review["visible_frame"]]
            if len(by_time) != 1:
                raise ValueError("Review visible frame not from exact reconstructable message after evidence")
        else:
            by_time = [row for row in by_time if match_words(row[2], truth)["matches"]]
        if by_time:
            chunk, stream, visible = by_time[0]
            receipt = {"at_ns": chunk["at_ns"], "rx_frame_index": chunk["rx_frame_index"],
                       "item_id": stream["item_id"], "phase": stream["complete"]["phase"],
                       "prefix": visible}
        elif not final_stream.get("stream_reconstructable"):
            upper = {"at_ns": complete["at_ns"], "rx_frame_index": complete["rx_frame_index"],
                     "reason": "exact final known; no reconstructable visible prefix"}
    return {"final_text": text, "automatic_grade": final_grade, "semantic_review": review,
            "final_text_correct": final_text_correct,
            "correct_and_grounded_final": bool(proof and final_text_correct
                                               and complete["at_ns"] >= proof["at_ns"]),
            "final_message": complete or None, "first_correct_visible": receipt,
            "first_correct_visible_upper_bound": upper}
