"""Run only the three unused original 016 positions on the qualified 003 input."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import traceback

from runtime_r1 import (CONTRACT, CYCLE, HERE, OLD_ROOT, OLD_SOURCE, ORIGINAL, PUBLIC, ROOT, RUNTIME, check, model,
                        need, now, old, pin, prepare_scope, public_fixture, read, save, untouched_slots)


PLAN = RUNTIME / "PLAN.json"
GATE = RUNTIME / "RUN_GATE.json"
FORMAL = RUNTIME / "formal_001"
PREVIOUS_PLAN = OLD_ROOT / "runtime/PLAN.json"
BASELINE = OLD_ROOT / "fixtures/private/NEUTRAL_003.json"
PREVIOUS_PLAN_SHA = "bcecde12b6c50ba71c90682bc3e4773eec2a793b976aaa8b0c3ede8702aeeba4"


def sources(extra):
    names = ("model_r1.py", "runtime_r1.py", "preflight_r1.py")
    preserved = ("audit_rules.md", "audit_capture.py", "audit_native_snapshot.py")
    return model.source_files([*(HERE / name for name in names), *(OLD_SOURCE / name for name in preserved), *extra])


def original_gates():
    need(pin(PREVIOUS_PLAN)["sha256"] == PREVIOUS_PLAN_SHA, "Preserved original plan changed")
    previous = read(PREVIOUS_PLAN)
    need(previous["operation_seconds"] == model.FORMAL_SECONDS == 540 and previous["tool_cap"] == model.CAP == 30
         and (previous["model"], previous["effort"]) == (model.MODEL, model.EFFORT),
         "R1 must retain original timing, model and authority")
    for name in ("preflight", "independent_reopen"):
        path = check(previous["gates"][name])
        result = read(path)
        need(result["status"] == "pass", "The original native read/write proof was not qualified")
        for item in old.core.contained_pins(result):
            check(item)
    return previous


def readiness(preflight, reopen):
    refs = {"preflight": pin(preflight), "independent_reopen": pin(reopen)}
    previous = original_gates()
    for record in refs.values():
        need(check(record).is_relative_to(ROOT.resolve()), "A live R1 qualification receipt escaped its own scope")
    plain, independent = (read(check(refs[name])) for name in ("preflight", "independent_reopen"))
    need(plain["status"] == independent["status"] == "pass" and plain["contract"] == CONTRACT
         and plain["fixture"] == pin(PUBLIC) and plain["prior_formal"] == pin(ORIGINAL)
         and plain["native_catalogs_equal"] and plain["same_native_material_and_local_texture_facts"]
         and plain["native"] == old.actual_native() and plain["model_submissions"] == 0, "Real R1 readiness missing")
    for document in (plain, independent):
        for item in old.core.contained_pins(document):
            check(item)
    catalogs = {arm: read(check(ref)) for arm, ref in plain["catalogs"].items()}
    historical = {arm: read(check(ref)) for arm, ref in previous["catalogs"].items()}
    need(catalogs == historical and set(plain["arms"]) == {"A", "B"}, "Original read, write or observation tool changed")
    for arm, ref in plain["arms"].items():
        path = check(ref)
        leaf = read(path)
        facts = leaf["status_gate"]["inspected"]
        owner = (path.parent / "native").resolve(strict=True)
        need(leaf["status"] == "pass" and leaf["arm"] == arm and leaf["model_submissions"] == 0
             and Path(facts["filepath"]).resolve(strict=True) == owner / "input.blend"
             and check(leaf["status_gate"]["saved"]) == owner / "result.blend",
             "R1 loaded or saved an unexpected path")
        for image in facts["images"]:
            actual = Path(image["resolved"]).resolve()
            for value in (image["filepath"], *image["paths"]):
                relative = value.replace("\\", "/")
                need(relative.startswith("//textures/") and (owner / relative[2:]).resolve() == actual
                     and actual.is_relative_to(owner / "textures"), "An actual packed hint resolved outside local textures")
    return refs, plain["catalogs"], plain["auditing_support"]


def freeze(preflight, reopen, extra):
    fixture = public_fixture()
    refs, catalogs, scoped = readiness(preflight, reopen)
    need(scoped == prepare_scope(), "Actual R1 managed audit support changed")
    save(PLAN, {"cycle_id": CYCLE, "contract": CONTRACT, "public_fixture": pin(PUBLIC), "prompt": fixture["prompt"],
                "asset": fixture["current_blend"], "guide": fixture["guide"], "view": fixture["view_config"],
                "prior_formal": pin(ORIGINAL), "prior_plan": pin(PREVIOUS_PLAN), "prior_qualification": original_gates()["gates"],
                "baseline": pin(BASELINE), "slots": untouched_slots(), "model": model.MODEL, "effort": model.EFFORT,
                "operation_seconds": model.FORMAL_SECONDS, "tool_cap": model.CAP, "remaining_model_submissions_cap": 3,
                "original_submissions_retained": 1, "total_formal_ceiling": 4,
                "owned_teardown_reserve_ns": model.TEARDOWN_NS, "send_margin_ns": model.SEND_MARGIN_NS,
                "same_native_tools": sorted(old.NATIVE_TOOLS), "gates": refs, "catalogs": catalogs,
                "auditing_support": scoped, "native": old.actual_native(), "sources": sources(extra),
                "cli": pin(old.ctl.r1.old_app.CLI), "shell_sandbox": "read-only", "approval_policy": "never",
                "desktop_config": pin(Path("D:/hefe/.codex/config.toml")),
                "desktop_hooks": pin(Path("D:/hefe/.codex/hooks.json"))})
    print(pin(PLAN), flush=True)


def verify():
    plan = read(PLAN)
    for item in old.core.contained_pins(plan):
        check(item)
    fixture = public_fixture()
    refs, catalogs, scoped = readiness(check(plan["gates"]["preflight"]), check(plan["gates"]["independent_reopen"]))
    need(plan["cycle_id"] == CYCLE and plan["contract"] == CONTRACT and plan["slots"] == untouched_slots()
         and plan["prompt"] == fixture["prompt"] and plan["asset"] == fixture["current_blend"]
         and plan["guide"] == fixture["guide"] and plan["view"] == fixture["view_config"]
         and plan["gates"] == refs and plan["catalogs"] == catalogs and plan["auditing_support"] == scoped == prepare_scope()
         and plan["native"] == old.actual_native() and plan["remaining_model_submissions_cap"] == 3
         and plan["original_submissions_retained"] == 1 and plan["total_formal_ceiling"] == 4
         and plan["operation_seconds"] == model.FORMAL_SECONDS and plan["tool_cap"] == model.CAP
         and plan["owned_teardown_reserve_ns"] == model.TEARDOWN_NS and plan["send_margin_ns"] == model.SEND_MARGIN_NS
         and plan["same_native_tools"] == sorted(old.NATIVE_TOOLS) and
         (plan["model"], plan["effort"]) == (model.MODEL, model.EFFORT)
         and all(ref in plan["sources"] for ref in sources([])), "Formal R1 frozen behavior changed")
    return plan, fixture


def authorize(explicit):
    need(explicit, "Explicit coordinator release required")
    plan, _ = verify()
    need(not FORMAL.exists(), "Three-cell continuation was already started")
    save(GATE, {"status": "pass", "cycle_id": CYCLE, "plan": pin(PLAN), "runner": pin(Path(__file__)),
                "independent_reopen": plan["gates"]["independent_reopen"], "remaining_submissions": 3,
                "explicit_coordinator_release": True, "at_ns": now()})
    print(pin(GATE), flush=True)


def uncertain(attempt, result):
    if result.get("submission_boundary_failure"):
        return "Actual prompt or turn cardinality ambiguous"
    if result.get("app_cleanup_failure"):
        app = result.get("app_close", {})
        cpu_file = attempt / "APP_CPU.json"
        if (not app.get("readers_joined") or app.get("pids") != [] or not cpu_file.exists()
                or read(cpu_file).get("active_processes") != 0):
            return "Application lifetime could not be resolved"
    if result.get("gui_cleanup_failure"):
        gui = result.get("blender_close", {})
        if not gui.get("process_reaped") or gui.get("released_port", {}).get("any_listener") is not False:
            return "Owned native process or endpoint lifetime could not be resolved"
        if not gui.get("source_unchanged"):
            return "Protected published source identity could not be verified"
    return None


def one_slot(row, plan, fixture, gui, support, catalog):
    folder = FORMAL / row["id"]
    folder.mkdir()
    attempts = []
    for number in (1, 2):
        attempt = folder / f"attempt_{number:03}"
        done = model.metered.attempt(attempt, row, plan, fixture, gui, support, catalog)
        attempts.append(pin(attempt / "RESULT.json"))
        halt = uncertain(attempt, done)
        if done["slot_consumed"] or halt:
            break
    value = {**row, "status": done["status"], "attempts": attempts, "receipt": attempts[-1],
             "observed_turn_submissions": done["observed_turn_submissions"],
             "slot_consumed": done["slot_consumed"], "halt": halt}
    save(folder / "RESULT.json", value)
    return value


def formal():
    plan, fixture = verify()
    gate = read(GATE)
    need(gate["status"] == "pass" and gate["cycle_id"] == CYCLE and gate["plan"] == pin(PLAN)
         and gate["runner"] == pin(Path(__file__)) and gate["explicit_coordinator_release"]
         and gate["remaining_submissions"] == 3, "No released exact three-cell continuation")
    FORMAL.mkdir(exist_ok=False)
    save(FORMAL / "OPEN.json", {"gate": pin(GATE), "plan": pin(PLAN), "controller_pid": os.getpid(),
                               "at_ns": now(), "slot_order": [row["id"] for row in plan["slots"]]})
    old.accounting.install(model.metered, old.ctl, model.client_account, save)
    start, results, failure = now(), [], None
    try:
        gui, support = old.prepare_gui(fixture)
        for row in plan["slots"]:
            if (FORMAL / "OPERATOR_STOP_BEFORE_NEXT.json").is_file():
                failure = "Operator requested stopping before the next immutable slot"
            if failure:
                results.append({**row, "status": "not_run_after_unresolved_boundary", "observed_turn_submissions": 0})
                continue
            result = one_slot(row, plan, fixture, gui, support, read(check(plan["catalogs"][row["arm"]])))
            results.append(result)
            if result["halt"]:
                failure = result["halt"]
    except Exception:
        failure = traceback.format_exc()
    finally:
        accounted = {row["id"] for row in results}
        for row in plan["slots"]:
            if row["id"] in accounted:
                continue
            attempts = list((FORMAL / row["id"]).glob("attempt_*"))
            submitted = sum(len(old.ctl.prior.observed_transmit(attempt)) for attempt in attempts)
            consumed = submitted > 0 or any((attempt / "SUBMISSION_INTENT.json").is_file() for attempt in attempts)
            results.append({**row, "status": "unknown_partial_attempt" if consumed else "not_run",
                            "observed_turn_submissions": submitted, "slot_consumed": consumed})
        submitted = sum(row["observed_turn_submissions"] for row in results)
        ending = {"status": "stopped" if failure else "complete", "failure": failure, "plan": pin(PLAN),
                  "gate": pin(GATE), "prior_formal": pin(ORIGINAL), "slots": results, "begin_ns": start, "end_ns": now(),
                  "model_turns_submitted": submitted, "all_original_positions_submitted": submitted + 1,
                  "paid_api_calls": 0,
                  "desktop_config_unchanged": pin(plan["desktop_config"]["path"]) == plan["desktop_config"],
                  "desktop_hooks_unchanged": pin(plan["desktop_hooks"]["path"]) == plan["desktop_hooks"]}
        save(FORMAL / "RESULT.json", ending)
        print(pin(FORMAL / "RESULT.json"), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    stage = cli.add_subparsers(dest="stage", required=True)
    draft = stage.add_parser("freeze")
    draft.add_argument("--preflight", type=Path, required=True)
    draft.add_argument("--reopen", type=Path, required=True)
    draft.add_argument("--source", type=Path, action="append", default=[])
    permit = stage.add_parser("authorize")
    permit.add_argument("--confirm-model-launch", action="store_true")
    stage.add_parser("formal")
    args = cli.parse_args()
    if args.stage == "freeze":
        freeze(args.preflight, args.reopen, args.source)
    elif args.stage == "authorize":
        authorize(args.confirm_model_launch)
    else:
        formal()
