"""A/O/T exact equivalence on frozen 024 arrays; direct archived kernel replay.

This is neither Blender capture nor an MCP invocation or performance trial.
The caller must wait until the main paired timing experiment has finished.
"""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time
import traceback
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
DEFAULT = HERE / "private/archive_exact"
PUBLIC_FIELDS = ("measurement_valid", "distance_m", "point_a_world", "point_b_world",
                 "direction_a_to_b", "witness_status", "direction_status", "topology",
                 "method", "reason", "direction_reason", "witness_reason",
                 "witness_triangle_indices", "exact_witness_triangles", "_exact_distance_sq")


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf8")


def fresh(path, doc):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=2).encode("utf8") + b"\n")
    return artifact(path)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[name] = loaded
    spec.loader.exec_module(loaded)
    return loaded


def verify(ref):
    current = artifact(ref["path"])
    if any(current[key] != ref[key] for key in ("bytes", "sha256")):
        raise ValueError("bound_artifact_changed:" + ref["path"])


def _case_meshes(scene, case, inputs):
    objects = {o["name"]: o for o in inputs.scene_objects(scene)}
    left, right = (objects[name] for name in case["pair"])
    mappings = [list(range(len(o["triangles"]))) for o in (left, right)]
    if case["query"]["mode"] == "source_region":
        # No geometric reselection: use exactly the preregistered source rows.
        mappings[0] = list(case["selected_source_triangle_indices"])
        if mappings[0] != [0, 1, 6, 11, 12, 13, 14, 15]:
            raise ValueError("frozen_rail_box_rows_changed")
        box = case["query"]["region"]["world_box_m"]
        selected = [i for i, face in enumerate(left["triangles"])
                    if all(all(box["min"][k] <= left["vertices_world"][v][k] <= box["max"][k]
                               for k in range(3)) for v in face)]
        if selected != mappings[0]:
            raise ValueError("frozen_box_row_identity_mismatch")
    meshes = [SimpleNamespace(vertices=o["vertices_world"], faces=[o["triangles"][i] for i in rows])
              for o, rows in zip((left, right), mappings)]
    count = len(meshes[0].faces) * len(meshes[1].faces)
    if count != case["input_triangle_pair_count"]:
        raise ValueError("frozen_case_pair_domain_changed")
    identity = {"case": case["id"], "pair": case["pair"], "scene_id": scene["id"],
                "input_triangle_pair_count": count, "input_to_original_source_rows": mappings,
                "objects": [{"name": o["name"], "object_id": o["object_id"],
                    "vertices_world_sha256": hashlib.sha256(canonical(o["vertices_world"])).hexdigest(),
                    "selected_ordered_faces_sha256": hashlib.sha256(canonical(mesh.faces)).hexdigest(),
                    "coordinate_provenance": o["world_points_provenance"]}
                    for o, mesh in zip((left, right), meshes)]}
    return meshes, identity


def _measure(engine, meshes, oracle):
    """Observe the existing witness row list without changing its computation."""
    trace, observed, holder, diagnostics = [], [], {}, {}
    original = engine._nearest

    def nearest_observer(prepared, budget, **kwargs):
        result = original(prepared, budget, **kwargs)
        pair = kwargs.get("witness_pair")
        observed.append(list(pair) if pair is not None else None)
        return result

    began, cpu = time.perf_counter(), time.process_time()
    engine._nearest = nearest_observer
    try:
        result = engine.measure_surface_proximity(*meshes, trace.append, diagnostics=diagnostics,
            retain_exact_rank=True, retain_witness_triangles=True, _prepared_holder=holder)
    finally:
        engine._nearest = original
    execution = {"wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu}
    public = {key: result[key] for key in PUBLIC_FIELDS if key in result}
    if not result.get("measurement_valid"):
        return {"public_result": public, "diagnostics": diagnostics,
                "execution_cost_not_a_timing_trial": execution, "chosen_pair": None,
                "unknown_preserved": True, "checkpoints": trace}
    pair = result.get("witness_triangle_indices") or result.get("exact_witness_triangles", {}).get("indices")
    if pair is None:
        if len(observed) != 1 or observed[0] is None or len(observed[0]) != 2:
            raise AssertionError("winning_input_rows_not_recoverable")
        pair = observed[0]
    if len(observed) != 1 or list(pair) != observed[0]:
        raise AssertionError("published_and_internal_winning_rows_differ")
    origin, factor = holder["pair"][2:4]
    points = tuple(tuple(origin[k] + Q(p[k], factor) for k in range(3))
                   for p in holder["witness_points"])
    squared = oracle.key_fraction(result["_exact_distance_sq"])
    if oracle.squared(*points) != squared:
        raise AssertionError("exact_witness_distance_does_not_match_rank")
    if oracle.nearest_float_sqrt(squared) != result["distance_m"]:
        raise AssertionError("public_distance_not_exact_sqrt_rounding")
    triangles = [tuple(oracle.rational_point(meshes[s].vertices[v]) for v in meshes[s].faces[i])
                 for s, i in enumerate(pair)]
    for point, triangle in zip(points, triangles):
        if oracle.point_hull(point, oracle.hull(triangle))[0] != 0:
            raise AssertionError("selected_exact_point_not_on_selected_input_triangle")
    # A separate Fraction feature solver checks the selected primitive pair.
    # Global minimality/canonical order across the whole asset is compared to A,
    # rather than mislabelling this local check as full-mesh exhaustive truth.
    independently_selected_squared = oracle.triangle_distance(*triangles)[0]
    if independently_selected_squared != squared:
        raise AssertionError("independent_selected_triangle_distance_disagrees")
    exact = result.get("exact_witness_triangles")
    if exact and tuple(tuple(Q(x) for x in point) for point in exact["points_m"]) != points:
        raise AssertionError("published_exact_witness_points_differ")
    return {"public_result": public, "chosen_pair": list(pair),
            "rational_distance_squared_world_m2": str(squared),
            "exact_selected_witness_world_m": [[str(x) for x in point] for point in points],
            "selected_triangle_independent_Fraction_squared": str(independently_selected_squared),
            "diagnostics": diagnostics, "checkpoints": trace,
            "chosen_pair_recovery": "retained_public_indices_and_in_memory_nearest_row_observer" if
                result.get("witness_triangle_indices") or exact else "in_memory_nearest_row_observer_public_provenance_omitted",
            "execution_cost_not_a_timing_trial": execution}


def _diagnostic_audit(path, identities):
    if not Path(path).exists():
        return {"status": "not_available", "path": str(path)}
    doc = json.loads(Path(path).read_bytes())
    rows = []
    for scene in doc["scenes"].values():
        for row in scene["results"]:
            witness = (row.get("fact", {}).get("value") or {}).get("nearest_witness") or {}
            source = witness.get("source_triangles") or witness.get("exact_source_triangles")
            item = {"case": row["case"], "arm": row["arm"], "valid": row["valid"],
                    "actual_path": row["path"], "receipt": row["receipt"],
                    "public_source_pair": None if source is None else
                        [source[side]["source_triangle_index"] for side in ("a", "b")]}
            verify(row["receipt"])
            if row["case"] == "rail_box":
                body = json.loads(Path(row["receipt"]["path"]).read_bytes())["body"]
                item["selected_source_triangle_indices"] = body["region_ref"]["source_triangle_indices"]
                if item["selected_source_triangle_indices"] != identities[row["case"]]["input_to_original_source_rows"][0]:
                    raise AssertionError("actual_diagnostic_selected_rows_differ_from_frozen_inputs")
                item["nearest_witness_membership"] = body["task_result"]["source_mapping"]["nearest_witness"]
            rows.append(item)
    return {"status": "read_only_audited", "receipt": artifact(path), "rows": rows,
            "scope": "existing actual public diagnostic provenance; not newly generated MCP evidence"}


def run(output=None, runtime_root=None):
    began, cpu = time.perf_counter(), time.process_time()
    out = Path(output).resolve() if output else DEFAULT
    if not out.is_relative_to((HERE / "private").resolve()):
        raise ValueError("output_must_stay_in_024_private")
    out.mkdir(parents=True, exist_ok=True)
    inputs = module("_archive_exact_inputs_024", HERE / "inputs.py")
    oracle = module("_archive_exact_oracle_024", HERE / "oracle.py")
    frozen = inputs.load()
    runtime = Path(runtime_root) if runtime_root else HERE / "private/runtime"
    identities, meshes = {}, {}
    for scene in frozen["scenes"]:
        for case in scene["cases"]:
            meshes[case["id"]], identities[case["id"]] = _case_meshes(scene, case, inputs)
    sources = {route: artifact(runtime / route / "repo/human_eye_plugin/surface_proximity.py")
               for route in ("A", "O", "T")}
    for route, ref in sources.items():
        raw = Path(ref["path"]).read_bytes()
        ref["git_blob_sha1"] = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if sources["A"]["git_blob_sha1"] != oracle.A_BLOB:
        raise ValueError("A_is_not_fixed_runtime_source")
    plan = {"cycle_id": "M6-BVH-ENTRY-QUALIFICATION-024", "kind": "direct_archived_kernel_replay",
            "not_Blender_or_MCP": True, "input_manifest": artifact(inputs.DEFAULT),
            "sources": {"archive_exact": artifact(__file__), "inputs": artifact(inputs.__file__),
                        "independent_oracle": artifact(oracle.__file__), "engines": sources},
            "case_order": frozen["case_order"], "arm_order": ["A", "O", "T"], "cases": identities,
            "observer": "in_memory_wrapper_reads_existing_nearest_witness_pair_after_original_returns; runtime_source_files_unchanged",
            "correctness_scope": "A/O/T full exact/public result equality, exact source row and witness equality; independent Fraction distance/membership on each selected primitive pair; no independent full-asset exhaustive assertion",
            "real_Blender_launches": 0, "MCP_invocations": 0, "models": 0}
    plan_ref = fresh(out / "PLAN.json", plan)
    results = {}
    try:
        engines = oracle.load_engines(runtime)
        for case in frozen["case_order"]:
            arms = {}
            for route in ("A", "O", "T"):
                row = _measure(engines[route], meshes[case], oracle)
                if row["chosen_pair"] is not None:
                    row["original_source_triangle_pair"] = [
                        identities[case]["input_to_original_source_rows"][side][index]
                        for side, index in enumerate(row["chosen_pair"])]
                arms[route] = row
            equal_fields = ("public_result", "chosen_pair", "original_source_triangle_pair",
                            "rational_distance_squared_world_m2", "exact_selected_witness_world_m")
            baseline = {key: arms["A"].get(key) for key in equal_fields}
            for route in ("O", "T"):
                if {key: arms[route].get(key) for key in equal_fields} != baseline:
                    raise AssertionError("A_O_T_exact_or_public_equivalence_failed:" + case + ":" + route)
            results[case] = {"status": "pass" if arms["A"]["public_result"]["measurement_valid"] else "preserved_unknown",
                             "arms": arms}
            fresh(out / (case + ".json"), results[case])
        audit = _diagnostic_audit(HERE / "private/diagnostic/RECEIPT.json", identities)
        for row in audit.get("rows", []):
            direct = results[row["case"]]["arms"][row["arm"]]
            expected = direct.get("original_source_triangle_pair")
            if row["public_source_pair"] is not None and row["public_source_pair"] != expected:
                raise AssertionError("actual_public_and_archived_chosen_rows_disagree:" + row["case"])
            if "nearest_witness_membership" in row:
                for side, index in zip(("a", "b"), expected):
                    if index not in row["nearest_witness_membership"][side]["source_triangle_indices"]:
                        raise AssertionError("direct_chosen_source_not_in_actual_exact_membership")
        for ref in sources.values():
            verify(ref)
        inputs.verify(frozen)
        result = {"status": "pass", "plan": plan_ref, "case_count": len(results),
                  "kernel_invocations": len(results)*3, "case_receipts": [artifact(out / (key + ".json")) for key in frozen["case_order"]],
                  "diagnostic_source_mapping_audit": audit, "real_Blender_launches": 0,
                  "MCP_invocations": 0, "models": 0, "kind": "direct_archived_kernel_replay",
                  "wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu}
    except Exception as error:
        fresh(out / "FAILURE.json", {"status": "fail", "plan": plan_ref, "reason": repr(error),
            "traceback": traceback.format_exc(), "completed_cases": list(results),
            "wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu,
            "real_Blender_launches": 0, "MCP_invocations": 0, "kind": "direct_archived_kernel_replay"})
        raise
    return fresh(out / "RESULT.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--runtime-root", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.runtime_root)))
