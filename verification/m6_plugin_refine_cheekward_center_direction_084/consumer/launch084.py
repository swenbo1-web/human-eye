"""Freeze 084 ordinary App qualification and each authorized formal submission."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re

from app084 import (ATTACHED, CAP, CASEBOOK, HERE, M4, NATIVE, ORDER, QUESTIONS, ROOT, TOOL, WINDOW_NS,
                    checked, closed, formal_slot, intake, need, pin, prior, production, put, read, relay)
from replay084 import CASEBOOK_OBJECT, CONTRACT, RAW_CASEBOOK
from cost079 import tally

ARMS = {
    "artec_A": ("26849696b5f7ae34010952e3e2a0ffa0ff5827d3", ROOT / "product_084_a_resident/PRODUCT.json"),
    "artec_B": ("d71f4fc3e023654ee33040899c4d673c82eff17a", ROOT / "product_084_b_final/PRODUCT.json"),
}


def controller():
    local = [Path(__file__), HERE / "app084.py", HERE / "replay084.py"]
    stock = [Path(prior.__file__), Path(prior.relay.__file__), Path(prior.hook.__file__),
             prior.HERE / "inner_m4_083.py", prior.HERE / "budget083.py", prior.HERE / "stock_pipe083.py"]
    return {path.name: pin(path) for path in (*local, *stock)}


def actual_child_rows(leaf, report):
    dossier = read(checked(report["native_business"]))
    rows = dossier["nested_calls"]
    matched = []
    for row in rows:
        route = leaf / "inside_m4" / str(row["wrapper_pid"])
        tx = route / "STOCK_TX.jsonl"
        rx = route / "STOCK_RX.jsonl"
        with tx.open("rb") as stream:
            actual_requests = {sha256(line).hexdigest() for line in stream}
        if row["sent_ns"] is None:
            need(row["request_sha256"] not in actual_requests, "One refused child request reached the real M4 stock")
            continue
        need(row["request_sha256"] in actual_requests, "The physical paid child request is absent from the actual provider")
        if row["reply_ns"] is not None:
            with rx.open("rb") as stream:
                need(row["reply_sha256"] in {sha256(line).hexdigest() for line in stream},
                     "Original M4 response digest changed")
        matched.append(row["ordinal"])
    return {"wire": report["native_business"], "raw_requests_matched": matched,
            "actual_forwarded_child": len(matched), "actual_formal_m6_plus_direct_m4_admitted": dossier["formal_outer_admitted"],
            "actual_formal_nested_m4_sent": dossier["formal_nested_sent"]}


def original_roles_matches(arms):
    a, b = arms["artec_A"], arms["artec_B"]
    need(a["real_originals"] == b["real_originals"] and a["operator_native_active"] == b["operator_native_active"]
         and a["independent_actual_reopen"]["active_geometry_sha256"] == b["independent_actual_reopen"]["active_geometry_sha256"],
         "Same chosen points and strength produced different A/B geometry or original inputs")
    roles = {}
    for key, first in a["four_actual_app_inline_images"].items():
        other = b["four_actual_app_inline_images"][key]
        fields = ("state", "camera", "width", "height", "evaluated_geometry_sha256", "actual_app_sha256")
        need(all(first[attr] == other[attr] for attr in fields),
             "Ordinary guidance changed actual same-draft photographs")
        roles[key] = {name: first[name] for name in fields}
    return roles


def gate(out, args):
    engine = read(args.engineering)
    external = ROOT / "engineering/d01/A_external/RESULT.json"
    replay = read(args.replay)
    need(engine["status"] in ("passed", "pass") and replay["status"] == "passed" and replay["actual_q2_remaining"] == 4,
         "084 frozen ordinary native gates or authentic prior App trace did not pass")
    need(engine["A_commit"] == ARMS["artec_A"][0] and engine["B_commit"] == ARMS["artec_B"][0] and
         read(external)["status"] == "passed", "The final same-source native or external-change control did not pass")
    for key in ("old_actual_app_q2_meter", "old_actual_app_q1_original", "old_actual_true_nested"):
        checked(replay[key])
    paths = {"artec_A": args.preflight_A, "artec_B": args.preflight_B}
    lanes, results, scopes, arms, wire_children = {}, {}, {}, {}, {}
    for slot in ORDER:
        commit, product = ARMS[slot]
        need(read(product)["product"]["commit"] == commit, "Unqualified replacement of the stable product source")
        lanes[slot] = intake(slot, product)
        result = results[slot] = read(paths[slot])
        leaf = paths[slot].parent
        need(result["status"] == "client_preflight_pass" and result["count_actual_turns"] == 0
             and not result.get("submission_audit_failed") and result["candidate"] == lanes[slot]["product"] and closed(leaf, result),
             "Actual App preparation did not finish on this pinned product")
        armed = read(checked(read(leaf / "LAUNCH_BINDING.json")["config"]))["local_refine"]["guided_reference"]
        need((armed.get("continuation_actions") is True) == lanes[slot]["continuation_actions"],
             "Actual connector did not bind only B's observe-only continuation aid")
        scopes[slot] = read(checked(result["opened"]["catalog"]))
        arm = arms[slot] = result["actual_operator_chain"]
        auth = read(checked(arm["operator_q2_receipt"]))
        denied = read(checked(arm["q1_prepare_denied"]))
        first_operator = read(leaf / "OPERATOR_ACTUAL_WINDOW.json")
        real_thread = read(checked(auth["actual_same_thread_readback"]))
        counts = arm["total_actual_scene_requests"]
        need(arm["status"] == "passed" and auth["thread"] == first_operator["thread"] ==
             real_thread["actual_app_reply"]["thread"]["id"] == result["opened"]["thread_id"]
             and first_operator["no_model_turn_submitted"] and auth["not_a_model_turn"],
             "Actual operator kept one App thread and real second-phase receipt")
        need(auth["real_operator_authority"] and auth["same_deadline_ns"] == first_operator["deadline_ns"]
             and auth["counts_before_editable_phase"]["combined"] < counts["combined"] <= CAP
             and denied["before"] == denied["after"] and denied["phase"] == 1 and denied["reply"]["isError"],
             "Physical operator flow left the established shared cap or read-only phase")
        wire_children[slot] = actual_child_rows(leaf, result)
        need(wire_children[slot]["actual_forwarded_child"] == 3, "Missing real M4 child provider raw trace")
    a, b = (scopes[slot] for slot in ORDER)
    need(set(a) == set(b) == {NATIVE, M4} and a[M4] == b[M4], "Actual App M4 or provider conditions differ")
    # Only B's ordinary use instructions and the resulting paired action text may differ.
    for name, tool in a[NATIVE].items():
        other = b[NATIVE][name]
        need(tool == other or name == TOOL and {k: v for k, v in tool.items() if k != "description"} ==
             {k: v for k, v in other.items() if k != "description"},
             "Candidate changed ordinary tool inventory, parameters or write access")
    a_actions = read(checked(arms["artec_A"]["explicit_horizontal_compare"]))["body"]["next_actions"]
    b_actions = read(checked(arms["artec_B"]["explicit_horizontal_compare"]))["body"]["next_actions"]
    a_missing = read(checked(arms["artec_A"]["missing_originals"]))["body"].get("next_actions") or {}
    b_missing = read(checked(arms["artec_B"]["missing_originals"]))["body"].get("next_actions") or {}
    same_continuation = (a_actions == b_actions and a_missing == b_missing)
    if not same_continuation:
        need(set(b_actions) - set(a_actions) == {"prepare_with_confirmed_strength"}
             and not a_missing and set(b_missing) == {"read_missing_originals", "retry_after_originals"},
             "Observed A/B difference is outside the contracted ordinary continuation")
    images = original_roles_matches(arms)
    formal_order = ["artec_A"] if same_continuation else list(ORDER)
    plan = {"status": "passed", "order": formal_order, "expected_frozen_order": list(ORDER),
            "equivalent_recovered_continuations_skip_B": same_continuation, "cases": lanes, "questions": QUESTIONS,
            "budget": {"calls": CAP, "shared_ns": WINDOW_NS}, "model": production.model.MODEL, "effort": production.model.EFFORT,
            "engineering": pin(args.engineering), "external_change_control": pin(external),
            "replay": pin(args.replay), "controller": controller(),
            "casebook": f"{CONTRACT}:{CASEBOOK_OBJECT}", "casebook_sha256": sha256(RAW_CASEBOOK).hexdigest(),
            "frozen_first_front": ATTACHED(), "same_four_ordinary_qualification_roles": images,
            "verified_stock_child": wire_children, "wind_is_physical_engineering_only": True}
    return put(out / "SUMMARY.json", {"status": "passed", "plan": put(out / "PLAN.json", plan),
               "slots": {slot: pin(path) for slot, path in paths.items()}, "actual_turns": 0})


def formal(out, args):
    qualified = read(args.gate)
    plan = read(checked(qualified["plan"]))
    claim = ROOT / "consumer/FORMAL_CLAIM.json"
    need(args.approve and not claim.exists() and qualified["status"] == "passed"
         and plan["controller"] == controller() and plan["frozen_first_front"] == ATTACHED()
         and plan["questions"] == {name: list(q) for name, q in QUESTIONS.items()}
         and plan["order"] == (["artec_A"] if plan["equivalent_recovered_continuations_skip_B"] else list(ORDER))
         and plan["budget"] == {"calls": CAP, "shared_ns": WINDOW_NS},
         "No repeat, unqualified formal App owner, added Wind slot, or changed frozen qualification")
    for item in (plan["engineering"], plan["external_change_control"], plan["replay"], *qualified["slots"].values()):
        checked(item)
    local_plan = put(out / "PLAN.json", plan)
    put(claim, {"gate": pin(args.gate), "plan": local_plan, "order": plan["order"], "generation": str(out)})
    slots = {}
    for slot in plan["order"]:
        leaf = out / slot
        ready = read(checked(qualified["slots"][slot]))
        result = formal_slot(leaf, slot, plan["cases"][slot], ready, local_plan)
        slots[slot] = pin(leaf / "RESULT.json")
        if not closed(leaf, result):
            break
    reports = {slot: read(checked(path)) for slot, path in slots.items()}
    complete = all(slot in reports and reports[slot]["status"] == "turns_completed"
                   and reports[slot]["count_actual_turns"] == 2 and reports[slot].get("actual_model_user_front")
                   for slot in plan["order"])
    summary = put(out / "SUMMARY.json", {"status": "passed" if complete else "partial_or_failed", "plan": local_plan,
                "slots": slots, "unlaunched": [slot for slot in plan["order"] if slot not in slots],
                "actual_turns": sum(r["count_actual_turns"] for r in reports.values())})
    costs = {slot: tally(out / slot) for slot in slots}
    for slot, result in reports.items():
        costs[slot]["actual_nested_scene_business"] = actual_child_rows(out / slot, result)
    put(out / "COSTS.json", {"summary": summary, "plan": local_plan, "slots": costs,
        "qualification": pin(args.gate), "new_auxiliary_model_turns": 0, "wind_model_turns": 0})
    return complete


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("gate", "formal"))
    cli.add_argument("generation")
    for key in ("engineering", "preflight-A", "preflight-B", "replay", "gate"):
        cli.add_argument("--" + key, type=Path)
    cli.add_argument("--approve", action="store_true")
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Private generation escaped 084's evidence root")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    success = {"gate": gate, "formal": formal}[args.phase](out, args)
    raise SystemExit(0 if success else 1)
