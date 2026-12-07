"""Gate 091's one allowed natural question on closed native and App evidence."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import re
import subprocess
import traceback

from app091 import (ACTIVE_LANE, BOOK, BOOK_BYTES, CONSUMER, CONTRACT, HERE, BOOK_PATH, check_positive_save,
                    checked, execute, frozen_inputs, lane_for, need, pin, prior, put, read)
from launch089 import code_pins as inherited_controllers
from launch084 import actual_child_rows
from receipt086 import tally as stock_tally
from cost079 import tally as usage_tally

CANDIDATE = "aaa07d3dc734b15d62c7b54e36535ebbd838224f"
DECISION_ROLES = {"closeup_before", "closeup_preview", "portrait_before", "portrait_preview"}


def controllers():
    return {**inherited_controllers(),
            "app090.py": pin(Path(prior.__file__)),
            "app091.py": pin(HERE / "app091.py"), "launch091.py": pin(HERE / "launch091.py")}


def second_effect(second_a, second_b, product):
    a, b = read(second_a), read(second_b)
    need(a["status"] == b["status"] == "completed" and a["case"] == b["case"] == "second" and
         a["arm"] == "A" and b["arm"] == "B" and b["product"] == product and
         read(checked(a["product"]))["product"]["commit"] == "45a3a8bd1fc725d0ea8596d63a901b40e913ba63" and
         a["genuine_original"] == b["genuine_original"] and a["gallery"] == b["gallery"],
         "The second frozen material site requires real, matched A and B trials")
    holdout_path = Path(BOOK_PATH).with_name("HOLDOUT.json").as_posix()
    held_bytes = subprocess.check_output(["git", "show", f"{BOOK['holdout_lock_commit']}:{holdout_path}"], cwd=HERE)
    need(sha256(held_bytes).hexdigest() == BOOK["holdout_sha256"], "Independent second-point lock changed")
    held = json.loads(held_bytes)["endpoints"]
    for row in (a, b):
        prepare = read(checked(row["trial"]["preparation"]))
        source_dirs = read(checked(row["gallery"]))["cases"]["artec"]["sources"]
        need(all(prepare["request"][key]["image_ref"] == source_dirs[side]["views"]["front"]["image_ref"]
                 == held[side]["registration_image"] and prepare["request"][key]["pixel"] == held[side]["pixel_xy"] and
                 source_dirs[side]["source"]["sha256"] == held[side]["asset"]["sha256"]
                 for key, side in (("target", "current"), ("reference", "historical"))),
             "Second-site physical reuse did not keep the original two native material endpoints")
        need(row["closed"]["process_reaped"] and not row["closed"]["released_port"]["any_listener"] and
             row["source_unchanged"] and row["trial"]["actual_524_measurement"]["frozen_unmarked_faces"] == 524,
             "A second-site trial has no real quality result or did not leave its owner")
    for motion in ("normal_licensed_moved", "unlicensed_moved"):
        need(b["trial"]["actual_524_measurement"][motion] == 0, "Second site violates protection")
    native = b["trial"]["actual_524_measurement"]
    need(not any(native["hard_protected_moved"].values()) and native["folds"]["status"] == "passed" and
         native["axial_gain_mm"] > .021 and b["trial"]["meets_effect_and_protection_gate"],
         "Second site did not meet the fixed 524-face gate")
    return {"reference_A_result": pin(second_a), "actual_B_result": pin(second_b),
            "locked_b_axial_rms_gain_mm": native["axial_gain_mm"]}


def gate(out, args):
    product = pin(args.candidate)
    custody = read(args.app)
    lane_paths = {row["case"]: row for row in custody["lanes"]}
    need(read(args.candidate)["product"]["commit"] == CANDIDATE and
         custody["status"] == "passed_actual_app_custody" and custody["actual_model_questions"] == 0 and
         len(lane_paths) == len(custody["lanes"]) == 2 and set(lane_paths) == {ACTIVE_LANE, "plane"} and
         all(row["product"] == product for row in custody["lanes"]),
         "Current binary and zero-model App qualifications must match")
    app_main = lane_paths[ACTIVE_LANE]
    source = app_main["measured_trial"]
    app_plane = lane_paths["plane"]
    physical = check_positive_save(args.main_save, product)
    need(app_main["native_midpoint_and_coordinate_match"] and
         read(checked(source["trial_authorization"])) == physical and
         len(source["four_actual_originals"]) == 4 and
         source["initial_native_signature"] == source["restored_native_signature"] and
         app_plane["surface_reads"]["readonly_comparison"]["repair_direction"]["status"] == "unknown",
         "Both actual App gates must agree with same-point native math and read-only ambiguity")
    second = second_effect(args.second_a, args.second_b, product)
    cold = read(args.cold_render)
    photos = {name: row for process in cold["role_processes"].values() for name, row in process["actual_pictures"].items()}
    need(cold["slot"] == physical["native_save_result"] and cold["actual_saved_source"] == physical["native_saved_copy"] and
         set(photos) == DECISION_ROLES and
         all(row["same_source_geometry_and_camera"] and row["byte_identical_to_original"] and row["pixel_identical_to_original"]
             for row in photos.values()), "Actual cold rerender did not prove four native originals")
    native_gate = read(args.native_gate)
    need(native_gate["status"] == "passed" and native_gate["candidate_commit"] == CANDIDATE and
         native_gate["natural_eligible"] is True, "Independent arithmetic, controls and safety have not qualified")
    lane = lane_for(ACTIVE_LANE, args.candidate)
    need(lane["cap"] == 18 and lane["window_ns"] == 480_000_000_000 and lane["operator_m4"] and lane["new_strokes"] == 1,
         "Stock, real M4 entry or single authorized moderate stroke has changed")
    question = frozen_inputs()
    plan = put(out / "PLAN.json", {
        "contract": CONTRACT, "casebook": BOOK_PATH, "casebook_sha256": sha256(BOOK_BYTES).hexdigest(),
        "controller": controllers(), "only_slot": ACTIVE_LANE, "candidate": product, "cases": {ACTIVE_LANE: lane},
        "prompt": question["input"][0]["text"], "prompt_receipt": question["receipt"],
        "actual_app": pin(args.app), "actual_main_app": app_main["result"], "actual_main_native": physical["native_save_result"],
        "second_effect": second, "actual_cold_render": pin(args.cold_render), "native_gate": pin(args.native_gate),
        "control": app_plane["result"], "maximum_model_questions": 1,
    })
    print(put(out / "SUMMARY.json", {"status": "passed", "plan": plan, "actual_model_questions": 0}), flush=True)
    return True


def formal(out, args):
    gate_row = read(args.gate)
    plan = read(checked(gate_row["plan"]))
    claim = CONSUMER / "FORMAL_CLAIM.json"
    original = frozen_inputs()
    need(gate_row["status"] == "passed" and not claim.exists() and args.approve and
         plan["controller"] == controllers() and plan["only_slot"] == ACTIVE_LANE and plan["maximum_model_questions"] == 1 and
         plan["prompt"] == original["input"][0]["text"] and plan["prompt_receipt"] == original["receipt"],
         "Formal experiment cannot post without exact gate, one untouched question and approval")
    for label in ("candidate", "actual_app", "actual_main_app", "actual_main_native", "actual_cold_render", "native_gate", "control"):
        checked(plan[label])
    for proof_key in ("reference_A_result", "actual_B_result"):
        checked(plan["second_effect"][proof_key])
    bound = put(out / "PLAN.json", plan)
    put(claim, {"gate": pin(args.gate), "plan": bound, "sole_slot": ACTIVE_LANE, "maximum_model_questions": 1})
    leaf = out / "s01"
    ready = read(checked(plan["actual_main_app"]))
    row = execute(leaf, ACTIVE_LANE, plan["cases"][ACTIVE_LANE], "formal", ready=ready, plan=bound)
    complete = (row["status"] == "turns_completed" and row["count_actual_turns"] == 1 and
                bool(row.get("actual_model_user_front")) and not row.get("submission_audit_failed") and prior.was_closed(leaf, row))
    result = put(out / "SUMMARY.json", {"status": "passed" if complete else "partial_or_failed", "plan": bound,
                 "actual_turns": row["count_actual_turns"], "slots": {ACTIVE_LANE: pin(leaf / "RESULT.json")},
                 "one_attempt_preserved": True, "status_is_transport_only": True})
    if (leaf / "BUDGET.sqlite").is_file() and (leaf / "PHASE_AND_BUDGET.json").is_file():
        clocks = stock_tally(leaf, row)
        costs = usage_tally(leaf)
        costs["actual_nested_scene_business"] = actual_child_rows(leaf, row)
        put(out / "FORMAL_STOCK_AND_CLOCKS.json", {"iteration": result, "slots": {ACTIVE_LANE: clocks}})
        put(out / "COSTS.json", {"summary": result, "plan": bound, "slots": {ACTIVE_LANE: costs}, "new_auxiliary_model_turns": 0})
    return complete


def main():
    cli = ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="phase", required=True)
    qualification = sub.add_parser("gate")
    run = sub.add_parser("formal")
    for arg in (qualification, run):
        arg.add_argument("generation")
    for key in ("candidate", "app", "main-save", "second-a", "second-b", "cold-render", "native-gate"):
        qualification.add_argument(f"--{key}", type=Path, required=True)
    run.add_argument("--gate", type=Path, required=True)
    run.add_argument("--approve", action="store_true")
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Formal generation must be fresh and local")
    out = CONSUMER / args.generation
    out.mkdir(parents=True, exist_ok=False)
    try:
        complete = (gate if args.phase == "gate" else formal)(out, args)
    except Exception:
        put(out / "CONTROLLER_FAILURE.json", {"phase": args.phase, "traceback": traceback.format_exc(),
             "formal_claim_exists": (CONSUMER / "FORMAL_CLAIM.json").is_file()})
        raise
    raise SystemExit(0 if complete else 1)


if __name__ == "__main__":
    main()
