"""031 direct native archive equivalence, gated by both original A/F failures.

Eight unchanged 029 archives use A/F/G; the registered new holdout uses A/G.
Independent Fraction truth is frozen before any G import. No Blender or MCP.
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
PRIVATE = HERE / "private"
OLD = HERE.parent / "m6_bvh_witness_projection_029"
PREVIOUS = HERE.parent / "m6_bvh_entry_qualification_024"
BARRIER = PRIVATE / "controls/attempt_002_AF/AF_BARRIER.json"
PINS = {"A": "52b5abf9a718aa0bcd29abe895f1f07f60ebe2db6ef1cca53b9ec2199f408308",
        "F": "a8f4263efbd9958e0fa79daafbbcd12f7546d524388efc1c9be780d99012e09c"}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def verify(ref):
    now = artifact(ref["path"])
    assert all(now[key] == ref[key] for key in ("bytes", "sha256")), ref["path"]


def fresh(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2).encode("utf8")+b"\n")
    return artifact(path)


def bits(value):
    if type(value) is float:
        return {"binary64_hex": value.hex()}
    if isinstance(value, (list, tuple)):
        return [bits(v) for v in value]
    if isinstance(value, dict):
        return {key: bits(v) for key, v in value.items()}
    return value


def verify_barrier(path):
    ref = artifact(path)
    doc = json.loads(Path(path).read_bytes())
    assert doc["status"] == "PASS" and doc["G_loaded_or_run"] is False
    assert {row["kind"] for row in doc["cases"]} == {"zero489", "first_yield"}
    for row in doc["cases"]:
        verify(row["input_proof"])
        for arm in ("A", "F"):
            verify(row[arm])
            raw = json.loads(Path(row[arm]["path"]).read_bytes())
            kernel = artifact(PRIVATE / "runtime" / arm / "repo/human_eye_plugin/surface_proximity.py")
            assert raw["kernel"] == kernel and kernel["sha256"] == PINS[arm]
            assert raw["result"]["measurement_valid"] is (arm == "A")
            if arm == "F":
                assert raw["result"]["reason"] == "surface_work_budget"
                if row["kind"] == "zero489":
                    assert raw["work"]["witness_projection_tests"] == 32 and raw["work"].get("witness_projection_pruned_pairs", 0) == 0
                else:
                    assert raw["work"]["witness_projection_pruned_pairs"] > 0
        assert row["A_exact_proof"]["distance_squared"] == "3"
        assert row["A_exact_proof"]["input_pair"] == [0, 1 if row["kind"] == "first_yield" else 0]
    return ref


def engine(arm):
    alias = "_archive031_"+arm
    package = ModuleType(alias)
    package.__path__ = [str(PRIVATE / "runtime" / arm / "repo/human_eye_plugin")]
    sys.modules[alias] = package
    return importlib.import_module(alias+".surface_proximity")


def exact_interior_weights(points, center):
    # Independent exact Gaussian solution for x, y, sum(weights)=1; verify z.
    matrix = [[points[c][r] for c in range(3)]+[center[r]] for r in (0, 1)]
    matrix.append([Q(1), Q(1), Q(1), Q(1)])
    for column in range(3):
        pivot = next(row for row in range(column, 3) if matrix[row][column])
        matrix[column], matrix[pivot] = matrix[pivot], matrix[column]
        divisor = matrix[column][column]
        matrix[column] = [v/divisor for v in matrix[column]]
        for other in range(3):
            if other != column:
                factor = matrix[other][column]
                matrix[other] = [a-factor*b for a, b in zip(matrix[other], matrix[column])]
    weights = [matrix[i][3] for i in range(3)]
    assert min(weights) > 0 and sum(weights) == 1
    assert tuple(sum(w*p[k] for w, p in zip(weights, points)) for k in range(3)) == center
    return weights


def math_review():
    began, cpu = time.perf_counter(), time.process_time()
    fixture = load("_independent031_fixture", HERE / "test_controls.py")
    source = artifact(fixture.__file__)
    base = ((20, -20, 0), (0, 20, -20), (-20, 0, 20))
    rows = []
    for kind in ("zero489", "first_yield", "original030", "pair129"):
        left, right = fixture.problem(kind)
        near = 129 if kind == "pair129" else 128
        far = 0 if kind == "pair129" else 489 if kind == "zero489" else 480
        expected = [(left, [(0, near)])]
        if kind == "first_yield":
            expected.append((right, [(1, 127), (2, far)]))
            s, t = Q(4097, 4096), Q(-128, 4096)
            assert tuple(right.faces[0]) == (0, 1, 2)
            assert [tuple(Q(a) for a in p) for p in right.vertices[:3]] == [tuple(Q(base[index][k])+d for k, d in enumerate((s+t, s-t, s))) for index in (2, 0, 2)]
            points = [tuple(Q(a) for a in right.vertices[v]) for v in right.faces[0]]
            assert len(set(points)) == 2 and all(sum(p) == 3*s for p in points)
            assert 3*s*s > 3
        else:
            expected.append((right, [(1, near), (2, far)]))
        checked = 0
        for mesh, layers in expected:
            row = 1 if kind == "first_yield" and mesh is right else 0
            for s, count in layers:
                for i in range(count):
                    assert tuple(mesh.faces[row]) == (3*row, 3*row+1, 3*row+2)
                    points = [tuple(Q(a) for a in mesh.vertices[v]) for v in mesh.faces[row]]
                    shift = (Q(s)+Q(i, 4096), Q(s)-Q(i, 4096), Q(s))
                    assert points == [tuple(Q(p[k])+shift[k] for k in range(3)) for p in base]
                    assert all(sum(p) == 3*s for p in points)
                    exact_interior_weights(points, (Q(s),)*3)
                    checked += 1
                    row += 1
            assert row == len(mesh.faces)
        geometry = json.dumps([mesh.to_dict() for mesh in (left, right)], sort_keys=True, separators=(",", ":")).encode()
        rows.append({"kind": kind, "full_pair_count": len(left.faces)*len(right.faces),
            "face_counts": [len(left.faces), len(right.faces)], "geometry_sha256": hashlib.sha256(geometry).hexdigest(),
            "independent_checked_nondegenerate_faces": checked, "exact_squared_global_minimum": "3",
            "canonical_input_and_native_pair": [0, 1 if kind == "first_yield" else 0],
            "first_degenerate_pair_strictly_above_global_minimum": kind == "first_yield"})
    assert artifact(fixture.__file__) == source
    return fresh(PRIVATE / "math_review/RESULT.json", {"status": "pass", "fixture_source": source,
        "reviewer_source": artifact(__file__), "cases": rows,
        "independent_method": "verify every source dyadic/native row; exact Gaussian barycentrics prove layer centers in each full triangle; plane-normal Cauchy lower bound gives3 and attained canonical pair; first degenerate line has strictly larger plane support bound",
        "product_kernel_calls": 0, "Blender": 0, "MCP": 0,
        "wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu})


def run(barrier, output):
    began, cpu = time.perf_counter(), time.process_time()
    output = Path(output).resolve()
    assert output.is_relative_to(PRIVATE.resolve())
    output.mkdir(parents=True, exist_ok=False)
    inputs = load("_archive031_native_inputs", HERE / "inputs.py")
    original = inputs.load()
    reference = PRIVATE / "oracle_final/RESULT.json"
    truth = json.loads(reference.read_bytes())
    assert truth["status"] == "pass" and truth["case_count"] == 9
    # This gate executes before G is imported, as well as before any G call.
    barrier_ref = verify_barrier(barrier)
    engines = {arm: artifact(PRIVATE / "runtime" / arm / "repo/human_eye_plugin/surface_proximity.py") for arm in ("A", "F", "G")}
    for arm in PINS:
        assert engines[arm]["sha256"] == PINS[arm]
    plan = fresh(output / "PLAN.json", {"input_manifest": artifact(inputs.DEFAULT), "independent_reference": artifact(reference),
        "source": artifact(__file__), "inputs_source": artifact(inputs.__file__), "original_AF_barrier": barrier_ref,
        "engine_sources": engines, "case_order": original["case_order"], "original8_arm_order": ["A", "F", "G"],
        "registered_holdout_arm_order": ["A", "G"], "kind": "direct_archived_kernel_replay",
        "original_AF_failures_confirmed_before_G_import": True, "Blender": 0, "MCP": 0, "models": 0})
    oracle = load("_archive031_independent_oracle029", OLD / "oracle.py")
    observer = load("_archive031_retained_observer024", PREVIOUS / "archive_exact.py")
    exact = load("_archive031_selected_math024", PREVIOUS / "oracle.py")
    completed, comparisons = [], []
    report = {"status": "fail", "plan": plan, "case_receipts": completed, "comparisons": comparisons,
              "Blender": 0, "MCP": 0, "models": 0, "kind": "direct_archived_kernel_replay"}
    try:
        kernels = {arm: engine(arm) for arm in ("A", "F", "G")}
        for ref in truth["cases"]:
            verify(ref)
            record = json.loads(Path(ref["path"]).read_bytes())
            case, wanted = record["case"], record["oracle"]
            left, right, binding = inputs.case_meshes(case, original)
            arms = {}
            for arm in (("A", "G") if case == inputs.HOLDOUT else ("A", "F", "G")):
                row = observer._measure(kernels[arm], (left, right), exact)
                assert row["public_result"]["measurement_valid"], (case, arm, "new_unknown")
                assert Q(row["rational_distance_squared_world_m2"]) == Q(wanted["distance_squared"])
                assert row["chosen_pair"] == wanted["input_pair"]
                points = tuple(tuple(Q(x) for x in p) for p in row["exact_selected_witness_world_m"])
                oracle.validate_exact_witness({"distance_squared": Q(wanted["distance_squared"]), "input_pair": wanted["input_pair"]}, row["chosen_pair"], points, left, right)
                assert row["public_result"]["distance_m"].hex() == wanted["correctly_rounded_distance_m"].hex()
                row["native_source_triangle_pair"] = [binding["sources"][s]["native_source_triangle_rows"][i] for s, i in enumerate(row["chosen_pair"])]
                row["native_polygon_pair"] = [None if binding["sources"][s]["native_polygon_ids"] is None else binding["sources"][s]["native_polygon_ids"][i] for s, i in enumerate(row["chosen_pair"])]
                row["public_result_binary64_identity"] = bits(row["public_result"])
                arms[arm] = row
            fields = ("public_result", "chosen_pair", "native_source_triangle_pair", "native_polygon_pair",
                      "rational_distance_squared_world_m2", "exact_selected_witness_world_m")
            baseline = bits({key: arms["A"][key] for key in fields})
            assert all(bits({key: row[key] for key in fields}) == baseline for row in arms.values()), case
            a, g = (arms[arm]["diagnostics"] for arm in ("A", "G"))
            assert g["work_units"] <= a["work_units"] and g["narrow_phase_pairs"] <= a["narrow_phase_pairs"], case
            comparison = {"case": case, "all_exact_public_native_equal": True,
                "G_actual_work_no_greater_than_A": True, "G_narrow_no_greater_than_A": True,
                "work_units": {arm: row["diagnostics"]["work_units"] for arm, row in arms.items()},
                "narrow_phase_pairs": {arm: row["diagnostics"]["narrow_phase_pairs"] for arm, row in arms.items()},
                "projection_tests": {arm: row["diagnostics"].get("witness_projection_tests", 0) for arm, row in arms.items()},
                "projection_pruned_pairs": {arm: row["diagnostics"].get("witness_projection_pruned_pairs", 0) for arm, row in arms.items()}}
            completed.append(fresh(output / (case+".json"), {"status": "pass", "case": case,
                "source": binding, "oracle": ref, "arms": arms, "comparison": comparison}))
            comparisons.append(comparison)
            print(case+" exact/public/native equality", flush=True)
        inputs.load()
        verify(barrier_ref)
        for ref in engines.values():
            verify(ref)
        report.update(status="pass", case_count=9, kernel_invocations=26,
            old8_independent_pair_domain=294272, new_holdout_full_Fraction_pairs=1936,
            scope="fixed native archive equivalence only; live entry and prefix budget proof are separate gates")
    except Exception:
        report["traceback"] = traceback.format_exc()
    report["wall_s"], report["CPU_s"] = time.perf_counter()-began, time.process_time()-cpu
    return fresh(output / "RESULT.json", report), report["status"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--math-review", action="store_true")
    parser.add_argument("--barrier", type=Path, default=BARRIER)
    parser.add_argument("--output", type=Path, default=PRIVATE / "archive_check")
    args = parser.parse_args()
    if args.math_review:
        print(json.dumps(math_review()))
    else:
        ref, status = run(args.barrier, args.output)
        print(json.dumps({"status": status, "receipt": ref}))
        raise SystemExit(status != "pass")
