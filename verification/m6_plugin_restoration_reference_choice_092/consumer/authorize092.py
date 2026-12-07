"""Freeze a proposed one-turn readonly lane after ordinary App qualification."""
from argparse import ArgumentParser
from pathlib import Path

from app092 import CONSUMER, PROMPT, SURFACE_READ, checked, intake, need, pin, put, read, was_closed


def prepare(slot, lane_path, preflight, output):
    lane = intake(slot, lane_path)
    answer = read(preflight)
    need(slot in {"s02", "s03"} and not lane["editable"] and
         answer["status"] == "client_preflight_pass" and answer["candidate"] == lane["product"] and
         answer["count_actual_turns"] == 0 and answer["native_before"] == answer["native_after"] and
         not answer.get("submission_audit_failed") and was_closed(preflight.parent, answer),
         "Actual scoped, unchanged zero-model App gate not met")
    reads = answer["preflight"]["ordinary_readonly_replays"]
    if slot == "s02":
        measurement, = reads
        row = read(checked(measurement["app_receipt"]))
        need(row["request"]["op"] == SURFACE_READ and row["body"]["target_status"] == "target_unknown_or_unneeded" and
             row["body"]["writes"] == 0 and len(measurement["media"]) == 2,
             "Opposite-patch current views, unknown/zero-write response or source access not established")
    else:
        comparisons = [read(checked(call["app_receipt"]))["body"] for call in reads
                       if call["status"] in {"reference_compared", "regional_reference_compared"}]
        need(len(comparisons) >= 2 and all(row["transfer"] == "unknown" and row["writes"] == 0 and
             row["geometry_edit_authorized"] is False for row in comparisons) and
             any(len(call["media"]) >= 2 for call in reads),
             "Actual relit photos and comparisons did not preserve zero-write evidence")
    return put(output, {"slot": slot, "prompt": PROMPT, "lane": pin(lane_path), "real_app_preflight": pin(preflight),
                        "formal_questions": 1, "original_window_seconds": 480, "actual_business_limit": 18,
                        "product": lane["product"], "no_prior_frozen_healthy_geometry_to_opposite_session": slot == "s02"})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--slot", choices=("s02", "s03"), required=True)
    cli.add_argument("--lane", required=True, type=Path)
    cli.add_argument("--preflight", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    need(all(v.resolve().is_relative_to(CONSUMER.resolve()) for v in (args.lane, args.preflight, args.out)),
         "Proposed slot artifacts escaped the owned consumer scope")
    print(prepare(args.slot, args.lane, args.preflight, args.out), flush=True)
