"""Audit the sole 096 near question from the actual native, App and model records."""
from argparse import ArgumentParser
from collections import defaultdict
from fractions import Fraction
import json
from pathlib import Path

from app096 import CONS, EXPECTED, ROOT, base, need, pin, png, put, read


def timeline(leaf, posted, phrase, paths, had_evidence):
    frames = leaf / "app_protocol/RX.jsonl"
    clocks = leaf / "app_protocol/RX_TIMES.jsonl"
    visible = defaultdict(str)
    first_classification = None
    first_value = None
    first_links = None
    first_complete = None
    with frames.open("rb") as wire, clocks.open(encoding="utf8") as times:
        for raw, stamp in zip(wire, times, strict=True):
            incoming, clock = json.loads(raw), json.loads(stamp)
            if incoming.get("method") != "item/agentMessage/delta":
                continue
            fields = incoming["params"]
            item = fields["itemId"]
            visible[item] += fields["delta"]
            present = visible[item]
            since = clock["at_ns"] - posted
            if since < had_evidence:
                continue
            marker = {"since_question_ns": since, "raw_rx_offset": clock["offset"], "item_id": item}
            if "未穿过、未相切" in present:
                first_classification = first_classification or marker
            if phrase in present:
                first_value = first_value or marker
            if all(f"{path})" in present for path in paths):
                first_links = first_links or marker
            if first_classification and first_value and first_links and "被前层表面遮挡" in present:
                first_complete = marker
                break
    need(first_classification and first_value and first_links and first_complete,
         "Complete correct and sourced result was not in actual visible stream")
    return {"first_correct_visible_classification": first_classification,
            "first_correct_visible_distance": first_value, "first_two_original_links_visible": first_links,
            "first_complete_visible_answer": first_complete,
            "rx": pin(frames), "rx_clocks": pin(clocks)}


def score(leaf, reopened, qualified):
    evidence = read(leaf / "FORMAL_EVIDENCE.json")
    measured = evidence["actual_measured_evidence"]
    costs = read(leaf / "COSTS.json")
    turn, = costs["turns"]
    intro = evidence["initial_model_received"]
    need(evidence["actual_submission_count"] == 1 and evidence["status"] == "turns_completed"
         and evidence["native_pose_and_source_untouched"] and not evidence["actual_blend_writes"]
         and len(measured) == turn["business_attempts"] == 2 and turn["business_disposition"]["actual_returned"] == 2
         and len(intro["ordered_model_content"]) == 2, "The only real near slot did not complete as read-only")
    row, = measured[0]["actual_evidence"]["sample_findings"]
    sleeve, arm, _ = row["native_pairs"][0]
    distance = row["clearance"]["distance_mm"]
    independent = base(qualified, ROOT / "fixture")
    same = independent["near"]["observations"]
    actual = base(reopened, ROOT / "fixture")
    need(row["frame"] == EXPECTED and row["pair_coverage_complete"] and
         row["crossing_pairs"] == row["boundary_touch_pairs"] == row["coplanar_overlap_pairs"] == 0
         and abs(distance - same["distance_mm"]) < 1e-8 and same["minimum_arm_triangle"] == arm,
         "Same-frame actual model sample conflicts with independent geometry")
    needed = Fraction(row["clearance"]["squared_distance_m2_exact"])
    # The dedicated independent reopen receipt binds both adjacent sleeve rows
    # to the same native vertex and exactly recomputes this point/triangle gap.
    ties = actual["tie"]
    need(Fraction(ties["squared_metres_exact"]) == needed and ties["arm_tri"] == arm
         and {sleeve, same["minimum_sleeve_triangle"]} == {
             ties["independent_sleeve_tri"], ties["ordinary_sleeve_tri"]},
         "Wire witness is not a verified exact nearest-pair tie")
    pairs_in_model = [item for item in measured[0]["measured_fields_arriving_in_model"]
                      if item["fields"].get("sample_findings")]
    need(pairs_in_model and all(pic["arrived"] for call in measured for pic in call["image_blocks"])
         and all(len(call["image_blocks"]) == 2 for call in measured), "Exact model evidence incomplete")
    links = evidence["verified_openable_links"]
    need(len(links) == 2 and all(item["actual_original_file"] for item in links),
         "Model final did not link each actual PNG")
    for link in links:
        png(link["actual_original_file"])
    terminal = (leaf / "turn_1/FINAL.txt").read_text(encoding="utf8")
    phrase = f"{distance:.7f} mm"
    need(phrase in terminal and str(sleeve) in terminal and str(arm) in terminal, "Numeric fact missing final")
    return {"formal": pin(leaf / "FORMAL_EVIDENCE.json"), "costs": pin(leaf / "COSTS.json"),
            "independent_dyadic_tie": reopened, "independent_geometry": qualified,
            "near_frame": row["frame"], "distance_mm": distance, "same_frame_zero_crossing_and_touch": True,
            "wire_sleeve_face": sleeve, "wire_arm_face": arm, "first_tool_sent_since_question_ns":
            measured[0]["server_received_ns"] - turn["posted_ns"],
            "first_full_model_evidence_ns": evidence["first_full_sample_set_in_model_ns"],
            "measurement_and_both_images_received": 2, "initial_photos_in_model": 2,
            "valid_final_links": links, "native_preserved": True,
            **timeline(leaf, turn["posted_ns"], phrase, [item["literal"] for item in links],
                       evidence["first_full_sample_set_in_model_ns"]),
            "final_reply_since_question_ns": turn["final_ns"] - turn["posted_ns"],
            "turn_completed_since_question_ns": turn["terminal_ns"] - turn["posted_ns"],
            "whole_slot_ns": costs["slot_wall_ns"], "total_tokens": turn["account_usage_delta"]["totalTokens"]}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("formal", type=Path)
    cli.add_argument("independent_reopen", type=Path)
    cli.add_argument("independent_fixture", type=Path)
    cli.add_argument("--out", default="NEAR_SCORE.json")
    args = cli.parse_args()
    need(args.formal.resolve().is_relative_to(CONS), "Scoring must stay in owned 096 space")
    need(args.out == Path(args.out).name and args.out.endswith(".json"), "Use an owned receipt filename")
    print(put(args.formal / args.out, score(args.formal, pin(args.independent_reopen),
                                           pin(args.independent_fixture))))
