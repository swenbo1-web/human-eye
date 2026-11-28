"""Bind completed real relay checks to the independently frozen oracle."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


CASES = {"tie": "X3", "partial": "C2", "referent": "C1"}


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    data = path.read_bytes()
    return {"path": str(path.resolve()), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def checked(ref):
    path = Path(ref["path"])
    actual = pin(path)
    if actual != ref:
        raise ValueError("evidence differs from frozen pointer: " + str(path))
    return path


def verify_case(path, case, truth):
    payload = read(path)
    if payload["case"] != case or payload["asset"] != truth["asset"]:
        raise ValueError("live check does not use the frozen source: " + case)
    row = {"record": pin(path), "case_id": truth["case_id"], "status": payload["status"]}
    scope_path = path.parent.parent / "SCOPE.json"
    scope = read(scope_path)
    checked(scope["relay"])
    checked(scope["controller"])
    if scope["cases"][case]["asset"] != truth["asset"]:
        raise ValueError("scope does not bind the same fixture: " + case)
    row["scope"] = pin(scope_path)
    row["relay"] = scope["relay"]
    if payload["status"] != "pass":
        return row
    comp = payload["comparison"]
    result = comp["geometry_at_same_live_scope"]
    checks = {
        "native_source_kept": payload["native_unchanged"] and payload["host_close"]["source_unchanged"],
        "owned_blender_recovered": payload["host_close"]["process_reaped"]
        and payload["host_close"]["status"] == "pass"
        and payload["host_close"]["released_port"]["any_listener"] is False,
        "installed_schema_and_common_catalog": comp["B_alias_descriptor_is_exact_installed_049"]
        and comp["common_catalog_is_exact"],
        "name_id_and_alias_match_common_output": comp["content_match_without_per_call_trace_id"],
        "fixed_live_session_cache_hit": comp["same_session_result_cache_verified"],
        "native_referent_usable_with_common_tools": comp["common_native_read_then_named_target"]
        if case == "referent" else True,
        "focal_from_frozen_truth": result["focal"]["name"] == truth["focal"],
        "known_best_and_distance": sorted(r["name"] for r in result["best_known_objects"])
        == sorted(truth["best_known_all"]) and result["best_known_distance_m"] == truth["distance_m"],
        "full_scope_and_unresolved_names": result["coverage"]["targets_excluding_focal"] == truth["coverage_total"]
        and sorted(r["name"] for r in result["unresolved"]) == sorted(truth["unknown_names"]),
        "expected_plain_result": result["unit"] == "m" and result["execution_authority"] is False,
    }
    if truth.get("expected_status") == "partial":
        checks["conclusion_does_not_overclaim"] = (
            result["status"] == "partial" and result["nearest_objects"] is None and result["distance_m"] is None
        )
    else:
        checks["conclusion_does_not_overclaim"] = (
            result["status"] == "complete"
            and sorted(r["name"] for r in result["nearest_objects"]) == sorted(truth["nearest_all"])
            and result["distance_m"] == truth["distance_m"]
        )
    row["checks"] = checks
    row["status"] = "pass" if all(checks.values()) else "fail"
    row["coverage"] = result["coverage"]
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-lock", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--prior", required=True, type=Path, action="append")
    for name in CASES:
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    lock = read(args.fixture_lock)
    if lock["status"] != "pass":
        raise ValueError("fixture lock has not passed")
    truth_path = checked(lock["truth"])
    oracle = {row["case_id"]: row for row in read(truth_path)["cases"]}
    rows = {name: verify_case(getattr(args, name), name, oracle[key]) for name, key in CASES.items()}
    if len({row["relay"]["sha256"] for row in rows.values()}) != 1:
        raise ValueError("pass cannot combine different relay implementations")
    summary = {
        "status": "pass" if all(row["status"] == "pass" for row in rows.values()) else "fail",
        "fixture_lock": pin(args.fixture_lock),
        "private_oracle": pin(truth_path),
        "prior_attempts": [{"receipt": pin(path), "status": read(path)["status"]} for path in args.prior],
        "cases": rows,
        "model_turns": 0,
    }
    with args.out.open("x", encoding="utf-8", newline="\n") as dest:
        json.dump(summary, dest, ensure_ascii=False, indent=2)
        dest.write("\n")
    print(json.dumps(pin(args.out)))
    return 0 if summary["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
