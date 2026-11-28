"""Recompute the fixed replay's first replies, counts, and complete windows."""
from __future__ import annotations

import argparse
from pathlib import Path

from freeze_controls import RAW, RUNS, checked, pin, read, require, save

OLD_CATALOG = RUNS / "M6-PLUGIN-NEAREST-ENTRY-002/qualify/attempt_001/X3/service/candidate/RESULT.json"


def lane(ref):
    result_path = checked(ref)
    d = read(result_path)
    raw = {"result": pin(result_path), "status": d["status"], "full_window_ns": d["full_window_ns"],
           "clean": d.get("service_closed", {}).get("clean") is True
           and d.get("GUI_closed", {}).get("status") == "pass"
           and d.get("GUI_closed", {}).get("process_reaped") is True,
           "model_turns": d["model_turns"], "errors": d.get("errors", [])}
    wire = d.get("wire")
    if not wire:
        return raw
    for ref in wire["files"]:
        checked(ref)
    measures = {}
    for label, row in wire["calls"].items():
        before, forwarded, returned, after = (row["clocks"][k] for k in (
            "client_tx", "service_tx", "service_rx", "client_rx"))
        events = d["production"][label]
        require(before["at_ns"] <= forwarded["at_ns"] <= returned["at_ns"] <= after["at_ns"],
                "same-call wire order differs")
        require(before["id"] == forwarded["id"] == returned["id"] == after["id"],
                "measured rows bind to different arrivals")
        require(returned["nbytes"] == after["nbytes"], "production reply bytes changed")
        obs = events["observation"]
        measures[label] = {
            "rpc_id": before["id"], "first_reply_ns": row["first_reply_ns"],
            "relay_processing_ns": forwarded["at_ns"] - before["at_ns"],
            "production_wire_ns": returned["at_ns"] - forwarded["at_ns"],
            "input_bytes": before["nbytes"], "forwarded_bytes": forwarded["nbytes"], "reply_bytes": after["nbytes"],
            "forward_count": 1, "adapted": forwarded["modified"], "native_capture_spans": events["span_counts"]["host.capture"],
            "service_observe_spans": events["span_counts"]["service.observe"],
            "kernel_calls": (obs or {}).get("task_work", {}).get("kernel_calls"),
            "cache_hit": (obs or {}).get("task_work", {}).get("result_cache_hit"),
        }
    raw.update(calls=measures, actual_native_requests=d.get("native_requests", {}).get("business_native_request_count"),
               owned_geometry_unchanged=d.get("geometry_unchanged"), geometry=d.get("result_geometry"),
               process_recovery=d.get("service_closed"), gui_port_recovery=d.get("GUI_closed", {}).get("released_port"),
               catalog_matches_fixed_002=d["catalog"] == read(OLD_CATALOG)["catalog"])
    return raw


def build(result):
    d = read(result)
    start = read(checked(d["opening"]))
    primary = {}
    for name, reference in d["primary"].items():
        record = read(checked(reference))
        primary[name] = {"status": record["status"], "record": reference,
                         "lanes": {marker: lane(ref) for marker, ref in record["lanes"].items()}}
    negative = read(checked(d["protected"]))
    controls = {"status": negative["status"], "record": d["protected"],
                "lanes": {arm: lane(ref) for arm, ref in negative["lanes"].items()}}
    rows = [item for case in primary.values() for item in case["lanes"].values()] + list(controls["lanes"].values())
    require(not any(r["model_turns"] for r in rows) and d["model_turns"] == start["model_turns"] == 0,
            "unexpected model consumption in a no-model batch")
    if d["status"] == "pass":
        require(len(rows) == 17 and all(r["clean"] and r["status"] == "pass"
                                        and r["catalog_matches_fixed_002"] for r in rows),
                "passing qualification hides a failed lane, teardown or catalog difference")
        require(sum(v["adapted"] for row in rows for v in row["calls"].values()) == 5,
                "wrong fixed conversion count")
    return {"outcome": d["status"], "primary": primary, "protected": controls, "actual_model_turns": 0,
            "total_run_wall_ns": d["ended_ns"] - start["began_ns"],
            "sum_lane_windows_ns": sum(r["full_window_ns"] for r in rows),
            "actual_native_requests": sum(r.get("actual_native_requests") or 0 for r in rows),
            "business_forward_count": sum(len(r.get("calls", {})) for r in rows),
            "cleanup_verified_lanes": sum(r["clean"] for r in rows), "original": pin(result),
            "fixed_002_catalog": pin(OLD_CATALOG)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", type=Path, default=RAW / "runtime/formal_001/RESULT.json")
    parser.add_argument("--output", type=Path, default=RAW / "SUMMARY.json")
    opts = parser.parse_args()
    print(save(opts.output, build(opts.result)))
