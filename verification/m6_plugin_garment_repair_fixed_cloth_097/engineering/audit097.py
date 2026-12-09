"""Join actual production, geometry and owner receipts for the 097 engineering runs."""
from argparse import ArgumentParser
from pathlib import Path

from ordinary097 import ROOT, ensure, pin, put, read


def collect(path):
    leaf = path.parent
    info = read(path)
    native = info["owned_close"]
    close = leaf / "production/CLOSED.json"
    ensure(native["process_reaped"] and not native["released_port"]["any_listener"] and
           info["asset_unchanged"] and read(close)["reader_closed"], "Actual GUI/stdio did not close normally")
    calls = []
    for item in sorted(leaf.glob("*.json")):
        row = read(item)
        if not isinstance(row, dict) or not {
                "tool", "request", "wall_ns", "is_error", "value", "images", "rpc_id"} <= row.keys():
            continue
        body = row["value"]
        calls.append({"wire": pin(item), "sequence": row["rpc_id"], "op": row["request"]["op"],
                      "elapsed_ns": row["wall_ns"], "status": body.get("status"),
                      "reason": body.get("reason", body.get("error")), "raw_images": len(row["images"]),
                      "error": row["is_error"]})
    calls.sort(key=lambda row: row["sequence"])
    result = {"case": info["case"], "result": pin(path), "whole_ns": info["wall_ns"], "status": info["status"],
              "business": calls, "stdio_close": pin(close), "gui_close": native["released_port"],
              "product": info["product"]}
    for row in calls:
        if row["op"] != "preview_garment_repair" or row["error"]:
            continue
        body = read(Path(row["wire"]["path"]))["value"]
        report = body.get("preview_readback", {})
        result["native_trial"] = {"phase": body.get("stopped_phase"), "previewed": body.get("status"),
                                  "actual_preview_ns": body.get("native_wall_ns"),
                                  "identities_checked_before_fit": len(body.get("baseline_samples", [])),
                                  "crossing_witnesses_before_fit": sum(row["crossing_pairs"] for row in
                                                                       body.get("baseline_samples", [])),
                                  "verification_pose_count": len(report.get("samples", [])),
                                  "saved": bool(body.get("saved")),
                                  "native_layer_temporarily_created": body.get("layer_created_temporarily"),
                                  "native_exact_restoration": info.get("restored"),
                                  "observed_peak_vertex_mm": report.get("vertex_max_mm"),
                                  "observed_peak_sum_mm": report.get("peak_sum_mm"),
                                  "producer_motion_comparison": body.get("producer_motion"),
                                  "conditioned_curve": body.get("native_driver")}
    if info.get("qa_only_preview_copy"):
        result["qa_only_preview_copy"] = info["qa_only_preview_copy"]
    if info.get("sample"):
        result["sample"] = {key: info["sample"][key]
                            for key in ("clearance", "crossing_pairs", "boundary_touch_pairs", "frame")}
    if info.get("exception"):
        result["earliest_failure"] = info["exception"]
    return result


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=ROOT / "engineering/ORDINARY_097.json")
    args = cli.parse_args()
    ensure(args.output.resolve().is_relative_to(ROOT / "engineering"), "Audit output escapes owned scope")
    rows = [collect(path) for path in sorted((ROOT / "engineering").glob("*/*/RESULT.json"))]
    print(put(args.output, {"cycle": ROOT.name, "slots": rows,
                           "actual_ordinary_business": sum(len(item["business"]) for item in rows)}))
