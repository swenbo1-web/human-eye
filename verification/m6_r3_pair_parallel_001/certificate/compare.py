"""Isolated serial M3/045 B3 proof comparator over an actual F049 pair feed.

This is a research adapter, not an installation or a replacement reducer.  It
uses the exact frozen 045 helper and the frozen F049 ordinary single-pair
function.  Unmeasured excluded pairs never receive fabricated distance fields.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import time
import traceback
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import exact_certificate as exact

RAW = Path("D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001")
M3 = RAW / "m3_fixed_source/human_eye_plugin/surface_batch_preproof.py"
M3_SHA = "74b13309e652f1aa77a50cb54da869bd46e8c13960cf7308716214668c1bfe66"
FINAL = Path("D:/HumanEye/runs/M6-049-R3-FINAL-REPLACEMENT/candidate/.human-eye/releases/9.7.2+k049final")
F_SOURCE = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"


def serial(value):
    if isinstance(value, Fraction):
        return {"rational": str(value)}
    if type(value).__module__.startswith("numpy"):
        return value.tolist() if hasattr(value, "tolist") else value.item()
    if isinstance(value, dict):
        return {str(k): serial(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [serial(v) for v in value]
    return value


def canonical(value):
    return json.dumps(serial(value), sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def artifact(path):
    path = Path(path).resolve()
    data = path.read_bytes()
    return dict(path=str(path), bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def save(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as out:
        json.dump(serial(value), out, ensure_ascii=False, allow_nan=False, indent=2)
        out.write("\n")
    return artifact(path)


def import_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def read_bundle(path):
    import numpy as np
    path = Path(path).resolve()
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc["schema"] != "m6-r3-pair-parallel-actual-solver-feed-v1" or doc["errors"]:
        raise ValueError("only a closed actual diagnostic feed without adapter errors is accepted")
    arrays_path = Path(doc["arrays"]["path"])
    if artifact(arrays_path) != doc["arrays"]:
        raise ValueError("array archive identity mismatch")
    if doc["identity"]["source_sha256"] != F_SOURCE:
        # The diagnostic release legitimately changes source identities.  Its
        # build manifest is an external pin; do not substitute the production ID.
        diagnostic = bool(doc.get("diagnostic_only"))
        if not diagnostic:
            raise ValueError("unexpected source identity")
    nearest = [s for s in doc["stages"] if s["function"] == "surface_nearest_result"]
    if not nearest:
        raise ValueError("no original nearest reducer interval in this feed")
    span = nearest[0]
    tasks = [t for t in doc["tasks"] if span["start_ns"] <= t["start_ns"] and t["end_ns"] <= span["end_ns"]]
    if not tasks:
        raise ValueError("no actual pair call belongs to the first nearest query")
    archive = np.load(arrays_path, allow_pickle=False)
    meshes = {}
    for task in tasks:
        for side in ("left", "right"):
            item = task[side]
            key = item["array_key"]
            if key in meshes:
                continue
            vertices = archive[key + "_vertices"].copy()
            faces = archive[key + "_faces"].copy()
            identity = exact.mesh_identity(vertices, faces)
            if any(identity[k] != item[k] for k in ("vertices_f64_sha256", "faces_i64_sha256")):
                raise ValueError("native-order array hash mismatch")
            vertices.flags.writeable = False
            faces.flags.writeable = False
            meshes[key] = SimpleNamespace(vertices=vertices, faces=faces,
                                          object_id=item["object_id"], name=item["name"])
    archive.close()
    return doc, tasks, meshes, span


def prepare_entry(mesh, m3):
    # Capture adapter only.  Original 045 full batch implementation is not
    # installed in F049; we reuse its exact, pinned root-proof functions.
    ids = sorted({int(x) for f in mesh.faces for x in f})
    if not ids or ids[0] < 0 or ids[-1] >= len(mesh.vertices):
        raise ValueError("invalid referenced native domain")
    compact = tuple(tuple(float(x) for x in mesh.vertices[i]) for i in ids)
    if any(not math.isfinite(x) for p in compact for x in p):
        raise ValueError("nonfinite referenced source")
    exponents = [m3._float_dyadic_exp(x) for p in compact for x in p if x != 0]
    lo, hi = (min(exponents), max(exponents)) if exponents else (None, None)
    eligible = lo is None or (hi-lo <= m3.MAX_PREPROOF_EXP_SPAN and lo >= m3.MIN_PREPROOF_EXP and hi <= m3.MAX_PREPROOF_EXP)
    identity = exact.mesh_identity(mesh.vertices, mesh.faces)
    return dict(mesh=SimpleNamespace(vertices=compact), min_exp=lo,
                referenced_bounds=(tuple(min(p[c] for p in compact) for c in range(3)),
                                   tuple(max(p[c] for p in compact) for c in range(3))),
                preproof_eligible=eligible, source_sha256=hashlib.sha256(canonical(identity)).hexdigest(),
                referenced_vertex_rows=ids, source_identity=identity)


def function_result_signature(value):
    return {k: v for k, v in value.items() if k != "work"}


def load_f():
    boot = import_file("_m6_certificate_verified_boot", FINAL / "admin/target_runtime_entry.py")
    proof = boot.validate_binding(expected_python=sys.executable)
    sys.path.insert(0, proof["module_root"])
    identity, _ = boot.verify_imported_runtime(proof)
    if identity["source_sha256"] != F_SOURCE:
        raise ValueError("F049 runtime identity mismatch")
    import human_eye_plugin.surface_proximity as sp
    return sp, boot, proof, identity


def run_arm(tasks, meshes, sp, m3, *, mode, seconds):
    rows, checkpoints = [], {}
    started = time.perf_counter_ns()
    deadline = started + int(seconds * 1e9)

    def checkpoint(stage):
        checkpoints[stage] = checkpoints.get(stage, 0) + 1
        if time.perf_counter_ns() >= deadline:
            raise TimeoutError("offline same-absolute-window checkpoint: " + stage)

    preparation = time.perf_counter_ns()
    entries = {key: prepare_entry(mesh, m3) for key, mesh in meshes.items()} if mode == "B3" else {}
    preparation_ns = time.perf_counter_ns() - preparation
    shared_cache = {"__sealed_query_meshes__": True}
    memo, incumbent, upper_key, axis, epoch, axis_source = {}, None, None, None, 0, None
    error = None
    try:
        for task in tasks:
            item_start = time.perf_counter_ns()
            left, right = meshes[task["left"]["array_key"]], meshes[task["right"]["array_key"]]
            row = dict(task_id=task["task_id"], ordinal=task["ordinal"],
                       left=task["left"], right=task["right"], start_ns=item_start,
                       proof_stages=[], expected_path=task["expected_result"]["work"].get("solver_path"))
            rows.append(row)
            proof = None
            if mode == "B3" and upper_key is not None:
                a, b = entries[task["left"]["array_key"]], entries[task["right"]["array_key"]]
                before = time.perf_counter_ns()
                trial = m3.check_pretree_root_aabb_exclusion(a, b, upper_key, checkpoint)
                row["proof_stages"].append(dict(kind="aabb", wall_ns=time.perf_counter_ns()-before, result=trial))
                if trial["excluded"]:
                    proof = trial
                elif axis is not None:
                    before = time.perf_counter_ns()
                    trial = m3.check_pretree_root_axis_exclusion(a, b, axis, upper_key, checkpoint,
                        target_memo=memo, axis_epoch=epoch, axis_source_peer_id=axis_source)
                    row["proof_stages"].append(dict(kind="axis", wall_ns=time.perf_counter_ns()-before, result=trial))
                    if trial["excluded"]:
                        proof = trial
            if proof is not None:
                row.update(disposition="strict_champion_exclusion", proof=proof,
                           incumbent_task_id=incumbent["task_id"], measured_result=None,
                           end_ns=time.perf_counter_ns())
                continue
            descriptors = task["original_options_descriptor"]
            unsupported = set(descriptors) - {"diagnostics", "retain_exact_rank", "retain_witness_triangles", "_mesh_cache", "_projection_mode"}
            if unsupported:
                raise ValueError("unsupported actual prepared options: " + repr(sorted(unsupported)))
            options = dict(task["options"])
            options.pop("diagnostics", None)
            if "_mesh_cache" in descriptors:
                options["_mesh_cache"] = shared_cache
            diagnostics = {}
            solve_start = time.perf_counter_ns()
            result = sp.measure_surface_proximity(left, right, checkpoint, diagnostics=diagnostics, **options)
            solve_end = time.perf_counter_ns()
            if canonical(function_result_signature(result)) != canonical(function_result_signature(task["expected_result"])):
                raise ValueError("ordinary F result differs from the exact original feed: " + task["task_id"])
            row.update(disposition="measured", measured_result=result, solver_start_ns=solve_start,
                       solver_end_ns=solve_end, solver_wall_ns=solve_end-solve_start,
                       semantic_equals_actual_feed=True, work_equals_actual_feed=canonical(result["work"]) == canonical(task["expected_result"]["work"]))
            if result.get("measurement_valid") and result.get("_exact_distance_sq") is not None:
                current = exact.key_fraction(result["_exact_distance_sq"])
                if upper_key is None or current < exact.key_fraction(upper_key):
                    # The archived exact witness is made available ONLY after
                    # this same ordinary F call has returned an identical fact.
                    cert = exact.certify_upper(task, left.vertices, left.faces, right.vertices, right.faces)
                    incumbent, upper_key = cert, list(result["_exact_distance_sq"])
                    axis = exact.primitive_axis(cert["points"])
                    epoch += 1
                    axis_source = right.object_id
                    row["new_incumbent"] = {k:v for k,v in cert.items() if k not in {"points", "upper"}}
                    row["exact_incumbent_axis"] = axis
            row["end_ns"] = time.perf_counter_ns()
    except BaseException:
        error = traceback.format_exc()
    end = time.perf_counter_ns()
    return dict(mode=mode, rows=rows, error=error, started_ns=started, end_ns=end,
                total_wall_ns=end-started, preparation_ns=preparation_ns, checkpoints=checkpoints,
                exact_best_key=upper_key, measured_pairs=sum(r.get("disposition")=="measured" for r in rows),
                excluded_pairs=sum(r.get("disposition")=="strict_champion_exclusion" for r in rows),
                solver_wall_ns=sum(r.get("solver_wall_ns", 0) for r in rows),
                proof_wall_ns=sum(s["wall_ns"] for r in rows for s in r["proof_stages"]),
                budget_scope="original F per-pair Work constants; one new offline 30s absolute callback, not the original live admission callback",
                preproof_work_scope="original045 separate proof counters; not debited from original F Work/credit",
                residual_cost_scope="actual ordinary F calls, with fresh query-local shared mesh cache")


def audit_arm(arm, tasks, meshes):
    by_id = {t["task_id"]: t for t in tasks}
    incumbents, proofs = {}, []
    for row in arm["rows"]:
        task = by_id[row["task_id"]]
        a, b = meshes[task["left"]["array_key"]], meshes[task["right"]["array_key"]]
        if row.get("new_incumbent"):
            incumbents[row["task_id"]] = exact.certify_upper(task, a.vertices, a.faces, b.vertices, b.faces)
        if row.get("proof"):
            proofs.append(exact.audit_exclusion(task, (a.vertices, a.faces), (b.vertices, b.faces),
                                               row["proof"], incumbents[row["incumbent_task_id"]]))
    expected = [exact.key_fraction(t["expected_result"]["_exact_distance_sq"]) for t in tasks]
    expected_best = min(expected)
    wanted_ids = [t["right"]["object_id"] for t, value in zip(tasks, expected, strict=True) if value == expected_best]
    actual_ids = [r["right"]["object_id"] for r in arm["rows"] if r.get("measured_result", {}) is not None
                  and r.get("measured_result", {}).get("measurement_valid")
                  and exact.key_fraction(r["measured_result"]["_exact_distance_sq"]) == expected_best]
    champion_equal = arm["error"] is None and exact.key_fraction(arm["exact_best_key"]) == expected_best and sorted(actual_ids) == sorted(wanted_ids)
    return dict(passed=champion_equal and all(x["valid"] for x in proofs), proofs=proofs,
                exact_champion_equal=champion_equal, nearest_ids=actual_ids, expected_nearest_ids=wanted_ids,
                full_pair_coverage_equal=arm["excluded_pairs"] == 0,
                distance_valid_original=len(tasks), distance_valid_research=arm["measured_pairs"],
                strict_same_coverage_necessary_pairs=len(tasks),
                missing_pair_distances=[r["right"]["object_id"] for r in arm["rows"] if r.get("proof")],
                production_comparable=False,
                reasons=["Research adapter is not a production reducer/admission path.",
                         "New proof work is separately measured, not settled against F's original Work/credit."]
                        + (["Champion exclusion cannot replace retained per-pair facts/coverage."] if arm["excluded_pairs"] else []))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--run", action="store_true", help="actual offline solves; requires an exclusive coordinated window")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    result = dict(schema="m6-pair-parallel-isolated-045-certificate-v1", status="started",
                  feed=artifact(args.bundle), controller=artifact(__file__), independent_verifier=artifact(HERE/"exact_certificate.py"),
                  m3_source=artifact(M3), m3_commit="4e67b42ff5833451c846a15abd4bd8488e8df019")
    save(args.output/"INTENT.json", result)
    try:
        if result["m3_source"]["sha256"] != M3_SHA:
            raise ValueError("frozen M3 helper changed")
        doc, tasks, meshes, span = read_bundle(args.bundle)
        result.update(task_count=len(tasks), original_nearest_reducer=span,
                      original_actual_pair_order=[dict(task_id=t["task_id"],left=t["left"],right=t["right"]) for t in tasks],
                      capture_identity=doc["identity"], only_first_original_nearest=True)
        if not args.run:
            result["status"] = "prepared_no_solve"
        else:
            m3 = import_file("_m6_exact_frozen_045", M3)
            sp, boot, proof, identity = load_f()
            result["ordinary_F_identity"] = identity
            arms = {}
            for mode in ("FULL_REFERENCE", "B3"):
                arms[mode] = run_arm(tasks, meshes, sp, m3, mode=mode, seconds=30)
                arms[mode]["audit"] = audit_arm(arms[mode], tasks, meshes)
                save(args.output/(mode+".json"), arms[mode])
            boot.verify_imported_runtime(proof)
            result.update(status="pass" if all(a["error"] is None and a["audit"]["passed"] for a in arms.values()) else "fail",
                          arms={k:{x:v for x,v in a.items() if x not in {"rows","checkpoints"}} for k,a in arms.items()},
                          formal_performance_claim=False, raw_arm_files=[artifact(args.output/(k+".json")) for k in arms],
                          no_champion_equals_all_distances=True,
                          strict_same_coverage_serial="ordinary F049 all retained calls remain required; B3 is champion-only research")
    except BaseException:
        result.update(status="fail", error=traceback.format_exc())
    save(args.output/"RESULT.json", result)
    print(json.dumps({k:result[k] for k in ("status", "task_count") if k in result}, ensure_ascii=False))
    return 0 if result["status"] in {"pass","prepared_no_solve"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
