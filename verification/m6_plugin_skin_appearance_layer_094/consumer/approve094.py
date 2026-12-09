"""Pin exact qualified App runs after the separately authorized dispatch decision."""
from argparse import ArgumentParser
import json
from pathlib import Path

from app094 import CONSUMER, PROMPT, ROOT, ROLES, SLOTS, load_lanes, need, owned, pin, put, read
from audit_app094 import preflight


def qualify(plan, app_generation, slot, score_file):
    lane = load_lanes(plan)["lanes"][slot]
    receipt = owned(CONSUMER / app_generation / slot / "RESULT.json")
    dry = preflight(receipt)
    independently = read(owned(score_file, ROOT / "fixture"))
    score = independently["cases"][lane["case_key"]]
    changed = score["npz_array_differences"]
    verdict = read(owned(lane["native_receipt"]["path"], ROOT / "engineering"))
    reads = dry["reads_and_draft"]["ordinary_readonly_replays"]
    classification = reads[1]["fields"]["classification"]
    if lane["positive"]:
        delivery = independently["delivery_pixels"]
        true_revert = ROOT / "engineering/b_revert_001/texture/RESULT.json"
        stale = ROOT / "engineering/b_stale_001/texture/RESULT.json"
        need(all(row["active_restored_repeated_exact"] and row["inactive_original_exact"] and
                 row["active_vs_healthy"]["whole"]["any"] == 0 for row in delivery.values()) and
             bool(delivery) and independently["damage_count"] == 197 and
             verdict["ordinary_verified"] and read(true_revert)["exact_native_revert"] and
             read(stale)["status"] == "stale_picture_and_assessment_refused" and
             set(dry["app_originals_reopened_after_exit"]) == ROLES and classification == "base_colour" and
             reads[1]["fields"]["layers"]["base_colour"]["proposed_texels"] == independently["damage_count"],
             "Colour draft has no actual independent exact native and App gate")
        support = [pin(true_revert), pin(stale)]
    else:
        layer = "corner_normals" if lane["case_key"] == "normals" else "lighting"
        changed_on = "normals" if layer == "corner_normals" else layer
        need(classification == layer and verdict["status"] == "no_colour_write" and
             verdict["native_unchanged"] and reads[1]["fields"]["layers"]["base_colour"]["proposed_texels"] == 0 and
             all(not value for group, value in changed.items() if group != changed_on) and changed[changed_on] > 0,
             "The confusion control has no separately evidenced change in exactly its intended layer")
        support = []
    evidence = put(CONSUMER / f"INDEPENDENT_GATE_{slot.upper()}.json",
                   {"natural_eligible": True, "native_receipt": lane["native_receipt"], "source_score": pin(score_file),
                    "additional_safety_originals": support,
                    "preflight": dry, "product": lane["product"]})
    return put(CONSUMER / f"GO_{slot.upper()}.json",
               {"formal_questions": 1, "slot": slot, "prompt": PROMPT, "plan": pin(plan),
                "app_preflight": pin(receipt), "independent_gate": evidence,
                "authorization": "Only the frozen case, after native and actual App gates pass"})


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--plan", type=Path, required=True)
    cli.add_argument("--app-generation", required=True)
    cli.add_argument("--slot", choices=tuple(SLOTS), required=True)
    cli.add_argument("--independent-score", type=Path, required=True)
    args = cli.parse_args()
    print(json.dumps(qualify(args.plan, args.app_generation, args.slot, args.independent_score)), flush=True)


if __name__ == "__main__":
    main()
