"""Freeze the actual engineering gate, then launch the prescribed four sessions once."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import traceback

from app087 import (BASELINE, M4, MODES, NATIVE, ORDER, SEED, TOOL, execute, handoff, intake, questions)
from replay087 import CASEBOOK, CONTRACT, HERE, OBJECT, RAW, ROOT, checked, need, pin, prior, put, read
from launch084 import actual_child_rows
from receipt086 import tally as stock_tally
from cost079 import tally


def controller():
    from launch086 import controller as previous_controller

    return {**previous_controller(), **{p.name: pin(p) for p in sorted(HERE.glob("*.py"))}}


def compare_custody(reports):
    cases = (("recovery_A", "recovery_B"), ("second_a", "second_b"))
    by_face = {}
    for left, right in cases:
        a, b = (read(checked(reports[slot]["prepared_handoff"])) for slot in (left, right))
        need(a["native_before"] == b["native_before"] and a["native_active"] == b["native_active"] and
             a["physical_source_triangle"] == b["physical_source_triangle"] and
             a["actual_total_operator_setup"] == b["actual_total_operator_setup"] == 5,
             "Actual recovery arms differ in starting/active native geometry, point or setup")
        corresponding = {}
        for role in handoff.ROLES:
            one, two = (draft["actual_reviewed_picture_roles"][role] for draft in (a, b))
            keys = ("actual_app_sha256", "camera", "width", "height", "state", "evaluated_geometry_sha256")
            need(all(one[key] == two[key] for key in keys), "Actual held originals differ beyond an arm's raw rejection")
            corresponding[role] = {key: one[key] for key in keys}
        need(a["rejection_native_read_requests"] == 0 and b["rejection_native_read_requests"] == 1,
             "Actual B did not add just one read-only native freshness check")
        need(reports[left]["preflight"]["verified"]["active_geometry_sha256"] ==
             reports[right]["preflight"]["verified"]["active_geometry_sha256"], "Paired real cold reopens differ")
        fault_a, fault_b = (read(checked(draft["ordinary_rejection"])) for draft in (a, b))
        recovery = fault_b["body"]["decision_argument_recovery"]
        need(recovery["unexpected_field"] == "delivery" and recovery["preserved_choice"] == "retain" and
             recovery["reason"] == "delivery_is_only_for_commit" and recovery["native_read_wall_ns"] > 0,
             "The genuine B refusal did not identify the extra field and preserve the caller's choice")
        rejected_text_bytes = [len(row["reply"]["content"][0]["text"].encode("utf-8")) for row in (fault_a, fault_b)]
        by_face[str(a["physical_source_triangle"])] = {"same_role_photos": corresponding,
            "actual_rejection_text_utf8_bytes_a_b": rejected_text_bytes, "original_untouched_trial": a["native_active"],
            "b_single_native_read_wall_ns": recovery["native_read_wall_ns"]}
    need(set(by_face) == {str(SEED), "73260"}, "The two independently matched engineering points were not both checked")
    return by_face


def gate(out, args):
    native, retry = (read(p) for p in (args.engineering, args.replay))
    candidate = read(args.candidate)["product"]
    frozen = sha256(RAW).hexdigest()
    need(native["status"] in {"pass", "passed"} and retry["status"] == "passed" and
         retry["casebook_sha256"] == native["frozen_casebook"]["sha256"] == frozen and
         candidate["commit"] == args.candidate_commit == native["b"] and native["a"] == CASEBOOK["stock"]["commit"],
         "Final native, historical replay or source pin is incomplete")
    cases = {slot: intake(slot, BASELINE if slot.endswith("_A") else args.candidate) for slot in ORDER}
    paths = {"recovery_A": args.recovery_a, "recovery_B": args.recovery_b,
             "second_a": args.second_a, "second_b": args.second_b,
             "artec_full_B": args.artec, "wind_readonly_B": args.wind}
    mapping = {"second_a": "recovery_A", "second_b": "recovery_B"}
    reports = {}
    for slot, path in paths.items():
        row = reports[slot] = read(path)
        lane = cases[mapping.get(slot, slot)]
        need(row["status"] == "client_preflight_pass" and row["count_actual_turns"] == 0 and
             not row.get("submission_audit_failed") and not row.get("native_business_audit_failed") and
             row["candidate"] == lane["product"] and prior.closed(path.parent, row),
             "Real App engineering path didn't finish, confirm input, or close")
        if lane["mode"] == "prepared":
            need(row["actual_zero_model_handoff"]["model_receipt_claimed"] is False and
                 row["preflight"]["decision_stages"]["native_host_requests"] == 1,
                 "Controlled bundle receipt or real verified continuation is missing")
    a, b = (read(checked(reports[slot]["opened"]["catalog"])) for slot in ("recovery_A", "recovery_B"))
    end = read(checked(reports["artec_full_B"]["opened"]["catalog"]))
    a_field, b_field = (r[NATIVE][TOOL]["inputSchema"]["properties"]["delivery"] for r in (a, b))
    need(set(a) == set(b) == {NATIVE, M4} and a[M4] == b[M4] == end[M4] and set(a[NATIVE]) == set(b[NATIVE]) and
         all(rule == b[NATIVE][key] for key, rule in a[NATIVE].items() if key != TOOL) and
         a_field == {"const": "save_copy_and_reopen"} and b_field["const"] == a_field["const"] and
         "commit only" in b_field["description"].lower() and "decide_preview" in b_field["description"],
         "The expected actual ordinary App parameter guidance did not arrive under the original tool scope")
    need(checked(reports["artec_full_B"]["preflight"]["ordinary_original"]).is_file(), "Natural Artec exact first original not proved")
    wind = read(paths["wind_readonly_B"].parent / "ORDINARY_WIND_CONTROLS.json")["body"]
    shape = wind["shape_evidence"]
    cross = shape["cross_draft_same_material"]
    need(wind["writes"] == 0 and cross == CASEBOOK["wind_baseline"]["cross_draft_material"] and
         [[row["source"], row["section"]["covered"], row["section"]["stations"]] for row in shape["sections_in_source_order"]]
         == CASEBOOK["wind_baseline"]["separately_measured"], "Wind evidence diverged beyond its scheduled user preference")
    plan = {"status": "passed", "casebook": f"{CONTRACT}:{OBJECT}", "casebook_sha256": sha256(RAW).hexdigest(),
            "order": list(ORDER), "cases": cases, "prompts": {slot: questions(MODES[slot]) for slot in ORDER},
            "expected_turns": {slot: len(questions(MODES[slot])) for slot in ORDER}, "controller": controller(),
            "native": pin(args.engineering), "replay": pin(args.replay), "candidate": pin(args.candidate),
            "genuine_bundle_photos_by_face": compare_custody(reports), "zero_auxiliary_model_turns": True}
    return put(out / "SUMMARY.json", {"status": "passed", "actual_model_turns": 0,
                "plan": put(out / "PLAN.json", plan), "slots": {slot: pin(path) for slot, path in paths.items()}})


def formal(out, args):
    gate_record = read(args.gate)
    plan = read(checked(gate_record["plan"]))
    claim = ROOT / "consumer/FORMAL_CLAIM.json"
    need(args.approve and gate_record["status"] == "passed" and plan["controller"] == controller() and
         not claim.exists() and plan["order"] == list(ORDER) and
         plan["prompts"] == {slot: list(questions(MODES[slot])) for slot in ORDER}, "No further or changed 087 runs are authorized")
    for record in (plan["native"], plan["replay"], plan["candidate"], *gate_record["slots"].values()):
        checked(record)
    fixed = put(out / "PLAN.json", plan)
    put(claim, {"gate": pin(args.gate), "plan": fixed, "order": list(ORDER), "maximum_actual_user_questions": 6})
    rows, stock, costs = {}, {}, {}
    replay = read(checked(plan["replay"]))
    for slot in ORDER:
        leaf = out / slot
        result = execute(leaf, slot, plan["cases"][slot], replay, "formal", read(checked(gate_record["slots"][slot])), fixed)
        rows[slot] = pin(leaf / "RESULT.json")
        if not prior.closed(leaf, result):
            break
    reports = {slot: read(checked(material)) for slot, material in rows.items()}
    def received_frozen_input(slot, row):
        if MODES[slot] == "prepared":
            receipt = row.get("actual_model_recovery_input")
            return bool(receipt and read(checked(receipt))["status"] == "observed")
        return MODES[slot] == "wind" or bool(row.get("actual_model_user_front"))

    complete = all(slot in reports and reports[slot]["status"] == "turns_completed" and
                   reports[slot]["count_actual_turns"] == plan["expected_turns"][slot] and
                   not reports[slot].get("submission_audit_failed") and received_frozen_input(slot, reports[slot])
                   for slot in ORDER)
    summary = put(out / "SUMMARY.json", {"status": "passed" if complete else "partial_or_failed", "plan": fixed,
                  "slots": rows, "unlaunched": [slot for slot in ORDER if slot not in rows],
                  "actual_turns": sum(row["count_actual_turns"] for row in reports.values()),
                  "status_is_turn_completion_only": True, "independent_task_scoring_pending": True})
    for slot, result in reports.items():
        leaf = out / slot
        costs[slot] = tally(leaf)
        costs[slot]["actual_nested_scene_business"] = actual_child_rows(leaf, result)
        costs[slot]["operator_seed_and_rejected_attempt_outside_model_window"] = result.get("prepared_handoff")
        stock[slot] = stock_tally(leaf, result)
    put(out / "FORMAL_STOCK_AND_CLOCKS.json", {"iteration": summary, "slots": stock})
    put(out / "COSTS.json", {"summary": summary, "plan": fixed, "slots": costs, "qualification": pin(args.gate),
                             "new_auxiliary_model_turns": 0})
    return complete


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("gate", "formal"))
    cli.add_argument("generation")
    for flag in ("engineering", "replay", "candidate", "recovery-a", "recovery-b", "second-a", "second-b", "artec", "wind", "gate"):
        cli.add_argument("--" + flag, type=Path)
    cli.add_argument("--candidate-commit")
    cli.add_argument("--approve", action="store_true")
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Preserve formal generations and successes")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    try:
        passed = {"gate": gate, "formal": formal}[args.phase](out, args)
    except Exception:
        put(out / "CONTROLLER_FAILURE.json", {"mode": args.phase, "traceback": traceback.format_exc(),
            "formal_claim_exists": (ROOT / "consumer/FORMAL_CLAIM.json").is_file()})
        raise
    raise SystemExit(0 if passed else 1)
