"""Compute a two-worker headroom bound from the matched ordinary serial captures."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

RAW = Path("D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001")


def read(path):
    return json.loads(path.read_bytes())


def reference(path):
    return {
        "path": str(path.resolve(strict=True)),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "bytes": path.stat().st_size,
    }


def plan_lanes(tasks):
    loads = [0, 0]
    assignments = {}
    for task in sorted(tasks, key=lambda t: (-t["wall_ns"], t["ordinal"], t["task_id"])):
        lane = min(range(2), key=lambda i: (loads[i], i))
        assignments[task["task_id"]] = lane
        loads[lane] += task["wall_ns"]
    return {
        "load_ns": loads,
        "tasks": [[t["task_id"] for t in tasks if assignments[t["task_id"]] == i] for i in range(2)],
    }


def stage_breakdown(stages, start, end, tasks):
    # The hooked spans are nested. The solver interval has priority, then
    # capture, then validation and the exact ranking reducer.
    labels = ["solver", "capture", "validation_normalization", "rank_merge"]
    spans = {
        k: [(s["start_ns"], s["end_ns"]) for s in stages if s["kind"] == k
            and start <= s["start_ns"] <= s["end_ns"] <= end]
        for k in labels[1:]
    }
    spans["solver"] = [(t["start_ns"], t["end_ns"]) for t in tasks]
    spans["reducer_other"] = [(s["start_ns"], s["end_ns"]) for s in stages
                              if s["kind"] == "reducer"
                              and start <= s["start_ns"] <= s["end_ns"] <= end]
    labels.append("reducer_other")
    edges = sorted({start, end, *(x for intervals in spans.values() for pair in intervals for x in pair)})
    elapsed = dict.fromkeys([*labels, "unattributed_window"], 0)
    for left, right in zip(edges, edges[1:]):
        owner = next((k for k in labels if any(a <= left and right <= b for a, b in spans[k])),
                     "unattributed_window")
        elapsed[owner] += right - left
    if elapsed["solver"] != sum(t["wall_ns"] for t in tasks):
        raise ValueError("solver interval overlap or mismatch")
    return elapsed


def measure(group_path):
    upath = group_path / "untouched" / "CELL.json"
    dpath = group_path / "diagnostic" / "CELL.json"
    fpath = group_path / "diagnostic" / "CORRELATED_PAIR_BUNDLE.json"
    up, diag, feed = (read(p) for p in (upath, dpath, fpath))
    if not (up["valid"] and diag["valid"] and feed["status"] == "closed" and not feed["errors"]):
        raise ValueError("requires closed and valid matched cells")
    if [r["label"] for r in up["rows"]] != [r["label"] for r in diag["rows"]]:
        raise ValueError("paired order changed")
    rows = []
    for orig, observed in zip(up["rows"], diag["rows"]):
        label = orig["label"]
        start, end = observed["timing"]["started_ns"], observed["body_decoded_ns"]
        tasks = [t for t in feed["tasks"] if t["request_label"] == label]
        if any(t["wall_ns"] != t["end_ns"] - t["start_ns"]
               or not start <= t["start_ns"] <= t["end_ns"] <= end for t in tasks):
            raise ValueError("pair span disagrees with ordinary request")
        tasks.sort(key=lambda t: t["ordinal"])
        lanes = plan_lanes(tasks)
        compute_ns = sum(lanes["load_ns"])
        longest_ns = max((t["wall_ns"] for t in tasks), default=0)
        ideal_ns = max(compute_ns / 2, longest_ns)
        lpt_ns = max(lanes["load_ns"])
        naive_gross_saving = compute_ns - ideal_ns
        baseline = orig["business_ns"]
        comparison = {
            "ideal_optimistic_saving_ns": naive_gross_saving,
            "ideal_fraction_of_untouched_business": naive_gross_saving / baseline,
            "ideal_fraction_of_diagnostic_business": naive_gross_saving / observed["business_ns"],
            "static_optimistic_saving_ns": compute_ns - lpt_ns,
            "static_extra_ns_headroom_at_twenty_percent": compute_ns - lpt_ns - baseline * .20,
            "qualifies_for_small_offline_measurement": label == "nearest" and len(tasks) >= 2
            and naive_gross_saving >= baseline * .20,
        }
        pair_details = []
        for t in tasks:
            result = t["expected_result"] or {}
            work = result.get("work", {})
            pair_details.append({
                "task_id": t["task_id"], "ordinal": t["ordinal"],
                "objects": [m["object_id"] for m in (t["left"], t["right"])],
                "names": [m["name"] for m in (t["left"], t["right"])],
                "triangles": [m["faces_count"] for m in (t["left"], t["right"])],
                "wall_ns": t["wall_ns"], "solver_path": work.get("solver_path"),
                "work": work, "native_tree_returns": t.get("native_tree_returns", []),
                "measurement_valid": result.get("measurement_valid"), "error": t["error"],
            })
        rows.append({
            "request_label": label, "complete_untouched_business_ns": baseline,
            "diagnostic_business_ns": observed["business_ns"],
            "diagnostic_minus_untouched_ns": observed["business_ns"] - baseline,
            "diagnostic_stages_ns": stage_breakdown(feed["stages"], start, end, tasks),
            "pairs": pair_details, "pair_kernel_ns": compute_ns, "longest_ns": longest_ns,
            "ideal_pair_critical_path_ns": ideal_ns, "lpt_pair_critical_path_ns": lpt_ns,
            "lpt": lanes, "comparison": comparison,
        })
    return {
        "family": group_path.name, "references": [reference(p) for p in (upath, dpath, fpath)],
        "diagnostic_to_untouched": "one descriptive matched comparison, not a calibrated correction",
        "headroom_scope": "substitute only measured diagnostic pair windows; perfect equal-speed workers; all other original work persists; no launch, IPC or cleanup cost included",
        "requests": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(RAW.resolve()):
        raise ValueError("output outside the experiment")
    result = measure(args.group)
    with output.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(result, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")
    print(reference(output))


if __name__ == "__main__":
    main()

