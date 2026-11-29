"""Run eight isolated recovery cells on the established direct Pro client."""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
from freeze import (ACTIVATION, EFFORT, MODEL, ORDER, PLAN, RAW, ROOT, TOOL,
                    checked, digest_text, make_prompt, pin, read, save)

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parents[1] / "m6_plugin_first_call_models_008/runtime/run.py"
CANDIDATE = ROOT / "candidate/PINS.json"
CANDIDATE_VERSION = "9.7.2+k049ne002mm006arg009"
BASELINE = ACTIVATION / "OFFICIAL_INSTALL.json"
GATE = RAW / "RUN_GATE.json"
FORMAL = RAW / "formal_001"
SOURCE_A = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"

spec = importlib.util.spec_from_file_location("nearest_argument_recovery_009_prior", PREVIOUS)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
need, now = prior.need, prior.NOW


def read_plan():
    plan = read(PLAN)
    need(plan["cycle_id"] == ROOT.name and plan["model"] == MODEL and plan["effort"] == EFFORT
         and plan["session_seconds"] == prior.entry.SECONDS and plan["tool_limit"] == prior.entry.CAP,
         "Frozen cycle, model or existing budgets changed")
    for key in ("catalog", "scope", "official_identity", "codex_executable", "private_truth",
                "historical_008", "historical_008_inputs"):
        checked(plan[key])
    expected = []
    for group, (variant, arms) in enumerate(ORDER, 1):
        for position, arm in enumerate(arms, 1):
            expected.append({"slot": f"s{len(expected)+1:02d}", "group": group, "position": position,
                             "case_id": variant, "arm": arm, "model": MODEL})
    need(plan["slots"] == expected and plan["pro_sessions_cap"] == len(expected) == 8,
         "Fixed pair order or denominator drifted")
    for variant, case in plan["cases"].items():
        for key in ("asset", "native"):
            checked(case[key])
        for key in ("formal_receipt", "call_evidence"):
            checked(case["history"][key])
        old = read(checked(case["history"]["call_evidence"]))["calls"][0]
        args = case["original_arguments"]
        request = {"name": TOOL, "arguments": args}
        need(old["tool"] == TOOL and old["arguments"] == args and case["frozen_first_tool_params"] == request
             and ("session_id" in args) == (variant == "explicit")
             and case["prompt"] == make_prompt(request, case["original_question"])
             and digest_text(case["prompt"]) == case["prompt_sha256"], "Frozen prompt or first historical call changed")
    return plan


def pinned_arms(plan, binding=CANDIDATE):
    installed_a = prior.service(plan)
    installed_b = prior.entry.previous.installed(binding)
    candidate = read(binding)
    need(candidate["status"] == "installed_identity_verified" and installed_b["source_file_count"] == 145
         and installed_b["version"] == CANDIDATE_VERSION and installed_b["source_sha256"] != SOURCE_A
         and plan["A_source_sha256"] == installed_a["source_sha256"] == SOURCE_A
         and installed_b["command_prefix"][0] == installed_a["command_prefix"][0],
         "Candidate is not the approved fixed installation on the same interpreter")
    return {"A": installed_a, "B": installed_b}


def preflight(generation):
    folder = RAW / generation
    folder.mkdir(parents=True, exist_ok=False)
    result = {"status": "fail", "model": MODEL, "effort": EFFORT, "began_ns": now(),
              "model_turns_submitted": 0, "paid_api_calls": 0, "blender_started": 0, "arms": {}}
    try:
        plan = read_plan()
        result.update(plan=pin(PLAN), source=pin(Path(__file__)), reused_runtime=pin(PREVIOUS),
                      candidate=pin(CANDIDATE))
        for label, arm in pinned_arms(plan).items():
            leaf = folder / label
            actual = prior.app_preflight(leaf, arm, "actual_zero_turn_thread_and_installed_stdio", MODEL)
            result["arms"][label] = pin(leaf / "RESULT.json")
            need(actual["status"] == "pass" and actual["model_turns_submitted"] == 0
                 and actual["blender_started"] is False and actual["availability"][MODEL],
                 "Zero-turn check did not qualify " + label)
        result["status"] = "pass"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        result["ended_ns"] = now()
        save(folder / "RESULT.json", result)
    print(folder / "RESULT.json", result["status"], flush=True)
    return result["status"] == "pass"


def root_grant():
    grant = read(GATE)
    need(grant["status"] == "pass" and checked(grant["plan"]) == PLAN.resolve()
         and checked(grant["runner"]) == Path(__file__).resolve()
         and checked(grant["candidate"]) == CANDIDATE.resolve(), "Experiment gate bound to wrong plan or source")
    engineering = read(checked(grant["engineering"]))
    ready = read(checked(grant["readiness"]))
    need(ready["status"] == engineering["status"] == "pass" and ready["candidate"] == grant["candidate"]
         and ready["model_turns_submitted"] == ready["blender_started"] == 0, "Gates did not pass before model turns")
    need(ready["source"] == grant["runner"] and ready["plan"] == grant["plan"]
         and ready["reused_runtime"] == pin(PREVIOUS), "Readiness did not exercise the same client")
    for ref in ready["arms"].values():
        need(read(checked(ref))["status"] == "pass", "A/B readiness evidence absent")
    return grant


def formal():
    grant = root_grant()
    plan = read_plan()
    arms = pinned_arms(plan, checked(grant["candidate"]))
    native, gui, provider, _, support = prior.entry.previous.geometry_settings()
    gui.PRIVATE = RAW
    gui.CYCLE = provider.CYCLE = prior.CYCLE = ROOT.name
    gui.ASSET_SHAS = {case["asset"]["sha256"]: case["case_id"] for case in plan["cases"].values()}
    prior.PLAN, prior.GATE = PLAN, GATE
    geometry = (native, gui, provider, None, support)
    FORMAL.mkdir(parents=True, exist_ok=False)
    report = {
        "status": "running", "started_ns": now(), "clock": "perf_counter_ns", "gate": pin(GATE),
        "plan": pin(PLAN), "runner": pin(Path(__file__)), "reused_runtime": pin(PREVIOUS),
        "source_sha256_by_arm": {key: arm["source_sha256"] for key, arm in arms.items()},
        "arm_installation": {"A": pin(BASELINE), "B": pin(CANDIDATE)},
        "slots": [], "original_slots": 8, "paid_api_calls": 0,
    }
    save(FORMAL / "OPEN.json", report)
    stop = None
    incomplete = None
    try:
        for spec in plan["slots"]:
            slot = {**spec, "case": spec["case_id"], "status": None, "receipt": None, "attempts": []}
            incomplete = slot
            report["slots"].append(slot)
            if stop:
                slot["status"] = "not_run_after_incomplete_resource_cleanup"
            else:
                prior.ACTIVATION_PROOF = BASELINE if spec["arm"] == "A" else CANDIDATE
                case = plan["cases"][spec["case_id"]]
                for generation in (1, 2):
                    folder = FORMAL / spec["slot"] / f"attempt_{generation:03d}"
                    result = prior.run_attempt(folder, slot, case, plan, arms[spec["arm"]], geometry)
                    slot["receipt"] = pin(folder / "RESULT.json")
                    slot["attempts"].append(slot["receipt"])
                    cleanup_risk = any(item["stage"] in {"app_cleanup", "gui_cleanup"}
                                       for item in result["failures"])
                    if cleanup_risk:
                        stop = "owned_cleanup_not_verified"
                    if result.get("slot_consumed") or cleanup_risk:
                        break
                slot["status"] = result["status"]
                slot["science_invocations"] = result["science_invocations"]
                slot["slot_consumed"] = result["slot_consumed"]
                slot["reason"] = prior.systemic(result)
            save(FORMAL / f"{slot['slot']}.json", slot)
            incomplete = None
    except Exception:
        stop = "controller"
        report["controller_error"] = traceback.format_exc()
        if incomplete:
            incomplete["status"] = "unsealed_controller_failure"
            # Submission intent still freezes this slot even if its receipt could not be saved.
            launches = sorted((FORMAL / incomplete["slot"]).glob("attempt_*"))
            incomplete["science_invocations"] = sum(len(prior.observed_transmit(path)) for path in launches)
            incomplete["slot_consumed"] = bool(incomplete["science_invocations"]) or any(
                (path / "SUBMISSION_INTENT.json").is_file() for path in launches)
    finally:
        present = {slot["slot"] for slot in report["slots"]}
        for slot in plan["slots"]:
            if slot["slot"] not in present:
                report["slots"].append({**slot, "status": "not_run_after_controller_failure",
                                        "receipt": None, "attempts": []})
        report["ended_ns"] = now()
        report["stop"] = stop
        report["status"] = "complete" if stop is None else "stopped"
        report["submitted"] = sum(slot.get("science_invocations", 0) for slot in report["slots"])
        report["consumed"] = sum(bool(slot.get("slot_consumed")) for slot in report["slots"])
        report["by_status"] = dict(Counter(slot["status"] for slot in report["slots"]))
        save(FORMAL / "RESULT.json", report)
    print(FORMAL / "RESULT.json", report["status"], report["submitted"], flush=True)
    return report["status"] == "complete"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preflight", "formal"))
    parser.add_argument("--preflight-name", choices=("preflight_001", "preflight_002"), default="preflight_001")
    arguments = parser.parse_args()
    raise SystemExit(0 if (preflight(arguments.preflight_name) if arguments.stage == "preflight" else formal()) else 1)
