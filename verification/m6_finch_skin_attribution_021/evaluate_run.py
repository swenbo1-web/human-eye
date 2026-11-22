"""Post-EXECUTED controller for frozen 021 independent native pose readbacks."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np


HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("_finch021_frozen_evaluator", HERE / "evaluate.py")
EVALUATOR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(EVALUATOR)
CYCLE = "M6-FINCH-SKIN-ATTRIBUTION-021"
CONDITIONS = ("original", "historical", "smooth")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def artifact(path):
    path = Path(path).resolve()
    return {"path": str(path), "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def checked(descriptor):
    actual = artifact(descriptor["path"])
    if actual["bytes"] != descriptor["bytes"] or actual["sha256"] != descriptor["sha256"]:
        raise ValueError("frozen artifact changed: " + str(descriptor["path"]))
    return actual


def load_arrays(descriptor):
    checked(descriptor)
    with np.load(descriptor["path"], allow_pickle=False) as packet:
        return {key: packet[key] for key in packet.files}


def same(a, b):
    return a.shape == b.shape and a.dtype == b.dtype and a.tobytes() == b.tobytes()


def executed_gate(private):
    """Complete this gate before opening any evaluated pose arrays."""
    execution = read(private / "EXECUTED.json")
    plan, binding = read(private / "PLAN.json"), read(private / "BINDING.json")
    if any(x.get("cycle_id") != CYCLE for x in (execution, plan, binding)):
        raise ValueError("cycle identity mismatch")
    if execution.get("science_stages_complete") is not True or set(execution["conditions"]) != set(CONDITIONS):
        raise ValueError("actual three-condition science execution is not complete")
    checked(execution["planned_source"])
    if execution["planned_source"]["sha256"] != artifact(private / "BINDING.json")["sha256"]:
        raise ValueError("EXECUTED binding does not identify current frozen binding")
    for key in ("baseline_snapshot", "baseline_signature", "archive_binding", "regions", "evaluation_registration"):
        checked(plan[key])
    if not plan["actual_source_identity_checks"] or not all(plan["actual_source_identity_checks"].values()):
        raise ValueError("registered source mapping failed")
    receipts = {}
    for name in CONDITIONS:
        entry = execution["conditions"][name]
        for key in ("saved", "write", "independent_evaluation", "write_process", "independent_process", "source_for_write"):
            checked(entry[key])
        for key in ("write_process", "independent_process"):
            if read(entry[key]["path"]).get("returncode") != 0:
                raise ValueError("actual Blender process failed: " + name + "/" + key)
        receipt = read(entry["independent_evaluation"]["path"])
        if receipt.get("status") != "evaluated":
            raise ValueError("independent evaluation receipt incomplete")
        for key in ("fresh_native_weights_exact_to_requested_float32", "saved_nonweight_identity_verified_before_RAM_render",
                    "no_save_performed", "input_unchanged_on_disk"):
            if receipt.get(key) is not True:
                raise ValueError("independent saved-source check failed: " + name + "/" + key)
        for key in ("baseline_checks", "underlying_rest_native_arrays_unchanged"):
            if not receipt.get(key) or not all(receipt[key].values()):
                raise ValueError("independent native identity failed: " + name + "/" + key)
        if receipt.get("archive_mapping", {}).get("pass_all") is not True:
            raise ValueError("independent archive source mapping failed")
        receipts[name] = receipt
    return execution, plan, binding, receipts


def triangle_keys(packet, rows):
    return Counter((int(packet["triangle_polygon_ids"][i]), tuple(sorted(map(int, packet["faces"][i])))) for i in rows)


def key_diff(first, second):
    return [{"native_polygon": key[0], "vertex_rows": list(key[1]), "multiplicity": int(count)}
            for key, count in sorted((first - second).items())]


def tessellation_comparison(reference, actual, groups):
    report = {"ordered_faces_equal": same(reference["faces"], actual["faces"]),
              "ordered_triangle_polygon_ids_equal": same(reference["triangle_polygon_ids"], actual["triangle_polygon_ids"]),
              "reference_triangle_count": len(reference["faces"]), "actual_triangle_count": len(actual["faces"]),
              "groups": {}}
    for name, ids in groups.items():
        polygons = np.unique(reference["triangle_polygon_ids"][np.asarray(ids, dtype=int)])
        source_rows = np.flatnonzero(np.isin(reference["triangle_polygon_ids"], polygons))
        actual_rows = np.flatnonzero(np.isin(actual["triangle_polygon_ids"], polygons))
        first, second = triangle_keys(reference, source_rows), triangle_keys(actual, actual_rows)
        report["groups"][name] = {"frozen_group_triangle_count": len(ids),
                                    "native_polygon_count": len(polygons),
                                    "polygon_expansion_reference_triangle_count": len(source_rows),
                                    "polygon_expansion_actual_triangle_count": len(actual_rows),
                                    "same_native_triangle_key_multiset": first == second,
                                    "reference_keys_missing_or_changed": key_diff(first, second),
                                    "actual_keys_added_or_changed": key_diff(second, first)}
    report["all_registered_group_polygons_same_tessellation"] = all(
        item["same_native_triangle_key_multiset"] for item in report["groups"].values())
    return report


def run_evaluation(private, output):
    start, cpu = time.perf_counter(), time.process_time()
    execution, plan, binding, receipts = executed_gate(private)
    initial = load_arrays(plan["baseline_snapshot"])
    regions = load_arrays(plan["regions"])
    registration = read(plan["evaluation_registration"]["path"])
    if not np.array_equal(registration["edges"], initial["edges"]):
        raise ValueError("registered scoring edges differ from original native mesh.edges")
    registration["historical"] = {"source": regions["source"], "component_ids": regions["component_ids"],
                                   "min_rest_edge_length": .03}
    registration["unit"] = "native_mesh_local_centimetres"
    registration["coordinate_frame"] = "saved_mesh_local_native_cm"
    actual, conditions, checks, frozen_tess, cross_tess, inputs = {}, {}, {}, {}, {}, {}
    fixed_keys = ("source_ids", "poly_offsets", "poly_vertices", "edges", "matrix_world", "armature_matrix_world", "names")
    for name in CONDITIONS:
        receipt = receipts[name]
        fresh = load_arrays(receipt["snapshot"])
        for key in ("vertices", "vertices_local", "faces", "triangle_polygon_ids", *fixed_keys):
            if not same(initial[key], fresh[key]):
                raise ValueError(f"{name}: reopened static native identity differs: {key}")
        actual[name], conditions[name], checks[name], frozen_tess[name], cross_tess[name] = {}, {}, {}, {}, {}
        inputs[name] = {"receipt": execution["conditions"][name]["independent_evaluation"],
                        "fresh_native": receipt["snapshot"], "poses": {}}
        pose_rows = {row["pose"]: row for row in receipt["poses"]}
        if set(pose_rows) != set(EVALUATOR.POSES):
            raise ValueError("independent actual pose set differs from frozen registration")
        for pose in EVALUATOR.POSES:
            row = pose_rows[pose]
            if row.get("evaluated_original_index_mapping_preserved") is not True or row.get("archived_skin_matrices_exact") is not True:
                raise ValueError(f"{name}/{pose}: actual native index or ordered pose-matrix identity failed")
            packet = load_arrays(row["arrays"])
            native_checks = {key: same(initial[key], packet[key]) for key in fixed_keys}
            native_checks["local_f32_promoted_exactly_to_scored_vertices"] = np.array_equal(
                packet["vertices_local"].astype(np.float64), packet["vertices"])
            offsets, poly_vertices = packet["poly_offsets"], packet["poly_vertices"]
            if packet["triangle_polygon_ids"].shape != (len(packet["faces"]),):
                raise ValueError("actual loop triangle polygon identity shape mismatch")
            for face, pid in zip(packet["faces"], packet["triangle_polygon_ids"]):
                if not 0 <= int(pid) < len(offsets) - 1 or not np.isin(face, poly_vertices[offsets[pid]:offsets[pid + 1]]).all():
                    raise ValueError("actual loop triangle outside its native polygon")
            native_checks["actual_triangles_in_native_polygon_loops"] = True
            if not all(native_checks.values()):
                raise ValueError(f"{name}/{pose}: actual pose topology/frame source identity failed: {native_checks}")
            if name != "original":
                reference = actual["original"][pose]
                for key in ("skin_matrices_armature", "skin_matrices_mesh_local", "bone_pose_matrices", "bone_pose_basis"):
                    native_checks["same_pose_" + key] = same(reference[key], packet[key])
                if not all(native_checks.values()):
                    raise ValueError("condition-specific pose matrices changed")
                cross_tess[name][pose] = tessellation_comparison(reference, packet, registration["intersection_groups"])
            frozen_tess[name][pose] = tessellation_comparison(initial, packet, registration["intersection_groups"])
            actual[name][pose], checks[name][pose] = packet, native_checks
            conditions[name][pose] = {"vertices": packet["vertices"], "source_ids": packet["source_ids"],
                                      "unit": registration["unit"], "coordinate_frame": registration["coordinate_frame"]}
            inputs[name]["poses"][pose] = row["arrays"]
    print(json.dumps({"stage": "identity_checked", "actual_pose_packets": 9,
                      "fixed_pair_domain_count": len(registration["intersection_domains"]),
                      "exact_scans_started": True}), flush=True)
    metric_start, metric_cpu = time.perf_counter(), time.process_time()
    result = EVALUATOR.evaluate_conditions(initial["vertices"], initial["faces"], conditions, registration,
                                            source_ids=initial["source_ids"], triangle_polygon_ids=initial["triangle_polygon_ids"])
    metric_wall, metric_cpu_s = time.perf_counter() - metric_start, time.process_time() - metric_cpu
    limitations = {}
    for name in CONDITIONS:
        limitations[name] = {}
        for pose in EVALUATOR.POSES:
            matching = frozen_tess[name][pose]["all_registered_group_polygons_same_tessellation"]
            original_matching = frozen_tess["original"][pose]["all_registered_group_polygons_same_tessellation"]
            comparisons = result["comparisons_to_original"].get(name, {}).get(pose, {}).get("intersection_domains", {})
            limitations[name][pose] = {"frozen_source_triangle_surface_measured": True,
                                       "actual_group_surface_tessellation_matches_frozen": matching,
                                       "actual_original_same_pose_surface_matches_frozen": original_matching,
                                       "actual_evaluated_surface_no_new_extra_pairs":
                                           all(d["no_new_extra_intersections"] is True for d in comparisons.values())
                                           if comparisons and matching and original_matching else None,
                                       "reason": "source triangulation exact results do not certify altered evaluated diagonals" if not (matching and original_matching)
                                       else "exact pair scope limited to registered sleeve/inner/collar groups; alpha, volume containment and semantic damage not inferred"}
    result["controller"] = {"cycle_id": CYCLE, "executed_gate": artifact(private / "EXECUTED.json"),
                             "plan": artifact(private / "PLAN.json"), "binding": artifact(private / "BINDING.json"),
                             "frozen_registration": plan["evaluation_registration"], "regions": plan["regions"],
                             "baseline": plan["baseline_snapshot"], "actual_inputs": inputs,
                             "pose_native_identity_checks": checks, "tessellation_vs_frozen": frozen_tess,
                             "tessellation_vs_original_same_pose": cross_tess,
                             "surface_attribution_limits": limitations,
                             "metric_wall_s": metric_wall, "metric_cpu_s": metric_cpu_s,
                             "total_worker_wall_before_serialization_s": time.perf_counter() - start,
                             "total_worker_cpu_before_serialization_s": time.process_time() - cpu,
                             "evaluator_source": artifact(HERE / "evaluate.py"), "controller_source": artifact(__file__),
                             "rule_changes": False, "new_Blender_or_render_runs": 0}
    # Recheck hashes after the calculation, preserving the inputs used for attribution.
    checked(plan["evaluation_registration"])
    checked(plan["regions"])
    checked(plan["baseline_snapshot"])
    for name in CONDITIONS:
        checked(inputs[name]["receipt"])
        for descriptor in inputs[name]["poses"].values():
            checked(descriptor)
    payload = (json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    with output.open("xb") as stream:
        stream.write(payload)
    print(json.dumps({"stage": "complete", "output": artifact(output), "metric_wall_s": metric_wall,
                      "status": result["status"]}, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", type=Path, default=HERE / "private")
    parser.add_argument("--worker", action="store_true")
    args = parser.parse_args()
    private = args.private.resolve()
    output, execution, log = (private / name for name in ("EVALUATION.json", "EVALUATION_EXECUTION.json", "EVALUATION_PROCESS.log"))
    if args.worker:
        run_evaluation(private, output)
        return
    for path in (output, execution, log):
        if path.exists():
            raise FileExistsError("preserve the first actual attempt: " + str(path))
    executed_gate(private)
    command = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), "--private", str(private), "--worker"]
    start, cpu = time.perf_counter(), time.process_time()
    with log.open("xb") as stream:
        process = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT)
    elapsed = time.perf_counter() - start
    record = {"wall_s": elapsed, "returncode": process.returncode, "output": artifact(output) if output.exists() else None,
              "log": artifact(log), "command": command, "controller_parent_cpu_s": time.process_time() - cpu,
              "executed_gate": artifact(private / "EXECUTED.json"), "evaluator_source": artifact(HERE / "evaluate.py"),
              "controller_source": artifact(__file__), "new_Blender_or_render_runs": 0}
    with execution.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps(record, ensure_ascii=False), flush=True)
    if process.returncode:
        raise SystemExit(process.returncode)


if __name__ == "__main__":
    main()
