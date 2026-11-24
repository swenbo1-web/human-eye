"""Reduce the frozen 034 receipts with matched quality, work, and full window costs."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from inputs import CYCLE, pin, read, save, ver


def skim(ref):
    return read(ver(ref))


def digest_slot(summary):
    detail = skim(summary["artifact"])
    folder = Path(summary["artifact"]["path"]).parent
    native_ref = pin(folder/"QUALITY.json")
    native = read(native_ref["path"])
    assert native["status"] == "pass"
    host = native["sequence_native_rpc"]
    assert native["capture_count"] == (2 if detail["arm"] == "A" else 1)
    work = Counter()
    stages = Counter()
    native_cost = Counter()
    for rpc in host:
        work.update({k: v for k,v in rpc["packet"]["work"].items() if type(v) is int})
        stages.update({k: v["elapsed_ns"] for k,v in rpc["packet"]["stages"].items() if "elapsed_ns" in v})
        native_cost["worker_rpc_ns"] += rpc["worker_event"]["elapsed_ns"]
        native_cost["TCP_TX_bytes"] += rpc["wire"]["request_bytes"]
        native_cost["TCP_RX_bytes"] += rpc["wire"]["response_attempted_bytes"]
    trace_spans = Counter()
    audit = pin(folder/"client"/"AUDIT.jsonl")
    for line in Path(audit["path"]).read_bytes().splitlines():
        event = json.loads(line)
        if event.get("event") != "request_trace":
            continue
        spans = event["trace"]["spans"]
        if not any(s["name"].startswith("host.capture_source_region_") for s in spans):
            continue
        for span in spans:
            trace_spans[span["name"]] += span["duration_ns"]
    cpu = {}
    rss = {}
    for proc in ("host", "product"):
        before = detail["cpu_RSS_before_business"][proc]
        after = detail["cpu_RSS_after_business"][proc]
        cpu[proc] = after["cpu_s"] - before["cpu_s"]
        rss[proc] = after["peak_working_set_bytes"]
    return {"quality": native_ref, "fixture_verified": pin(folder/"HIDDEN_QA.json"), "audit": audit,
            "source_native_rpc_count": len(host), "native_work": dict(work), "native_stages_ns": dict(stages),
            "native_cost": dict(native_cost), "product_spans_ns": dict(trace_spans),
            "business_CPU_s": cpu, "process_peak_working_set_bytes_at_reply": rss,
            "MCP_TX_bytes": sum(row["mcp_tx"]["bytes"] for row in detail["tool_rows"]),
            "MCP_RX_bytes": sum(row["mcp_rx"]["bytes"] for row in detail["tool_rows"]),
            **{k: detail[k] for k in ("first_region_available_ns","complete_two_region_ns",
                                         "cold_start_to_complete_ns","lifecycle_ns","QA_after_reply_ns",
                                         "post_close_verification_ns")}}


def pair_summary(groups):
    rows = []
    for wave in groups:
        if any(x["status"] != "pass" for x in wave["arms"].values()):
            rows.append(wave)
        else:
            rows.append({**wave, "metrics": {arm: digest_slot(row) for arm,row in wave["arms"].items()}})
    complete = [row["metrics"] for row in rows if "metrics" in row and set(row["metrics"]) == {"A","B"}]
    timings = {}
    for metric in ("first_region_available_ns", "complete_two_region_ns", "cold_start_to_complete_ns", "lifecycle_ns"):
        if not complete:
            continue
        savings = [1-r["B"][metric]/r["A"][metric] for r in complete]
        timings[metric] = {arm: median(x[arm][metric] for x in complete) for arm in "AB"}
        timings[metric].update(paired_median_gain=median(savings), B_faster=sum(d>0 for d in savings),
                               per_wave=savings)
    return {"rows": rows, "paired": timings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("offline", "initial", "preflight", "measure", "cold", "C"):
        parser.add_argument("--" + key, type=Path)
    args = parser.parse_args()
    paths = {name: pin(path) for name,path in vars(args).items() if path}
    docs = {name: read(row["path"]) for name,row in paths.items()}
    statuses = {key: docs[key]["status"].lower() if key in docs else "unrun"
                for key in ("offline", "initial", "preflight", "measure", "cold", "C")}
    measurements = {key: pair_summary(docs[key]["groups"]) for key in ("preflight","measure","cold") if key in docs}
    keep = (all(status == "pass" for status in statuses.values()) and docs["measure"]["performance_gate"])
    doc = {"cycle_id": CYCLE, "stages": statuses, "refs": paths, "timing_and_quality": measurements,
           "performance_gate": "pass" if keep else "fail" if statuses["measure"] != "unrun" else "unrun",
           "recommend_permitted_followup": keep, "model_sessions": 0, "training": 0, "paid_calls": 0, "deployment": 0}
    save(HERE/"RESULTS.json", doc)
    print({key:doc[key] for key in ("cycle_id","stages","performance_gate")})


if __name__ == "__main__":
    main()
