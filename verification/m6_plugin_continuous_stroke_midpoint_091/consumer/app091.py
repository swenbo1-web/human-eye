"""Qualify the 091 product with a real App, native M6, and an owned Blender."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_subdivided_skin_visibility_090" / "consumer"))
import app090 as prior
import audit090

need, pin, put, read, checked = prior.need, prior.pin, prior.put, prior.read, prior.checked
CYCLE = "M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091"
ROOT = prior.ROOT.parent / CYCLE
CONSUMER = ROOT / "consumer"
BASELINE = "45a3a8bd1fc725d0ea8596d63a901b40e913ba63"
CONTRACT = "1ebf176fd9230fbefc08a775b90ed6e54b256f53"
BOOK_PATH = "verification/m6_continuous_stroke_midpoint_091/CASEBOOK.json"
BOOK_BYTES = subprocess.check_output(["git", "show", f"{CONTRACT}:{BOOK_PATH}"], cwd=HERE)
BOOK = json.loads(BOOK_BYTES)
PAIRS = ROOT / "engineering_inputs/FROZEN_ORDINARY_SOURCES.json"
ORIGINAL_PROMPT = prior.ROOT / "consumer/formal_001/s01/turn_1/PROMPT.json"
PROMPT_SHA = "34a7efc5d7ba08c842e09ea41027514b2e13897d048cc0fd6269970a001ef75f"
ACTIVE_LANE = "holdout"


def frozen_inputs():
    prior_question = read(ORIGINAL_PROMPT)
    original = pin(ORIGINAL_PROMPT)
    need(original["sha256"] == PROMPT_SHA and len(prior_question["input"]) == 1 and
         prior_question["input"][0]["text"] == prior.PROMPTS[0] and
         prior_question["input"][0]["type"] == "text" and prior_question["effort"] == "medium",
         "The sole inherited user prompt differs from the actual 090 post")
    return {**prior_question, "receipt": original}


def lane_for(case, product):
    entry = read(PAIRS)["pairs"]["main" if case == ACTIVE_LANE else case]
    need(checked(entry["gallery"]).is_relative_to(ROOT.resolve()),
         "Production requires the source manifest in the current private workspace")
    need(BOOK["baseline_product"] == BASELINE, "The contextual baseline was changed")
    with patch.multiple(prior, BASELINE_COMMIT=BASELINE, RAW=BOOK_BYTES):
        lane = prior.frozen_lane(case, "B", product, entry)
    if case == ACTIVE_LANE:
        origin = BOOK["known_model_origin"]
        sources = read(checked(lane["gallery"]))["cases"][lane["case"]]["sources"]
        need(all(sources[side]["source"]["sha256"] == expected["source_sha256"] and
                 sources[side]["views"]["front"]["image_ref"] == expected["image_ref"]
                 for side, expected in origin.items()),
             "Active App did not use the exact fixed current and historic material source")
    return lane


def check_positive_save(result_path, product):
    result = read(result_path)
    need(result["status"] == "completed" and result["arm"] == "B" and result["case"] == "main" and
         result["product"] == product and result["mode"] == "save" and result["source_unchanged"] and
         result["closed"]["process_reaped"] and not result["closed"]["released_port"]["any_listener"],
         "The same physical 73362 B engineering source and accepted save must come first")
    trial = result["trial"]
    physical = trial["actual_524_measurement"]
    review = read(checked(trial["actual_ordinary_review"]))["value"]["checks"]
    prep = read(checked(trial["preparation"]))
    native = trial["independent_native"]
    followed = trial["ordinary_followup"]
    args = prep["request"]
    origin = BOOK["known_model_origin"]
    need(args["op"] == "prepare_reference_trial" and args.get("strength") == "moderate" and
         all(args[key]["image_ref"] == origin[side]["image_ref"] and
             args[key]["pixel"] == origin[side]["pixel"]
             for key, side in (("target", "current"), ("reference", "historical"))),
         "Fresh engineering preparation did not use frozen actual current/historical pixels")
    need(trial["meets_effect_and_protection_gate"] is True and physical["axial_gain_mm"] > .021 and
         physical["frozen_unmarked_faces"] == 524 and physical["current_residual_tangent_unchanged"] is True and
         physical["normal_licensed_moved"] == physical["unlicensed_moved"] == 0 and
         not any(physical["hard_protected_moved"].values()) and physical["folds"]["status"] == "passed" and
         review["status"] == review["contact_and_face_orientation"]["status"] == "pass" and
         followed["status"] == "verified" and followed["verification"]["process"]["process_reaped"] and
         native["keys"]["toggle_restored_exact"] and
         native["pid"] not in {result["closed"]["pid"], followed["verification"]["process"]["pid"]},
         "Actual engineering trial lacks the effect, safety, or independent native reopen gate")
    checked(trial["delivery"])
    return {
        "specimen": ACTIVE_LANE, "product": product, "native_save_result": pin(result_path),
        "same_point_preparation": trial["preparation"], "native_saved_copy": trial["delivery"],
        "native_physical_trial_eligible": True, "actual_axial_rms_gain_mm": physical["axial_gain_mm"],
    }


def execute(leaf, case, lane, phase, **kwargs):
    with patch.multiple(prior, ROOT=ROOT, BRIDGE={**prior.BRIDGE, "cycle_id": CYCLE}):
        return prior.execute(leaf, case, lane, phase, **kwargs)


def preflight(generation, case, product, same_point):
    lane = lane_for(case, product)
    if same_point:
        need(case == ACTIVE_LANE, "Only the 091 physical main point can be used for this App preview")
        proof = check_positive_save(same_point, lane["product"])
        path = CONSUMER / "inputs" / f"{generation}_ACTUAL_MAIN_QUALIFICATION.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        authorization = put(path, proof)
        prep = proof["same_point_preparation"]
    else:
        authorization = None
        prep = None
    leaf = CONSUMER / generation / case
    row = execute(leaf, case, lane, "preflight", preparation=prep, authorization=authorization)
    return row["status"] == "client_preflight_pass" and prior.was_closed(leaf, row)


def inspect_apps(output, paths, earlier):
    # This independent reader is the same ordinary App audit as 090 and inspects
    # closed receipts and actual post-close PNG payloads rather than renderer claims.
    reports = [audit090.inspect(path) for path in paths]
    for report in reports:
        if report["case"] != ACTIVE_LANE or not report.get("measured_trial"):
            continue
        trial = report["measured_trial"]
        native = read(checked(read(checked(trial["trial_authorization"]))["native_save_result"]))
        saved_preview = read(checked(native["trial"]["actual_preview"]))["value"]
        actual_preview = read(checked(trial["actual_preview"]["ordinary"]))["body"]
        engineering = saved_preview["surface_estimate"]["continuous_stroke"]
        presented = actual_preview["surface_estimate"]["continuous_stroke"]
        def fold_facts(stroke):
            return {
                "attempts": [{key: value for key, value in row.items() if key != "fold_wall_ns"}
                             for row in stroke["attempts"]],
                **{key: stroke[key] for key in ("selected_scale", "midpoint", "planned_total_mm",
                                                "planned_peak_mm", "actual_native_folds")},
            }

        need(fold_facts(engineering) == fold_facts(presented),
             "Actual App changed the accepted engineering attempt sequence or rounded fold result")
        need(saved_preview["evaluated_geometry_sha256"] == actual_preview["evaluated_geometry_sha256"],
             "Same material App preview did not reproduce engineering's evaluated geometry")
        report["native_midpoint_and_coordinate_match"] = True
        report["actual_continuous_stroke"] = presented
    table = {"status": "passed_actual_app_custody", "actual_model_questions": 0, "lanes": reports,
             "earlier_attempts": [pin(path) for path in earlier],
             "actual_ordinary_calls": sum(len(row["actual_ordinary_calls"]) for row in reports)}
    need(output.resolve().is_relative_to(CONSUMER.resolve()), "App audit must remain in the 091 raw scope")
    print(put(output, table), flush=True)
    return True


def main():
    cli = ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="phase", required=True)
    run = commands.add_parser("preflight")
    run.add_argument("generation")
    run.add_argument("--case", choices=[ACTIVE_LANE, "plane"], required=True)
    run.add_argument("--product", type=Path, required=True)
    run.add_argument("--main-save", type=Path)
    audit = commands.add_parser("audit")
    audit.add_argument("--output", type=Path, required=True)
    audit.add_argument("--lane", type=Path, action="append", required=True)
    audit.add_argument("--earlier", type=Path, action="append", default=[])
    args = cli.parse_args()
    if args.phase == "preflight":
        need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Use a fresh isolated generation")
        passed = preflight(args.generation, args.case, args.product, args.main_save)
    else:
        passed = inspect_apps(args.output, args.lane, args.earlier)
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
