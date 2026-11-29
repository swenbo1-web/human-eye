"""Freeze, authorize and run the eight 014 one-shot Pro slots."""
from __future__ import annotations

import argparse
from pathlib import Path

from runtime014 import (BROKER, CATALOG_013, CONTRACT, CYCLE, HERE, MODE, PROMPT, PUBLIC_FREEZE,
                        ROOT, RUNTIME, RUNNER_SOURCE, TOOLS, check, core, ctl, need, now, pin,
                        public_schedule, read, save)


PLAN = RUNTIME / "PLAN.json"
GATE = RUNTIME / "RUN_GATE.json"
FORMAL = RUNTIME / "formal_001"


def sources(extra):
    # The original controller includes its stable transport, vision, metrics and cleanup dependencies.
    local = ("runtime014.py", "preflight014.py", "native014.py", "recheck.py", "process_cost.py",
             "score_RULES.md", "RECHECK_RULES.md")
    return core.pinned_runtime_sources([RUNNER_SOURCE, Path(__file__), BROKER["B"],
                                       *(HERE/name for name in local), *extra])


def receipt_at(path, scope):
    out = pin(path)
    need(check(out).is_relative_to((ROOT/scope).resolve()), "Gate receipt escaped this cycle")
    return out


def preflight_gate(path):
    ref = receipt_at(path, "runtime")
    result = read(check(ref))
    need(result["status"] == "pass" and result["model_submissions"] == 0
         and result["contract"] == CONTRACT and result["broker"] == {arm: pin(BROKER[arm]) for arm in "AB"}
         and set(result["archived_013_requests_reproduced"]) == {"s02", "s03", "s06", "s07"}
         and result["both_app_arms"] == ["A", "B"], "Zero-turn exact 014 app readiness missing")
    catalogs = result["catalogs"]
    need(set(catalogs) == {"A", "B"} and all(read(check(p)) == read(CATALOG_013) for p in catalogs.values()),
         "Actual 014 thread tools or authority differ from the original plugin")
    for p in core.contained_pins(result):
        check(p)
    return ref, catalogs


def engineering_gate(path):
    ref = receipt_at(path, "engineering")
    value = read(check(ref))
    need(value.get("status") == "pass", "Independent 014 engineering gate not passed")
    if value.get("contract") is not None:
        need(value["contract"] == CONTRACT, "Independent engineering qualified another contract")
    for p in core.contained_pins(value):
        check(p)
    return ref


def freeze(engineering, preflight, extra):
    published, rows = public_schedule()
    readiness, tools = preflight_gate(preflight)
    qualified = engineering_gate(engineering)
    data = {"cycle_id": CYCLE, "contract_commit": CONTRACT, "mode": MODE, "engineering": qualified,
            "readiness": readiness, "catalogs": tools, "public_fixture": pin(core.PUBLIC),
            "public_freeze": pin(PUBLIC_FREEZE), "reference": published["reference"], "camera": published["camera"],
            "slots": rows, "prompt": PROMPT, "model": ctl.MODEL, "effort": ctl.EFFORT,
            "tool_cap": core.CAP, "model_seconds": core.SECONDS, "budget_formal_submissions": 8,
            "approval_policy": "never", "sandbox": "read-only", "tool_approvals": {arm: sorted(TOOLS) for arm in "AB"},
            "cli": pin(ctl.r1.old_app.CLI), "python": pin(ctl.OFFICIAL_PYTHON),
            "desktop_config": pin(Path("D:/hefe/.codex/config.toml")),
            "desktop_hooks": pin(Path("D:/hefe/.codex/hooks.json")),
            "source_files": sources(extra), "private_reviewer_resources_in_child": False}
    RUNTIME.mkdir(parents=True, exist_ok=True)
    save(PLAN, data)
    print(pin(PLAN), flush=True)


def verify():
    value = read(PLAN)
    for ref in core.contained_pins(value):
        check(ref)
    published, rows = public_schedule()
    ready, tools = preflight_gate(check(value["readiness"]))
    qualified = engineering_gate(check(value["engineering"]))
    need(value["cycle_id"] == CYCLE and value["contract_commit"] == CONTRACT and value["reference"] == published["reference"]
         and value["camera"] == published["camera"] and value["slots"] == rows and value["prompt"] == PROMPT
         and value["mode"] == MODE and value["engineering"] == qualified and value["readiness"] == ready
         and value["catalogs"] == tools and value["model"] == ctl.MODEL and value["effort"] == ctl.EFFORT
         and value["tool_approvals"] == {p:sorted(TOOLS) for p in "AB"}
         and value["tool_cap"] == core.CAP and value["model_seconds"] == core.SECONDS
         and value["budget_formal_submissions"] == 8 and value["cli"] == pin(ctl.r1.old_app.CLI),
         "Frozen runtime parameters changed")
    need(all(item in value["source_files"] for item in sources([])), "Formal runtime sources were not frozen")
    return value


def authorize(confirmed):
    need(confirmed, "Explicit gate release required")
    plan = verify()
    need(not FORMAL.exists(), "Formal slot directory already exists")
    save(GATE, {"status": "pass", "cycle_id": CYCLE, "mode": MODE, "plan": pin(PLAN),
                "corrected_launcher_smoke": plan["readiness"], "runner": pin(Path(__file__)),
                "maximum_new_submissions": 8, "isolated_window_confirmed_by_authorizer": True,
                "at_ns": now()})
    print(pin(GATE), flush=True)


def formal():
    from process_cost import install

    plan = verify()
    core.CYCLE, core.RAW, core.RUNTIME = CYCLE, ROOT, RUNTIME
    core.PLAN, core.GATE, core.FORMAL = PLAN, GATE, FORMAL
    core.SMOKE = check(plan["readiness"]).parent
    core.verified_plan = verify
    # The prior controller checks its own __file__ to bind each gate and holds the
    # acquired one-shot lock until final outcome. Its actual code is unchanged.
    core.__file__ = str(Path(__file__).resolve())
    install(core, ctl, core.client, save)
    core.run_formal()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="stage", required=True)
    draft = commands.add_parser("freeze")
    draft.add_argument("--engineering", required=True, type=Path)
    draft.add_argument("--preflight", required=True, type=Path)
    draft.add_argument("--source", action="append", type=Path, default=[])
    open_formal = commands.add_parser("authorize")
    open_formal.add_argument("--confirm-model-launch", action="store_true")
    commands.add_parser("formal")
    args = cli.parse_args()
    if args.stage == "freeze":
        freeze(args.engineering, args.preflight, args.source)
    elif args.stage == "authorize":
        authorize(args.confirm_model_launch)
    else:
        formal()


if __name__ == "__main__":
    main()
