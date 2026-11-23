"""031 frozen nine-case native inputs and independent holdout Fraction truth.

No candidate geometry kernel, Blender, MCP, or model creation is used here.
The new holdout is the contract's sealed N02 -> N05, never a selected candidate.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction as Q
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import time
import traceback
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = HERE.parent / "m6_bvh_witness_projection_029"
PRIVATE = HERE / "private/inputs"
DEFAULT = HERE / "inputs.json"
CONTRACT = "e1c115a8eae6a6d5ad6742c7e498bb9bc49f6c17"
HISTORY = "3ccea33b8ed50d50dceab8729c4aef1530827b1e"
ASSET = Path("D:/he_m3_whole_object_rounded_witness_consumption_001/slots/B1")
PINS = {
    "blend": (ASSET / "native/input.blend", "91129d2e82749162bd0c9f4b232be10bd74d422be53c73e248325c0894b14a85"),
    "raw_snapshot": (ASSET / "initial_capture/TERMINAL_SOURCE.json", "8d96047cdd0a542dd81939827a6cfc6dd855e8ae4e7f2841589a3d8bd2792ca6"),
}
SCENE = "m3_rotated_holdout"
HOLDOUT = "m3_rotated_n02_n05"
OLD_INPUT_SHA = "593aed0a795d4ebe7a89ce42bae4560fdda24c7f04f1757eb11369d454f5da4d"
OLD_ORACLE_SHA = "c810fa06b6a07642a079a48a52ba68dfcea04564d119b70e7e1eb8c1d0196da8"
M4_SQUARED = Q(712465322006677547697286704489, 909856526336129705155387084242944)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("utf8")


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def verify_ref(ref):
    now = artifact(ref["path"])
    if any(now[key] != ref[key] for key in ("bytes", "sha256")):
        raise ValueError("bound_source_changed:" + ref["path"])


def fresh(path, doc=None, raw=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if raw is None:
        raw = json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=2).encode("utf8") + b"\n"
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("refuse_to_replace_frozen_bytes:" + str(path))
        return artifact(path)
    with path.open("xb") as stream:
        stream.write(raw)
    return artifact(path)


def module(name, path):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        value = importlib.util.module_from_spec(spec)
        sys.modules[name] = value
        spec.loader.exec_module(value)
    return sys.modules[name]


def old_inputs():
    return module("_frozen031_inputs029", OLD / "inputs.py")


def scene_objects(scene):
    if scene["id"] != SCENE:
        return old_inputs().scene_objects(scene)
    doc = json.loads(Path(scene["snapshot"]["path"]).read_bytes())
    return [{key: row[key] for key in ("name", "object_id", "vertices_local", "vertices_world",
                                      "matrix_world", "triangles", "native_polygon_ids", "coordinate_provenance")}
            for row in doc["objects"]]


def case_meshes(case_id, manifest=None):
    doc = manifest if isinstance(manifest, dict) else load(manifest)
    case = next(case for case in doc["cases"] if case["id"] == case_id)
    scene = next(scene for scene in doc["scenes"] if scene["id"] == case["scene_id"])
    objects = {row["name"]: row for row in scene_objects(scene)}
    meshes, sources = [], []
    for side, name in enumerate(case["pair"]):
        obj = objects[name]
        rows = (case["selected_source_triangle_indices"] if side == 0 and
                "selected_source_triangle_indices" in case else list(range(len(obj["triangles"]))))
        mesh = SimpleNamespace(vertices=obj["vertices_world"], faces=[obj["triangles"][i] for i in rows])
        meshes.append(mesh)
        sources.append({"name": name, "object_id": obj["object_id"], "native_source_triangle_rows": rows,
            "native_polygon_ids": None if obj["native_polygon_ids"] is None else [obj["native_polygon_ids"][i] for i in rows],
            "source_vertex_indices": list(range(len(mesh.vertices))), "coordinate_provenance": obj["coordinate_provenance"],
            "geometry": old_inputs()._mesh_ref(mesh.vertices, mesh.faces), "snapshot": scene["snapshot"], "blend": scene["blend"]})
    assert len(meshes[0].faces)*len(meshes[1].faces) == case["input_triangle_pair_count"]
    return *meshes, {"case": case, "scene_id": scene["id"], "sources": sources}


def freeze():
    began, cpu = time.perf_counter(), time.process_time()
    if DEFAULT.exists():
        return artifact(DEFAULT)
    original = old_inputs().load()
    old_manifest = artifact(OLD / "private/inputs/INPUTS.json")
    old_oracle = artifact(OLD / "private/oracle/RESULT.json")
    assert old_manifest["sha256"] == OLD_INPUT_SHA and old_oracle["sha256"] == OLD_ORACLE_SHA
    refs = {}
    for role, (path, expected) in PINS.items():
        ref = artifact(path)
        assert ref["sha256"] == expected
        refs["original_"+role] = ref
        refs[role] = fresh(PRIVATE / ("N02_N05.blend" if role == "blend" else "TERMINAL_SOURCE.json"), raw=path.read_bytes())
    raw = json.loads(Path(refs["raw_snapshot"]["path"]).read_bytes())
    assert len(raw["objects"]) == 28
    assert raw["source"]["asset_sha256"] == PINS["blend"][1]
    assert raw["source"]["frame"] == 1 and raw["source"]["subframe"] == 0.0 and raw["source"]["scale_length"] == 1.0
    rows, compat = [], []
    for source in sorted(raw["objects"], key=lambda row: row["name"]):
        evaluated, matrix = source["evaluated"], source["matrix_world"]
        local, world, triangles = evaluated["vertices"], evaluated["vertices_world_m"], evaluated["triangles"]
        calculated = [[(sum(matrix[a][c]*p[c] for c in range(3))+matrix[a][3])*raw["source"]["scale_length"]
                       for a in range(3)] for p in local]
        actual_bits = b"".join(struct.pack("<3d", *p) for p in world)
        qa_bits = b"".join(struct.pack("<3d", *p) for p in calculated)
        assert actual_bits == qa_bits, (source["name"], "old_QA_world_arithmetic_incompatible")
        stable_id = "blender:" + hashlib.sha256(canonical(["", source["name"]])).hexdigest()
        assert stable_id == source["object_id"]
        assert len(triangles) == len(evaluated["triangle_polygons"])
        assert all(set(face) <= set(evaluated["polygons"][p]) for face, p in zip(triangles, evaluated["triangle_polygons"]))
        if source["name"] in ("N02", "N05"):
            assert source["native"] == evaluated and len(triangles) == 44 and len(local) == 24
        compat.append({"name": source["name"], "vertices": len(local), "triangles": len(triangles),
                       "QA_world_binary64_equals_sealed_world": True, "object_id_verified": True})
        rows.append({"name": source["name"], "name_full": source["name"], "library_path": "", "logical_id": None,
            "object_id": stable_id, "vertices_local": local, "vertices_world": world, "matrix_world": matrix,
            "triangles": triangles, "native_polygon_ids": evaluated["triangle_polygons"],
            "source_polygon_count": evaluated["polygon_count"], "polygons": evaluated["polygons"],
            "coordinate_provenance": "sealed_actual_world_binary64_from_registered_rotated_holdout_capture"})
    snapshot = fresh(PRIVATE / "NATIVE_SNAPSHOT.json", {"schema": "spatial-task-qualification-actual-evaluated-v1",
        "unit": "m", "coordinate_frame": "world", "frame": 1, "subframe": 0.0, "scale_length": 1.0,
        "objects": rows, "normalization": "field adaptation only; original evaluated world/local/face order unchanged",
        "sealed_native_source": refs["raw_snapshot"], "original_object_order": [o["name"] for o in raw["objects"]],
        "original_source_face_offsets": raw["source_face_offsets"]})
    historical = subprocess.check_output(["git", "show", HISTORY+":verification/m3_whole_object_rounded_witness_consumption_001/fixture/TRUTH.json"], cwd=ROOT)
    history_ref = fresh(PRIVATE / "HISTORICAL_TRUTH.json", raw=historical)
    h = json.loads(historical)["facts"]["N05"]
    assert h["registered_source_triangle_indices"] == [22, 5] and h["ordered_objects"] == ["N02", "N05"]
    contract = fresh(PRIVATE / "CONTRACT.md", raw=subprocess.check_output(["git", "show", CONTRACT+":docs/M6_BVH_WORK_CREDIT_031_TASK.md"], cwd=ROOT))
    doc = deepcopy(original)
    doc.update(schema="m6-bvh-work-credit-inputs-v1", cycle_id="M6-BVH-WORK-CREDIT-031", contract=contract,
        inputs_source=artifact(__file__), original029_manifest=old_manifest, original029_inputs_source=artifact(OLD / "inputs.py"),
        original029_oracle_result=old_oracle, independent_oracle_source=artifact(OLD / "oracle.py"),
        rotated_sources=refs, historical_reference=history_ref, historical_reference_git=HISTORY,
        qa_export_compatibility={"source": artifact(HERE.parent / "m6_bvh_projection_yield_030/private/support/qa_snapshot.py"),
            "status": "pass", "all_28_objects": compat, "scope": "offline source arithmetic/schema compatibility; actual Blender reopen still required"},
        previous_warm_primary_cases=original["warm_primary_cases"],
        warm_primary_cases=["m3_peer", "m3_untuned", "assembly_holdout", "m4_independent_heavy", HOLDOUT],
        new_holdout_case=HOLDOUT,
        work={"wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu},
        gate="all_sources_and_exact_native_domains_frozen_before_independent_holdout_oracle_and_any_G",
        Blender=0, candidate_solver_calls=0)
    previous_attempt = PRIVATE / "attempt001_INPUTS.json"
    if previous_attempt.exists():
        doc["preserved_pre_G_binding_assertion_failure"] = {
            "input_manifest": artifact(previous_attempt), "source_archive": artifact(PRIVATE / "attempt001_inputs.py"),
            "failure": artifact(HERE / "private/oracle/FAILURE.json"),
            "reason": "historical exact squared truth agrees; its old published approximate distance is one ULP below independently correctly rounded sqrt; overstrict legacy float equality assertion removed before any G",
            "original_source_path_now_revised": str(Path(__file__).resolve()),
            "geometry_and_canonical_truth_unchanged": True}
    doc["scenes"].append({"id": SCENE, "blend": refs["blend"], "snapshot": snapshot, "unit": "m",
        "coordinate_frame": "world", "frame": 1, "subframe": 0.0, "scale_length": 1.0,
        "raw_snapshot": refs["raw_snapshot"], "provenance": "contract_registered_B1_owned_actual_evaluated_rotated_whole_objects"})
    doc["cases"].append({"id": HOLDOUT, "scene_id": SCENE, "pair": ["N02", "N05"],
        "role": "registered_cross_asset_holdout_not_selected_with_G", "input_triangle_pair_count": 44*44,
        "query": {"mode": "task", "objects": [{"name": "N02"}, {"name": "N05"}], "requested_facts": ["surface_proximity"]},
        "include_image": False, "historical_independent_reference": history_ref})
    doc["case_order"].append(HOLDOUT)
    return fresh(DEFAULT, doc)


def load(path=None, *, verify_files=True):
    doc = json.loads(Path(path or DEFAULT).read_bytes())
    if verify_files:
        for key in ("contract", "inputs_source", "original029_manifest", "original029_inputs_source", "original029_oracle_result",
                    "independent_oracle_source", "historical_reference"):
            verify_ref(doc[key])
        old_inputs().load(doc["original029_manifest"]["path"])
        for ref in doc["rotated_sources"].values():
            verify_ref(ref)
        for scene in doc["scenes"]:
            verify_ref(scene["blend"])
            verify_ref(scene["snapshot"])
        verify_ref(doc["qa_export_compatibility"]["source"])
    return doc


def independent_holdout():
    began, cpu = time.perf_counter(), time.process_time()
    doc = load()
    oracle = module("_independent031_Fraction029", OLD / "oracle.py")
    out = HERE / "private/oracle_final"
    out.mkdir(parents=True, exist_ok=False)
    plan = fresh(out / "PLAN.json", {"kind": "independent_complete_Fraction_enumeration_not_Blender_or_MCP",
        "input_manifest": artifact(DEFAULT), "oracle_source": artifact(oracle.__file__), "input_source": artifact(__file__),
        "case": HOLDOUT, "ordered_pair_count": 1936, "all_pair_feature_solves": True,
        "AABB_pruning": False, "product_or_historical_answer_seeded": False, "candidate_kernel_calls": 0})
    try:
        left, right, binding = case_meshes(HOLDOUT, doc)
        truth = oracle.exhaustive(left, right, use_bounds=False)
        assert truth["full_pair_count"] == truth["exact_feature_pairs"] == 1936 and truth["independent_AABB_proved_pairs"] == 0
        assert truth["input_pair"] == (22, 5)
        historical = json.loads(Path(doc["historical_reference"]["path"]).read_bytes())["facts"]["N05"]
        assert truth["distance_squared"] == Q(historical["distance_squared_m2"])
        truth["correctly_rounded_distance_m"] = oracle.nearest_float_sqrt(truth["distance_squared"])
        truth["historical_float_comparison"] = {
            "historical_distance_m": historical["distance_m"],
            "historical_binary64_hex": historical["distance_m"].hex(),
            "correctly_rounded_binary64_hex": truth["correctly_rounded_distance_m"].hex(),
            "exact_squared_equal": True,
            "correct_minus_historical_ULPs": struct.unpack("<Q", struct.pack("<d", truth["correctly_rounded_distance_m"]))[0]
                - struct.unpack("<Q", struct.pack("<d", historical["distance_m"]))[0],
            "historical_approximate_float_is_not_a_correct_rounding_requirement": True}
        truth["canonical_native_source_triangle_pair"] = list(truth["input_pair"])
        truth["canonical_native_polygon_pair"] = [binding["sources"][side]["native_polygon_ids"][i] for side, i in enumerate(truth["input_pair"])]
        oracle.validate_exact_witness(truth, truth["input_pair"], truth["one_independent_witness"], left, right)
        case_ref = fresh(out / (HOLDOUT+".json"), oracle.json_exact({"status": "pass", "case": HOLDOUT, "source": binding, "oracle": truth}))
        prior = json.loads(Path(doc["original029_oracle_result"]["path"]).read_bytes())
        assert prior["status"] == "pass" and prior["case_count"] == 8
        for ref in prior["cases"]:
            verify_ref(ref)
        load()
        return fresh(out / "RESULT.json", {"status": "pass", "plan": plan, "cases": prior["cases"]+[case_ref],
            "case_count": 9, "new_independent_case_count": 1, "reused_unchanged029_case_count": 8,
            "new_exact_feature_pair_count": 1936, "new_AABB_proved_pair_count": 0,
            "source_order_and_faces_preserved": True, "wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu,
            "Blender": 0, "MCP_calls": 0, "production_geometry_calls": 0,
            "kind": "combined_frozen_independent_exact_reference"})
    except Exception:
        fresh(out / "FAILURE.json", {"status": "fail", "plan": plan, "traceback": traceback.format_exc(),
            "wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu, "production_geometry_calls": 0})
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oracle", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.oracle:
        result = independent_holdout()
    elif args.verify:
        result = {"manifest": artifact(DEFAULT), "case_order": load()["case_order"]}
    else:
        result = freeze()
    print(json.dumps(result))
