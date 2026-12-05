"""Seal actual App evidence and dispatch each authorized 083 model question only once."""
from argparse import ArgumentParser
from base64 import b64decode
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re

from app083 import (BASELINE, CAP, CASEBOOK, CASEBOOK_BYTES, CASES_GIT, HERE, M4, NATIVE, ORDER,
                    QUESTIONS, ROOT, TOOL, WINDOW_NS, checked, cleaned, execute_cell, hook, intake,
                    need, pin, prior, production, put, read, relay)
from cost079 import tally


def controller():
    local = [Path(__file__), *(HERE / name for name in (
        "app083.py", "relay083.py", "budget083.py", "inner_m4_083.py", "stock_pipe083.py", "replay083.py"))]
    shared = [Path(hook.__file__), Path(prior.__file__), prior.HERE / "relay082.py", prior.HERE / "stock_pipe082.py"]
    return {path.name: pin(path) for path in (*local, *shared)}


def ownership(leaf, result):
    if not cleaned(leaf, result):
        return False
    if result["case"] == "artec":
        record = read(leaf / "m4_native/TERMINAL_OWNERSHIP.json")
        return (record["status"] == "pass" and record["process_reaped"] and not record["released_port"]["owned_listener"]
                and not record["released_port"]["any_listener"] and record["source_unchanged"] and record["owned_copy_unchanged"])
    return not (leaf / "m4_native").exists()


def catalog(path):
    result = read(path)
    return read(checked(result["opened"]["catalog"]))


def real_child_wire(leaf, report):
    manifest = read(checked(report["native_business"]))
    charges = manifest["nested_calls"]
    matches = []
    for call in charges:
        root = leaf / "inside_m4" / str(call["wrapper_pid"])
        stock = root / "STOCK_TX.jsonl"
        if call["sent_ns"] is None:
            need(not stock.is_file() or not any(sha256(line).hexdigest() == call["request_sha256"]
                     for line in stock.read_bytes().splitlines(keepends=True)),
                 "A denied child identity reached the actual stock provider")
            continue
        with stock.open("rb") as stream:
            requests = [sha256(line).hexdigest() for line in stream]
        need(requests.count(call["request_sha256"]) == 1, "A nested charged dispatch vanished from its raw stock trace")
        if call["reply_ns"] is not None:
            with (root / "STOCK_RX.jsonl").open("rb") as stream:
                replies = [sha256(line).hexdigest() for line in stream]
            need(replies.count(call["reply_sha256"]) == 1, "Actual stock M4 reply hash changed")
        matches.append(call["ordinal"])
    observed = []
    if report["slot"] == "artec_B":
        for req, body, reply in production.native_calls(leaf):
            if req.get("arguments", {}).get("op") != relay.REINSPECT:
                continue
            value = body or {}
            work = value.get("work") or {}
            observed.append({"actual_execution_id": (req.get("_meta") or {}).get("callId"),
                "status": value.get("status"), "error": value.get("reason") or value.get("error"),
                "observed_native_work": work, "inline_response_image_bytes": sum(
                    len(b64decode(part["data"], validate=True)) for part in reply["content"] if part["type"] == "image"),
                "png": (value.get("oblique") or {}).get("original_png")})
    return {"business_receipt": report["native_business"], "matched_true_stock_child_requests": matches,
            "formal_outer_admitted": manifest["formal_outer_admitted"],
            "formal_nested_admitted": manifest["formal_nested_admitted"], "formal_nested_sent": manifest["formal_nested_sent"],
            "formal_nested_replied": manifest["formal_nested_replied"],
            "nested_refusals": dict(Counter(row["reason"] for row in charges if not row["admitted"])),
            "reinspection_visible_work": observed}


def gate(out, args):
    engine = read(args.engineering)
    need(engine["status"] in ("pass", "passed"), "Exact ordinary native engineering has not passed")
    old_product = read(BASELINE)["product"]
    active_candidate = read(args.candidate)["product"]
    need(old_product["commit"] == CASEBOOK["m6_baseline"]["commit"] and
         old_product["identity"]["source_sha256"] == CASEBOOK["m6_baseline"]["source_sha256"],
         "A checked source differs from its fixed productive baseline")
    need(active_candidate["commit"] == "67ccca2b309849ca20b94eba6f98d95e3191fc06" and
         sha256(prior.public_casebook()).hexdigest() == CASEBOOK["inputs_from_082"]["sha256"],
         "Candidate or inherited 082 original input pin differs")
    replay = read(args.replay)
    need(replay["status"] == "passed" and replay["controlled_cost_boundary"]["status"] == "passed"
         and all(source == pin(HERE / name) for name, source in replay["source"].items()),
         "Direct, nested, prior carrier or image scoring replay changed")
    cases = {slot: intake(slot, args.candidate) for slot in ORDER}
    paths = {"artec_A": args.preflight_A, "artec_B": args.preflight_B, "wind_readonly": args.preflight_wind}
    records = {slot: read(path) for slot, path in paths.items()}
    for slot in ORDER:
        result, leaf = records[slot], paths[slot].parent
        need(result["status"] == "client_preflight_pass" and result["count_actual_turns"] == 0
             and result["candidate"] == cases[slot]["product"] and not result.get("submission_audit_failed")
             and ownership(leaf, result), "Only actual clean zero-model ordinary App records may qualify")
    actual = {slot: catalog(path) for slot, path in paths.items()}
    front = prior.photo_pin()
    for slot in ("artec_A", "artec_B"):
        result = records[slot]
        attached = read(checked(result["front_attachment"]))
        need(set(actual[slot]) == {NATIVE, M4} and set(actual[slot][M4]) == {relay.M4_TOOL}
             and attached["asset"]["sha256"] == front["sha256"] and attached["original"] == front
             and result["preflight"]["ordinary_original"] and result["preflight"]["m4"]["status"] == "passed",
             "Both actual Artec App arms require one matching M4 route and the same original App photo")
    a, b = (actual[slot][NATIVE] for slot in ("artec_A", "artec_B"))
    need(set(a) == set(b) and {n: v for n, v in a.items() if n != TOOL} == {n: v for n, v in b.items() if n != TOOL}
         and actual["artec_A"][M4] == actual["artec_B"][M4]
         and set(actual["wind_readonly"]) == {NATIVE} and records["wind_readonly"]["preflight"]["wind_paired_originals"],
         "Only B's ordinary local refine metadata may differ. Wind needs its two original read-only views.")
    a_operations, b_operations = (set(tools[TOOL]["inputSchema"]["properties"]["op"]["enum"]) for tools in (a, b))
    need(a_operations | {relay.REINSPECT} == b_operations and relay.REINSPECT not in a_operations,
         "B changed the other available M6 operations")
    current = records["artec_B"]
    probe = current["preflight"]["reinspection"]
    need(probe["status"] == "passed" and probe["ordinary_app_reinspection"] and probe["ordinary_app_stale_refused"]
         and probe["unissued_front_rejected"] and probe["issued_front_same_point"],
         "Actual B App reinspection and latest-pose refusal are required")
    nested = real_child_wire(paths["artec_B"].parent, current)
    need(len(nested["matched_true_stock_child_requests"]) == 3 and nested["formal_nested_sent"] == 0,
         "Separate actual preflight should have its front, child and exact repick independently archived")
    plan = {"status": "passed", "order": list(ORDER), "cases": cases, "questions": QUESTIONS,
            "expected_formal_questions": {slot["id"]: slot["turns"] for slot in CASEBOOK["fresh_slots"]},
            "budget": {"calls": CAP, "shared_ns": WINDOW_NS}, "model": production.model.MODEL, "effort": production.model.EFFORT,
            "engineering": pin(args.engineering), "meter_and_carrier_replay": pin(args.replay), "controller": controller(),
            "casebook_source": CASES_GIT, "casebook_sha256": sha256(CASEBOOK_BYTES).hexdigest(), "frozen_first_front": front,
            "m4_commit": hook.COMMIT, "real_b_preflight_nested": nested}
    return put(out / "SUMMARY.json", {"status": "passed", "plan": put(out / "PLAN.json", plan),
               "slots": {slot: pin(path) for slot, path in paths.items()}, "actual_turns": 0})


def formal(out, args):
    qualified = read(args.gate)
    plan = read(checked(qualified["plan"]))
    claim = ROOT / "consumer/FORMAL_CLAIM.json"
    need(args.approve and not claim.exists() and qualified["status"] == "passed"
         and plan["order"] == list(ORDER) and plan["controller"] == controller() and plan["frozen_first_front"] == prior.photo_pin()
         and plan["questions"] == {key: list(v) for key, v in QUESTIONS.items()}
         and plan["budget"] == {"calls": CAP, "shared_ns": WINDOW_NS},
         "Formal lacks the exact ordinary engineering, actual App and shared native cap proofs")
    for proof in (plan["engineering"], plan["meter_and_carrier_replay"], *qualified["slots"].values()):
        checked(proof)
    put(claim, {"gate": pin(args.gate), "plan": qualified["plan"], "order": list(ORDER), "generation": str(out)})
    local_plan = put(out / "PLAN.json", plan)
    slots = {}
    for slot in ORDER:
        ready = read(checked(qualified["slots"][slot]))
        leaf = out / slot
        result = execute_cell(leaf, slot, plan["cases"][slot], "formal", ready, local_plan)
        slots[slot] = pin(leaf / "RESULT.json")
        if not ownership(leaf, result):
            break
    reports = {slot: read(checked(p)) for slot, p in slots.items()}
    complete = all(slot in reports and reports[slot]["status"] == "turns_completed"
                   and reports[slot]["count_actual_turns"] == plan["expected_formal_questions"][slot]
                   and (slot == "wind_readonly" or reports[slot].get("actual_model_user_front")) for slot in ORDER)
    summary = put(out / "SUMMARY.json", {"status": "passed" if complete else "partial_or_failed", "plan": local_plan,
                "slots": slots, "unlaunched": [slot for slot in ORDER if slot not in slots],
                "actual_turns": sum(r["count_actual_turns"] for r in reports.values())})
    accounting = {slot: tally(out / slot) for slot in slots}
    for slot, report in reports.items():
        if report.get("native_business"):
            accounting[slot]["business_with_independent_inner_m4"] = real_child_wire(out / slot, report)
    put(out / "COSTS.json", {"summary": summary, "plan": local_plan, "slots": accounting,
                           "qualification": pin(args.gate), "new_auxiliary_model_turns": 0})
    return complete


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("gate", "formal"))
    cli.add_argument("generation")
    for key in ("engineering", "preflight-A", "preflight-B", "preflight-wind", "candidate", "replay", "gate"):
        cli.add_argument("--" + key, type=Path)
    cli.add_argument("--approve", action="store_true")
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Private generation escaped the 083 evidence root")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    value = {"gate": gate, "formal": formal}[args.phase](out, args)
    raise SystemExit(0 if value else 1)
