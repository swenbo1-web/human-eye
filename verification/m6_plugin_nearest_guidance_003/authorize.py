"""Pin the single formal run to the genuine no-model client and wire checks."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path

from prepare import ENTRY, GUIDANCE, HERE, INSTALL, RAW, SEQUENCE, SOURCE, TRIAL, checked, pin, read, require, save


def gate(qualification, relay_check):
    plan = read(TRIAL)
    scope = read(checked(plan["scope"]))
    checked(plan["scoring_rules"])
    require(len(plan["slots"]) == 10 and plan["sequence"] == [list(row) for row in SEQUENCE],
            "formal case order changed")
    require(scope["candidate_source_sha256"] == SOURCE and checked(scope["installed"]) == INSTALL.resolve(),
            "private release identity changed")

    runtime = read(qualification)
    relay = read(relay_check)
    require(runtime["status"] == relay["status"] == "pass"
            and runtime["science_invocations"] == runtime["blender_started"] == relay["model_turns"] == 0,
            "both actual zero-model checks must pass")
    require(checked(runtime["source"]) == (HERE / "runtime/run.py").resolve()
            and checked(runtime["relay_source"]) == checked(relay["relay_source"]) == (HERE / "relay/relay.py").resolve()
            and checked(runtime["candidate"]) == checked(relay["installation"]) == INSTALL.resolve()
            and runtime["cli"]["sha256"] == scope["codex_executable"]["sha256"], "unbound source or launcher")
    require(relay["one_exact_catalog_prefix"] is True and relay["business_byte_parity"] is True,
            "actual production-wire check did not prove byte preservation")
    current = read(checked(runtime["catalogs"]))
    original = read(checked(read(ENTRY / "consumer/qualification_001/RESULT.json")["catalog"]))
    modified = deepcopy(original)
    modified["human_eye_scene_observe"]["description"] = GUIDANCE + " " + original["human_eye_scene_observe"]["description"]
    require(set(original) == set(scope["settings"]["model_tools"]) and current == {"A": original, "B": modified},
            "client catalog changed outside the one prepended sentence")
    sides = {}
    for arm, reference in runtime["sides"].items():
        sides[arm] = read(checked(reference))
        side = sides[arm]
        require(side["status"] == "pass" and not side["app_closed"]["pids"]
                and read(checked(side["catalog"])) == current[arm]
                and side["effective"]["tool_permissions"] == scope["settings"]["permissions"]
                and all(identity["identity_check"]["actual"]["source_sha256"] == SOURCE
                        for identity in side["startup_identity"]), "activation, approvals, or process proof differs")
    require(set(sides) == {"A", "B"}
            and sides["A"]["effective"]["features"] == sides["B"]["effective"]["features"]
            and sides["A"]["effective"]["settings"] == sides["B"]["effective"]["settings"],
            "effective model settings differ")
    return save(RAW / "FORMAL_RUN_GATE.json", {
        "status": "pass", "trial": pin(TRIAL), "qualification": pin(qualification), "relay_check": pin(relay_check),
        "scope": plan["scope"], "scoring_rules": plan["scoring_rules"], "candidate": pin(INSTALL),
        "formal_turn_limit": 10, "current_scene_only": True,
    })


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--qualification", type=Path, required=True)
    cli.add_argument("--relay-check", type=Path, required=True)
    args = cli.parse_args()
    print(gate(args.qualification, args.relay_check))
