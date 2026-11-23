"""Bind actual 029 evidence and compute aligned cold, warm and diagnostic summaries."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
CYCLE = "M6-BVH-WITNESS-PROJECTION-029"
ARMS = "AOD"


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def ref(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path": path.relative_to(HERE).as_posix(), "bytes": path.stat().st_size,
                "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def grouped(result):
    return [read(item["path"]) for item in result["scenes"].values()]


def medians(rows):
    return {key: median(row[key] for row in rows)
            for key in sorted(set.intersection(*(set(row) for row in rows)))
            if all(type(row[key]) in (int, float) for row in rows)} if rows else {}


def phases(row):
    return {entry["name"]: entry["duration_ns"] for entry in row["product_spans"]}


def warm_data(results):
    groups = grouped(results)
    rows = [row for group in groups for row in group["rows"] if not row["repeat_control"]]
    result = {}
    for case in results["workloads"]:
        variants = {}
        for arm in ARMS:
            batch = [row for row in rows if row["case"] == case and row["arm"] == arm]
            variants[arm] = {
                "waves": len(batch),
                "work_median": medians([row["narrow_and_projection_work"] for row in batch]),
                "product_spans_ns": medians([phases(row) for row in batch]),
                "client_and_wire_median": medians([{
                    "client_full_ns": row["wire_timing"]["complete_ns"],
                    "client_decode_ns": row["wire_timing"]["client_decode_ns"],
                    "client_RX_bytes": row["wire_timing"]["rx_bytes"],
                    "host_TX_bytes": row["host_wire"]["request_bytes"],
                    "host_RX_bytes": row["host_wire"]["response_attempted_bytes"],
                    "worker_capture_ns": row["native_event"]["elapsed_ns"],
                    "product_CPU_s": row["wire_timing"]["process_cpu_delta_s"],
                    "product_peak_working_set_bytes": row["wire_timing"]["after"].get("peak_working_set_bytes"),
                    "Blender_peak_working_set_bytes": row["host_after"].get("peak_working_set_bytes"),
                    "qa_wall_ns": row["check_wall_ns"]} for row in batch]),
                "complete_request_waves_ns": [row["wire_timing"]["complete_ns"] for row in batch],
            }
        result[case] = variants
    return result


def cold_data(results):
    cases = {row["case"] for row in results["cold"]}
    output = {}
    for case in sorted(cases):
        rows = [row["arms"] for row in results["cold"] if row["case"] == case]
        output[case] = {}
        for arm in ARMS:
            details = []
            for wave in rows:
                slot = read(wave[arm]["phase_report"]["path"])
                row = slot.get("row") or {}
                timing = row.get("wire_timing", {})
                close = (slot.get("product_close") or {}).get("cpu_rss", {})
                host = row.get("host_after", {})
                details.append({**wave[arm], "client_once_ns": timing.get("complete_ns"),
                    "product_cpu_through_close_s": close.get("cpu_s"),
                    "product_peak_working_set_bytes": close.get("peak_working_set_bytes"),
                    "Blender_cpu_through_receipt_s": host.get("cpu_s"),
                    "Blender_peak_at_receipt_bytes": host.get("peak_working_set_bytes")})
            output[case][arm] = medians(details)
    return output


def diagnostic_data(results):
    rows = [row for group in grouped(results) for row in group["rows"]]
    return {name: {arm: {"profile": row.get("separate_profile"), "product_spans_ns": phases(row),
                        "inner_work": row["narrow_and_projection_work"]}
                   for row in rows if row["case"] == name for arm in (row["arm"],)}
            for name in sorted({row["case"] for row in rows})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("preflight", "warm", "cold", "diagnostic"):
        parser.add_argument("--" + name, required=True, type=Path)
    options = parser.parse_args()
    paths = {name: getattr(options, name).resolve(strict=True) for name in ("preflight", "warm", "cold", "diagnostic")}
    results = {name: read(path) for name, path in paths.items()}
    warm, cold, diag = (results[name] for name in ("warm", "cold", "diagnostic"))
    good = all(report["status"] == "pass" for report in results.values())
    result = {"cycle_id": CYCLE, "all_actual_modes_quality_passed": good,
              "advance": good and warm["performance_threshold"], "warm_gate": {
                  key: warm[key] for key in ("workloads", "lights_no_median_regression_over_5pct", "performance_threshold")},
              "warm_detailed": warm_data(warm), "cold_separate_ns": cold_data(cold),
              "cold_waves": cold["cold"], "diagnostic_only": diagnostic_data(diag),
              "counts": {name: report.get("rows", report.get("slots")) for name, report in results.items()},
              "stage_wall_ns": {name: report["total_stage_wall_ns"] for name, report in results.items()},
              "runs": {name: ref(path) for name, path in paths.items()},
              "model_sessions": 0, "training": 0, "paid_calls": 0, "deployment": 0}
    save(HERE / "RESULTS.json", result)

    folders = ("inputs", "oracle", "archive_check", "controls", "support", "build_sources", "runs", "drafts")
    candidates = sorted({path for name in folders for path in (PRIVATE / name).rglob("*")
                         if path.is_file() and path.suffix.lower() != ".pyc"})
    candidates.extend(path for pattern in ("WINDOW*.json", "M4*.json") for path in PRIVATE.glob(pattern))
    candidates.extend(PRIVATE / "runtime" / arm / name for arm in ARMS for name in ("BUILD.json", "EXTRACTION.json"))
    index = PRIVATE / "RAW_EVIDENCE.json"
    entries = [ref(path) for path in sorted(set(candidates))]
    save(index, {"cycle_id": CYCLE, "files": entries})
    sources = sorted({*HERE.glob("*.py"), *HERE.glob("*.ps1"), *HERE.glob("*.patch"),
                      *HERE.glob("patches/*.patch"), HERE / "KERNEL_CONTROL_NOTES.md", HERE / "RESULTS.json"})
    save(HERE / "EVIDENCE.json", {"cycle_id": CYCLE, "sources": [ref(path) for path in sources],
                "input_freeze": ref(PRIVATE / "inputs" / "INPUTS.json"),
                "independent_oracle": ref(PRIVATE / "oracle" / "RESULT.json"),
                "actual_runs": result["runs"], "raw_inventory": ref(index), "raw_file_count": len(entries)})
    print("sealed", len(entries), "local artifacts", flush=True)


if __name__ == "__main__":
    main()
