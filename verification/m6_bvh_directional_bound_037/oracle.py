"""037 independent actual-array truth. No product, probe or Blender imports.

All files written by this module stay under the external batch /oracle root.
The 029 Fraction feature equations enumerate original rows in native order;
only a strict independent integer AABB lower proof may omit feature work.
D48 additionally replays every candidate's independent support/face bracket.
"""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction as Q
import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import struct
import sys
import time
import traceback
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = Path("D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND/oracle")
FRACTION_SOURCE = ROOT / "verification/m6_bvh_witness_projection_029/oracle.py"
FRACTION_SHA = "eb64ddf535747c05c3c26589b84a62f689a13de668cbdccfa2fe86e3c1b8a04d"
PRISM_SOURCE = ROOT / "verification/m6_post032_profile_036/private/inputs/frozen_oracle.py"
PRISM_SHA = "c2224f9e218589a7ab945510cc390f9ca5162220765e34036b4e6dd9461bc028"
REPLAY_SOURCE = ROOT / "verification/m6_post032_profile_036/immutable_oracle.py"
REPLAY_SHA = "2b6831cad6abb7e14733cf68d7fe7d87dcca1a0b270c7505ecbebf2434d03be3"
MANIFEST036 = ROOT / "verification/m6_post032_profile_036/INPUTS.json"
MANIFEST036_SHA = "c6dc40380bfe4d97959d7bd807c692065e54941d935741defe338a12777b5607"


def read(path):
    return json.loads(Path(path).read_bytes())


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def artifact(path):
    p = Path(path).resolve(strict=True)
    data = p.read_bytes()
    return {"path": str(p), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def checked(ref):
    actual = artifact(ref["path"])
    assert all(actual[k] == ref[k] for k in ("bytes", "sha256")), ref["path"]
    return Path(actual["path"])


def pin(path, expected):
    ref = artifact(path)
    assert ref["sha256"] == expected, str(path)
    return ref


def exact_json(value):
    if isinstance(value, Q):
        return str(value)
    if isinstance(value, dict):
        return {k: exact_json(v) for k, v in value.items() if k != "hulls"}
    if isinstance(value, (tuple, list)):
        return [exact_json(v) for v in value]
    return value


def save(path, value=None, raw=None):
    path = Path(path).resolve()
    assert path.is_relative_to(OUT.resolve()), "037_oracle_output_scope"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = raw if raw is not None else json.dumps(exact_json(value), ensure_ascii=False, indent=2, allow_nan=False).encode() + b"\n"
    with path.open("xb") as stream:
        stream.write(data)
    return artifact(path)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


def sources():
    refs = {"Fraction029": pin(FRACTION_SOURCE, FRACTION_SHA), "prism": pin(PRISM_SOURCE, PRISM_SHA),
            "replay036": pin(REPLAY_SOURCE, REPLAY_SHA), "input036": pin(MANIFEST036, MANIFEST036_SHA)}
    return refs, load_module("_037_independent_fraction029", FRACTION_SOURCE), load_module("_037_independent_prism", PRISM_SOURCE)


def packed(rows, fmt):
    return hashlib.sha256(b"".join(struct.pack(fmt, *row) for row in rows)).hexdigest()


def normalize(snapshot_path):
    """Read complete native snapshot. World arrays are already metres, never refit."""
    raw = read(snapshot_path)
    meta = raw.get("source", raw)
    scale = meta.get("scale_length", raw.get("unit_scale_m", raw.get("scale")))
    assert scale == 1., "037_frozen_unit_scale"
    assert meta.get("frame", raw.get("frame", 1)) == 1
    assert meta.get("subframe", raw.get("subframe", 0.)) == 0.
    rows = []
    for obj in raw["objects"]:
        if obj.get("type", "MESH") != "MESH":
            continue
        ev = obj.get("evaluated")
        world = ev["vertices_world_m"] if ev else obj["vertices_world"]
        local = ev["vertices"] if ev else obj["vertices_local"]
        faces = ev["triangles"] if ev else obj["triangles"]
        matrix = obj["matrix_world"]
        assert len(world) == len(local) > 0 and len(faces) > 0
        assert all(len(p) == 3 and all(type(v) in (int, float) and math.isfinite(v) for v in p) for p in world+local)
        assert all(len(f) == 3 and all(type(v) is int and 0 <= v < len(world) for v in f) for f in faces)
        # This exact operation order matches native snapshots and the actual
        # product's local-to-world input construction, not an ideal rotation.
        projected = [[sum(matrix[r][k]*p[k] for k in range(3))+matrix[r][3] for r in range(3)] for p in local]
        assert packed(projected, "<3d") == packed(world, "<3d"), "actual_forward_world_map"
        native = obj.get("native")
        if native is not None:
            assert native["triangles"] == faces, "native_evaluated_triangle_rows_not_one_to_one"
            assert packed(native["vertices"], "<3d") == packed(local, "<3d"), "native_evaluated_vertices_changed"
        polygon_ids = ev.get("triangle_polygons") if ev else None
        if polygon_ids is not None:
            assert len(polygon_ids) == len(faces)
        rows.append({"name": obj["name"], "object_id": obj.get("object_id"),
            "instance_id": obj.get("instance_id"), "logical_id": obj.get("logical_id"),
            "vertices_world": world, "vertices_local": local, "triangles": faces, "matrix_world": matrix,
            "native_polygon_ids": polygon_ids, "native_triangle_rows": list(range(len(faces))),
            "world_f64_le_sha256": packed(world, "<3d"), "local_f64_le_sha256": packed(local, "<3d"),
            "triangles_i64_le_sha256": packed(faces, "<3q"), "matrix_f64_le_sha256": packed(matrix, "<4d")})
    assert len({r["name"] for r in rows}) == len(rows), "unique_native_names"
    return raw, rows


def mesh(row):
    return SimpleNamespace(vertices=row["vertices_world"], faces=row["triangles"])


def source_receipt(snapshot_path, rows, receipt_paths):
    return {"actual_native_snapshot": artifact(snapshot_path),
        "save_reopen_receipts": [artifact(p) for p in receipt_paths],
        "objects": [{k: r[k] for k in ("name", "object_id", "instance_id", "logical_id", "world_f64_le_sha256",
                    "local_f64_le_sha256", "triangles_i64_le_sha256", "matrix_f64_le_sha256", "native_triangle_rows", "native_polygon_ids")}
                    for r in rows],
        "native_order": [r["name"] for r in rows], "world_units": "m", "source_triangle_order_changed": False}


def pair_truth(left, right, solver):
    value = solver.exhaustive(mesh(left), mesh(right), use_bounds=True)
    solver.validate_exact_witness(value, value["input_pair"], value["one_independent_witness"], mesh(left), mesh(right))
    value["canonical_native_triangle_rows"] = list(value["input_pair"])
    value["canonical_native_polygon_ids"] = [r["native_polygon_ids"][i] if r["native_polygon_ids"] is not None else None
                                             for r, i in zip((left, right), value["input_pair"])]
    value["correctly_rounded_distance_m"] = solver.nearest_float_sqrt(value["distance_squared"])
    value["point_pair_binary64"] = [[float(v) for v in p] for p in value["one_independent_witness"]]
    value["point_pair_binary64_hex"] = [[float(v).hex() for v in p] for p in value["one_independent_witness"]]
    value["canonical_policy"] = "earliest original native (left_row,right_row) at global exact minimum; independent point representative is lexicographic exact feature representative on that row pair"
    value["point_representative_limit"] = "other exact minimizing points on the canonical pair remain geometrically valid; product feature-tie representative equality must additionally be checked against frozen A"
    return value


def _begin(snapshot_path, case_id, kind, receipt_paths):
    assert case_id and all(c.isalnum() or c in "_-" for c in case_id), "safe_case_id"
    folder = OUT / case_id
    folder.mkdir(parents=True, exist_ok=False)
    refs, solver, prism = sources()
    raw, rows = normalize(snapshot_path)
    binding = source_receipt(snapshot_path, rows, receipt_paths)
    source = save(folder / "SOURCE.json", binding)
    plan = save(folder / "PLAN.json", {"schema": "m6-037-independent-oracle-plan-v1", "case": case_id, "kind": kind,
        "source": source, "oracle_sources": refs, "orchestrator_source": artifact(__file__),
        "native_snapshot_sha256": binding["actual_native_snapshot"]["sha256"],
        "bounds": "complete original ordered enumeration, independently proved integer AABB strict lower only; equality never omitted",
        "product_answer_seeded": False, "candidate_probe_imported": False, "new_Blender_runs": 0})
    return folder, refs, solver, prism, raw, rows, source, plan


def run_assembly(snapshot_path, case_id, receipt_paths=()):
    start, cpu = time.perf_counter(), time.process_time()
    folder, refs, solver, prism, raw, rows, source, plan = _begin(snapshot_path, case_id, "actual_rotated_assembly_Fraction", receipt_paths)
    try:
        table = {r["name"]: r for r in rows}
        assert len(table) == 24 and "Obj_014" in table and "Obj_003" in table
        result = pair_truth(table["Obj_014"], table["Obj_003"], solver)
        assert result["full_pair_count"] == 3584, "frozen_128_by_28_native_domain"
        return save(folder / "RESULT.json", {"schema": "m6-037-independent-assembly-truth-v1", "status": "pass",
            "case": case_id, "plan": plan, "source": source, "pair": ["Obj_014", "Obj_003"], "oracle": result,
            "wall_s": time.perf_counter()-start, "CPU_s": time.process_time()-cpu,
            "new_Blender_runs": 0, "candidate_calls": 0, "production_geometry_calls": 0})
    except Exception as error:
        save(folder / "FAILURE.json", {"status": "fail", "plan": plan, "error": repr(error),
            "traceback": traceback.format_exc(), "wall_s": time.perf_counter()-start})
        raise


def run_d48(snapshot_path, case_id, receipt_paths=(), baseline_path=None, edit_name=None, selection_receipt=None):
    start, cpu = time.perf_counter(), time.process_time()
    folder, refs, solver, prism, raw, rows, source, plan = _begin(snapshot_path, case_id, "actual_D48_all_candidates", receipt_paths)
    try:
        bound = read(checked(pin(MANIFEST036, MANIFEST036_SHA)))
        original = read(checked(bound["cases"]["D48"]["snapshot"]))
        names = {r["name"]: r for r in rows}
        original_names = {r["name"]: r for r in original["objects"]}
        assert set(names) == set(original_names) and len(names) == 48
        if edit_name is None:
            for name, row in names.items():
                prior = original_names[name]
                assert row["triangles"] == prior["triangles"] and row["matrix_world"] == prior["matrix_world"]
                assert row["world_f64_le_sha256"] == packed(prior["vertices_world"], "<3d")
                assert row["local_f64_le_sha256"] == packed(prior["vertices_local"], "<3d")
            edit_proof = None
        else:
            assert baseline_path is not None and selection_receipt is not None, "edit_needs_actual_baseline_and_frozen_selection"
            before_raw, before_rows = normalize(baseline_path)
            before = {r["name"]: r for r in before_rows}
            assert set(before) == set(names) and edit_name in names and edit_name != "Target"
            changed = []
            for name, row in names.items():
                old = before[name]
                assert row["triangles"] == old["triangles"] and row["local_f64_le_sha256"] == old["local_f64_le_sha256"]
                if row["world_f64_le_sha256"] != old["world_f64_le_sha256"] or row["matrix_f64_le_sha256"] != old["matrix_f64_le_sha256"]:
                    changed.append(name)
            assert changed == [edit_name], "only_designated_candidate_changes"
            matrix, old_matrix = names[edit_name]["matrix_world"], before[edit_name]["matrix_world"]
            for r in range(4):
                for c in range(4):
                    assert Q(matrix[r][c])-Q(old_matrix[r][c]) == (Q(1, 1024) if (r, c) == (2, 3) else 0)
            edit_proof = {"baseline": artifact(baseline_path), "selection_receipt": artifact(selection_receipt),
                          "changed_names": changed, "world_translation_exact_m": ["0", "0", "1/1024"]}
        normalized = []
        for row in rows:
            normalized.append({"name": row["name"], "logical_id": original_names[row["name"]]["logical_id"],
                "vertices_local": row["vertices_local"], "vertices_world": row["vertices_world"],
                "matrix_world": row["matrix_world"], "triangles": row["triangles"]})
        table = {r["logical_id"]: prism.mesh(r) for r in normalized}
        independent = read(checked(bound["historical_oracle"]))
        old_pairs = {p["candidate"]: p for r in independent["snapshots"] if r["id"] == "D48" for p in r["pairs"]}
        target = table[original["target_id"]]
        pairs, reused = [], 0
        replay = load_module("_037_replay036", checked(refs["replay036"]))
        for row in normalized:
            candidate = table[row["logical_id"]]
            if candidate["id"] == target["id"]:
                continue
            previous = old_pairs[candidate["id"]]
            if previous["left_geometry_sha256"] == target["geometry_sha256"] and previous["right_geometry_sha256"] == candidate["geometry_sha256"]:
                cert = deepcopy(previous)
                reused += 1
            else:
                cert = prism.pair_certificate(target, candidate, 1e-6)
            replay.replay_pair(target, candidate, cert)
            for label, obj in (("target", target), ("candidate", candidate)):
                qualifier = prism.prism_qualification(obj["local"], obj["faces"], obj["world"], obj["matrix"])
                assert qualifier == cert["solid_qualification"][label] and qualifier["qualified"]
            assert cert["relation_qualified"] and cert["solid_relation"] == "separated"
            pairs.append(cert)
        assert len(pairs) == 47
        best = min(pairs, key=lambda p: p["distance_upper_m"])
        possible = [p["candidate"] for p in pairs if p["distance_lower_m"] <= best["distance_upper_m"]]
        assert possible == [best["candidate"]], "strict_unique_global_candidate"
        winner = next(r["name"] for r in normalized if r["logical_id"] == best["candidate"])
        exact = pair_truth(names["Target"], names[winner], solver)
        assert Q(best["distance_lower_m"])**2 <= exact["distance_squared"] <= Q(best["distance_upper_m"])**2
        return save(folder / "RESULT.json", {"schema": "m6-037-independent-D48-truth-v1", "status": "pass",
            "case": case_id, "plan": plan, "source": source, "edit_proof": edit_proof,
            "candidate_count": 47, "candidate_intervals": pairs, "reused_immutable_pair_certificates": reused,
            "new_pair_certificates": 47-reused, "strict_unique_global_winner": winner,
            "winner_fraction_oracle": exact, "scope": "all 47 candidates enclosed and separated; complete exact native-row winner enumeration",
            "wall_s": time.perf_counter()-start, "CPU_s": time.process_time()-cpu,
            "new_Blender_runs": 0, "candidate_calls": 0, "production_geometry_calls": 0})
    except Exception as error:
        save(folder / "FAILURE.json", {"status": "fail", "plan": plan, "error": repr(error),
            "traceback": traceback.format_exc(), "wall_s": time.perf_counter()-start})
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("D48", "assembly"))
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--case", required=True)
    parser.add_argument("--receipt", action="append", type=Path, default=[])
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--edit-name")
    parser.add_argument("--selection-receipt", type=Path)
    args = parser.parse_args()
    if args.kind == "assembly":
        result = run_assembly(args.snapshot, args.case, args.receipt)
    else:
        result = run_d48(args.snapshot, args.case, args.receipt, args.baseline, args.edit_name, args.selection_receipt)
    print(json.dumps(result, ensure_ascii=False))
