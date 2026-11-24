"""036 immutable archive bindings; this module never imports or launches Blender.

freeze() records existing bytes and exact source arrays.  load()/case() are the
small runner interface; check_snapshot() accepts the ordinary GUI snapshot or
the historical full-array snapshot, outside the business measurement window.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private" / "inputs"
MANIFEST = HERE / "INPUTS.json"
CONTRACT = "4aa4011f7b9c8da000424195035fb03c08c46966"
PRODUCT = "6c93f2375d1073b33e721a168f1fcf610ac6dbdc"
DIAG = Path("C:/Users/Administrator/.codex/worktrees/m4-single-pass-acquisition/hefe/verification/scale_diag_001")
MATRIX = Path("D:/he_b32g_release_acceptance/matrix")
B1 = Path("D:/HumanEye/runs/archive/he_m1_m2_source_region_scoped_measurement_consumption_001/slots/B1")
YB = Path("D:/he_m1_m2_source_region_scoped_measurement_001/slots/YB")
MAIN035 = HERE.parent / "m6_scoped_batch_entry_035/private/inputs/FROZEN.json"
PINS = {
    "oracle.py": "c2224f9e218589a7ab945510cc390f9ca5162220765e34036b4e6dd9461bc028",
    "ORACLE.json": "4c6d45ddc087e2c9c38864890a4f99333e3c6cda40c6f36397b1768791509720",
    "fixtures/D48.blend": "8729d98bcbcc774b36b69e7df73ac48c5ec09553df27e55bb24b6fbce28bc431",
    "fixtures/G60_D12.blend": "9bba515e72bcbd307d3b41b42d426e253d9da56b1723c0da21663b3653bb7cd8",
    "fixtures/D48.json": "5d0dde58b8857481c68c8b894825573cd41e847f49ff530072802ce9e0254472",
    "fixtures/G60_D12.json": "290915f74488ef43d7ac393ebedda772ed7b3da2b766f924a925d6b385dda82d",
    "fixtures/T0.json": "c96100fd94549473e792a072681fbf6a8b32724fa336633d271ff2f84a648865",
    "fixtures/T3.json": "1b2306426e1d0ae05250ee54d14b41cb54b7b0e72e0bc8e07444f8cd1fa6d91a",
    "fixtures/T6.json": "2d4676b0665add05a087c5e66285a8cc65536cb482c8f74338d1e68d9eb599aa",
}


def read(path):
    return json.loads(Path(path).read_bytes())


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def artifact(path):
    p = Path(path).resolve(strict=True)
    raw = p.read_bytes()
    return {"path": str(p), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def checked(ref):
    actual = artifact(ref["path"])
    assert all(actual[k] == ref[k] for k in ("bytes", "sha256")), ref["path"]
    return Path(actual["path"])


def save(path, value=None, raw=None):
    p = Path(path).resolve()
    assert p.is_relative_to(HERE.resolve()), "036_output_scope"
    p.parent.mkdir(parents=True, exist_ok=True)
    if raw is None:
        raw = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n"
    with p.open("xb") as stream:
        stream.write(raw)
    return artifact(p)


def packed(values, fmt):
    return hashlib.sha256(b"".join(struct.pack(fmt, *row) for row in values)).hexdigest()


def geometry(raw):
    """Native source arrays and their actual order, not generator parameters."""
    rows = {}
    for obj in raw["objects"]:
        evaluated = obj.get("evaluated")
        world = evaluated["vertices_world_m"] if evaluated else obj["vertices_world"]
        local = evaluated["vertices"] if evaluated else obj["vertices_local"]
        faces = evaluated["triangles"] if evaluated else obj["triangles"]
        projected = [[sum(obj["matrix_world"][r][k] * p[k] for k in range(3)) + obj["matrix_world"][r][3]
                      for r in range(3)] for p in local]
        assert packed(projected, "<3d") == packed(world, "<3d"), "actual_world_matrix_projection"
        rows[obj["name"]] = {
            "logical_id": obj.get("logical_id"), "vertices": len(world), "triangles": len(faces),
            "world_sha256": packed(world, "<3d"), "triangles_sha256": packed(faces, "<3i"),
            "local_sha256": packed(local, "<3d"), "matrix": obj["matrix_world"],
        }
    assert len(rows) == len(raw["objects"]), "unique_actual_names"
    return rows


def freeze():
    start, cpu = time.perf_counter(), time.process_time()
    PRIVATE.mkdir(parents=True, exist_ok=False)
    refs = {}
    for rel, expected in PINS.items():
        ref = artifact(DIAG / rel)
        assert ref["sha256"] == expected, rel
        raw_git = subprocess.check_output(["git", "show", PRODUCT + ":verification/scale_diag_001/" + rel], cwd=ROOT)
        assert hashlib.sha256(raw_git).hexdigest() == expected, "fixed_product_git_bytes:" + rel
        refs[rel] = dict(ref, git=PRODUCT, source_path="verification/scale_diag_001/" + rel)
    contract = save(PRIVATE / "CONTRACT.md", raw=subprocess.check_output(
        ["git", "show", CONTRACT + ":docs/M6_POST032_PROFILE_036_TASK.md"], cwd=ROOT))
    copied_oracle = save(PRIVATE / "frozen_oracle.py", raw=checked(refs["oracle.py"]).read_bytes())
    historic = read(checked(refs["ORACLE.json"]))
    assert historic["script_sha256"] == refs["oracle.py"]["sha256"]
    oracle_rows = {r["id"]: r for r in historic["snapshots"]}
    matrix = artifact(MATRIX / "FROZEN.json")
    cases = {}
    for name, count in (("D48", 48), ("G60_D12", 12)):
        raw = read(refs["fixtures/" + name + ".json"]["path"])
        assert len(raw["objects"]) == count and raw["unit_scale_m"] == 1
        original = geometry(raw)
        assert all((r["vertices"], r["triangles"]) == (32, 60) for r in original.values())
        assert digest(raw) == oracle_rows[name]["snapshot_geometry_sha256"]
        asset = refs["fixtures/" + name + ".blend"]
        copies = [artifact(MATRIX / (arm + "_" + name) / "native/input.blend") for arm in ("A", "B")]
        assert all(r["sha256"] == asset["sha256"] for r in copies)
        initial = artifact(MATRIX / ("B_" + name) / "INITIAL.json")
        assert read(initial["path"]) == {k: raw[k] for k in ("unit_scale_m", "objects")}
        request = ({"name": "human_eye_scene_observe", "arguments": {
            "session_id": "m6-036-d48", "include_image": False,
            "query": {"mode": "surface_nearest", "objects": [{"name": "Target"}]}}} if name == "D48" else
            {"name": "human_eye_spatial_relations", "arguments": {
                "target": {"name": "Target"}, "candidates": [{"name": "Peer_000"}]}})
        selected = oracle_rows[name]
        expected = selected["global_nearest_unsigned"] if name == "D48" else next(
            p for p in selected["pairs"] if p["candidate"] == raw["peer_id"])
        cases[name] = {"asset": asset, "codec": "Blender zstd compressed .blend; magic 28b52ffd",
            "codec_magic_hex": checked(asset).read_bytes()[:4].hex(), "snapshot": refs["fixtures/" + name + ".json"],
            "frame": 1, "subframe": 0.0, "scale_length": 1.0, "directory": original,
            "object_order": [o["name"] for o in raw["objects"]], "candidate_count": count - 1,
            "requests": [deepcopy(request), deepcopy(request)], "sequence": ["cold", "natural_repeat"],
            "request_budget_s": 30.0, "historical_copies": copies, "historical_actual_initial": initial,
            "oracle_snapshot_id": name, "expected": expected, "accuracy_m": 1e-6}
        assert cases[name]["codec_magic_hex"] == "28b52ffd"
    main = read(MAIN035)
    main_ref = artifact(MAIN035)
    assert main["asset"]["sha256"] == "614684bb54bcbea6f2494fe704a0f77dd2a607fdba115a391686abdb362b8a7d"
    asset = artifact(YB / "native/input.blend")
    archived_asset = artifact(B1 / "native/input.blend")
    terminal = artifact(B1 / "initial_capture/TERMINAL_SOURCE.json")
    yb_terminal = artifact(YB / "initial_capture/TERMINAL_SOURCE.json")
    assert asset["sha256"] == archived_asset["sha256"] == main["asset"]["sha256"]
    assert terminal["sha256"] == main["terminal"]["sha256"]
    base_raw, yb_raw = read(terminal["path"]), read(yb_terminal["path"])
    basic = geometry(base_raw)
    assert basic == geometry(yb_raw), "YB_actual_geometry_vs_B1"
    for name, row in basic.items():
        wanted = main["objects"][name]
        assert row["world_sha256"] == wanted["evaluated_world_f64_le_sha256"]
        assert row["triangles_sha256"] == wanted["native_faces_i32_le_sha256"]
        assert row["matrix"] == wanted["matrix_world"]
    for raw in (base_raw, yb_raw):
        assert tuple(raw["source"][k] for k in ("frame", "subframe", "scale_length", "asset_sha256")) == (1, 0., 1., asset["sha256"])
    qa_root = HERE.parent / "m6_same_frame_scoped_batch_034/private/c_qa"
    truths = {label: artifact(qa_root / (label + ".json")) for label in ("high", "low")}
    cases["Yanyite"] = {"asset": asset, "snapshot": terminal, "rebound_YB_snapshot": yb_terminal,
        "original035": main_ref, "historical_asset": archived_asset, "frame": 1, "subframe": 0.0,
        "scale_length": 1.0, "directory": basic, "object_order": [o["name"] for o in base_raw["objects"]],
        "target": main["target"], "reference": main["reference"], "regions": deepcopy(main["regions"]),
        "requests": [deepcopy(main["requests_A"][i]) for i in (0, 0, 1)],
        "sequence": ["high_cold", "high_natural_repeat", "low_same_generation"], "request_budget_s": 30.0,
        "solver_combined_face_limit": 4096, "host_target_triangles": 53264,
        "independent_full_Fraction_truth": truths,
        "expected": {label: {k: v for k, v in read(ref["path"])["oracle"].items()
                               if k in ("distance_squared", "canonical_native_triangle_rows", "correctly_rounded_distance_m",
                                        "one_independent_witness", "native_minimizing_pairs", "full_pair_count", "exact_feature_pairs")}
                     for label, ref in truths.items()}}
    inventory = {}
    for p in sorted(DIAG.rglob("*.blend")):
        ref = artifact(p)
        inventory.setdefault(ref["sha256"], []).append({"path": ref["path"], "bytes": ref["bytes"]})
    save(PRIVATE / "BLEND_INVENTORY.json", {"sha256_groups": inventory, "files": sum(map(len, inventory.values()))})
    edit = {"existing_saved_edited_blend_found": False,
        "scope": "all 28 .blend files under archived scale_diag_001: five initial fixtures only; T input copies are original D48 bytes",
        "inventory": artifact(PRIVATE / "BLEND_INVENTORY.json"),
        "historical_states": {name: refs["fixtures/" + name + ".json"] for name in ("T0", "T3", "T6")},
        "historical_pose_edit": {"logical_id": "competitor", "name": "Competing_001", "state": "T3",
            "matrix_world": next(o["matrix_world"] for o in read(refs["fixtures/T3.json"]["path"])["objects"] if o["logical_id"] == "competitor"),
            "legacy_sequence_note": "T2 also renamed Peer_000; T3 pose edit arrays alone are not a saved edited scene",
            "expected": oracle_rows["T3"]["global_nearest_unsigned"]},
        "decision": "not scheduled by input preparation; parent must qualify any existing isolated editable copy before optional actual change/restore"}
    manifest = {"schema": "m6-036-frozen-inputs-v1", "batch": "M6-036-POST032-PROFILE", "contract": contract,
        "product_git": PRODUCT, "input_module": artifact(__file__), "archive_refs": refs,
        "historical_oracle": refs["ORACLE.json"], "frozen_independent_oracle_source": copied_oracle,
        "release_acceptance_registration": matrix, "cases": cases, "optional_edit": edit,
        "archive_resolution": {"index": artifact("D:/HumanEye/runs/archive/ARCHIVE_INDEX.json"),
            "legacy_B1_path": "D:/he_m1_m2_source_region_scoped_measurement_consumption_001/slots/B1",
            "resolved_B1_path": str(B1), "bytes_preserved": True},
        "fixture_generation": 0, "new_Blender_runs": 0, "product_queries": 0,
        "preparation_wall_s": time.perf_counter() - start, "preparation_CPU_s": time.process_time() - cpu}
    save(MANIFEST, manifest)
    return artifact(MANIFEST)


def load(verify_files=True):
    manifest = read(MANIFEST)
    assert manifest["schema"] == "m6-036-frozen-inputs-v1"
    if verify_files:
        for ref in manifest["archive_refs"].values():
            checked(ref)
        checked(manifest["frozen_independent_oracle_source"])
        for item in manifest["cases"].values():
            checked(item["asset"])
            checked(item["snapshot"])
        checked(manifest["cases"]["Yanyite"]["rebound_YB_snapshot"])
    return manifest


def case(name, verify_files=True):
    return deepcopy(load(verify_files)["cases"][name])


def check_snapshot(name, actual, expected_case=None):
    """Check a parsed snapshot dict or JSON path; new instance/PID is permitted."""
    if not isinstance(actual, dict):
        actual = read(actual)
    wanted = expected_case or case(name)
    if "geometry" in actual:
        rows = actual["geometry"]
        assert set(rows) == set(wanted["directory"]), "complete_scene_object_names"
        for obj, expected in wanted["directory"].items():
            for key in ("vertices", "triangles", "world_sha256", "triangles_sha256", "matrix"):
                assert rows[obj][key] == expected[key], (obj, key)
        assert (actual["frame"], actual["subframe"], actual["scale"]) == (wanted["frame"], wanted["subframe"], wanted["scale_length"])
        fields = "complete name directory, frame/scale, exact ordered f64 world/i32 triangles and matrix"
    else:
        assert geometry(actual) == wanted["directory"], "actual_full_source_arrays"
        fields = "complete names, local/world arrays, matrix, ordered native triangles and logical IDs"
    return {"status": "pass", "case": name, "scope": fields, "objects": len(wanted["directory"]),
            "snapshot_sha256": digest(actual), "business_queries": 0, "Blender_launches": 0}


if __name__ == "__main__":
    print(json.dumps(freeze(), ensure_ascii=False))
