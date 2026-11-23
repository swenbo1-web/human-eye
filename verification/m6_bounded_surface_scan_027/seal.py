"""Summarize frozen replay receipts and bind the local raw evidence by SHA-256."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
FRAMES = ("BASE", "REPEAT", "EDIT")
ARMS = ("A", "B")
CYCLE = "M6-BOUNDED-SURFACE-SCAN-027"


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    with path.open("x", encoding="utf8") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def ref(path):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": path.relative_to(HERE).as_posix(), "bytes": path.stat().st_size, "sha256": digest}


def medians(samples):
    keys = set.intersection(*(set(s) for s in samples))
    return {key: median(s[key] for s in samples) for key in sorted(keys)
            if all(type(s[key]) in (int, float) for s in samples)}


def timing_record(frame, sequence):
    row = sequence["frames"][frame]
    timing = row["timing"]
    replay = next(item for item in sequence["replay"]["frames"] if item["frame"] == frame)
    trace, = row["traces"]
    spans = {item["name"]: item["duration_ns"] for item in trace["trace"]["spans"]}
    work = row["work"]
    negative_hits = sum(bool(pair.get("surface_negative_cache_hit")) for pair in work.get("pairs", {}).values())
    negative_proofs = sum(item.get("negative_certificate") is True for item in work["dispositions"])
    nonmatch_keys = [json.dumps(item["object_ids"], separators=(",", ":"))
                     for item in work["dispositions"] if item["status"] == "measured_nonmatch"]
    nonmatch_work = [work.get("pairs", {}).get(key, {}).get("surface_work", {}) for key in nonmatch_keys]
    return {"replay_stages": replay, "product_spans_ns": spans, "client_timing": timing,
            "result_cache_hit": work["result_cache_hit"], "kernel_calls": work["kernel_calls"],
            "pair_calls": work["pair_calls"], "geometry_normalizations": work["normalizations"],
            "pair_cache_hits": work["cache_hits"], "negative_pair_cache_hits": negative_hits,
            "exact_pair_cache_hits": work["cache_hits"] - negative_hits,
            "negative_dispositions": negative_proofs,
            "nonmatch_narrow_phase_pairs": sum(p.get("narrow_phase_pairs", 0) for p in nonmatch_work),
            "nonmatch_work_units": sum(p.get("work_units", 0) for p in nonmatch_work),
            "retained_measurement_bytes": work["measurement_cache_after"]["accounted_bytes"],
            "retained_measurement_entries": work["measurement_cache_after"]["measurement_entries"],
            "narrow_phase_pairs": sum(p.get("surface_work", {}).get("narrow_phase_pairs", 0)
                                      for p in work.get("pairs", {}).values()),
            "work_units": sum(p.get("surface_work", {}).get("work_units", 0)
                             for p in work.get("pairs", {}).values())}


def key_costs(record):
    return {key: value for key, value in record.items() if type(value) in (int, float)}


def summary(gate, measured, controls, scheduling):
    result = read(measured / "RESULTS.json")
    gate_result = read(gate / "RESULTS.json")
    assert result["status"] == gate_result["status"] == "passed"
    assert len(result["waves"]) == 6 and read(controls)["status"] == "PASS"
    assert read(scheduling)["status"] == "PASS"
    by_arm = {}
    for arm in ARMS:
        sequences = [read(measured / f"wave_{round_id:02d}" / arm / "SEQUENCE.json")
                     for round_id in range(1, 7)]
        details = {frame: [timing_record(frame, seq) for seq in sequences] for frame in FRAMES}
        profiled = read(gate / "profile" / arm / "SEQUENCE.json")["replay"]["profile"]
        for frame, costs in profiled.items():
            cache = costs.get("cache.pair_lookup_compute_publish")
            kernel = costs.get("geometry.kernel_inclusive")
            if cache:
                costs["cache.pair_path_excluding_kernel"] = {
                    "wall_ns": cache["wall_ns"] - (kernel["wall_ns"] if kernel else 0),
                    "calls": cache["calls"],
                }
        by_arm[arm] = {
            "profile": {"scope": "separate instrumented run; spans may nest", "frames": profiled},
            "process_cpu_sequence_median_s": median(item["client_timing"]["after"]["cpu_s"]
                                                    for item in details["EDIT"]),
            "peak_working_set_sequence_median_bytes": median(
                item["client_timing"]["after"]["peak_working_set_bytes"] for item in details["EDIT"]),
            "peak_working_set_sequence_max_bytes": max(
                item["client_timing"]["after"]["peak_working_set_bytes"] for item in details["EDIT"]),
            "manifest_install_ns": medians([seq["replay"]["installation_stages"] for seq in sequences]),
            "frames": {frame: {
                "work_median": medians([key_costs(record) for record in details[frame]]),
                "process_cpu_delta_median_s": median(
                    item["client_timing"]["process_cpu_delta_s"] for item in details[frame]),
                "replay_median": medians([record["replay_stages"] for record in details[frame]]),
                "production_span_median_ns": medians([record["product_spans_ns"] for record in details[frame]]),
                "reply_bytes_median": median(item["client_timing"]["rx_bytes"] for item in details[frame]),
            } for frame in FRAMES},
        }
    return {"cycle_id": CYCLE, "status": "complete", "gate": ref(gate / "RESULTS.json"),
            "measure": ref(measured / "RESULTS.json"), "controls": ref(controls), "scheduling": ref(scheduling),
            "archive_checks": gate_result["archive_checks"], "metrics": result["metrics"],
            "rounds": result["waves"], "by_arm": by_arm,
            "advances_to_isolated_host_qualification": result["advances_to_isolated_host_qualification"],
            "host_capture_cost": "not measured in offline replay",
            "new_Blender_runs": 0, "model_consumers": 0, "paid_calls": 0, "training_runs": 0, "deployments": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gate", type=Path, required=True)
    parser.add_argument("--measure", type=Path, required=True)
    parser.add_argument("--controls", type=Path, required=True)
    parser.add_argument("--scheduling", type=Path, required=True)
    args = parser.parse_args()
    gate, measured, controls = (value.resolve(strict=True) for value in (args.gate, args.measure, args.controls))
    result = summary(gate, measured, controls, args.scheduling.resolve(strict=True))
    save(HERE / "RESULTS.json", result)
    inventory = PRIVATE / "RAW_EVIDENCE.json"
    raw_paths = []
    for name in ("inputs", "oracle", "runs", "drafts"):
        raw_paths.extend(path for path in (PRIVATE / name).rglob("*") if path.is_file())
    for arm in ARMS:
        raw_paths.extend(PRIVATE / "runtime" / arm / name for name in ("BUILD.json", "EXTRACTION.json"))
    entries = [ref(path) for path in sorted(set(raw_paths))]
    save(inventory, {"cycle_id": CYCLE, "files": entries})
    files = ("build.py", "driver.py", "inputs.py", "oracle.py", "runtime_entry.py",
             "scheduling_controls.py", "seal.py", "test_controls.py", "patches/B.patch", "RESULTS.json")
    save(HERE / "EVIDENCE.json", {
        "cycle_id": CYCLE, "raw_inventory": ref(inventory), "raw_files": len(entries),
        "sources": {name: ref(HERE / name) for name in files},
        "frozen_input": ref(PRIVATE / "inputs" / "INPUTS.json"),
        "source_builds": {arm: ref(PRIVATE / "runtime" / arm / "BUILD.json") for arm in ARMS},
        "gate": result["gate"], "measure": result["measure"], "controls": result["controls"], "scheduling": result["scheduling"],
        "inputs_and_raw_artifacts_retained_locally": True,
    })


if __name__ == "__main__":
    main()
