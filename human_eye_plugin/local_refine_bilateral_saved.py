"""Bind an optional bilateral change read to two verified saved skin endpoints."""

from pathlib import Path
from time import perf_counter_ns

import numpy as np

from .local_refine_bilateral_change import compare
from .local_refine_opposite_eye_registration import paired_stage, validate_live
from .local_refine_profile_context import _digest_file, _require, _same, archived_endpoints, material_receipt


def _unknown(reason):
    return {"status": "unknown", "preview_ref": None, "read_only": True, "writes": 0,
            "bilateral_change": {"status": "unknown", "reason": reason, "writes": 0}}


def saved_change_review(spec):
    from . import local_refine_native as native

    start = perf_counter_ns()
    reference = spec.get("opposite_eye")
    if (not spec.get("review_file") or not reference or spec.get("preview_ref") != "current"
            or spec.get("reference_ref") != spec.get("opposite_eye_ref")):
        return _unknown("opposite_eye_saved_comparison_not_registered")
    try:
        native.guard_deadline(spec)
        scene, obj, mesh = native.archive_subject(spec)
        source, _ = native.isolated_file(spec)
        before_pin = spec["review_file"]
        before = Path(before_pin["path"])
        _require(before.resolve(strict=True) == before, "opposite_eye_paired_baseline_path_changed")
        current_label = validate_live(reference, spec, scene, obj, mesh)
        before_label, before_stage = paired_stage(reference, before_pin["sha256"])
        geometry = mesh.geometry()
        snapshot = native.capture_contact()
        old, current, binding = archived_endpoints(
            spec, scene, obj, mesh, snapshot, material_receipt(obj, mesh), source, before,
            stages={"before": before_stage, "current": reference["stages"][current_label]})
        _require(old["material_binding"] == current["material_binding"]
                 and _same(old["subject"], current["subject"],
                           ("triangles", "polygons", "triangle_loops", "material_slots", "matrix"))
                 and old["occluders"].keys() == current["occluders"].keys()
                 and all(_same(block, current["occluders"][name], block)
                         for name, block in old["occluders"].items()),
                 "opposite_eye_paired_skin_pose_or_foreground_changed")
        proof = spec["registration"]
        count = len(mesh.points)
        allowed = native.mask(proof["transition_vertices"], count, "local_refine_transition_indices_invalid")
        protected = np.logical_or.reduce([
            native.mask(ids, count, "local_refine_protected_indices_invalid")
            for ids in proof["hard_regions"].values()
        ])
        binding.update(session_id=spec["session_id"], reference_ref=spec["reference_ref"],
                       registration_sha256=reference["dossier_sha256"], reference_id=reference["reference_id"],
                       before_stage=before_label, current_stage=current_label, object=obj.name_full,
                       frame=proof["frame"], current_evaluated_geometry_sha256=geometry)
        result = compare(old, current, proof, reference, allowed_vertices=allowed,
                         protected_vertices=protected, deadline_ns=spec["deadline_ns"], binding=binding,
                         include_points=spec.get("measurement_detail") == "points",
                         include_sections=spec.get("measurement_detail") == "sections")
        native.guard_deadline(spec)
        _require(native.mesh_read(obj).geometry() == geometry
                 and _digest_file(source) == spec["expected_input_sha256"] and _digest_file(before) == before_pin["sha256"],
                 "opposite_eye_paired_source_changed_during_read")
        result["source_work"] = {"current_native_scene_captures": 1, "before_native_scene_captures": 0,
                                 "current_capture_wall_ns": snapshot["wall_ns"], "wall_ns": perf_counter_ns()-start}
        return {"status": "unknown" if result["status"] == "unknown" else "reviewed",
                "preview_ref": "current", "read_only": True, "writes": 0, "bilateral_change": result}
    except (OSError, RuntimeError, ValueError, TypeError, IndexError, KeyError) as error:
        return _unknown(str(error)[:160] or "opposite_eye_paired_native_evidence_unavailable")
