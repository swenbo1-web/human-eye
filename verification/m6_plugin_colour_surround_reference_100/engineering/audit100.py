"""Index actual native and ordinary receipts without reopening formal or engineering tasks."""
from argparse import ArgumentParser
import json
from pathlib import Path

from ordinary100 import ROOT, ensure, pin, put, read
from audit099 import audited


def actual_costs(slot):
    """Use the service's own TX/RX records, excluding JSON envelope bytes from text."""
    sent = {entry["id"]: entry["params"]["arguments"]
            for entry in map(json.loads, (slot / "production/TX.jsonl").read_bytes().splitlines())
            if entry.get("method") == "tools/call"}
    cost = {}
    with (slot / "production/RX.jsonl").open("rb") as stream:
        for line in stream:
            frame = json.loads(line)
            key = frame.get("id")
            if key not in sent:
                continue
            blocks = frame.get("result", {}).get("content", [])
            text = [row["text"] for row in blocks if row["type"] == "text"]
            cost[key] = {"wire_bytes_including_terminator": len(line),
                         "text_chars": sum(map(len, text)),
                         "text_bytes_utf8": sum(len(s.encode("utf8")) for s in text),
                         "inline_images": sum(row["type"] == "image" for row in blocks),
                         "request": sent[key]}
    return cost


def gather(path):
    row = audited(path)
    data = read(path)
    costs = actual_costs(path.parent)
    for call in row["wire"]:
        item = read(call["wire"]["path"])
        cost = costs[call["rpc"]]
        ensure(item["request"] == cost["request"] and item["arrived_op"] == cost["request"]["op"]
               and len(item["images"]) == cost["inline_images"], "Actual receipt differs from wire")
        call.update(cost, inline_png_bytes=sum(mark["bytes"] for mark in item["images"]),
                    native_ns=item["value"].get("native_wall_ns"))
        report = item["value"].get("surround_reference")
        if report is not None:
            call["forecast"] = {k: report.get(k) for k in ("status", "reason", "cache_hit", "renders_completed",
                                                             "linked_image_bytes", "material")}
            for image in report.get("originals_delivery", {}).get("files", []):
                stored = pin(image["path"])
                ensure(stored["sha256"] == image["sha256"] and stored["bytes"] == image["bytes"],
                       "Published comparison or source original changed")
    row["host_ready_ns"] = data.get("host_ready_ns")
    row["client_ready_ns"] = data.get("client_ready_ns")
    row["unmatched_replies"] = sorted(set(costs) - {call["rpc"] for call in row["wire"]})
    row["unanswered_requests"] = sorted({request["id"] for request in map(
        json.loads, (path.parent / "production/TX.jsonl").read_bytes().splitlines())
        if request["method"] == "tools/call"} - set(costs))
    row["evaluated_native_readonly_forecast"] = data.get("report")
    row["before_trial_memory"] = data.get("forecast_memory")
    row["repeated_read_memory"] = data.get("repeated_memory")
    row["same_candidate_and_actual_preview"] = data.get("forecast_actual_candidate_byte_agreement")
    row["active_clone"] = data.get("active_clone")
    row["prior_099_original_replay"] = data.get("original_old_selection")
    row["prior_only_learned_at_preview"] = data.get("render_time_effect")
    return row


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=ROOT / "engineering/ORDINARY_100.json")
    args = cli.parse_args()
    ensure(args.output.resolve().is_relative_to(ROOT / "engineering"), "Index leaves 100 scope")
    slots = [gather(path) for path in sorted((ROOT / "engineering").glob("*/*/RESULT.json"))]
    print(put(args.output, {"cycle": ROOT.name, "actual_ordinary_windows": slots,
                           "business_count": sum(len(row["wire"]) for row in slots),
                           "engineering_preopen_failures": [pin(p) for p in (ROOT / "engineering").glob(
                               "*/PREOPEN_FAILURE.json")]}))
