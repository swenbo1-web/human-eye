"""Independently rejoin the frozen pair IDs, anonymous clocks and numeric exception."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from statistics import median
import math

from run020 import RUNTIME, need, pin, read, save

FORMAL = RUNTIME / "formal_001"


def verify():
    plan = read(RUNTIME / "FORMAL_PLAN.json")
    score = read(FORMAL / "SCORED.json")
    wire = read(FORMAL / "WIRE.json")
    opaque = {read(f)["slot"]: f.stem for f in (RUNTIME / "blind_mapping").glob("r*.json")}
    marks = {}
    for slot in plan["slots"]:
        slot_id = slot["id"]
        uid = opaque[slot_id]
        packet = read(RUNTIME / "blind_review" / f"{uid}.json")
        judgment = read(RUNTIME / "adjudication_items" / f"{uid}.json")
        row = read(FORMAL / f"{slot_id}_STATUS.json")
        need(row["observed_turn_submissions"] == 1 and row["status"] == "pass" and judgment["final_grounded"],
             "First turn or its grounded final is missing")
        marks[slot_id] = {key: packet["events"][judgment[key]["row"] - 1]["elapsed_ms"] / 1000
                          for key in ("first_decision", "full_layers", "complete")}
    pair_rows, count = [], Counter()
    for want, got in zip(plan["groups"], score["pairs"], strict=True):
        arms = dict(zip(want["run_order"], want["slot_ids"], strict=True))
        need(want["pair"] == got["pair"] and want["family"] == got["family"]
             and all(arms[arm] == got[arm] for arm in "AB"), "One actual slot was paired incorrectly")
        count.update(arms.values())
        d = {delta: marks[arms["B"]][key] - marks[arms["A"]][key] for delta,key in
             (("complete_B_minus_A_s", "complete"), ("first_decision_B_minus_A_s", "first_decision"),
              ("layers_B_minus_A_s", "full_layers"))}
        need(all(math.isclose(val, got[key], abs_tol=5e-10) for key,val in d.items()), "Pair clock mismatch")
        pair_rows.append({"pair": got["pair"], "slots": arms, **d, "strict": got["strict_quality_matched"]})
    need(len(opaque) == len(count) == len(marks) == 28 and all(v == 1 for v in count.values()),
         "Frozen 28 slots were not used exactly once")
    need(sum(a["host_empty_metadata_completed"] for a in wire["totals"].values()) == 5
         and all(row["real_qualifying_integrated_seen"] == 14 for row in wire["totals"].values())
         and all(a["closed_app_and_blender"] for r in wire["slots"] for a in r["attempts"]),
         "Actual App or ownership qualification changed")
    singled, = (FORMAL / "s27/evidence").glob("*/*/NATIVE.json")
    witnesses = read(singled)["native_witnesses"]
    need(len(witnesses) == 49 and sum(w["current_minus_reference_view_depth_m"] == 0 for w in witnesses) == 2,
         "Numerical wording control does not match the original native observations")
    def summarize(rows):
        deltas = [r["complete_B_minus_A_s"] for r in rows]
        return {"pairs": len(deltas), "B_earlier": sum(x < 0 for x in deltas), "median_B_minus_A_s": median(deltas)}
    strict = [r for r in pair_rows if r["strict"]]
    need(len(pair_rows) == 14 and len(strict) == 13, "Quality-matched timing denominator changed")
    return {"status": "pass", "plan": pin(RUNTIME / "FORMAL_PLAN.json"), "score": pin(FORMAL / "SCORED.json"),
            "source_signal_control": pin(singled), "actual_observed_slots": len(marks),
            "passed_slot_closes": 28, "distinct_paired_slots": len(count),
            "host_empty_completed_not_forwarded": 5, "pairs": pair_rows,
            "scoped_layer_and_bounds": summarize(pair_rows), "strict_numerical_wording": summarize(strict)}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=FORMAL / "INDEPENDENT_PAIR_CHECK.json")
    args = parser.parse_args()
    result = verify()
    save(args.out, result)
    print(result["scoped_layer_and_bounds"], result["strict_numerical_wording"])
