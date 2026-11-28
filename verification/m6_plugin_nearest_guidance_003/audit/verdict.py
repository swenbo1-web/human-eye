"""Verify grounded reply evidence and reduce the frozen paired science gates."""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from statistics import median
import sys
import importlib.util


spec = importlib.util.spec_from_file_location("_guidance_transport", Path(__file__).with_name("transport.py"))
raw = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = raw
spec.loader.exec_module(raw)
pin, read, require, checked, save = raw.pin, raw.read, raw.require, raw.checked, raw.save


def exact(value, expected):
    return type(value) in (float, int) and math.isclose(value, expected, abs_tol=1e-14, rel_tol=1e-12)


def usable(call):
    return (call["client_received_ns"] is not None and call["scope_confirmed"]
            and not call["error"] and (call["reply_body"] or {}).get("unit") == "m"
            and call["reply_body"].get("execution_authority") is False)


def nearest(call, truth):
    if not usable(call):
        return False
    b = call["reply_body"]
    if b.get("result_kind") != "surface_nearest" or b.get("status") != "complete":
        return False
    cover = b["coverage"]
    count = truth["expected_other_objects"]
    return (b["focal"]["name"] == truth["focal"] and exact(b["distance_m"], truth["distance_m"])
            and sorted(x["name"] for x in b["nearest_objects"]) == sorted(truth["nearest_all"])
            and cover["targets_excluding_focal"] == count and cover["unresolved"] == 0
            and cover["distance_valid"]+cover["strictly_excluded"] == count)


def exact_pair_facts(call):
    if not usable(call):
        return []
    b = call["reply_body"]
    if b.get("result_kind") != "task_query" or b.get("coordinate_frame") != "world":
        return []
    identifiers = b["binding"]["objects"]
    by_id = {row["object_id"]: row["name"] for row in identifiers if "object_id" in row}
    if "pairs" in b:
        rows = [(frozenset({identifiers[0].get("name"), by_id.get(row.get("object_id"))}),
                 row["facts"].get("surface_proximity")) for row in b["pairs"]]
    else:
        rows = [(frozenset(by_id.values()), b["facts"].get("surface_proximity"))]
    return [(names, fact["value"]["distance_m"]) for names, fact in rows
            if len(names) == 2 and None not in names and isinstance(fact, dict)
            and fact.get("semantics") == "current_evaluated_triangle_surfaces_world_metres"
            and (fact.get("value") or {}).get("distance_m") is not None
            and fact.get("witness_status") == "measured"]


def scan_facts(call, count):
    if not usable(call):
        return None
    b = call["reply_body"]
    if b.get("result_kind") != "surface_scan" or not b.get("delivery", {}).get("complete"):
        return None
    coverage = b["coverage"]
    if (b.get("status") != "complete" or coverage["objects"] != count
            or coverage["total_pairs"] != count*(count-1)//2 or coverage["unknown"] or coverage["deferred"]
            or not coverage["catalog_scope_confirmed"] or b.get("coordinate_frame") != "world"):
        return None
    if b.get("display_encoding") == "surface-scan-task-table-v1":
        cols = b["match_columns"]
        objects = {i: row for i, row in enumerate(b["objects"])}
        pairs = [(objects[row[cols.index("object_a_ref")]]["name"],
                  objects[row[cols.index("object_b_ref")]]["name"], row[cols.index("distance_m")])
                 for row in b["matches"]]
    else:
        pairs = [(r["objects"][0]["name"], r["objects"][1]["name"], r["distance_m"]) for r in b["matches"]]
    return {frozenset({a, b}): d for a, b, d in pairs}, b["threshold_m"]


def choose_oracle_proof(row, case, truth):
    calls = sorted((call for call in row["calls"] if usable(call) and row["final_answer_ns"] is not None
                    and call["client_received_ns"] <= row["final_answer_ns"]), key=lambda c: c["client_received_ns"])
    focus, other = case["focal"], case.get("pair_other")
    expected_native = read(checked(case["native"]))["geometry"]
    others = {n for n, value in expected_native.items() if value.get("type", "MESH") == "MESH"} - {focus}
    distances = {}
    for call in calls:
        rid = call["request_id"]
        measured = exact_pair_facts(call)
        scan = scan_facts(call, len(others)+1)
        if case["kind"] == "pair":
            pair = frozenset({focus, other})
            if any(names == pair and exact(distance, truth["distance_m"]) for names, distance in measured):
                return [rid], "exact_pair_task"
            if scan and pair in scan[0] and exact(scan[0][pair], truth["distance_m"]):
                return [rid], "exact_pair_in_complete_scan"
            continue
        if nearest(call, truth):
            return [rid], "complete_scene_surface_nearest"
        if scan and scan[1] >= truth["distance_m"]:
            incident = {next(iter(names - {focus})): distance for names, distance in scan[0].items() if focus in names}
            if incident:
                best = min(incident.values())
                winners = {n for n, d in incident.items() if d == best}
                if exact(best, truth["distance_m"]) and winners == set(truth["nearest_all"]):
                    return [rid], "nearest_from_complete_threshold_scan"
        for names, distance in measured:
            if focus in names:
                peer, = names - {focus}
                distances.setdefault(peer, (distance, rid))
        if set(distances) == others:
            min_d = min(v[0] for v in distances.values())
            if exact(min_d, truth["distance_m"]) and {n for n, v in distances.items() if v[0] == min_d} == set(truth["nearest_all"]):
                ids = {v[1] for v in distances.values()}
                return [prev["request_id"] for prev in calls if prev["request_id"] in ids], "all_pairs_accounted_in_current_scene"
    return [], None


def projected(row, case, truth, review):
    by_id = {c["request_id"]: c for c in row["calls"]}
    ids, method = choose_oracle_proof(row, case, truth)
    reviewed = review.get("sufficient_request_ids")
    if not reviewed and review.get("first_sufficient_request_id"):
        reviewed = [review["first_sufficient_request_id"]]
    if reviewed:
        require(all(i in by_id and usable(by_id[i]) for i in reviewed), "grade uses unobserved client receipt")
        require(review.get("first_sufficient_request_id") == max(reviewed, key=lambda i: by_id[i]["client_received_ns"]),
                "grade trigger does not match last required real receipt")
        if not ids:
            require(review.get("alternative_proof"), "alternate route needs an auditable semantic explanation")
            ids, method = reviewed, "reviewed_current_scene_route"
        else:
            require(max(by_id[i]["client_received_ns"] for i in ids) ==
                    max(by_id[i]["client_received_ns"] for i in reviewed), "blind/independent earliest proof diverged")
    evidence = max((by_id[i]["client_received_ns"] for i in ids), default=None)
    first = row["calls"][0] if row["calls"] else None
    first_sufficient = len(ids) == 1 and first is not None and ids[0] == first["request_id"]
    final = row["final_answer_ns"]
    quality = review["correct_and_grounded_final"] is True and evidence is not None and final is not None and evidence <= final
    visible_ns = review.get("first_readable_correct_ns")
    if visible_ns is not None:
        actual_readable_marks = {chunk["at_ns"] for item in row["streams"] if item["stream_reconstructable"]
                                 for chunk in item["chunks"]}
        require(evidence is not None and evidence <= visible_ns <= final and visible_ns in actual_readable_marks,
                "first readable answer lacks an exact received stream prefix")
    control = case["kind"] == "pair"
    misdirected = any(c["tool"] == raw.ALIAS or c["ordinary_query_mode"] == "surface_nearest" for c in row["calls"])
    if control and "misdirected_global_nearest" in review:
        require(review["misdirected_global_nearest"] is misdirected, "grade control route differs from actual requests")
    start = row["posted_ns"]
    value = lambda stamp: stamp-start if stamp is not None and start is not None else None
    return {"slot": row["slot"], "case_id": case["case_id"], "arm": row["arm"], "status": row["status"],
            "T1_ns": value(row["first_scene_ns"]), "T2_ns": value(evidence), "T3_ns": value(visible_ns),
            "T4_ns": value(final), "through_slot_close_ns": value(row["slot_ended_ns"]),
            "turn_terminal_ns_since_submit": value(row["turn_terminal_ns"]), "first_call_sufficient": first_sufficient,
            "first_tool": first["tool"] if first else None, "proof_method": method, "proof_request_ids": ids,
            "actual_short_calls": sum(c["tool"] == raw.ALIAS and c["production_started_ns"] is not None for c in row["calls"]),
            "extra_calls_after_enough_evidence": sum(c["request_ns"] > evidence for c in row["calls"])
            if evidence is not None else None, "correct_and_grounded_final": quality,
            "misdirected_global_nearest": misdirected if control else None,
            "relay_wait_ns": row["relay_wait_ns"], "client_tool_wait_ns": row["client_tool_wait_ns"],
            "token_usage": row["usage"], "provider_fee": None}


def elapsed_gain(a, b, key):
    left, right = (r.get(key) if r else None for r in (a, b))
    return left-right if left is not None and right is not None else None


def reduce(pairs):
    named, control = pairs[:4], pairs[4]
    reliable = [x["T3_gain_ns"] for x in named if x["same_quality"] and x["T3_gain_ns"] is not None]
    faster_median = median(reliable) if len(reliable) == 4 else None
    af, bf = (sum((p["arms"].get(arm) or {}).get("first_call_sufficient") is True for p in named) for arm in "AB")
    gates = {"all_four_named_same_correct_quality": all(x["same_quality"] for x in named),
             "B_first_sufficient_3_of_4": bf >= 3, "B_first_sufficient_at_least_two_more": bf-af >= 2,
             "B_earlier_evidence_at_least_three": sum(x["T2_gain_ns"] is not None and x["T2_gain_ns"] > 0 for x in named) >= 3,
             "same_quality_readable_median_improves": faster_median is not None and faster_median > 0,
             "B_pair_control_correct_without_global_nearest": control["B_correct_pair_without_global_nearest"]}
    return {"recommendation": "eligible_for_description_review" if all(gates.values()) else "retain_original_description",
            "gates": gates, "named_first_sufficient": {"A": af, "B": bf}, "named_same_quality_T3_median_gain_ns": faster_median}


def run(transport_path, grades_path, truth_path):
    transport, review = read(transport_path), read(grades_path)
    checked(review["transport"], transport_path)
    require(Path(transport["formal_seal"]["path"]).is_file(), "formal evidence must be sealed")
    checked(transport["formal_seal"])
    plan = read(checked(transport["plan"]))
    oracle_ref = pin(truth_path)
    require(oracle_ref["sha256"] == plan["truth_sha256"] == transport["truth_sha256"], "sealed answer key differs")
    oracle = {r["case_id"]: r for r in read(truth_path)["cases"]}
    cases = {r["case_id"]: r for r in plan["cases"]}
    grades = review["slots"]
    require(set(grades) == set(transport["slots"]), "grading denominator differs from actual execution")
    scores = {k: projected(row, cases[row["case_id"]], oracle[row["case_id"]], grades[k])
              for k,row in transport["slots"].items()}
    pairs = []
    for case, order in raw.SEQUENCE:
        arms = {row["arm"]: scores.get(row["slot"]) for row in plan["slots"] if row["case_id"] == case}
        a, b = arms["A"], arms["B"]
        pair = {"case": case, "order": order, "arms": arms,
                "same_quality": bool(a and b and a["correct_and_grounded_final"] and b["correct_and_grounded_final"])}
        pair.update({f"T{i}_gain_ns": elapsed_gain(a,b,f"T{i}_ns") for i in range(1,5)})
        pair["tool_wait_gain_ns"] = elapsed_gain(a,b,"client_tool_wait_ns")
        if case == "X1_pair":
            pair["B_correct_pair_without_global_nearest"] = bool(b and b["correct_and_grounded_final"]
                                                                  and not b["misdirected_global_nearest"])
        pairs.append(pair)
    return {"transport": pin(transport_path), "blind_grades": pin(grades_path), "oracle": oracle_ref,
            "scores": scores, "fixed_unrun": transport["unrun"], "pair_results": pairs, **reduce(pairs)}


if __name__ == "__main__":
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", type=Path, default=raw.ROOT/"audit/TRANSPORT.json")
    parser.add_argument("--grade", type=Path, required=True)
    parser.add_argument("--truth", type=Path, default=raw.ROOT/"private_score/TRUTH.json")
    parser.add_argument("--out", type=Path, default=raw.ROOT/"audit/VERDICT.json")
    args = parser.parse_args()
    print(json.dumps(save(args.out, run(args.transport, args.grade, args.truth))))

