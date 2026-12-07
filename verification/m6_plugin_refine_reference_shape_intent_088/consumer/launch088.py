"""Bind 088 ordinary evidence, and run each natural Wind session once."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import traceback

from app088 import (ARMS, BASELINE, CASEBOOK, CONTRACT, HERE, NATIVE, OBJECT, ORDER, ORIGINAL, RAW, ROOT, STORAGE,
                    checked, closed, execute, intake, need, pin, previous, put, questions, read)
from launch087 import controller as previous_controller
from receipt086 import tally as stock_tally
from cost079 import tally as usage_tally


def fingerprints():
    return {**previous_controller(), **{path.name: pin(path) for path in sorted(HERE.glob("*.py"))}}


def validate_explanation(b, axis):
    shape = b["shape_evidence"]
    intent = shape["shape_intent"]
    expect = ORIGINAL[axis]["sources"]
    for role in ("target", "reference"):
        group = intent["separate_sections"][role]
        frozen = expect["current" if role == "target" else "historical"]
        old_section = next(row for row in shape["sections_in_source_order"] if row["source"] == group["source"])
        trace = frozen["trace_mm"]
        need(group["source"] == old_section["source"] and group["image_ref"] == frozen["image_ref"] and
             group["anchor_pixel"] == frozen["anchor_pixel"] and group["anchor_triangle"] == frozen["anchor_face"] and
             group["skin_material_registered"] == frozen["skin_material_registered"] and
             group["covered_stations"] == sum(y is not None for _, y in trace) and group["requested_stations"] == len(trace) and
             group["missing_station_reasons"] == frozen["missing_reasons"] and group["runs"] == frozen["same_source_groups"],
             "Ordinary App emitted a patch that joined missing sample groups, invented derivative/coverage, or lost raw source")
    restoration = intent["restoration"]
    cross = shape["cross_draft_same_material"]
    need(restoration["status"] == "unknown" and restoration["material_pair_coverage"] == cross["coverage"] and
         all(restoration[key] is None for key in ("restoration_direction", "target_surface", "displacement_mm")),
         "New App wording supplied an unearned restoration target or movement")
    expected = []
    for offset, height in expect["current"]["trace_mm"]:
        if offset < 0:
            continue
        if height is None:
            break
        expected.append([offset, height])
    preference = intent["preference_comparison"]
    need(preference["current_selection_role"] == "target" and preference["contiguous_from_current_anchor_mm"] == expected and
         preference["geometry_edit_authorized"] is False, "Ordinary preference evidence changed the sampled start or write scope")
    return intent


def align_app(a, b):
    need(a["native_before"] == a["native_after"] == b["native_before"] == b["native_after"],
         "Real ordinary App read changed Wind geometry and keys or arms started from different material")
    a_catalog = read(checked(a["opened"]["catalog"]))
    b_catalog = read(checked(b["opened"]["catalog"]))
    need(set(a_catalog) == {NATIVE} and a_catalog == b_catalog, "Ordinary App got new tools, prompts or scopes")
    comparisons = {}
    for axis in ("toward_cheek", "screen_right"):
        aa, bb = a["preflight"][axis], b["preflight"][axis]
        a_value, b_value = [read(checked(row["ordinary_reply"]))["body"] for row in (aa, bb)]
        old_shape, new_shape = [row["shape_evidence"] for row in (a_value, b_value)]
        need(aa["media"] == bb["media"] and aa["sections"] == bb["sections"] and
             old_shape == {key: value for key, value in new_shape.items() if key != "shape_intent"} and
             all(a_value[key] == b_value[key] for key in ("target", "reference", "feature_comparison", "originals")),
             "Candidate added more than ordinary shape explanation or changed image/old detail")
        intent = validate_explanation(b_value, axis)
        sizes = [row["actual_reply_text_utf8_bytes"] for row in (aa, bb)]
        comparisons[axis] = {"A_reply": aa["ordinary_reply"], "B_reply": bb["ordinary_reply"],
                            "actual_photos": aa["media"], "unchanged_sections": aa["sections"],
                            "reply_utf8_bytes_A_B": sizes, "added_reply_utf8_bytes": sizes[1] - sizes[0],
                            "B_shape_intent": intent}
    return comparisons


def gate(out, args):
    engine, replay = [read(path) for path in (args.engineering, args.replay)]
    new_product = read(args.candidate)["product"]
    casebook_sha = sha256(RAW).hexdigest()
    need(engine["status"] in {"pass", "passed"} and replay["status"] == "passed" and
         replay["casebook_sha256"] == engine["casebook"]["sha256"] == casebook_sha and
         engine["products"] == {"A": pin(BASELINE), "B": pin(args.candidate)} and
         new_product["commit"] == args.candidate_commit,
         "Exact native, replay or ordinary candidate pin does not qualify")
    paths = {"A": args.preflight_a, "B": args.preflight_b}
    cases = {slot: intake(slot, BASELINE if ARMS[slot] == "A" else args.candidate) for slot in ORDER}
    arms = {}
    for arm, path in paths.items():
        result = arms[arm] = read(path)
        need(result["status"] == "client_preflight_pass" and result["count_actual_turns"] == 0 and
             not result.get("submission_audit_failed") and not result.get("native_business_audit_failed") and
             result["candidate"] == cases[arm+"_gentler"]["product"] and result["wind_scope"]["new_strokes"] == 0 and
             len(result["calls"]) == 2 and closed(path.parent, result),
             "Actual isolated App qualification, output and cleanup must pass in both arms")
    complete_paths = {"A": args.complete_a, "B": args.complete_b}
    complete = {}
    for arm, path in complete_paths.items():
        report = read(path)
        need(report["status"] == "client_preflight_pass" and report["count_actual_turns"] == 0 and
             not report.get("submission_audit_failed") and not report.get("native_business_audit_failed") and
             report["candidate"] == cases[arm + "_gentler"]["product"] and
             report["native_before"] == report["native_after"] and len(report["calls"]) == 1 and
             closed(path.parent, report), "Actual App independent complete profile control was not read-only and closed")
        complete[arm] = report["preflight"]
    need(complete["A"]["cross_draft"] == complete["B"]["cross_draft"] and
         complete["A"]["feature_comparison"] == complete["B"]["feature_comparison"] and
         complete["B"]["feature_comparison"]["target_minus_reference"] == 0.9636729955673218,
         "Complete real App comparison did not preserve the native ordinary descriptive difference")
    plan = {"status": "passed", "casebook": f"{CONTRACT}:{OBJECT}", "casebook_sha256": casebook_sha,
            "order": list(ORDER), "slot_storage": STORAGE, "cases": cases, "prompts": {slot: questions(slot) for slot in ORDER},
            "native": pin(args.engineering), "replay": pin(args.replay), "candidate": pin(args.candidate),
            "candidate_commit": args.candidate_commit, "controller_bytes": fingerprints(),
            "actual_app_comparison": align_app(arms["A"], arms["B"]), "complete_profile_app_control": complete,
            "operator_new_model_turns": 0}
    return put(out / "SUMMARY.json", {"status": "passed", "plan": put(out / "PLAN.json", plan),
                "ordinary_qualifications": {key: pin(path) for key, path in paths.items()},
                "complete_profile_controls": {key: pin(path) for key, path in complete_paths.items()}, "actual_turns": 0})


def check_followup(leaf, row):
    if row["count_actual_turns"] < 2:
        need(not (leaf / "SECOND_QUESTION_WRITE_WINDOW.json").exists(), "Partial first-turn sample gained unauthorized follow-up")
        return None
    phase = leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json"
    meter = read(phase)
    first = read(leaf / "FIRST_ANSWER_BEFORE_FOLLOWUP.json")
    turned = read(checked(first["receipt"]))
    window = read(leaf / "SECOND_QUESTION_WRITE_WINDOW.json")
    need(turned["status"] == "pass" and turned["final"]["artifact"] == first["answer"] and
         turned["turn_terminal_ns"] <= first["recorded_ns"] < window["posted_ns"] and
         meter["first_budget_consumed_preserved"] and meter["cap_begin_deadline_closed_before"] ==
         meter["cap_begin_deadline_closed_after"] and row["wind_scope"]["second_question_marker_authorizes_writes"] is False,
         "Second Wind prompt arrived without a real sealed first terminal or same readonly window")
    return {"first_final_seal": pin(leaf / "FIRST_ANSWER_BEFORE_FOLLOWUP.json"), "same_meter": pin(phase),
            "new_readonly_question": pin(leaf / "SECOND_QUESTION_WRITE_WINDOW.json")}


def formal(out, args):
    gate_record = read(args.gate)
    plan = read(checked(gate_record["plan"]))
    claim = ROOT / "consumer/FORMAL_CLAIM.json"
    need(args.approve and gate_record["status"] == "passed" and not claim.exists() and
         plan["controller_bytes"] == fingerprints() and plan["order"] == list(ORDER) and
         plan["slot_storage"] == STORAGE and plan["prompts"] == {slot: list(questions(slot)) for slot in ORDER},
         "The next formal slot is not authorized")
    for record in (plan["native"], plan["replay"], plan["candidate"], *gate_record["ordinary_qualifications"].values(),
                   *gate_record["complete_profile_controls"].values()):
        checked(record)
    held = put(out / "PLAN.json", plan)
    put(claim, {"gate": pin(args.gate), "plan": held, "order": list(ORDER), "maximum_actual_model_questions": 8})
    entries = {}
    for slot in ORDER:
        leaf = out / STORAGE[slot]
        ready = read(checked(gate_record["ordinary_qualifications"][ARMS[slot]]))
        result = execute(leaf, slot, plan["cases"][slot], "formal", ready, held)
        entries[slot] = pin(leaf / "RESULT.json")
        if not closed(leaf, result):
            break
    results = {slot: read(checked(receipt)) for slot, receipt in entries.items()}
    complete = all(slot in results and results[slot]["status"] == "turns_completed" and
                   results[slot]["count_actual_turns"] == 2 and not results[slot].get("submission_audit_failed")
                   for slot in ORDER)
    summary = put(out / "SUMMARY.json", {"status": "passed" if complete else "partial_or_failed", "plan": held,
                  "slots": entries, "unlaunched": [slot for slot in ORDER if slot not in entries],
                  "actual_turns": sum(row["count_actual_turns"] for row in results.values()),
                  "status_is_turn_completion_only": True, "independent_task_scoring_pending": True})
    stock = {}
    usage = {}
    for slot, result in results.items():
        leaf = out / STORAGE[slot]
        stock[slot] = stock_tally(leaf, result)
        stock[slot]["actual_followup_after_sealed_first_answer"] = check_followup(leaf, result)
        usage[slot] = usage_tally(leaf)
    put(out / "FORMAL_STOCK_AND_CLOCKS.json", {"iteration": summary, "slots": stock})
    put(out / "COSTS.json", {"summary": summary, "plan": held, "slots": usage, "qualification": pin(args.gate),
                             "new_auxiliary_model_turns": 0})
    return complete


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("gate", "formal"))
    cli.add_argument("generation")
    for key in ("engineering", "replay", "candidate", "preflight-a", "preflight-b", "complete-a", "complete-b", "gate"):
        cli.add_argument("--" + key, type=Path)
    cli.add_argument("--candidate-commit")
    cli.add_argument("--approve", action="store_true")
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Keep evidence generations separate")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    try:
        completed = {"gate": gate, "formal": formal}[args.phase](out, args)
    except Exception:
        put(out / "CONTROLLER_FAILURE.json", {"phase": args.phase, "traceback": traceback.format_exc(),
             "formal_claim_exists": (ROOT / "consumer/FORMAL_CLAIM.json").is_file()})
        raise
    raise SystemExit(0 if completed else 1)
