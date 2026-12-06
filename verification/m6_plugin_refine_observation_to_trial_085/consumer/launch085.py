"""Join qualifying ordinary App receipts and run the three frozen natural 085 slots."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re

from app085 import (ATTACHED, BASELINE, CAP, CASEBOOK, M4, NATIVE, ORDER, QUESTIONS, ROOT, TOOL,
                    WINDOW_NS, actual_model_slot, carrier, checked, closed, intake, need, pin, previous,
                    production, put, read)
from replay085 import CASEBOOK_OBJECT, CONTRACT, RAW_CASEBOOK
from cost079 import tally
from launch084 import actual_child_rows

HERE = Path(__file__).resolve().parent
FINAL_B = ROOT / "product_085_ready/PRODUCT.json"
FINAL_B_GIT = "24fcc89953320ff64fdc2288500b39983284df9f"


def controller():
    local = [Path(__file__), HERE / "app085.py", HERE / "replay085.py"]
    inherited = [
        Path(previous.__file__), Path(carrier.__file__), Path(carrier.relay.__file__), Path(carrier.hook.__file__),
        carrier.HERE / "stock_pipe083.py", carrier.HERE / "budget083.py", carrier.HERE / "inner_m4_083.py",
    ]
    return {p.name: pin(p) for p in local + inherited}


def wind_result(leaf, result):
    response = read(leaf / "ORDINARY_WIND_CONTROLS.json")
    value = response["body"]
    observed = value["observation_to_trial"]
    ops = read(checked(result["opened"]["catalog"]))[NATIVE][TOOL]["inputSchema"]["properties"]["op"]
    names = set(ops.get("enum", [ops.get("const")]))
    need(observed["writes"] == 0 and observed["geometry_edit_authorized"] is False
         and observed["state"] == "observe_or_retain" and
         not any(entry.get("next_request") or entry.get("observation_ref") for entry in observed["candidates"])
         and value["repair_direction"]["status"] == "unknown"
         and value["target"]["coverage"]["paired_same_material_location"] == 0
         and value["reference"]["coverage"]["paired_same_material_location"] == 0
         and value["target"]["section"]["covered"] == 4 and value["reference"]["section"]["covered"] == 8
         and not names & {"prepare_reference_trial", "preview", "commit", "revert"}
         and result["native_before"] == result["native_after"],
         "Wind ordinary App did not preserve separate actual measurements and unknown cross-version repair direction")
    return {"actual_ordinary_unknown": pin(leaf / "ORDINARY_WIND_CONTROLS.json"),
            "actual_app_originals": result["preflight"]["wind_paired_originals"], "active_geometry_unchanged": True}


def paired(arms):
    a, b = (arms[name] for name in ("artec_A", "artec_B"))
    need(a["observed_selection_triangle"] == b["observed_selection_triangle"] == 73271 and
         a["actual_regional_originals"] == b["actual_regional_originals"]
         and a["operator_native_active"] == b["operator_native_active"]
         and a["independent_actual_reopen"]["active_geometry_sha256"] == b["independent_actual_reopen"]["active_geometry_sha256"],
         "True App A/B changed the selected original material point, photo, draft native state or cold readback")
    images = {}
    for role, row in a["four_actual_app_inline_images"].items():
        other = b["four_actual_app_inline_images"][role]
        fields = ("camera", "state", "width", "height", "evaluated_geometry_sha256", "actual_app_sha256")
        need(all(row[field] == other[field] for field in fields), "Same primary point has different A/B photo evidence")
        images[role] = {field: row[field] for field in fields}
    return images


def gate(out, args):
    engineering = read(args.engineering)
    native_replay = read(args.replay)
    need(engineering["status"] in {"passed", "pass"} and native_replay["status"] == "passed" and
         native_replay["actual_paid_scene_before_both_observations"] == 12
         and read(FINAL_B)["product"]["commit"] == FINAL_B_GIT,
         "Exact 085 engineering, same 73271 App or authentic old 12-call boundary did not qualify")
    for evidence in ("authentic_old_window", "authentic_old_same_thread_q2", "actual_user_original_model_frame"):
        checked(native_replay[evidence])
    paths = {"artec_A": args.artec_a, "artec_B": args.artec_b, "wind_B": args.wind_b}
    lanes, facts, scopes, arms = {}, {}, {}, {}
    for slot in ORDER:
        lanes[slot] = asset = intake(slot, BASELINE if slot == "artec_A" else FINAL_B)
        leaf = paths[slot].parent
        report = read(paths[slot])
        need(report["status"] == "client_preflight_pass" and report["count_actual_turns"] == 0
             and not report.get("submission_audit_failed") and report["candidate"] == asset["product"]
             and closed(leaf, report), "The candidate lacks closed true ordinary App qualification")
        tools = scopes[slot] = read(checked(report["opened"]["catalog"]))
        spec = read(checked(read(leaf / "LAUNCH_BINDING.json")["config"]))["local_refine"]["guided_reference"]
        need(spec.get("continuation_actions") is True and
             (spec.get("observation_to_trial") is True) == asset["observation_to_trial"],
             "Actual App connector did not use the selected narrow guidance condition")
        if slot == "wind_B":
            need(set(tools) == {NATIVE}, "Wind ordinary read-only cannot dispatch M4 or edits")
            facts[slot] = wind_result(leaf, report)
            continue
        need(set(tools) == {NATIVE, M4}, "Both Artec lanes must expose identical M4 ordinary companion")
        arm = arms[slot] = report["actual_operator_chain"]
        first = read(checked(arm["real_q1_refusal"]))
        second = read(checked(arm["operator_q2_receipt"]))
        identity = read(checked(second["actual_same_thread_readback"]))
        auth = read(leaf / "OPERATOR_ACTUAL_WINDOW.json")
        chosen = read(checked(arm["confirmed_first_selection"]))
        prep = read(checked(arm["preparation"]))
        need(arm["status"] == "passed" and first["reply"]["isError"] and first["phase"] == 1
             and first["before"] == first["after"] and first["grant"] is None
             and second["phase"] == 2 and second["real_operator_authority"] and second["not_a_model_turn"]
             and second["thread"] == auth["thread"] == identity["actual_app_reply"]["thread"]["id"]
             and second["same_deadline_ns"] == auth["deadline_ns"] and auth["actual_scene_budget"] == 18
             and second["counts_before_editable_phase"]["combined"] == 12 and arm["total_actual_scene_requests"]["combined"] == 18
             and prep["phase"] == 2 and prep["request"] == chosen["input"]
             and chosen["first_observation_selected"] and chosen["input"]["strength"] == "moderate"
             and ("observation_ref" in chosen["input"]) == asset["observation_to_trial"]
             and prep["body"].get("selected_observation_ref") == chosen["input"].get("observation_ref"),
             "Actual held selection, first-phase refusal, same-thread second phase or exact shared cap failed")
        actual = actual_child_rows(leaf, report)
        need(actual["actual_forwarded_child"] == 6, "Measured held prefix lost true M4 business or its archived bytes")
        facts[slot] = {"actual_scene_calls": arm["total_actual_scene_requests"], "actual_nested_stock": actual,
                       "operator_authorization": arm["operator_q2_receipt"],
                       "ordinary_independent_readback": arm["independent_actual_reopen"]}
    a, b = (scopes[slot] for slot in ("artec_A", "artec_B"))
    need(a[M4] == b[M4] and set(a[NATIVE]) == set(b[NATIVE]), "A/B ordinary tool inventory changed")
    for name in a[NATIVE]:
        if name != TOOL:
            need(a[NATIVE][name] == b[NATIVE][name], "Other ordinary App tools changed")
    a_props, b_props = (tools[NATIVE][TOOL]["inputSchema"]["properties"] for tools in (a, b))
    need("observation_ref" not in a_props and "observation_ref" in b_props
         and all(v == b_props[k] for k, v in a_props.items()), "Candidate changed existing accepted inputs and scope")
    plan = {"status": "passed", "order": list(ORDER), "expected_turns": {"artec_B": 2, "artec_A": 2, "wind_B": 1},
            "cases": lanes, "questions": QUESTIONS, "frozen_first_front": ATTACHED(),
            "budget": {"calls": CAP, "shared_ns": WINDOW_NS}, "model": production.model.MODEL, "effort": production.model.EFFORT,
            "native_gate": pin(args.engineering), "replay": pin(args.replay), "controller": controller(),
            "casebook": f"{CONTRACT}:{CASEBOOK_OBJECT}", "casebook_sha256": sha256(RAW_CASEBOOK).hexdigest(),
            "true_same_point_and_four_photo_roles": paired(arms), "true_app_qualification": facts,
            "same_business_count_both_artec": True, "b_compact_selected_request_differs": True}
    return put(out / "SUMMARY.json", {"status": "passed", "plan": put(out / "PLAN.json", plan),
              "slots": {slot: pin(path) for slot, path in paths.items()}, "actual_turns": 0})


def formal(out, args):
    qualified = read(args.gate)
    plan = read(checked(qualified["plan"]))
    claim = ROOT / "consumer/FORMAL_CLAIM.json"
    need(args.approve and not claim.exists() and qualified["status"] == "passed"
         and plan["controller"] == controller() and plan["frozen_first_front"] == ATTACHED()
         and plan["questions"] == {key: list(value) for key, value in QUESTIONS.items()}
         and plan["order"] == list(ORDER) and plan["budget"] == {"calls": CAP, "shared_ns": WINDOW_NS},
         "No repeated, unqualified, or altered formal 085 submission")
    for item in (plan["native_gate"], plan["replay"], *qualified["slots"].values()):
        checked(item)
    local_plan = put(out / "PLAN.json", plan)
    put(claim, {"gate": pin(args.gate), "plan": local_plan, "order": list(ORDER), "generation": str(out)})
    slots = {}
    for slot in ORDER:
        leaf = out / slot
        ready = read(checked(qualified["slots"][slot]))
        report = actual_model_slot(leaf, slot, plan["cases"][slot], ready, local_plan)
        slots[slot] = pin(leaf / "RESULT.json")
        if not closed(leaf, report):
            break
    records = {slot: read(checked(path)) for slot, path in slots.items()}
    complete = all(
        slot in records and records[slot]["status"] == "turns_completed"
        and records[slot]["count_actual_turns"] == plan["expected_turns"][slot]
        and (slot == "wind_B" or records[slot].get("actual_model_user_front")) for slot in ORDER)
    summary = put(out / "SUMMARY.json", {"status": "passed" if complete else "partial_or_failed", "plan": local_plan,
                "slots": slots, "unlaunched": [slot for slot in ORDER if slot not in slots],
                "actual_turns": sum(r["count_actual_turns"] for r in records.values())})
    costs = {slot: tally(out / slot) for slot in slots}
    for slot in slots:
        costs[slot]["actual_nested_scene_business"] = actual_child_rows(out / slot, records[slot])
    put(out / "COSTS.json", {"summary": summary, "plan": local_plan, "slots": costs,
                           "qualification": pin(args.gate), "new_auxiliary_model_turns": 0})
    return complete


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("gate", "formal"))
    cli.add_argument("generation")
    for key in ("engineering", "artec-a", "artec-b", "wind-b", "replay", "gate"):
        cli.add_argument("--" + key, type=Path)
    cli.add_argument("--approve", action="store_true")
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Private generation escaped the 085 evidence root")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    raise SystemExit(0 if {"gate": gate, "formal": formal}[args.phase](out, args) else 1)
