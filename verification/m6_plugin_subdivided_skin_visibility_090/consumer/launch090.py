"""Freeze the exact physical gate and original 089 prompts before either natural case."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import traceback

from app090 import (CONTRACT, EDITABLE, HERE, OBJECT, ORDER, PROMPTS, RAW, ROOT, STORAGE,
                    checked, execute, need, pin, put, read, was_closed)
from launch089 import code_pins as previous_controller
from receipt086 import tally as stock_tally
from cost079 import tally as usage_tally
from launch084 import actual_child_rows
from app084 import DECISION_ROLES

FROZEN_CANDIDATE = "45a3a8bd1fc725d0ea8596d63a901b40e913ba63"


def controllers():
    return {**previous_controller(), **{path.name: pin(path) for path in sorted(HERE.glob("*.py"))}}


def gate(out, args):
    physical = read(args.engineering)
    product = pin(args.candidate)
    controls = physical["real_registered_foreground_and_tied_layer_controls"]
    retained = physical["previous_128_ordinary_holdout_actual_regression"]["facts"]
    need(physical["status"] == "passed" and physical["natural_eligible"] is True and
         physical["candidate_commit"] == read(args.candidate)["product"]["commit"] == FROZEN_CANDIDATE and
         physical["products"]["candidate"] == product and len(controls) == 7 and
         all(row["scope_control_passed"] for row in controls.values()) and
         set(retained) == {"changed", "normal"} and
         all(row["same_material_and_measurement"] == row["total"] == 64 for row in retained.values()),
         "Exact physical, seven occlusion conditions and 128 retained or guarded comparisons are required")
    paths = {"dev": args.dev, "holdout": args.holdout, "plane": args.plane, "wind": args.wind}
    cold = {"dev": args.dev_cold, "holdout": args.holdout_cold}
    custody = read(args.app_custody)
    need(custody["status"] == "passed_actual_app_custody" and custody["actual_model_questions"] == 0 and
         {row["case"]: row["result"] for row in custody["lanes"]} == {name: pin(path) for name, path in paths.items()},
         "Independent App custody must match all four selected ordinary receipts")
    application = {}
    cases = {}
    for name, path in paths.items():
        preflight = read(path)
        lane = read(path.parent / "OWNED_INPUT.json")["cases"][name]
        need(preflight["status"] == "client_preflight_pass" and preflight["count_actual_turns"] == 0 and
             preflight["native_before"] == preflight["native_after"] and
             not preflight.get("submission_audit_failed") and not preflight.get("native_business_audit_failed") and
             was_closed(path.parent, preflight) and preflight["arm"] == "B" and
             lane["product"] == preflight["candidate"] == product, "Actual App gate incomplete for frozen product")
        if name in EDITABLE:
            qualifier = preflight["preflight"]["same_fixture_matched_point"]
            auth = read(checked(qualifier["trial_authorization"]))
            need(auth["native_physical_trial_eligible"] is True and auth["actual_axial_rms_gain_mm"] > .021 and
                 auth["product"] == product and auth["specimen"] == name and
                 auth["same_point_preparation"] == qualifier["source_ordinary_preparation"] and
                 not qualifier["prepare_only"] and len(qualifier["four_actual_originals"]) == 4 and
                 qualifier["initial_native_signature"] == qualifier["restored_native_signature"],
                 "Both retained editable use cases must independently pass native",)
            native = physical["final_B_actual_save_and_independent_reopen"][name]
            verify_render = read(cold[name])
            originals = {role: row for stage in verify_render["role_processes"].values()
                         for role, row in stage["actual_pictures"].items()}
            need(native["result"] == auth["native_save_result"] == verify_render["slot"] and
                 auth["native_saved_copy"] == native["actual_independently_verified_engineering_file"] == verify_render["actual_saved_source"]
                 and set(originals) == DECISION_ROLES and
                 all(row["same_source_geometry_and_camera"] and row["byte_identical_to_original"] and
                     row["pixel_identical_to_original"] for row in originals.values()),
                 "Cold independent rerender must match all four native original roles")
            for proof in (native["result"], auth["native_saved_copy"], *(row["reopen_rerender_png"] for row in originals.values())):
                checked(proof)
        else:
            need(preflight["preflight"]["unknown_material"]["repair_direction"] is None,
                 "Readonly App falsely gained a source-supported repair direction")
        application[name] = pin(path)
        if name in ORDER:
            need(lane["cap"] == 18 and lane["window_ns"] == 480_000_000_000 and lane["operator_m4"] == (name == "holdout")
                 and lane["new_strokes"] == int(name == "holdout") and lane["continuity"] == (name == "holdout"),
                 "A natural lane drifted from its exact shared clock, write limits, or source authority")
            cases[name] = lane
    plan = put(out / "PLAN.json", {"casebook": f"{CONTRACT}:{OBJECT}", "casebook_sha256": sha256(RAW).hexdigest(),
              "candidate": product, "physical": pin(args.engineering), "app_custody": pin(args.app_custody), "controller": controllers(),
              "independent_cold_rerender": {name: pin(path) for name, path in cold.items()},
              "order": list(ORDER), "storage": STORAGE, "prompts": list(PROMPTS), "actual_app": application, "cases": cases})
    return put(out / "SUMMARY.json", {"status": "passed", "plan": plan, "actual_model_turns": 0})


def model(out, args):
    gate_record = read(args.gate)
    plan = read(checked(gate_record["plan"]))
    execution = ROOT / "consumer/FORMAL_CLAIM.json"
    need(args.approve and gate_record["status"] == "passed" and not execution.exists() and
         plan["controller"] == controllers() and plan["order"] == list(ORDER) and
         plan["storage"] == STORAGE and plan["prompts"] == list(PROMPTS) and len(PROMPTS) == 2,
         "No revised, repeated or unconfirmed formal model tasks")
    for proof in (plan["candidate"], plan["physical"], plan["app_custody"],
                  *plan["independent_cold_rerender"].values(), *plan["actual_app"].values()):
        checked(proof)
    fixed = put(out / "PLAN.json", plan)
    put(execution, {"gate": pin(args.gate), "plan": fixed, "order": list(ORDER), "maximum_model_questions": 2})
    rows = {}
    for slot in ORDER:
        leaf = out / STORAGE[slot]
        result = execute(leaf, slot, plan["cases"][slot], "formal", read(checked(plan["actual_app"][slot])), fixed)
        rows[slot] = pin(leaf / "RESULT.json")
        if not was_closed(leaf, result):
            break
    actual = {slot: read(checked(record)) for slot, record in rows.items()}
    complete = all(slot in actual and actual[slot]["status"] == "turns_completed" and
                   actual[slot]["count_actual_turns"] == 1 and not actual[slot].get("submission_audit_failed")
                   for slot in ORDER) and bool(actual["holdout"].get("actual_model_user_front"))
    close = put(out / "SUMMARY.json", {"status": "passed" if complete else "partial_or_failed", "plan": fixed,
        "actual_turns": sum(row["count_actual_turns"] for row in actual.values()), "slots": rows,
        "unlaunched": [slot for slot in ORDER if slot not in rows], "status_is_transport_only": True})
    clocks, costs = {}, {}
    for slot, report in actual.items():
        leaf = out / STORAGE[slot]
        clocks[slot] = stock_tally(leaf, report)
        costs[slot] = usage_tally(leaf)
        costs[slot]["actual_nested_scene_business"] = actual_child_rows(leaf, report)
    put(out / "FORMAL_STOCK_AND_CLOCKS.json", {"iteration": close, "slots": clocks})
    put(out / "COSTS.json", {"summary": close, "plan": fixed, "slots": costs, "new_auxiliary_model_turns": 0})
    return complete


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("gate", "formal"))
    cli.add_argument("generation")
    for key in ("engineering", "candidate", "app-custody", "dev", "holdout", "plane", "wind", "dev-cold", "holdout-cold", "gate"):
        cli.add_argument("--" + key, type=Path)
    cli.add_argument("--approve", action="store_true")
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Preserve the original execution generation")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    try:
        completed = {"gate": gate, "formal": model}[args.phase](out, args)
    except Exception:
        put(out / "CONTROLLER_FAILURE.json", {"phase": args.phase, "traceback": traceback.format_exc(),
             "formal_claim_exists": (ROOT / "consumer/FORMAL_CLAIM.json").is_file()})
        raise
    raise SystemExit(0 if completed else 1)
