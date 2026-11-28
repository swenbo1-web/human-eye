"""Bind the one eight-turn run to its exact app and engineering qualification."""
from __future__ import annotations

import argparse
from pathlib import Path

from prepare import HERE, INSTALL, RAW, SOURCE, TRIAL, checked, pin, read, require, save


def gate(qualification, relay_check):
    plan = read(TRIAL)
    scope = read(checked(plan["scope"]))
    require(len(plan["slots"]) == 8 and plan["sequence"] == [
        ["X1_pair", "AB"], ["B02_pair", "BA"], ["G508_pair", "BA"], ["X3_pair", "AB"]],
        "frozen order changed")
    require(pin(RAW / "private_score/TRUTH.json")["sha256"] == plan["truth_sha256"], "private accuracy key changed")
    q, live = read(qualification), read(relay_check)
    require(q["status"] == live["status"] == "pass"
            and q["science_invocations"] == q["blender_started"] == live["model_turns"] == 0,
            "both actual no-model checks must pass")
    require(all(live[k] for k in ("ordinary_catalog_byte_identical", "primary_requests_byte_identical",
                                  "production_facts_identical_except_live_trace_id",
                                  "original_engine_result_and_model_visible_body_verified"))
            and live["extra_scene_reads"] == 0 and live["native_scene_unchanged"]
            and live["actual_added_display_bytes"] > 0, "same-request zero-extra-read engineering check is missing")
    require(live["GUI_close"]["process_reaped"] and live["engine_source"] == SOURCE
            and checked(q["candidate"]) == checked(live["installed"]) == INSTALL.resolve(), "wrong engine or cleanup")
    require(checked(q["source"]) == (HERE / "runtime/run.py").resolve()
            and checked(q["relay_source"]) == checked(live["relay_source"]) == (HERE / "relay/relay.py").resolve(),
            "app and engineering did not use the same frozen display relay")
    require(q["cli"]["sha256"] == scope["codex_executable"]["sha256"], "host changed")
    source_catalog = read(checked(scope["stock_catalog"]))
    actual_catalogues = read(checked(q["catalogs"]))
    require(actual_catalogues == {"A": source_catalog, "B": source_catalog}, "only display fields may differ")
    for arm, ref in q["sides"].items():
        side = read(checked(ref))
        require(side["status"] == "pass" and not side["app_closed"]["pids"]
                and side["effective"]["tool_permissions"] == scope["settings"]["permissions"],
                "actual per-tool authority or process proof differs")
        require(all(identity["identity_check"]["actual"]["source_sha256"] == SOURCE
                    for identity in side["startup_identity"]), "different client production identity")
    return save(RAW / "FORMAL_RUN_GATE.json", {
        "status": "pass", "trial": pin(TRIAL), "qualification": pin(qualification), "relay_check": pin(relay_check),
        "scope": plan["scope"], "scoring_rules": plan["scoring_rules"], "formal_turn_limit": 8,
    })


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--qualification", type=Path, required=True)
    cli.add_argument("--relay-check", type=Path, required=True)
    args = cli.parse_args()
    print(gate(args.qualification, args.relay_check))
