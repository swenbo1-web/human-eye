"""Summarize the attended numerical and live stages and hash local raw evidence."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from statistics import median


HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_bvh_witness_projection_029"
PRIVATE = HERE / "private"
CYCLE = "M6-BVH-WORK-CREDIT-031"


def load_summary():
    spec = importlib.util.spec_from_file_location("_audit029_summary", PRIOR / "seal.py")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    helper.ARMS = "AFG"
    return helper


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def ref(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path": path.relative_to(HERE).as_posix(), "bytes": path.stat().st_size,
                "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def cold_pairs(rows):
    result = {}
    for cost in ("cold_to_complete_ns", "cold_lifecycle_ns"):
        result[cost] = {}
        for other in ("A", "F"):
            observed = [row["arms"] for row in rows if all(a["status"] == "pass" for a in row["arms"].values())]
            gains = [1 - arms["G"][cost] / arms[other][cost] for arms in observed]
            result[cost]["G_vs_" + other] = {"paired_median_gain": median(gains) if gains else None,
                                              "faster": sum(n > 0 for n in gains), "gains": gains}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gate", type=Path, required=True)
    for mode in ("preflight", "warm", "cold", "diagnostic"):
        parser.add_argument("--" + mode, type=Path)
    args = parser.parse_args()
    gate = read(args.gate)
    paths = {key: getattr(args, key) for key in ("preflight", "warm", "cold", "diagnostic") if getattr(args, key)}
    runs = {key: read(path) for key, path in paths.items()}
    fields = ("preflight", "warm", "cold", "diagnostic")
    installed = PRIVATE / "INSTALLED.json"
    installation = read(installed)["status"] if installed.is_file() else "unrun"
    good = gate["status"] == "pass" and installation == "pass" and all(
        key in runs and runs[key]["status"] == "pass" for key in fields)
    warm, cold, diagnostic = (runs.get(mode) for mode in ("warm", "cold", "diagnostic"))
    summary = load_summary()
    result = {"cycle_id": CYCLE, "numeric_gate": ref(args.gate), "numeric_status": gate["status"],
              "recommend_for_independent_M3_qualification_review": bool(good and warm["performance_threshold"]),
              "installation": installation, "actual_modes": {key: runs[key]["status"] if key in runs else "unrun" for key in fields},
              "counts": {key: value.get("rows", value.get("slots")) for key, value in runs.items()},
              "stage_wall_ns": {key: value["total_stage_wall_ns"] for key, value in runs.items()},
              "run_receipts": {key: ref(path) for key, path in paths.items()},
              "model_sessions": 0, "training": 0, "paid_calls": 0, "deployment": 0}
    if warm:
        result.update(warm_gate={key: warm[key] for key in ("workloads", "performance_requirements", "performance_threshold")},
                      warm_detail=summary.warm_data(warm))
    if cold:
        result.update(cold_detail=summary.cold_data(cold), cold_waves=cold["cold"], cold_paired=cold_pairs(cold["cold"]))
    if diagnostic:
        result["diagnostic_only"] = summary.diagnostic_data(diagnostic)
    save(HERE / "RESULTS.json", result)

    folders = ("controls", "archive", "archive_check", "support", "build_sources", "source", "patch_inputs",
               "inputs", "oracle", "oracle_final", "math_review", "regressions", "runs", "drafts", "installed", "install_support")
    candidates = {path for folder in folders for path in (PRIVATE / folder).rglob("*")
                  if path.is_file() and path.suffix.lower() != ".pyc"}
    candidates.update(path for pattern in ("WINDOW*.json", "M4*.json", "*.json")
                      for path in PRIVATE.glob(pattern) if path.is_file())
    candidates.update(path for arm in "AFG" for path in (PRIVATE / "runtime" / arm).glob("*.json"))
    candidates.add(args.gate.resolve(strict=True))
    index = PRIVATE / "RAW_EVIDENCE.json"
    entries = [ref(path) for path in sorted(candidates)]
    save(index, {"cycle_id": CYCLE, "files": entries})
    sources = sorted(path for path in HERE.iterdir()
                     if path.is_file() and path.suffix in (".py", ".ps1", ".patch", ".json"))
    sources.extend(sorted(HERE.glob("patches/*.patch")))
    save(HERE / "EVIDENCE.json", {"cycle_id": CYCLE,
         "sources": [ref(path) for path in sources if path.name not in ("HANDOFF.json", "EVIDENCE.json")],
         "numeric_gate": result["numeric_gate"], "installation": ref(installed) if installed.is_file() else None, "runs": result["run_receipts"],
         "raw_inventory": ref(index), "raw_file_count": len(entries)})
    print("sealed", len(entries), "local artifacts", flush=True)


if __name__ == "__main__":
    main()
