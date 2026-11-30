"""Read truth and actual slot evidence only after two neutral marks are sealed."""
from __future__ import annotations

import argparse
from collections import defaultdict

from review020 import PUBLIC, KEYS, READERS, JUDGMENTS, FORMAL, RUNTIME, check, read
from trace018 import observed


def joined():
    plan = read(RUNTIME / "FORMAL_PLAN.json")
    slots = {row["id"]: row for row in plan["slots"]}
    for packet in sorted(PUBLIC.glob("r*.json")):
        uid = packet.stem
        previous = JUDGMENTS / packet.name
        if previous.exists():
            continue
        marks = [READERS / f"reader_0{n}" / packet.name for n in (1, 2)]
        if not all(path.exists() for path in marks):
            continue
        binding = read(KEYS / packet.name)
        turn = read(check(binding["turn_record"]))
        case = slots[binding["slot"]]
        role = plan["condition_by_case_private"][case["case"]]
        yield case, role, read(packet), turn, [read(path) for path in marks]


def show(cases=None, include_final=False):
    for case, role, packet, turn, readers in sorted(joined(), key=lambda row: row[0]["id"]):
        uid = packet["id"]
        if cases and not any(term in (uid, case["id"]) for term in cases):
            continue
        print(f"\n{case['id']} p{case['pair']:02} {case['family']}/{role} {uid}")
        for reader in readers:
            for key in ("first_decision", "full_layers", "complete"):
                if item := reader.get(key):
                    row = packet["events"][item["row"] - 1]
                    print(f"{key} @{item['row']} / {row['elapsed_ms']/1000:.3f} | {item['quote']}")
            print(reader.get("layer_timing_relation"), reader.get("interpreted_layers"), reader.get("notes"))
        print("FINAL", turn.get("final") is not None, turn.get("terminal", {}).get("status"))
        if include_final:
            print(packet.get("final"))
        summary = defaultdict(list)
        for item in turn["tools"]:
            call = observed(item)
            for atom in call["facts"]:
                stamp = (call["reply_visible_ns"] - turn["posted_ns"])/1e9
                label = atom["evidence"]
                facts = atom["facts"]
                selected = {"surface": ("paired_visible_main_surface_pixels", "sampled_registered_pixels",
                                          "median_current_minus_reference_view_depth_m", "min_max_current_minus_reference_view_depth_m",
                                          "unknown_counts_by_reason"),
                            "normals": ("same_native_corner_authored_checks", "pixels_with_different_authored_corner_values",
                                        "median_evaluated_shading_angle_delta_deg"),
                            "lighting": ("frames",), "appearance": ("approved_reference_withheld",)}[label]
                measured = []
                for field in selected:
                    data = facts.get(field)
                    if field == "frames" and data is not None:
                        data = [(frame["surface"], frame["lighting"], frame["median_display_luma_0_to_1"]) for frame in data]
                    measured.append(data)
                next_value = (round(stamp, 3), measured)
                prior = summary[label]
                if not prior or prior[-1][1] != measured:
                    prior.append(next_value)
        print("MEAS", dict(summary))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cases", nargs="*")
    cli.add_argument("--final", action="store_true")
    args = cli.parse_args()
    show(args.cases, args.final)
