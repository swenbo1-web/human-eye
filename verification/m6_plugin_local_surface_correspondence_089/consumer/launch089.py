"""Admit 089 natural slots only after ordinary geometry, independent scoring and App gates."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import traceback

from app089 import (BOOK, CONTRACT, HERE, OBJECT, ORDER, PROMPTS, RAW, ROOT, STORAGE,
                    checked, execute, need, pin, put, read, was_closed)
from launch088 import fingerprints as inherited_controller
from launch084 import actual_child_rows
from receipt086 import tally as stock_tally
from cost079 import tally as usage_tally

MATRIX = ("A_same_index", "A_reordered", "A_retessellated", "B_same_index", "B_reordered",
          "B_retessellated", "B_holdout", "B_wind", "B_plane")


def code_pins():
    paths = [*sorted(HERE.glob("*.py")), HERE.parent / "engineering/ordinary089.py"]
    pins = {path.name: pin(path) for path in paths}
    return {**inherited_controller(), **pins}


def actual_gate(out, args):
    engine, score = [read(path) for path in (args.engineering, args.independent)]
    material = score["material_coverage_gate"]
    if isinstance(material, dict):
        material = material.get("passed")
    candidate = read(args.candidate)["product"]
    need(engine["status"] in {"pass", "passed"} and engine.get("natural_eligible", True) is True and
         material is True and score["incorrect_determinate_total"] == 0 and
         score["product_commit"] == args.commit == candidate["commit"], "The physical/homology candidate did not qualify for natural use")
    reports = dict(row.split("=", 1) for row in args.app_report)
    need(len(reports) == len(args.app_report) and set(reports) == set(MATRIX), "Not all two-arm/independent App cases qualified")
    fixed = {}
    pairs = {}
    for name in MATRIX:
        arm, specimen = name.split("_", 1)
        path = Path(reports[name])
        result = read(path)
        lane = read(path.parent / "OWNED_INPUT.json")["cases"][specimen]
        need(result["status"] == "client_preflight_pass" and result["count_actual_turns"] == 0
             and not result.get("submission_audit_failed") and not result.get("native_business_audit_failed")
             and result["native_before"] == result["native_after"] and was_closed(path.parent, result)
             and lane["product"] == result["candidate"] and lane["specimen"] == result["specimen"] == specimen,
             "A genuine isolated App slot did not qualify unchanged and release its resources")
        product = read(checked(lane["product"]))["product"]["commit"]
        need(product == (BOOK["accepted_geometry_baseline"] if arm == "A" else args.commit),
             "Actual ordinary comparison used a non-frozen product")
        fixed[name] = lane
        pairs[name] = pin(path)
    for specimen in ("same_index", "reordered", "retessellated"):
        a, b = [fixed[arm + "_" + specimen] for arm in ("A", "B")]
        need(all(a[key] == b[key] for key in ("asset", "gallery", "history", "registration")),
             "A and B compared different current or historical geometry")
        a_report, b_report = [read(checked(pairs[arm + "_" + specimen])) for arm in ("A", "B")]
        for group in ("changed", "normal"):
            one, two = [row["preflight"][group]["photos"] for row in (a_report, b_report)]
            need(one == two, "The same new physical source had different ordinary original bytes")
    positive, negative = (fixed["B_" + slot] for slot in ORDER)
    public = read(args.holdout_pair)
    need(positive["gallery"] == public["gallery"] and positive["history"] == public["history_solver"] and
         positive["continuity"] and positive["operator_m4"] and positive["new_strokes"] == 1 and
         not negative["continuity"] and not negative["operator_m4"] and negative["new_strokes"] == 0,
         "Natural App contexts differ from the public holdout and readonly control")
    held = put(out / "PLAN.json", {"status": "passed", "casebook": f"{CONTRACT}:{OBJECT}", "casebook_sha256": sha256(RAW).hexdigest(),
        "classic_baseline": BOOK["accepted_geometry_baseline"], "candidate": pin(args.candidate), "controller": code_pins(),
        "order": list(ORDER), "slots": STORAGE, "prompts": list(PROMPTS), "lanes": dict(zip(ORDER, (positive, negative), strict=True)),
        "ordinary_native_gate": pin(args.engineering), "independent_holdout_gate": pin(args.independent),
        "holdout_public": pin(args.holdout_pair), "gate_calls": pairs})
    return put(out / "SUMMARY.json", {"status": "passed", "plan": held, "actual_auxiliary_model_turns": 0})


def formal(out, args):
    verified = read(args.gate)
    source = read(checked(verified["plan"]))
    claim = ROOT / "consumer/FORMAL_CLAIM.json"
    need(args.approve and verified["status"] == "passed" and source["status"] == "passed" and
         not claim.exists() and source["controller"] == code_pins() and source["order"] == list(ORDER) and
         source["slots"] == STORAGE and source["prompts"] == list(PROMPTS) and len(PROMPTS) == 2,
         "No further or altered 089 formal slot is authorized")
    for proof in (source["ordinary_native_gate"], source["independent_holdout_gate"], source["holdout_public"],
                  source["candidate"], *source["gate_calls"].values()):
        checked(proof)
    plan = put(out / "PLAN.json", source)
    put(claim, {"gate": pin(args.gate), "plan": plan, "order": list(ORDER), "maximum_natural_user_messages": 2})
    results = {}
    for slot in ORDER:
        leaf = out / STORAGE[slot]
        ready = read(checked(source["gate_calls"]["B_" + slot]))
        report = execute(leaf, slot, source["lanes"][slot], "formal", ready, plan)
        results[slot] = pin(leaf / "RESULT.json")
        if not was_closed(leaf, report):
            break
    records = {key: read(checked(value)) for key, value in results.items()}
    complete = all(slot in records and records[slot]["status"] == "turns_completed" and records[slot]["count_actual_turns"] == 1
                   and not records[slot].get("submission_audit_failed") for slot in ORDER) and bool(records["holdout"].get("actual_model_user_front"))
    summary = put(out / "SUMMARY.json", {"status": "passed" if complete else "partial_or_failed", "plan": plan,
        "actual_turns": sum(row["count_actual_turns"] for row in records.values()), "slots": results,
        "unlaunched": [slot for slot in ORDER if slot not in results], "status_is_transport_only": True})
    clocks, costs = {}, {}
    for slot, report in records.items():
        leaf = out / STORAGE[slot]
        clocks[slot] = stock_tally(leaf, report)
        costs[slot] = usage_tally(leaf)
        costs[slot]["actual_nested_scene_business"] = actual_child_rows(leaf, report)
    put(out / "FORMAL_STOCK_AND_CLOCKS.json", {"iteration": summary, "slots": clocks})
    put(out / "COSTS.json", {"summary": summary, "plan": plan, "qualification": pin(args.gate),
                             "slots": costs, "new_auxiliary_model_turns": 0})
    return complete


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("gate", "formal"))
    cli.add_argument("generation")
    for flag in ("engineering", "independent", "candidate", "holdout-pair", "gate"):
        cli.add_argument("--" + flag, type=Path)
    cli.add_argument("--commit")
    cli.add_argument("--approve", action="store_true")
    cli.add_argument("--app-report", action="append", default=[])
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Keep evidence generations separate")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    try:
        complete = {"gate": actual_gate, "formal": formal}[args.phase](out, args)
    except Exception:
        put(out / "CONTROLLER_FAILURE.json", {"phase": args.phase, "traceback": traceback.format_exc(),
             "formal_claim_exists": (ROOT / "consumer/FORMAL_CLAIM.json").is_file()})
        raise
    raise SystemExit(0 if complete else 1)
