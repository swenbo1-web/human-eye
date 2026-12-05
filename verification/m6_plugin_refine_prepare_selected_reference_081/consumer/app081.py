"""Verify normal 081 App operations and dispatch the three fixed two-turn cells."""
from argparse import ArgumentParser
from pathlib import Path
import re
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_concise_reference_review_080" / "consumer"))
import app080 as last
import relay081 as relay
from replay081 import ORDER, ROOT

old = last.old
need, pin, put, read, checked, cleaned = last.need, last.pin, last.put, last.read, last.checked, last.cleaned
TOOL, legacy, QUESTIONS = old.TOOL, old.legacy, old.QUESTIONS
CAP, WINDOW_NS = relay.CAP, old.WINDOW_NS
BASE_PHASE_SCOPE = old.phase_scope
A_COMMIT = "71983bc4b390789764f0b6cec6998238b7896743"
BASELINE = ROOT / "product_080/PRODUCT.json"
GALLERY = ROOT / "fixture/GALLERY.json"


def exact_control():
    replay = read(ROOT / "consumer/replay_001/SUMMARY.json")
    need(replay["status"] == "passed" and replay["router"] == pin(Path(relay.__file__))
         and replay["order"] == list(ORDER) and all(read(checked(r))["status"] == "passed" for r in replay["counter_replay"].values()),
         "Actual 080 cap, formal wording or Q2 binding proof changed")
    return replay


def phase_scope(selected, smoke=False):
    ops = BASE_PHASE_SCOPE(selected, smoke)
    return ops | {relay.PREPARE} if selected["case"] == "artec" and not smoke else ops


def expected_examples(selected):
    rows = last.ordinary_rows(selected)
    exact = old.boxes_from_gallery(rows, selected["case"])
    by_ref = {row["image_ref"]: row for row in rows}
    selection = {side: {"source": by_ref[choice["image_ref"]]["source"], "view": by_ref[choice["image_ref"]]["role"],
                         "box": choice["box"]} for side, choice in exact.items()}
    roles = {entry["view"] for entry in selection.values()}
    public = {row["image_ref"]: row for row in rows if row["role"] in roles}
    feature = "horizontal_relief" if selected["case"] == "artec" else "cheekward_slope"
    return legacy.request("compare_reference", selected["session"], **selection, feature=feature), public


def prepare_body(raw, body):
    need(not raw.get("isError") and body and body["status"] == "prepared" and
         body["writes"] == 0 and body["moved_vertex_count"] == 0 and body["trial_attempts_remaining"] == 1
         and body["assessment"]["reference_basis"] == "selected_comparison"
         and body.get("next_actions", {}).get("preview"),
         "Ordinary App did not get a motion-free preparation and independent preview action")
    need(not any(part["type"] == "image" for part in raw.get("content", ())),
         "Ordinary preparation took or delivered unnecessary new pictures")
    return body["next_actions"]["preview"]


def preflight(leaf, ask, selected, smoke):
    need(not smoke, "App preflight uses zero-model exact ordinary client requests")
    case, arm, session = (selected[k] for k in ("case", "arm", "session"))
    tools = read(leaf / "VISIBLE_CATALOG.json")["human_eye"]
    properties = tools[TOOL]["inputSchema"]["properties"]
    choices = set(properties["op"].get("enum", [properties["op"].get("const")]))
    feature = relay.PREPARE in choices
    need(feature == (case == "artec" and arm == "B"), "Actual normal App preparation menu escaped its armed editor")
    if feature:
        desc = tools[TOOL]["description"]
        need(relay.PREPARE in desc and "target" in properties and "reference" in properties and
             "strength" in properties and "moderate" in properties["strength"]["enum"],
             "Normal discovery does not explain chosen source, target and strength")
    result = {"catalog_prepare_available": feature}
    authority = exact_control()["public_engineering_point_choice"]
    if case == "artec" and arm == "B":
        raw, body = ask("UNSEEN_ORIGINALS_PREPARE_REFUSED", TOOL, authority["preparation_args"])
        need(raw.get("isError") and body["error"] == "guided_reference_read_exact_original_images_first",
             "Preparation succeeded before the actual ordinary App original pictures arrived")
        result["unseen_refusal"] = pin(leaf / "UNSEEN_ORIGINALS_PREPARE_REFUSED.json")
    query, expected = expected_examples(selected)
    raw, regional = ask("APP_FROZEN_BOXES", TOOL, query)
    need(not raw.get("isError") and regional and regional["status"] == "regional_reference_compared" and regional["writes"] == 0,
         "Both registered boxes and their originals did not reach the actual App")
    result["cold_exact_measurement"] = last.check_images(raw, regional, set(expected), expected)
    result["box_reply"] = pin(leaf / "APP_FROZEN_BOXES.json")
    previous = read(old.previous.PREVIOUS / "OPERATOR_PICKS.json")[case]
    gallery = old.prior.gallery_check(ask, session, previous)
    result["gallery"] = [{k: row[k] for k in ("source", "role", "size", "sha256")} for row in gallery]
    if case == "artec":
        raw, page = ask("ACTUAL_080_EXPLICIT_POINT", TOOL, authority["comparison_args"])
        body = legacy.successful((raw, page), "same actual 080 point selection")
        need(body["status"] == "reference_compared" and body["writes"] == 0, "Exact legacy point choice changed")
        result["same_080_point"] = pin(leaf / "ACTUAL_080_EXPLICIT_POINT.json")
        raw, prepared = ask("ACTUAL_EXPLICIT_PREPARE", TOOL, authority["preparation_args"])
        if arm == "A":
            need(raw.get("isError"), "Baseline accepted the new tool operation")
        else:
            preview = prepare_body(raw, prepared)
            show, repeated = ask("ACTUAL_REPEAT_PREPARED", TOOL, authority["preparation_args"])
            need(prepare_body(show, repeated) == preview and repeated["preparation_reused"] is True,
                 "Identical still-live preparation created a different preview request")
            result["next_preview_action"] = preview
        result["prepare_reply"] = pin(leaf / "ACTUAL_EXPLICIT_PREPARE.json")
    else:
        need(regional["repair_direction"]["status"] == "unknown", "Wind unauthorized geometry direction resulted")
        result["retained_wind_point"] = old.prior.test_relation(ask, session, gallery, previous)
    return result


def execute_cell(leaf, slot, asset, phase, ready=None, plan=None):
    with patch.multiple(old, ROOT=ROOT, relay=relay, qualifications=preflight, phase_scope=phase_scope):
        return old.run_cell(leaf, slot, asset, phase, ready, plan)


def product_lanes(candidate):
    gallery = pin(GALLERY)
    return {slot: old.lane(*slot.split("_"), BASELINE if slot.endswith("_A") else candidate, gallery) for slot in ORDER}


def controller_sources():
    return {**old.meter_pins(), Path(__file__).name: pin(Path(__file__)), Path(relay.__file__).name: pin(Path(relay.__file__))}


def ordinary_gate(out, args, assets):
    plan = {"order": list(ORDER), "questions": QUESTIONS, "meter": controller_sources(),
            "budget": {"calls": CAP, "shared_ns": WINDOW_NS}, "engineering": pin(args.engineering),
            "counter_calibration": pin(ROOT / "consumer/replay_001/SUMMARY.json"), "cases": assets}
    need(read(args.engineering)["status"] == "passed", "The exact native 081 release gate did not pass")
    plan_pin = put(out / "PLAN.json", plan)
    slots = {slot: last.verify_lane(mark, assets[slot], slot) for slot, mark in
             (("artec_A", args.retained_A), ("artec_B", args.retained_B), ("wind_B", args.retained_wind))}
    rows = {slot: read(checked(record)) for slot, record in slots.items()}
    identity = last.qualification_identity(rows, slots)
    need(rows["artec_A"]["preflight"]["gallery"] == rows["artec_B"]["preflight"]["gallery"] and
         relay.PREPARE in identity["tool_scopes"]["artec_A"] and relay.PREPARE not in identity["tool_scopes"]["wind_B"],
         "Actual App first source or the common Artec/Wind routed editing boundary changed")
    return put(out / "SUMMARY.json", {"status": "passed", "slots": slots, "plan": plan_pin,
                "actual_turns": 0, "verified_common_app": identity, "order": list(ORDER)})


def formal(out, args):
    gate = read(args.preflight)
    plan = read(checked(gate["plan"]))
    phase = read(args.phase_proof)
    need(args.approve and gate["status"] == "passed" and gate["actual_turns"] == 0 and
         phase["status"] == "passed" and phase["preflight"] == pin(args.preflight) and
         phase["actual_auxiliary_turns"] == 2 and phase["candidate"] == plan["cases"]["artec_B"]["product"] and
         phase["new_ordinary_q2_prepare"] and phase["q1_prepare_denied_without_native_read"] and
         plan["order"] == list(ORDER) and plan["questions"] == {k: list(v) for k, v in QUESTIONS.items()} and
         plan["meter"] == controller_sources() and
         read(checked(plan["engineering"]))["status"] == "passed" and
         plan["counter_calibration"] == pin(ROOT / "consumer/replay_001/SUMMARY.json"),
         "Frozen App, permission proof, native engineering, prompts or meter changed")
    claim = ROOT / "consumer/FORMAL_CLAIM.json"
    need(not claim.exists(), "Formal sample already admitted")
    put(claim, {"plan": gate["plan"], "preflight": pin(args.preflight), "phase_qualification": pin(args.phase_proof),
                "generation": str(out), "order": list(ORDER)})
    plan_pin = put(out / "PLAN.json", plan)
    slots = {}
    for slot in ORDER:
        ready = read(checked(gate["slots"][slot]))
        report = execute_cell(out / slot, slot, plan["cases"][slot], "formal", ready, plan_pin)
        slots[slot] = pin(out / slot / "RESULT.json")
        if not cleaned(out / slot, report):
            break
    return last.summarize(out, out / "PLAN.json", slots, None, "formal")


def run(args):
    need(re.fullmatch(r"[a-z0-9_]+", args.generation) and read(BASELINE)["product"]["commit"] == A_COMMIT,
         "Private 081 generation or contemporaneous A differs")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    exact_control()
    if args.phase == "formal":
        return formal(out, args)
    if args.phase == "baseline":
        selected = old.lane("artec", "A", BASELINE, pin(GALLERY))
        result = execute_cell(out / "artec_A", "artec_A", selected, "preflight")
        return result["status"] == "client_preflight_pass" and cleaned(out / "artec_A", result)
    assets = product_lanes(args.candidate)
    if args.phase == "preflight":
        ordinary_gate(out, args, assets)
        return True
    receipts = {}
    for slot in ("artec_B", "wind_B"):
        report = execute_cell(out / slot, slot, assets[slot], "preflight")
        receipts[slot] = pin(out / slot / "RESULT.json")
        if not cleaned(out / slot, report):
            break
    success = len(receipts) == 2 and all(read(checked(rec))["status"] == "client_preflight_pass" for rec in receipts.values())
    put(out / "STAGED.json", {"status": "passed" if success else "failed", "actual_turns": 0, "slots": receipts,
                             "candidate": pin(args.candidate)})
    return success


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("baseline", "candidate_stage", "preflight", "formal"))
    cli.add_argument("generation")
    for flag in ("candidate", "engineering", "preflight", "retained-A", "retained-B", "retained-wind", "phase-proof"):
        cli.add_argument("--" + flag, type=Path)
    cli.add_argument("--approve", action="store_true")
    raise SystemExit(0 if run(cli.parse_args()) else 1)
