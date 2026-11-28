"""Authorize exactly one natural Pro turn once both real entrance checks pass."""
from __future__ import annotations

import argparse
from pathlib import Path

from audit_consumer import LIVE_NAMES
from prepare import HERE, RAW, SOURCE, checked, pin, read, require, save


def gate(engineering, qualification):
    plan_file = RAW / "CONSUMER_PLAN.json"
    plan = read(plan_file)
    require(checked(plan["scope"]) == (RAW / "SCOPE.json").resolve(), "wrong frozen model scope")
    for key in ("asset", "native"):
        checked(plan[key])
    candidate = RAW / "candidate" / "PINS.json"
    identity = read(candidate)
    source = identity["source_sha256"]
    require(identity["status"] == "installed_identity_verified"
            and identity["baseline_source_sha256"] == SOURCE
            and identity["changed_sources"] == ["human_eye_plugin/live_spatial_mcp.py"]
            and identity["arm"]["source_sha256"] == source, "candidate changed outside the frozen product entry")
    checked(identity["wheel"])
    checked(identity["launcher"])

    eng = read(engineering)
    require(eng["status"] == "pass" and eng["model_turns"] == 0
            and set(eng["cases"]) == {"X3", "C2"} and all(row["status"] == "pass" for row in eng["cases"].values()),
            "real engineering gate has not passed")
    scope = read(checked(eng["scope"]))
    require(scope["direct_production_stdio"] and scope["installs"]["candidate"]["source_sha256"] == source,
            "engineering used a foreign installation or indirect service")
    require(scope["installs"]["original"]["source_sha256"] == SOURCE, "engineering did not run accepted original 049")

    q = read(qualification)
    effective = q["effective"]
    require(q["status"] == "pass" and q["science_invocations"] == q["blender_started"] == 0
            and checked(q["installed"]) == candidate.resolve()
            and checked(q["source"]) == (HERE / "consumer" / "run.py").resolve()
            and set(read(checked(q["catalog"]))) == LIVE_NAMES
            and effective["approval_policy"] == "never" and effective["sandbox_mode"] == "read-only"
            and effective["tools"]["human_eye_transform"] == effective["tools"]["human_eye_clearance_segment"] == "prompt"
            and effective["tools"]["human_eye_surface_nearest"] == "approve",
            "full catalog or read-only authority not qualified on current direct client")
    return save(RAW / "CONSUMER_RUN_GATE.json", {
        "status": "pass", "plan": pin(plan_file), "candidate": pin(candidate),
        "engineering": pin(engineering), "qualification": pin(qualification),
        "actual_pro_turn_cap": 1, "candidate_source": source,
    })


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--engineering", type=Path, required=True)
    cli.add_argument("--qualification", type=Path, required=True)
    args = cli.parse_args()
    print(gate(args.engineering, args.qualification))
