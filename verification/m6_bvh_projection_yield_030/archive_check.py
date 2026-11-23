"""Frozen eight-case A/D/F exact archive replay; no Blender or MCP.

The independent 029 exhaustive oracle is reused without modifying its arrays.
Per-arm costs are diagnostic work, never the live paired timing experiment.
Run --freeze before replay, and wait for the registered A/D failure gate.
"""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import hashlib
import importlib
import importlib.util
import json
from pathlib import Path
import sys
import time
import traceback
from types import ModuleType

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "m6_bvh_witness_projection_029"
PREVIOUS = HERE.parent / "m6_bvh_entry_qualification_024"
PRIVATE = HERE / "private"
DEFAULT = HERE / "inputs.json"
ARMS = ("A", "D", "F")
HEAVY = ("m3_peer", "m4_independent_heavy")
LIGHT = ("m3_untuned", "assembly_holdout")
BARRIER = PRIVATE / "controls/attempt_001_AD/AD_BARRIER.json"


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":")).encode("utf8")


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def fresh(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2).encode("utf8") + b"\n")
    return artifact(path)


def verify(ref):
    now = artifact(ref["path"])
    assert all(now[key] == ref[key] for key in ("bytes", "sha256")), ref["path"]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def package_identity(arm):
    directory = PRIVATE / "runtime" / arm / "repo" / "human_eye_plugin"
    rows = []
    for path in sorted(directory.glob("*.py")):
        ref = artifact(path)
        rows.append({"file": path.name, "bytes": ref["bytes"], "sha256": ref["sha256"]})
    return {"directory": str(directory.resolve()), "python_files": len(rows),
            "total_bytes": sum(row["bytes"] for row in rows),
            "ordered_python_manifest_sha256": hashlib.sha256(canonical(rows)).hexdigest()}


def engine(arm):
    package = ModuleType("_archive030_" + arm)
    package.__path__ = [str(PRIVATE / "runtime" / arm / "repo" / "human_eye_plugin")]
    sys.modules[package.__name__] = package
    return importlib.import_module(package.__name__ + ".surface_proximity")


def bits(value):
    if type(value) is float:
        return {"binary64_hex": value.hex()}
    if type(value) is list or type(value) is tuple:
        return [bits(item) for item in value]
    if type(value) is dict:
        return {key: bits(item) for key, item in value.items()}
    return value


def freeze():
    """Seal original source references and row order before any 030 replay."""
    began, cpu = time.perf_counter(), time.process_time()
    inputs = load("_freeze030_old_inputs", OLD / "inputs.py")
    original = inputs.load()
    oracle = json.loads((OLD / "private/oracle/RESULT.json").read_bytes())
    assert oracle["status"] == "pass" and oracle["case_count"] == 8
    cases = []
    for ref in oracle["cases"]:
        verify(ref)
        truth = json.loads(Path(ref["path"]).read_bytes())
        case_id = truth["case"]
        _, _, metadata = inputs.case_meshes(case_id, original)
        cases.append({"id": case_id, "oracle": ref, "source": metadata,
                      "expected_input_pair": truth["oracle"]["input_pair"],
                      "expected_squared_distance_m2": truth["oracle"]["distance_squared"]})
    assert [case["id"] for case in cases] == original["case_order"]
    sources = {"archive_check": artifact(__file__), "inputs029": artifact(OLD / "inputs.py"),
               "independent_oracle029": artifact(OLD / "oracle.py"),
               "retained_row_observer024": artifact(PREVIOUS / "archive_exact.py"),
               "selected_triangle_math024": artifact(PREVIOUS / "oracle.py")}
    engines = {arm: {"surface_proximity": artifact(PRIVATE / "runtime" / arm / "repo/human_eye_plugin/surface_proximity.py"),
                     "build": artifact(PRIVATE / "runtime" / arm / "BUILD.json"),
                     "package_identity": package_identity(arm)} for arm in ARMS}
    barrier = check_barrier(artifact(BARRIER))
    return fresh(DEFAULT, {"schema": "m6-bvh-projection-yield-inputs-v1",
        "batch": "M6-BVH-PROJECTION-YIELD-030", "kind": "direct_archived_kernel_replay",
        "input_manifest029": artifact(OLD / "private/inputs/INPUTS.json"),
        "independent_oracle_result029": artifact(OLD / "private/oracle/RESULT.json"),
        "original_AD_reproduction_barrier": artifact(BARRIER),
        "original_AD_raw": {arm: barrier[arm + "_raw"] for arm in ("A", "D")},
        "case_order": original["case_order"], "cases": cases, "sources": sources,
        "arms": engines, "arm_order": list(ARMS), "heavy_mechanism_cases": list(HEAVY),
        "zero_projection_light_cases": list(LIGHT),
        "observer": "unchanged024 observer wraps existing _nearest only to read chosen row list after original return",
        "proof": "029 global exhaustive independent Fraction truth plus exact witness membership and canonical native row checks; A/D/F public fields compared by float.hex including signed zero and absent keys",
        "source_bytes_frozen_before_replay": True, "Blender": 0, "MCP": 0,
        "work": {"wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu}})


def verify_manifest(doc):
    for ref in (doc["input_manifest029"], doc["independent_oracle_result029"]):
        verify(ref)
    check_barrier(doc["original_AD_reproduction_barrier"])
    for ref in doc["sources"].values():
        verify(ref)
    for case in doc["cases"]:
        verify(case["oracle"])
    for arm in ARMS:
        for key in ("surface_proximity", "build"):
            verify(doc["arms"][arm][key])
        assert package_identity(arm) == doc["arms"][arm]["package_identity"], arm


def check_barrier(ref):
    verify(ref)
    barrier = json.loads(Path(ref["path"]).read_bytes())
    assert barrier["status"] == "PASS" and barrier["F_loaded_or_run"] is False
    assert barrier["A_exact_proof"]["distance_squared"] == "3"
    assert barrier["A_exact_proof"]["input_pair"] == [0, 0]
    for arm in ("A", "D"):
        verify(barrier[arm + "_raw"])
        raw = json.loads(Path(barrier[arm + "_raw"]["path"]).read_bytes())
        assert raw["kernel_source"] == artifact(PRIVATE / "runtime" / arm / "repo/human_eye_plugin/surface_proximity.py")
        assert raw["result"]["measurement_valid"] is (arm == "A")
        if arm == "D":
            assert raw["result"]["reason"] == "surface_work_budget"
            assert raw["result"]["work"]["witness_projection_tests"] == 16320
            assert raw["result"]["work"].get("witness_projection_pruned_pairs", 0) == 0
    return barrier


def mathematical_review():
    """Independent exact linear-system proof of the published fixture family.

    No product kernel imports, optional projection, or enumeration of mesh pairs.
    The generator is shared; the source-coordinate and attainability checks are
    independently recomputed here, without calling its proof function.
    """
    began, cpu = time.perf_counter(), time.process_time()
    fixture = load("_archive030_public_fixture", HERE / "test_controls.py")
    source_before = artifact(fixture.__file__)
    base = ((20, -20, 0), (0, 20, -20), (-20, 0, 20))
    cases = []
    for near, far in ((128, 480), (128, 300), (128, 384), (129, 0)):
        meshes = fixture.counterexample(near=near, far=far)
        inspected, minimum_weight = 0, Q(1)
        for mesh, layers in zip(meshes, (((0, near),), ((1, near), (2, far)))):
            row = 0
            for layer, count in layers:
                for index in range(count):
                    assert tuple(mesh.faces[row]) == (3*row, 3*row+1, 3*row+2)
                    points = [tuple(Q(axis) for axis in mesh.vertices[v]) for v in mesh.faces[row]]
                    translation = (Q(layer)+Q(index, 4096), Q(layer)-Q(index, 4096), Q(layer))
                    assert points == [tuple(Q(p[k])+translation[k] for k in range(3)) for p in base]
                    assert all(sum(point) == 3*layer for point in points)
                    # Solve x/y/barycentric-sum equations by independent exact
                    # Gaussian elimination, rather than using generator weights.
                    matrix = [[points[c][r] for c in range(3)] + [Q(layer)] for r in (0, 1)]
                    matrix.append([Q(1), Q(1), Q(1), Q(1)])
                    for column in range(3):
                        pivot = next(r for r in range(column, 3) if matrix[r][column])
                        matrix[column], matrix[pivot] = matrix[pivot], matrix[column]
                        factor = matrix[column][column]
                        matrix[column] = [value/factor for value in matrix[column]]
                        for other in range(3):
                            if other != column:
                                factor = matrix[other][column]
                                matrix[other] = [x-factor*y for x, y in zip(matrix[other], matrix[column])]
                    weights = [matrix[r][3] for r in range(3)]
                    assert min(weights) > 0 and sum(weights) == 1
                    assert tuple(sum(w*p[k] for w, p in zip(weights, points)) for k in range(3)) == (Q(layer),)*3
                    minimum_weight = min(minimum_weight, *weights)
                    row += 1
                    inspected += 1
            assert row == len(mesh.faces)
        geometry_hash = hashlib.sha256(canonical([mesh.to_dict() for mesh in meshes])).hexdigest()
        if (near, far) == (128, 480):
            assert geometry_hash == check_barrier(artifact(BARRIER))["input_geometry_sha256"]
        cases.append({"near": near, "far": far, "face_counts": [len(mesh.faces) for mesh in meshes],
            "input_geometry_sha256": geometry_hash, "inspected_faces": inspected,
            "minimum_exact_interior_barycentric_weight": str(minimum_weight),
            "full_pair_count": near*(near+far), "near_pair_count": near*near, "far_pair_count": near*far,
            "near_exact_distance_squared": "3", "far_exact_distance_squared": None if far == 0 else "12",
            "canonical_input_and_native_pair": [0, 0],
            "all_near_pairs_attain_global_lower_bound": True,
            "all_far_pairs_attain_far_layer_lower_bound": True,
            "all_native_face_rows_and_source_dyadics_verified": True})
    assert source_before == artifact(fixture.__file__)
    return fresh(PRIVATE / "math_review/RESULT.json", {"status": "pass", "fixture_source": source_before,
        "reviewer_source": artifact(__file__), "cases": cases,
        "independent_method": "exact Gaussian elimination verifies each triangle contains its layer center; all vertices on x+y+z=3s; Cauchy-Schwarz gives distance_squared >= (3delta_s)^2/3, attained by layer centers; first pair attains canonical minimum",
        "pair_budget_negative_control": "129^2=16641 > original16384; geometric truth3 does not imply permitted exhaustive solver completion",
        "cost": {"wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu},
        "candidate_kernel_calls": 0, "Blender": 0, "MCP": 0})


def signature_audit():
    """Read-only provenance check; original regression failures remain failures."""
    names = ("task_query.py", "scene_cache.py")
    rows = {}
    for name in names:
        current = {arm: artifact(PRIVATE / "runtime" / arm / "repo/human_eye_plugin" / name) for arm in ARMS}
        previous = artifact(OLD / "private/runtime/A/repo/human_eye_plugin" / name)
        rows[name] = {"arms": current, "old029A": previous,
                      "all_same_source": len({ref["sha256"] for ref in [*current.values(), previous]}) == 1}
        assert rows[name]["all_same_source"], name
    old = {}
    for arm in ("A", "O", "D"):
        path = OLD / "private/controls/attempt_002/regressions" / arm / "RESULT.json"
        doc = json.loads(path.read_bytes())
        assert doc["tests_run"] == 193 and doc["errors"] == 1 and doc["failures"] == 0
        assert doc["known_same_source_stale_mock_signature"]
        old[arm] = {"receipt": artifact(path), "tests_run": doc["tests_run"], "errors": doc["errors"],
                    "failures": doc["failures"], "unaltered_archived_suite_status": doc["unaltered_archived_suite_status"],
                    "separate_signature_compatibility_assertion": doc["separate_signature_compatibility_assertion"]}
    return {"status": "same_source_issue_preserved", "relevant_sources": rows, "old029_suites": old,
            "cause": "archived test double recorded() omits before_compute supplied by unchanged task_query; separate adapted harness must not erase original error",
            "new_regression_execution": False}


def run(manifest, out):
    began, cpu = time.perf_counter(), time.process_time()
    out = Path(out).resolve()
    assert out.is_relative_to(PRIVATE.resolve())
    out.mkdir(parents=True, exist_ok=False)
    doc = json.loads(Path(manifest).read_bytes())
    verify_manifest(doc)
    inputs = load("_archive030_inputs029", OLD / "inputs.py")
    oracle = load("_archive030_oracle029", OLD / "oracle.py")
    observer = load("_archive030_row_observer024", PREVIOUS / "archive_exact.py")
    exact = load("_archive030_selected_math024", PREVIOUS / "oracle.py")
    original = inputs.load(doc["input_manifest029"]["path"])
    plan = fresh(out / "PLAN.json", {"manifest": artifact(manifest), "arm_order": list(ARMS),
        "case_order": doc["case_order"], "kind": "direct_archived_kernel_replay",
        "Blender": 0, "MCP": 0, "models": 0,
        "performance_claim": False, "same_source_signature_audit": signature_audit()})
    completed, comparisons = [], []
    result = {"status": "fail", "plan": plan, "case_receipts": completed, "comparisons": comparisons,
              "Blender": 0, "MCP": 0, "models": 0, "kind": "direct_archived_kernel_replay"}
    try:
        engines = {arm: engine(arm) for arm in ARMS}
        for case in doc["cases"]:
            case_id = case["id"]
            wanted = json.loads(Path(case["oracle"]["path"]).read_bytes())["oracle"]
            left, right, binding = inputs.case_meshes(case_id, original)
            assert binding == case["source"]
            arms = {}
            for arm, kernel in engines.items():
                row = observer._measure(kernel, (left, right), exact)
                assert row["public_result"]["measurement_valid"], (case_id, arm, "unknown")
                assert Q(row["rational_distance_squared_world_m2"]) == Q(wanted["distance_squared"])
                assert row["chosen_pair"] == wanted["input_pair"], (case_id, arm, "canonical row")
                points = tuple(tuple(Q(axis) for axis in point) for point in row["exact_selected_witness_world_m"])
                oracle.validate_exact_witness({"distance_squared": Q(wanted["distance_squared"]),
                    "input_pair": wanted["input_pair"]}, row["chosen_pair"], points, left, right)
                assert row["public_result"]["distance_m"].hex() == wanted["correctly_rounded_distance_m"].hex()
                row["original_source_triangle_pair"] = [binding["sources"][s]["native_source_triangle_rows"][i]
                    for s, i in enumerate(row["chosen_pair"])]
                row["public_result_bit_identity"] = bits(row["public_result"])
                row["native_polygon_pair"] = [None if binding["sources"][s]["native_polygon_ids"] is None
                    else binding["sources"][s]["native_polygon_ids"][i] for s, i in enumerate(row["chosen_pair"])]
                arms[arm] = row
            fields = ("public_result", "chosen_pair", "original_source_triangle_pair", "native_polygon_pair",
                      "rational_distance_squared_world_m2", "exact_selected_witness_world_m")
            core = lambda arm: bits({key: arms[arm][key] for key in fields})
            assert core("A") == core("D") == core("F"), case_id
            d, f = arms["D"]["diagnostics"], arms["F"]["diagnostics"]
            changes = {key: {"D": d.get(key), "F": f.get(key)} for key in sorted(d.keys() | f.keys())
                       if d.get(key) != f.get(key)}
            if case_id in HEAVY:
                for key in ("narrow_phase_pairs", "witness_projection_tests", "witness_projection_pruned_pairs"):
                    assert f.get(key) == d.get(key) and f.get(key, 0) > 0, (case_id, key)
            if case_id in LIGHT:
                for arm in ("D", "F"):
                    actual = {key: value for key, value in arms[arm]["diagnostics"].items()
                              if key.startswith("witness_projection_") and key != "witness_projection_completed_exact" and value}
                    assert not actual, (case_id, arm, actual)
            comparison = {"case": case_id, "public_exact_native_equal": True,
                "D_F_counter_differences": changes,
                "narrow_phase_pairs": {arm: arms[arm]["diagnostics"].get("narrow_phase_pairs", 0) for arm in ARMS},
                "projection_tests": {arm: arms[arm]["diagnostics"].get("witness_projection_tests", 0) for arm in ARMS},
                "projection_pruned_pairs": {arm: arms[arm]["diagnostics"].get("witness_projection_pruned_pairs", 0) for arm in ARMS}}
            completed.append(fresh(out / (case_id + ".json"), {"status": "pass", "case": case_id,
                "source": binding, "oracle": case["oracle"], "arms": arms, "comparison": comparison}))
            comparisons.append(comparison)
            print(case_id + " A/D/F exact/public/native equality", flush=True)
        verify_manifest(doc)
        inputs.load(doc["input_manifest029"]["path"])
        assert len(completed) == 8
        result.update(status="pass", case_count=8, kernel_invocations=24,
            all_D_F_counter_equal=all(not row["D_F_counter_differences"] for row in comparisons),
            independent_global_oracle_pairs=294272,
            scope="frozen archive only; no live Blender/MCP or paired performance claim")
    except Exception:
        result["traceback"] = traceback.format_exc()
    result["wall_s"], result["CPU_s"] = time.perf_counter()-began, time.process_time()-cpu
    return fresh(out / "RESULT.json", result), result["status"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--math-review", action="store_true")
    parser.add_argument("--manifest", type=Path, default=DEFAULT)
    parser.add_argument("--output", type=Path, default=PRIVATE / "archive_check")
    args = parser.parse_args()
    if args.math_review:
        print(json.dumps(mathematical_review()))
    elif args.freeze:
        print(json.dumps(freeze()))
    else:
        ref, status = run(args.manifest, args.output)
        print(json.dumps({"status": status, "receipt": ref}))
        raise SystemExit(status != "pass")
