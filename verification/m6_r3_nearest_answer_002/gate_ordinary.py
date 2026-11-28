"""Independently check same-source ordinary results and the frozen G508 gate."""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from study import BASE_SHA, LIVE_ORDER, RAW, file_pin, private_truth, read, save


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def check(condition, finding):
    if not condition:
        raise ValueError(finding)


def archived_body(case):
    refs = [Path(r["path"]) for r in case["sources"]]
    by_name = {p.name: p for p in refs}
    if "GROUP.json" in by_name:
        source = read(by_name["GROUP.json"])["cells"]["untouched"]["rows"]
    else:
        source = read(by_name["CELL.json"])["rows"]
    return next(row.get("result", row.get("value")) for row in source
                if row.get("label", row.get("step")) == "nearest")


def semantic(body):
    keys = ("result_kind", "status", "scope", "distance_m", "best_known_distance_m",
            "unit", "nearest_objects", "best_known_objects", "best_known_evidence",
            "focal", "measurement_semantics", "execution_authority")
    return canonical({key: body[key] for key in keys})


def cache_work(row):
    candidates = row["telemetry"]["work"]
    if isinstance(candidates, dict):
        return candidates
    return next(v for v in candidates if "kernel_calls" in v and "result_cache_hit" in v)


def check_row(row, expected, answer, arm_sha):
    value = row["result"]
    check(not row["tool_error"] and row["rpc_error"] is None, "ordinary reply errored")
    check(semantic(value) == semantic(expected), "same-source witness/rank/public meaning differs")
    check(value["binding"]["runtime_source_sha256"] == arm_sha, "unexpected active source")
    check(value["status"] == "complete" and value["unit"] == "m", "noncomplete nearest")
    check(value["distance_m"].hex() == float(answer["reported_m"]).hex(), "fixed exact distance differs")
    check(sorted(v["name"] for v in value["nearest_objects"]) == sorted(answer["nearest_all"]),
          "nearest objects or ties differ")
    coverage = value["coverage"]
    check(coverage.keys() == expected["coverage"].keys(), "public coverage fields differ")
    check(coverage["targets_excluding_focal"] == answer["directory_other_objects"]
          and coverage["distance_valid"] + coverage["strictly_excluded"] + coverage["unresolved"]
          == coverage["targets_excluding_focal"],
          "coverage partition incomplete")
    check(not value["unresolved"] and coverage["unresolved"] == 0, "unexpected unresolved")
    check(row["business_ns"] == row["body_decoded_ns"] - row["timing"]["started_ns"]
          and row["business_ns"] > 0, "ordinary duration mismatch")
    return coverage, cache_work(row)


def cell_data(folder, expected, answer, arm_sha):
    path = folder / "CELL.json"
    cell = read(path)
    check(cell["valid"] and len(cell["rows"]) == 2, "invalid ordinary cell")
    cold, warm = cell["rows"]
    if "label" in cold:
        check([cold["label"], warm["label"]] == ["cold", "warm"], "unexpected order within cell")
    cold_cov, cold_work = check_row(cold, expected, answer, arm_sha)
    warm_cov, warm_work = check_row(warm, expected, answer, arm_sha)
    check(not cold_work["result_cache_hit"] and cold_work["kernel_calls"] == cold_cov["distance_valid"],
          "cold initial actual solver count differs")
    check(warm_work["result_cache_hit"] and warm_work["kernel_calls"] == 0 and cold_cov == warm_cov,
          "natural repeat not from original retained result")
    cold_binding, warm_binding = (r["result"]["binding"] for r in (cold, warm))
    keys = ("scene_revision", "scene_fingerprint", "directory_sha256")
    check(all(cold_binding[k] == warm_binding[k] and cold_binding[k] for k in keys),
          "natural repeat changed scene dependency")
    return {
        "cell": file_pin(path), "cold_ns": cold["business_ns"], "warm_ns": warm["business_ns"],
        "cold_calls": cold_work["kernel_calls"], "warm_calls": warm_work["kernel_calls"],
        "coverage": cold_cov, "clock_bounds": [cold["timing"]["started_ns"], warm["body_decoded_ns"]],
        "source_binding": {k: cold_binding[k] for k in keys},
        "service_ns": cell["workflow_ns"], "payload_bytes": [cold["rx"]["bytes"], warm["rx"]["bytes"]],
        "cold_request_trace": cold["telemetry"]["spans"],
        "warm_request_trace": warm["telemetry"]["spans"],
        "new_proof": cold_work.get("preproof"),
        "measured_pair_ns": {oid: v["pair_elapsed_ns"] for oid, v in cold_work.get("pairs", {}).items()
                             if "pair_elapsed_ns" in v},
    }


def check_live(root, candidate_sha):
    oracle = private_truth()["cases"]
    rows = {}
    for family, case in oracle.items():
        expected = archived_body(case)
        pairs = []
        for index, order in enumerate(LIVE_ORDER, start=1):
            folder = root / family / f"round_{index:02}"
            a = cell_data(folder / "A", expected, case, BASE_SHA)
            b = cell_data(folder / "B", expected, case, candidate_sha)
            check(a["source_binding"] == b["source_binding"], "arms use different live geometry")
            first, second = (a, b) if order == "AB" else (b, a)
            check(first["clock_bounds"][1] <= second["clock_bounds"][0], "matched order differs")
            added = b["coverage"]["strictly_excluded"] - a["coverage"]["strictly_excluded"]
            check(added >= 0 and a["cold_calls"] - b["cold_calls"] == added,
                  "excluded objects counted as actual solves")
            proof = b["new_proof"]
            check(proof is not None and a["new_proof"] is None, "missing or spurious proof audit")
            check(proof["catalog_strictly_excluded"] == a["coverage"]["strictly_excluded"]
                  and proof["certified_strictly_excluded"] == added
                  and len(proof["certificates"]) == added, "certificate coverage or catalog disagrees")
            check(proof["source_binding"]["scene_fingerprint"] == b["source_binding"]["scene_fingerprint"]
                  and proof["source_binding"]["directory_sha256"] == b["source_binding"]["directory_sha256"],
                  "certificate was not made within its actual scene")
            check(proof["work_units"] <= proof["max_work_units"], "optional proof work over cap")
            pairs.append({
                "round": index, "order": order, "A": a, "B": b,
                "catalog_excluded": a["coverage"]["strictly_excluded"],
                "added_strict_excluded": added,
                "cold_fraction_saved": 1 - b["cold_ns"] / a["cold_ns"],
                "warm_fraction_saved": 1 - b["warm_ns"] / a["warm_ns"],
            })
        rows[family] = {
            "pairs": pairs,
            "cold_median_fraction_saved": statistics.median(r["cold_fraction_saved"] for r in pairs),
            "warm_median_fraction_saved": statistics.median(r["warm_fraction_saved"] for r in pairs),
            "cold_faster_count": sum(r["cold_fraction_saved"] > 0 for r in pairs),
        }
    g = rows["G508"]
    return rows, g["cold_faster_count"] >= 3 and g["cold_median_fraction_saved"] >= .20


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main", required=True, type=Path)
    parser.add_argument("--candidate-sha", required=True)
    parser.add_argument("--control-audit", required=True, type=Path)
    args = parser.parse_args()
    check(args.main.resolve().is_relative_to(RAW.resolve()), "outside study main-window scope")
    check(args.control_audit.resolve().is_relative_to(RAW.resolve()), "outside study control scope")
    controls = read(args.control_audit)
    check(controls["status"] == "pass", "ordinary correctness controls failed")
    ordinary = read(args.main / "RESULTS.json")
    check(ordinary["status"] == "pass", "ordinary harness did not validate all formal slots")
    pins_path = RAW / "candidate" / "PINS.json"
    check(read(pins_path)["source_sha256"] == args.candidate_sha, "wrong frozen candidate")
    families, screen = check_live(args.main, args.candidate_sha)
    print(save(RAW / "LIVE_GATE.json", {
        "status": "pass" if screen else "fail",
        "scope": "ordinary read-only host and separate correctness controls",
        "candidate_source_sha256": args.candidate_sha,
        "study_plan": file_pin(RAW / "STUDY_PLAN.json"),
        "candidate_pins": file_pin(pins_path),
        "pre_timing_freeze": file_pin(RAW / "PRE_TIMING_FREEZE.json"),
        "ordinary_results": file_pin(args.main / "RESULTS.json"),
        "quality_controls": file_pin(args.control_audit),
        "families": families,
        "allow_confirmed_eight_Pro_consumers": screen,
    }))


if __name__ == "__main__":
    main()

