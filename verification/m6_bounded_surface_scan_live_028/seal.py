"""Assemble the live qualification and retained evidence without altering any run."""
from __future__ import annotations

import argparse
import ast
import base64
import binascii
import hashlib
import json
import zlib
from pathlib import Path
from statistics import median


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
CYCLE = "M6-BOUNDED-SURFACE-SCAN-LIVE-028"
FRAMES = ("BASE", "REPEAT", "EDIT")
SHARED = ("build.py", "driver.py", "live_host.py", "offline_checks.py", "quality.py",
          "runtime_entry.py", "window_check.ps1", "seal.py")


def read(path):
    return json.loads(path.read_bytes())


def ref(path):
    with path.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": path.relative_to(HERE).as_posix(), "bytes": path.stat().st_size, "sha256": checksum}


def save(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def median_numeric(rows):
    keys = set.intersection(*(set(row) for row in rows)) if rows else set()
    return {key: median(row[key] for row in rows) for key in sorted(keys)
            if all(type(row[key]) in (int, float) for row in rows)}


def compute_counters(work):
    units = {}
    for pair in work.get("pairs", {}).values():
        for field, value in pair.get("surface_work", {}).items():
            if type(value) is int:
                units[field] = units.get(field, 0) + value
    return units


def frame_data(slots, label):
    rows = [row for slot in slots for row in slot["responses"] if row["label"] == label and "proof" in row]
    if not rows:
        return {}
    work = [row["work"] for row in rows]
    metrics = []
    for row in rows:
        after = row["work"]["measurement_cache_after"]
        pair_rows = row["work"].get("pairs", {}).values()
        metrics.append({"retained_measurement_bytes": after["accounted_bytes"],
                        "retained_measurement_entries": after["measurement_entries"],
                        "negative_pair_cache_hits": sum(bool(x.get("surface_negative_cache_hit")) for x in pair_rows),
                        "host_capture_wall_ns": row["host_event"]["elapsed_ns"],
                        "native_wire_request_bytes": row["socket_wire"]["request_bytes"],
                        "native_wire_reply_bytes": row["socket_wire"]["response_attempted_bytes"],
                        "mcp_client_receipt_bytes": row["timing"]["rx_bytes"],
                        "mcp_client_full_ns": row["timing"]["complete_request_ns"],
                        "quality_check_ns": row["quality_ns"],
                        "product_CPU_delta_s": row["timing"]["process_cpu_delta_s"],
                        "host_CPU_delta_s": cpu_delta(row["host_before"], row["host_after"])})
    return {
        "rows": len(rows),
        "work": median_numeric(work),
        "inner_operations": median_numeric([compute_counters(item) for item in work]),
        "cost": median_numeric(metrics),
        "product_trace_spans_ns": median_numeric([
            {span["name"]: span["duration_ns"] for span in row["trace"]["spans"]} for row in rows]),
        "native_current_work": median_numeric([
            ((row["host_event"].get("m2_work") or {}).get("native_work") or {}) for row in rows]),
        "native_materialized_resources": median_numeric([
            ((row["host_event"].get("m2_work") or {}).get("new_resource_arrays") or {}) for row in rows]),
    }


def cpu_delta(before, after):
    if "cpu_s" in before and "cpu_s" in after:
        return after["cpu_s"] - before["cpu_s"]
    return None


def processes(slots):
    stats = []
    for slot in slots:
        host = slot["blender_process_after_close"]
        if "cpu_s" not in host:
            host = slot["blender_process_before_close"]
        closure = slot["product_closes"][0]
        product = closure["process_sample_after_close"]
        if "cpu_s" not in product:
            product = closure["process_sample_before_close"]
        stats.append({"native_cpu_s": host.get("cpu_s"), "product_cpu_s": product.get("cpu_s"),
                      "native_peak_working_set_bytes": host.get("peak_working_set_bytes"),
                      "product_peak_working_set_bytes": product.get("peak_working_set_bytes"),
                      "owns_normal_native_close": slot["native_close"]["exit_code"] == 0,
                      "owns_normal_product_close": closure["returncode"] == 0})
    result = {"median": median_numeric(stats), "samples": stats}
    if stats:
        result["maximum_peak_working_set_bytes"] = {
            key: max(row[key] for row in stats if type(row[key]) is int)
            for key in ("native_peak_working_set_bytes", "product_peak_working_set_bytes")
            if any(type(row[key]) is int for row in stats)}
    return result


def bootstrap_sources(row, digest_to_path):
    """Bind the embedded sources on the real first call, with AST-only decoding."""
    request_file = Path(row["socket_tx"]["path"])
    raw_request = request_file.read_bytes()
    assert hashlib.sha256(raw_request).hexdigest() == row["socket_tx"]["sha256"]
    source = json.loads(raw_request)["params"]["code"]
    found = {}
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str) or len(node.value) < 1000:
            continue
        try:
            stream = zlib.decompressobj()
            decoded = stream.decompress(base64.b64decode(node.value, validate=True), 2 * 1024 * 1024)
        except (ValueError, binascii.Error, zlib.error):
            continue
        if not stream.eof:
            continue
        digest = hashlib.sha256(decoded).hexdigest()
        if digest in digest_to_path:
            found[digest_to_path[digest]] = {"sha256": digest, "bytes": len(decoded)}
    assert {"human_eye_plugin/blender_host.py", "human_eye_plugin/scene_residency.py"} <= set(found)
    assert found["human_eye_plugin/blender_host.py"]["sha256"] == row["proof"]["host_source_sha256"]
    return {"label": row["label"], "wire": ref(request_file), "embedded_git_sources": found}


def repeat_trace(row):
    by_name = {span["name"]: span["duration_ns"] for span in row["trace"]["spans"]}
    capture = by_name["host.capture"]
    native = row["host_event"]["elapsed_ns"]
    return {"client_full_ns": row["timing"]["complete_request_ns"], "product_host_capture_ns": capture,
            "worker_elapsed_before_socket_send_ns": native, "capture_residual_ns": capture - native,
            "result_cache_stage_ns": by_name["observation.surface_scan"],
            "kernel_calls": row["work"]["kernel_calls"]}


def slot_index(folder):
    return ref(folder / "SLOT.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", type=Path, required=True)
    parser.add_argument("--measure", type=Path, required=True)
    args = parser.parse_args()
    pre, matrix = (path.resolve(strict=True) for path in (args.preflight, args.measure))
    gate = read(pre / "RESULTS.json")
    measured = read(matrix / "RESULTS.json")
    assert gate["status"] == "pass"
    assert measured["planned_pairs"] == 6
    slots = {arm: [read(matrix / f"wave_{turn:02d}" / arm / "SLOT.json") for turn in range(1, 7)]
             for arm in "AB"}
    preflight = {arm: read(pre / arm / "SLOT.json") for arm in "AB"}
    counts = {"preflight_public_responses": sum(len(slot["responses"]) for slot in preflight.values()),
              "main_planned_slots": 12,
              "main_passed_slots": sum(slot["status"] == "pass" for batch in slots.values() for slot in batch),
              "main_planned_public_responses": 36,
              "main_verified_public_responses": sum("proof" in row and row["proof"]["actual_socket_binding_checked"]
                                       for batch in slots.values() for slot in batch for row in slot["responses"])}
    by_arm = {}
    for arm, batch in slots.items():
        source_rows = read(PRIVATE / "runtime" / arm / "BUILD.json")["files"]
        digest_to_path = {row["sha256"]: row["relative_path"] for row in source_rows}
        cold_preflight = [row for row in preflight[arm]["responses"]
                          if row["label"] in ("BASE", "RECONNECT_COLD")]
        cold_measure = [slot["responses"][0] for slot in batch if slot["status"] == "pass"]
        valid = [slot for slot in batch if slot["status"] == "pass"]
        by_arm[arm] = {
            "slot_status": [slot["status"] for slot in batch],
            "actual_cold_socket_bootstraps": [bootstrap_sources(row, digest_to_path)
                                              for row in (*cold_preflight, *cold_measure)],
            "repeat_phase_by_wave": [repeat_trace(slot["responses"][1]) if slot["status"] == "pass" else None
                                     for slot in batch],
            "outside_business_median_ns": median(slot["full_lifecycle_ns"] - slot["business_window_ns"]
                                                 for slot in valid) if valid else None,
            "stages_ns": median_numeric([slot["stages_ns"] for slot in valid]),
            "terminal_evidence_check_ns": median(slot["terminal_evidence_check_ns"] for slot in valid) if valid else None,
            "requests": {frame: frame_data(valid, frame) for frame in FRAMES},
            "processes": processes(valid),
            "preflight_summary": {
                "verified_responses": sum(row["proof"]["actual_socket_binding_checked"]
                                          for row in preflight[arm]["responses"]),
                "native_pid": preflight[arm]["native_pid"],
                "phase_costs_ns": preflight[arm]["stages_ns"],
                "lifecycle_with_reconnect_ns": preflight[arm]["full_lifecycle_ns"],
                "published_3d_points_verified": sum(row["proof"]["actual_native_public_surface_points_checked"]
                                                    for row in preflight[arm]["responses"]),
                "reconnect_cold_kernel_calls": next(row["work"]["kernel_calls"] for row in preflight[arm]["responses"]
                                                     if row["label"] == "RECONNECT_COLD"),
            },
        }
    result = {"cycle_id": CYCLE, "status": measured["status"],
              "qualifies_this_live_workload": measured["qualifies_this_live_workload"],
              "scope": "one owned 24-mesh Blender scene, real loopback, ordinary MCP stdio",
              "counts": counts, "metrics": measured["stats"], "rounds": measured["waves"],
              "comparable_pairs": measured["comparable_pairs"], "per_arm": by_arm,
              "preflight": ref(pre / "RESULTS.json"), "measure": ref(matrix / "RESULTS.json"),
              "main_slots": {arm: [slot_index(matrix / f"wave_{turn:02d}" / arm)
                                    for turn in range(1, 7)] for arm in "AB"},
              "model_consumers": 0, "training_runs": 0, "paid_calls": 0, "deployments": 0}
    save(HERE / "RESULTS.json", result)
    paths = []
    for child in ("runs", "source", "host_controls", "build_import_preflight", "offline_recheck"):
        paths.extend(path for path in (PRIVATE / child).rglob("*")
                     if path.is_file() and "repo" not in path.relative_to(PRIVATE).parts
                     and path.suffix.lower() not in (".pyc",))
    for arm in "AB":
        paths.extend(path for path in (PRIVATE / "runtime" / arm).glob("*.json") if path.is_file())
    paths.extend(PRIVATE.glob("WINDOW*.json"))
    raw = PRIVATE / "RAW_EVIDENCE.json"
    entries = [ref(path) for path in sorted(set(paths))]
    save(raw, {"cycle_id": CYCLE, "files": entries})
    save(HERE / "EVIDENCE.json", {"cycle_id": CYCLE,
        "source_refs": {name: ref(HERE / name) for name in (*SHARED, "RESULTS.json")},
        "archive_reconstruction": ref(PRIVATE / "source" / "SOURCE.json"),
        "source_builds": {arm: ref(PRIVATE / "runtime" / arm / "BUILD.json") for arm in "AB"},
        "offline_controls": ref(PRIVATE / "offline_recheck" / "RESULT.json"),
        "preflight": result["preflight"], "measure": result["measure"],
        "inventory": ref(raw), "raw_files": len(entries), "raw_assets_and_wire_kept_local": True})


if __name__ == "__main__":
    main()
