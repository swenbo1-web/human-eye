"""Freeze and run only the eight designated read-only Sol/medium observations."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from runtime015 import (BROKER, CONTRACT, CYCLE, HERE, MODE, PROMPT, PUBLIC, RECHECK, ROOT, RUNNER, RUNTIME,
                        TOOLS, check, core, ctl, need, now, pin, public_schedule, read, save)


PLAN = RUNTIME / "PLAN.json"
GATE = RUNTIME / "RUN_GATE.json"
FORMAL = RUNTIME / "formal_001"
RULES = HERE / "RULES.md"
CASES = {"p01", "p02", "p03", "p04", "normal", "occlusion"}


def runtime_sources(extra):
    files = ["runtime015.py", "model015.py", "preflight015.py", "qualify015.py",
             "broker015.py", "native015.py", "direction.py", RULES.name]
    prior = ["broker014.py", "native014.py", "recheck.py", "process_cost.py"]
    return core.pinned_runtime_sources([RUNNER, *(HERE/name for name in files), *(RECHECK/name for name in prior), *extra])


def receipt_at(path, folder):
    receipt = pin(path)
    need(check(receipt).is_relative_to(folder.resolve()), "Gate escaped its cycle scope")
    return receipt


def readiness(path, fixture):
    ref = receipt_at(path, RUNTIME)
    data = read(check(ref))
    need(data["status"] == "pass" and data["contract"] == CONTRACT and data["mode"] == MODE
         and data["public_fixture"] == fixture and data["model_submissions"] == 0 and not data["halted"]
         and set(data["cases"]) == CASES and data["catalog_equal"] and data["sources_unchanged"],
         "The actual both-arm zero-turn gate is missing")
    for pinned in core.contained_pins(data):
        check(pinned)
    for pair in data["cases"].values():
        need(set(pair) == {"A", "B"}, "Incomplete real App Server case")
        for arm, p in pair.items():
            path = check(p)
            cell = read(path)
            need(cell["status"] == "pass" and cell["variant"] == arm and cell["model_submissions"] == 0
                 and not cell["unexpected_blends"] and cell["gui_close"]["source_unchanged"]
                 and cell["gui_close"]["owned_copy_unchanged"]
                 and cell["gui_close"]["process_reaped"] and not cell["gui_close"]["released_port"]["any_listener"],
                 "Readiness did not qualify both closed read-only paths")
            binding = read(path.parent / "LAUNCH_BINDING.json")
            need(binding["broker"] == pin(BROKER), "Actual preflight used a different broker")
            check(cell["gui_close"]["exit_cache"])
    catalogs = data["catalogs"]
    need(set(catalogs) == {"A", "B"} and read(check(catalogs["A"])) == read(check(catalogs["B"]))
         and set(read(check(catalogs["A"]))) == TOOLS, "Both variants must present identical actual four-tool catalog")
    return ref, catalogs


def engineering(path):
    ref = receipt_at(path, ROOT / "engineering")
    data = read(check(ref))
    need(data.get("status") == "pass" and data.get("contract", CONTRACT) == CONTRACT,
         "Independent actual-source observations must qualify")
    for p in core.contained_pins(data):
        check(p)
    return ref


def freeze(fixture, preflight, gate, extra):
    published, _, rows = public_schedule(fixture)
    published_pin = pin(fixture)
    actual, catalogs = readiness(preflight, published_pin)
    independent = engineering(gate)
    data = {"cycle_id": CYCLE, "contract_commit": CONTRACT, "mode": MODE, "public_fixture": published_pin,
            "readiness": actual, "engineering": independent, "catalogs": catalogs, "rules": pin(RULES),
            "camera": published["camera"], "slots": rows, "prompt": PROMPT, "model": ctl.MODEL, "effort": ctl.EFFORT,
            "tool_cap": core.CAP, "model_seconds": core.SECONDS, "budget_formal_submissions": 8,
            "approval_policy": "never", "sandbox": "read-only", "tool_approvals": {arm: sorted(TOOLS) for arm in "AB"},
            "cli": pin(ctl.r1.old_app.CLI), "python": pin(ctl.OFFICIAL_PYTHON),
            "desktop_config": pin(Path("D:/hefe/.codex/config.toml")),
            "desktop_hooks": pin(Path("D:/hefe/.codex/hooks.json")),
            "source_files": runtime_sources(extra), "private_reviewer_resources_in_child": False}
    RUNTIME.mkdir(parents=True, exist_ok=True)
    save(PLAN, data)
    print(pin(PLAN), flush=True)


def verify():
    plan = read(PLAN)
    for p in core.contained_pins(plan):
        check(p)
    publication, _, rows = public_schedule(check(plan["public_fixture"]))
    observed, catalogs = readiness(check(plan["readiness"]), plan["public_fixture"])
    independent = engineering(check(plan["engineering"]))
    need(plan["cycle_id"] == CYCLE and plan["contract_commit"] == CONTRACT and plan["mode"] == MODE
         and plan["prompt"] == PROMPT and plan["camera"] == publication["camera"] and plan["slots"] == rows
         and plan["readiness"] == observed and plan["engineering"] == independent and plan["catalogs"] == catalogs
         and plan["rules"] == pin(RULES) and plan["model"] == ctl.MODEL and plan["effort"] == ctl.EFFORT
         and plan["tool_approvals"] == {arm: sorted(TOOLS) for arm in "AB"} and plan["budget_formal_submissions"] == 8
         and plan["model_seconds"] == core.SECONDS and plan["tool_cap"] == core.CAP
         and plan["cli"] == pin(ctl.r1.old_app.CLI) and plan["python"] == pin(ctl.OFFICIAL_PYTHON),
         "Formal fixture, route, tools or rules changed")
    need(all(p in plan["source_files"] for p in runtime_sources([])), "Runtime source pin absent")
    return plan


def authorize(confirm):
    need(confirm, "Explicit coordinator release required")
    plan = verify()
    need(not FORMAL.exists(), "Formal slot directory already exists")
    save(GATE, {"status": "pass", "cycle_id": CYCLE, "mode": MODE, "plan": pin(PLAN),
                "corrected_launcher_smoke": plan["readiness"], "runner": pin(Path(__file__)),
                "maximum_new_submissions": 8, "isolated_window_confirmed_by_authorizer": True,
                "at_ns": now()})
    print(pin(GATE), flush=True)


def formal():
    sys.path.insert(0, str(RECHECK))
    from process_cost import install

    plan = verify()
    core.CYCLE, core.RAW, core.RUNTIME = CYCLE, ROOT, RUNTIME
    core.PLAN, core.GATE, core.FORMAL = PLAN, GATE, FORMAL
    core.SMOKE = check(plan["readiness"]).parent
    core.verified_plan = verify
    # The reused one-shot controller verifies the pinned entry of the current cycle.
    core.__file__ = str(Path(__file__).resolve())
    install(core, ctl, core.client, save)
    core.run_formal()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="stage", required=True)
    draft = commands.add_parser("freeze")
    draft.add_argument("--fixture", type=Path, default=PUBLIC)
    draft.add_argument("--engineering", required=True, type=Path)
    draft.add_argument("--preflight", required=True, type=Path)
    draft.add_argument("--source", type=Path, action="append", default=[])
    permit = commands.add_parser("authorize")
    permit.add_argument("--confirm-model-launch", action="store_true")
    commands.add_parser("formal")
    args = cli.parse_args()
    if args.stage == "freeze":
        freeze(args.fixture, args.preflight, args.engineering, args.source)
    elif args.stage == "authorize":
        authorize(args.confirm_model_launch)
    else:
        formal()
