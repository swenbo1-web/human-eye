"""Freeze existing native scene inputs and request order without running geometry.

Only this batch's private/inputs directory is written.  No Blender, product
engine, performance result, model answer or old scoring truth is imported.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEFAULT = HERE / "private/inputs/INPUTS.json"
CONTRACT = "e8703599ea976353302e7a2897fe3f4a305cbaaf"
CONTRACT_PATH = "docs/M6_BVH_ENTRY_QUALIFICATION_024_TASK.md"
M3_COMMIT = "743a484f16f1dadff8dedcf1abad8d0a14398d17"
M3_SNAPSHOT = "verification/m3_pair_scalability_001/entry/run_01/ACTUAL_SNAPSHOT.json"
PINS = {
    "m3_blend": ("verification/spatial_task_qualification_001/assets/G508_control.blend", "27f197a8cc312832382ae06cb633cbf846f20a1a22797909a15dfda8513ade46"),
    "m3_snapshot": (M3_SNAPSHOT, "29dfdccd839170b70ec03339925323d433b5e4221d1caac6649b2060fefa453c"),
    "assembly_blend": ("verification/native_plugin_complex_003/scene.blend", "a1a593fc1591365bbbff0c62c535af90ab8b1cdd2dc5ce560d3922252c4e1fcb"),
    "assembly_snapshot": ("verification/native_plugin_complex_003/cells/preflight/owner/INITIAL.json", "8bf74deffbb5641b34ea40ae0c667819971bd334bf0ec4fcd0c4c3d97180441b"),
    "assembly_author": ("verification/native_plugin_complex_003/private/author_mesh_snapshots.json", "5a089d22faad7c90b9a28c6ea408ea8b73e8b939e47a3cb66a193ba85f23fc14"),
    "rail_blend": ("verification/m4_grooved_rail_transfer_001/asset/grooved_rail.blend", "49c0dccb233181a97d6d1508cc2570c03c961dffd2f8c8ef4ba12ebae3f9ec67"),
    "rail_snapshot": ("verification/m4_grooved_rail_transfer_001/asset/ACTUAL_SNAPSHOT.json", "6bb073b9aa29e7eecc5aa74ad2330cbb8fb5c5e06c79e70bf71091a33470ff52"),
}


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def descriptor(path):
    path = Path(path).resolve()
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": sha(raw)}


def _git(commit, path):
    return subprocess.check_output(["git", "show", commit + ":" + path], cwd=ROOT)


def _read_pin(name):
    path, expected = PINS[name]
    raw = (ROOT / path).read_bytes()
    if sha(raw) != expected:
        raise ValueError("upstream_pin_changed:" + name)
    return raw


def _exclusive(path, raw):
    path = Path(path)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("existing_input_changed:" + str(path))
        return
    with path.open("xb") as stream:
        stream.write(raw)


def _id(name):
    # Same native directory name/library identity; live directory must confirm.
    raw = json.dumps(["", name], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return "blender:" + sha(raw)


def scene_objects(scene):
    """Return canonical source fields for independent native reopen comparison.

    The assembly archive has no world-point export.  Its native local points
    and matrices remain authoritative; derived binary64 points are labelled.
    """
    doc = json.loads(Path(scene["snapshot"]["path"]).read_bytes())
    result = []
    for source in doc["objects"]:
        faces = source.get("triangles", source.get("faces"))
        matrix = source["matrix_world"]
        world = source.get("vertices_world")
        if world is None:
            world = [[((m[0] * p[0] + m[1] * p[1]) + m[2] * p[2]) + m[3]
                      for m in matrix[:3]] for p in source["vertices_local"]]
        result.append({"name": source["name"], "object_id": source.get("object_id", _id(source["name"])),
                       "vertices_local": source["vertices_local"], "vertices_world": world,
                       "matrix_world": matrix, "triangles": faces,
                       "world_points_provenance": "archived_actual_export" if "vertices_world" in source else
                           "derived_from_archived_actual_local_matrix_binary64_left_associative"})
    return result


def _metadata(objects):
    rows = []
    for obj in objects:
        vertices, faces = obj["vertices_world"], obj["triangles"]
        if not vertices or not faces or any(len(f) != 3 for f in faces):
            raise ValueError("invalid_native_triangle_input")
        if any(not math.isfinite(x) for p in vertices for x in p):
            raise ValueError("nonfinite_native_input")
        rows.append({"name": obj["name"], "object_id": obj["object_id"],
                     "vertex_count": len(vertices), "triangle_count": len(faces),
                     "matrix_world": obj["matrix_world"],
                     "vertices_local_sha256": sha(encoded(obj["vertices_local"])),
                     "vertices_world_sha256": sha(encoded(vertices)),
                     "ordered_triangles_sha256": sha(encoded(faces)),
                     "world_points_provenance": obj["world_points_provenance"],
                     "source_triangle_index_domain": "original_evaluated_loop_triangle_row_before_selection",
                     "source_triangle_indices": list(range(len(faces)))})
    return rows


def _pair(case_id, names, objects, role):
    by_name = {o["name"]: o for o in objects}
    count = len(by_name[names[0]]["triangles"]) * len(by_name[names[1]]["triangles"])
    return {"id": case_id, "pair": list(names), "role": role,
            "query": {"mode": "task", "objects": [{"name": name} for name in names],
                      "requested_facts": ["surface_proximity"]},
            "input_triangle_pair_count": count,
            "expected_dispatch": "dual_tree_if_no_zero_boundary_witness" if count > 256 else "linear_if_no_zero_boundary_witness",
            "actual_dispatch": "unmeasured_requires_real_entry_trace",
            "include_image": False}


def freeze(output_dir=None):
    """Copy fixed inputs, validate archived provenance, then seal request order."""
    began, cpu = time.perf_counter(), time.process_time()
    out = Path(output_dir).resolve() if output_dir else DEFAULT.parent
    owned = (HERE / "private").resolve()
    if not out.is_relative_to(owned):
        raise ValueError("inputs_output_must_stay_in_024_private")
    if (out / "INPUTS.json").exists():
        return load(out / "INPUTS.json")
    out.mkdir(parents=True, exist_ok=True)
    refs = []
    for name in PINS:
        _read_pin(name)
        refs.append(descriptor(ROOT / PINS[name][0]))
    if _git(M3_COMMIT, M3_SNAPSHOT) != _read_pin("m3_snapshot"):
        raise ValueError("m3_snapshot_git_object_mismatch")
    contract = _git(CONTRACT, CONTRACT_PATH)
    _exclusive(out / "CONTRACT.md", contract)
    evidence = [
        "verification/spatial_task_qualification_001/assets/DERIVED_MANIFEST.json",
        "verification/m3_pair_scalability_001/entry/run_01/ACTUAL_SOURCE_BINDING.json",
        "verification/m3_pair_scalability_001/entry/QUERY_RULES.json",
        "verification/native_plugin_complex_003/FREEZE.json",
        "verification/native_plugin_complex_003/cells/preflight/ACTOR_CONFIG.json",
        "verification/native_plugin_complex_003/cells/preflight/owner/INITIAL.json.receipt.json",
        "verification/native_plugin_complex_003/cells/preflight/owner/FINAL.json",
        "verification/native_plugin_complex_003/cells/preflight/owner/CLOSE.json",
        "verification/m4_grooved_rail_transfer_001/asset/ASSET_BINDING.json",
        "verification/m4_grooved_rail_transfer_001/QUALIFICATION_READY.json",
        "verification/spatial_task_qualification_001/oracle/verify_actual.py",
    ]
    refs += [descriptor(ROOT / name) for name in evidence]
    m3_binding = json.loads((ROOT / evidence[1]).read_bytes())
    canonical_m3 = json.dumps(json.loads(_read_pin("m3_snapshot")), sort_keys=True,
        separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()
    if not m3_binding["passed"] or m3_binding["snapshot_sha256"] != sha(canonical_m3):
        raise ValueError("m3_archived_source_binding_failed")
    assembly = json.loads(_read_pin("assembly_snapshot"))
    author = json.loads(_read_pin("assembly_author"))["initial"]
    fields = ("name", "vertices_local", "matrix_world", "faces")
    if [{k: o[k] for k in fields} for o in assembly["objects"]] != [{k: o[k] for k in fields} for o in author["objects"]]:
        raise ValueError("assembly_actual_not_author_initial")
    final = json.loads((ROOT / evidence[6]).read_bytes())
    close = json.loads((ROOT / evidence[7]).read_bytes())
    if assembly != final or not all(close[k] for k in ("confirmed", "geometry_unchanged", "asset_unchanged")):
        raise ValueError("assembly_initial_final_or_close_failed")
    if close["native_close"]["exit_code"] != 0 or not close["native_close"]["process_reaped"]:
        raise ValueError("assembly_owned_process_not_reaped")
    rail_ready = json.loads((ROOT / evidence[9]).read_bytes())
    if rail_ready["qualification_status"] != "passed" or not rail_ready["independent_review_passed"]:
        raise ValueError("rail_archived_qualification_failed")
    scenes = []
    for name, blend_key, snapshot_key, provenance in (
        ("m3", "m3_blend", "m3_snapshot", "fixed_743a484f_actual_evaluated_snapshot_and_sealed_G508_control"),
        ("assembly", "assembly_blend", "assembly_snapshot", "different_scene_already_audited_native_plugin_complex_003_assembly_initial"),
        ("rail", "rail_blend", "rail_snapshot", "already_qualified_m4_grooved_rail_actual_native_snapshot"),
    ):
        _exclusive(out / (name + ".blend"), _read_pin(blend_key))
        _exclusive(out / (name + "_SNAPSHOT.json"), _read_pin(snapshot_key))
        scene = {"id": name, "blend": descriptor(out / (name + ".blend")),
                 "snapshot": descriptor(out / (name + "_SNAPSHOT.json")),
                 "original_blend": descriptor(ROOT / PINS[blend_key][0]),
                 "original_snapshot": descriptor(ROOT / PINS[snapshot_key][0]),
                 "unit": "m", "coordinate_frame": "world", "frame": 1, "subframe": 0.0,
                 "scale_length": 1.0, "provenance": provenance,
                 "live_reopen_status": "not_run_by_input_freezer",
                 "native_comparison_fields": ["name", "vertices_local", "matrix_world", "triangles"],
                 "directory_id_policy": "confirm_exact_unique_name_and_id_in_new_actual_directory"}
        objects = scene_objects(scene)
        scene["objects"] = _metadata(objects)
        if name == "m3":
            names = sorted(o["name"] for o in objects)
            excluded = {frozenset(("Target", "Competing_001")), frozenset(("Target", "Peer_000"))}
            eligible = [pair for pair in itertools.combinations(names, 2)
                        if frozenset(pair) not in excluded and
                        _pair("unused", pair, objects, "unused")["input_triangle_pair_count"] > 256]
            if eligible[0] != ("Competing_001", "Control_A"):
                raise ValueError("m3_first_untuned_pair_changed")
            scene["selection_rule"] = {"ordered_object_names": names,
                "pair_rule": "lexicographic_unordered_combinations_first_product_over_256_excluding_two_prototype_pairs",
                "excluded_prototype_pairs": [["Target", "Competing_001"], ["Target", "Peer_000"]],
                "selected_pair": list(eligible[0]), "candidate_performance_used": False}
            choices = [("m3_untuned", eligible[0], "untuned_same_scene_name_order"),
                       ("m3_development", ("Target", "Competing_001"), "prototype_development_control"),
                       ("m3_peer", ("Target", "Peer_000"), "prototype_regression_control"),
                       ("m3_linear", ("Control_A", "Control_B"), "small_linear_control")]
        elif name == "assembly":
            choices = [("assembly_holdout", ("Object_01", "Object_02"), "independent_scene_lexicographic_first_pair")]
            scene["archived_owned_pid"] = close["native_close"]["pid"]
            scene["archived_initial_equals_final"] = True
        else:
            choices = [("rail_whole", ("Target", "Part_A"), "whole_source_mapping_linear_control")]
        scene["cases"] = [_pair(case, pair, objects, role) for case, pair, role in choices]
        if name == "rail":
            target = next(o for o in objects if o["name"] == "Target")
            vertices = target["vertices_world"]
            lo = [min(p[k] for p in vertices) for k in range(3)]
            hi = [max(p[k] for p in vertices) for k in range(3)]
            hi[0] = (lo[0] + hi[0]) * 0.5
            selected = [i for i, face in enumerate(target["triangles"])
                        if all(all(lo[k] <= vertices[v][k] <= hi[k] for k in range(3)) for v in face)]
            if not selected or len(selected) == len(target["triangles"]):
                raise ValueError("deterministic_rail_box_not_a_nonempty_proper_subset")
            region = _pair("rail_box", ("Target", "Part_B"), objects, "closed_world_box_source_mapping_linear_control")
            region["query"] = {"mode": "source_region", "region": {"object": {"name": "Target"},
                "world_box_m": {"min": lo, "max": hi}}, "reference": {"name": "Part_B"},
                "requested_facts": ["surface_proximity"]}
            region["selected_source_triangle_indices"] = selected
            region["input_triangle_pair_count"] = len(selected) * 4
            region["expected_dispatch"] = "linear_if_no_zero_boundary_witness"
            region["box_origin"] = "new_fixed_request_from_archived_actual_Target_bbox_lower_x_half; y_z_full_span; no_performance_selection"
            scene["cases"].append(region)
        scenes.append(scene)
    doc = {"schema": "m6-bvh-entry-qualification-inputs-v1", "cycle_id": "M6-BVH-ENTRY-QUALIFICATION-024",
           "contract": {"git_commit": CONTRACT, "git_path": CONTRACT_PATH, **descriptor(out / "CONTRACT.md")},
           "input_freezer": descriptor(__file__), "upstream_sources": refs, "scenes": scenes,
           "case_order": [c["id"] for s in scenes for c in s["cases"]],
           "selection_before_candidate_measurement": True,
           "discovery_note": "Input/source discovery only; no candidate execution/performance used for selection. Discovery shell text may list archived result filenames; those values are not inputs.",
           "dispatch_qualification": "triangle_count_gate_only; physical_public_entry_must_confirm_dual_tree_vs_zero_fast_path_or_unknown",
           "blender_launches": 0, "model_calls": 0, "asset_mutations": 0,
           "work": {"freeze_wall_s": time.perf_counter()-began, "freeze_CPU_s": time.process_time()-cpu,
                    "scope": "this freeze invocation including pins/git byte check/copies/schema; interactive discovery separately recorded by caller"}}
    _exclusive(out / "INPUTS.json", json.dumps(doc, ensure_ascii=False, sort_keys=True,
               allow_nan=False, indent=2).encode("utf-8") + b"\n")
    return load(out / "INPUTS.json")


def verify(doc):
    """Fail closed on changed source, frozen copy, contract or request order."""
    refs = [doc["contract"], doc["input_freezer"], *doc["upstream_sources"]]
    refs += [ref for scene in doc["scenes"] for ref in (scene["blend"], scene["snapshot"])]
    for ref in refs:
        current = descriptor(ref["path"])
        if any(current[k] != ref[k] for k in ("bytes", "sha256")):
            raise ValueError("frozen_reference_changed:" + ref["path"])
    if doc["case_order"] != [c["id"] for s in doc["scenes"] for c in s["cases"]]:
        raise ValueError("case_order_changed")
    for scene in doc["scenes"]:
        if _metadata(scene_objects(scene)) != scene["objects"]:
            raise ValueError("frozen_object_metadata_changed:" + scene["id"])
    return True


def load(path=None):
    doc = json.loads(Path(path or DEFAULT).read_bytes())
    verify(doc)
    return doc


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    doc = load() if args.verify else freeze()
    print(json.dumps({"path": str(DEFAULT), "manifest": descriptor(DEFAULT),
                      "case_order": doc["case_order"], "blender_launches": 0}, ensure_ascii=False))
