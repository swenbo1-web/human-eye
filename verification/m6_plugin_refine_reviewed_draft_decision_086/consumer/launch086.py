"""Freeze the reviewed-draft ordinary App gates and dispatch each natural slot once."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import traceback

from app086 import (BASELINE, CASEBOOK, HERE, M4, NATIVE, ORDER, ROOT, TOOL, carrier, checked, closed, execute,
                    intake, need, pin, previous, put, questions, read)
from replay086 import CONTRACT, OBJECT, RAW
from cost079 import tally
from launch084 import actual_child_rows


def controller():
    local = [HERE / filename for filename in ("app086.py", "launch086.py", "relay086.py", "replay086.py", "scope086.py")]
    inherited = [Path(carrier.__file__), Path(previous.__file__), Path(carrier.relay.__file__),
                 Path(carrier.hook.__file__), carrier.HERE / "stock_pipe083.py", carrier.HERE / "budget083.py", carrier.HERE / "inner_m4_083.py"]
    return {path.name: pin(path) for path in local + inherited}


def picture_custody(cards):
    a, b, c = (cards[lane]["preflight"] for lane in ("prepared_A", "prepared_B", "candidate_revert"))
    need(a["starts_from_native"] == b["starts_from_native"] == c["starts_from_native"] and
         a["native_final"] == b["native_final"], "Ordinary A/B did not start and keep the same editable native draft")
    need(a["decision"]["active_geometry_sha256"] == b["decision"]["result"]["active_geometry_sha256"],
         "A/B ordinary independent reopen did not verify the same active shape")
    proven = {}
    for name in CASEBOOK["requested_picture_roles"]:
        rows = [lane["four_actual_app_originals"][name] for lane in (a, b, c)]
        first, *rest = rows
        keys = ("camera", "state", "width", "height", "evaluated_geometry_sha256", "actual_app_sha256")
        need(all(all(first[key] == other[key] for key in keys) for other in rest),
             "Identical registered seed did not use the same four actual App PNGs and camera")
        proven[name] = {key: first[key] for key in keys}
    need("portrait_before" not in a["expected_published_original_roles"] and
         set(b["expected_published_original_roles"]) == set(c["expected_published_original_roles"]) == set(proven),
         "The formerly missing same-camera before portrait did not become reopenable")
    return proven


def gate(out, arguments):
    engine, replay, scope = (read(path) for path in (arguments.engineering, arguments.replay, arguments.scope))
    need(engine["status"] in {"pass", "passed"} and replay["status"] == scope["status"] == "passed" and
         replay["casebook_sha256"] == sha256(RAW).hexdigest(), "Native, prior raw evidence, or actual permission replay failed")
    candidate = read(arguments.candidate)["product"]
    need(candidate["commit"] == arguments.candidate_commit == engine["B_commit"] and
         engine["A_commit"] == CASEBOOK["baseline_product"]["commit"] and
         engine["casebook"]["sha256"] == sha256(RAW).hexdigest() and
         engine["exact_geometry_and_ordered_png_payload_equal"],
         "Candidate or baseline differs from the separately fixed native source and matched photo proof")
    paths = {"prepared_A": arguments.prepared_a, "prepared_B": arguments.prepared_b,
             "candidate_revert": arguments.candidate_revert, "end_to_end_B": arguments.end_to_end_b, "wind_B": arguments.wind_b}
    cases = {slot: intake(slot, BASELINE if slot.endswith("_A") else arguments.candidate) for slot in ORDER}
    cards = {}
    for slot, receipt in paths.items():
        result = cards[slot] = read(receipt)
        lane = cases["prepared_B" if slot == "candidate_revert" else slot]
        need(result["status"] == "client_preflight_pass" and result["count_actual_turns"] == 0
             and not result.get("submission_audit_failed") and result["candidate"] == lane["product"]
             and closed(receipt.parent, result), "Only actually closed zero-model ordinary receipts qualify")
    for slot in ("prepared_B", "candidate_revert"):
        p = cards[slot]["preflight"]
        state = "verified" if slot == "prepared_B" else "reverted"
        need(p["remaining_at_actual_view"] == 2 and p["actual_total_after_seed"] == 5 and
             p["decision"]["state"] == state and p["decision"]["stage_costs"]["native_host_requests"] == 1,
             "Actual B retain or revert did not qualify from only two remaining")
    baseline = cards["prepared_A"]["preflight"]
    need([r["op"] for r in baseline["actual_calls"]] == ["view_preview", "review", "commit", "verify_delivery"]
         and baseline["actual_total_after_seed"] == 4, "A did not use the true original three-step keep path")
    end_photo = cards["end_to_end_B"]["preflight"]
    need(checked(end_photo["front_attachment"]).is_file() and checked(end_photo["ordinary_original"]).is_file()
         and cards["end_to_end_B"]["native_before"] == cards["end_to_end_B"]["native_after"],
         "The identical end-to-end original was not proved in the true App event path")
    wind_receipt = paths["wind_B"].parent / "ORDINARY_WIND_CONTROLS.json"
    wind = read(wind_receipt)["body"]
    shape = wind["shape_evidence"]
    cross = shape["cross_draft_same_material"]
    need(wind["writes"] == 0 and cross["status"] == "unknown" and cross["repair_direction"] is None
         and [row["source"] for row in shape["sections_in_source_order"]] == ["current", "historical"]
         and [row["section"]["covered"] for row in shape["sections_in_source_order"]] == [4, 8]
         and all(v["paired_same_material_location"] == 0 and v["attempted"] == 81 for v in cross["coverage"].values()),
         "Wind actual ordinary App did not keep proof of two separate sections and unknown repair direction")
    a, b = (read(checked(cards[name]["opened"]["catalog"])) for name in ("prepared_A", "prepared_B"))
    end = read(checked(cards["end_to_end_B"]["opened"]["catalog"]))
    need(set(a) == set(b) == {NATIVE, M4} and a[M4] == b[M4] == end[M4] and set(a[NATIVE]) == set(b[NATIVE])
         and all(value == b[NATIVE][name] for name, value in a[NATIVE].items() if name != TOOL),
         "Candidate ordinary App leaked new tool permissions or changed fixed M4")
    plan = {"status": "passed", "order": list(ORDER), "cases": cases,
            "prompts": {slot: questions(cases[slot]["mode"]) for slot in ORDER},
            "expected_turns": {"prepared_A": 1, "prepared_B": 1, "end_to_end_B": 2, "wind_B": 1},
            "native": pin(arguments.engineering), "replay": pin(arguments.replay), "scope": pin(arguments.scope),
            "candidate": pin(arguments.candidate), "controller": controller(), "casebook": f"{CONTRACT}:{OBJECT}",
            "casebook_sha256": sha256(RAW).hexdigest(), "same_four_pictures": picture_custody(cards),
            "wind_ordinary_separate_shapes": pin(wind_receipt), "no_new_probe_models": True}
    return put(out / "SUMMARY.json", {"status": "passed", "plan": put(out / "PLAN.json", plan),
               "slots": {slot: pin(receipt) for slot, receipt in paths.items()}, "actual_turns": 0})


def formal(out, args):
    gate_record = read(args.gate)
    plan = read(checked(gate_record["plan"]))
    claim = ROOT / "consumer/FORMAL_CLAIM.json"
    need(args.approve and gate_record["status"] == "passed" and not claim.exists()
         and plan["controller"] == controller() and plan["order"] == list(ORDER) and
         plan["prompts"] == {slot: list(questions(plan["cases"][slot]["mode"])) for slot in ORDER},
         "No repeated or changed formal 086 slot is authorized")
    for evidence in (plan["native"], plan["replay"], plan["scope"], plan["candidate"], *gate_record["slots"].values()):
        checked(evidence)
    saved_plan = put(out / "PLAN.json", plan)
    put(claim, {"gate": pin(args.gate), "plan": saved_plan, "order": list(ORDER), "generation": str(out)})
    archives = {}
    replay = read(checked(plan["replay"]))
    for slot in ORDER:
        leaf = out / slot
        result = execute(leaf, slot, plan["cases"][slot], replay, "formal", read(checked(gate_record["slots"][slot])), saved_plan)
        archives[slot] = pin(leaf / "RESULT.json")
        if not closed(leaf, result):
            break
    reports = {slot: read(checked(p)) for slot, p in archives.items()}
    complete = all(slot in reports and
                   reports[slot]["status"] == "turns_completed" and
                   reports[slot]["count_actual_turns"] == plan["expected_turns"][slot] and
                   (slot != "end_to_end_B" or reports[slot].get("actual_model_user_front")) for slot in ORDER)
    summary = put(out / "SUMMARY.json", {"status": "passed" if complete else "partial_or_failed", "plan": saved_plan,
                "slots": archives, "unlaunched": [slot for slot in ORDER if slot not in archives],
                "actual_turns": sum(report["count_actual_turns"] for report in reports.values()),
                "status_is_turn_completion_only": True, "independent_task_scoring_pending": True})
    costs = {slot: tally(out / slot) for slot in archives}
    for slot, due in costs.items():
        result = reports[slot]
        due["actual_nested_scene_business"] = actual_child_rows(out / slot, result)
        due["operator_seed_outside_model_window"] = result.get("prepared_handoff")
    put(out / "COSTS.json", {"summary": summary, "plan": saved_plan, "slots": costs,
        "qualification": pin(args.gate), "new_auxiliary_model_turns": 0})
    return complete


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("gate", "formal"))
    cli.add_argument("generation")
    for key in ("engineering", "replay", "scope", "candidate", "prepared-a", "prepared-b", "candidate-revert", "end-to-end-b", "wind-b", "gate"):
        cli.add_argument("--" + key, type=Path)
    cli.add_argument("--candidate-commit")
    cli.add_argument("--approve", action="store_true")
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Keep frozen 086 raw transactions separate")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    try:
        completed = {"gate": gate, "formal": formal}[args.phase](out, args)
    except Exception:
        put(out / "CONTROLLER_FAILURE.json", {"mode": args.phase, "traceback": traceback.format_exc(),
            "formal_claim_exists": (ROOT / "consumer/FORMAL_CLAIM.json").is_file()})
        raise
    raise SystemExit(0 if completed else 1)
