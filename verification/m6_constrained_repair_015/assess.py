"""Independent saved-reopen assessment for the frozen 015 method comparison.

This module never solves, edits, renders, or starts Blender.  Private clean
coordinates enter only after validating the main four-cell freeze.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write
from evaluate import evaluate_packets
import numpy as np


CYCLE = "M6-CONSTRAINED-REPAIR-015"
NORMAL_LIMIT = 0.014506080599458708
SUPPORT_REDUCTION_MIN = 0.30
SUPPORT_LOSS_MAX = 0.02
NORMAL_RMS_GAIN_MIN = 0.10
METHODS = ("A", "B")
CONDITIONS = ("normal", "damage")
NATIVE_TOPOLOGY = ("source_ids", "poly_offsets", "poly_vertices", "matrix_world")
TESSELLATION = ("faces", "triangle_polygon_ids")
SAVED_ARRAYS = (*NATIVE_TOPOLOGY, *TESSELLATION, "vertices", "vertices_world", "vertices_local")
STATE_FIELDS = ("blend", "readback", "scene", "receipt")
CAMERA_KEYS = ("specification", "camera_matrix_world", "world_to_image_affine_2_by_3",
               "world_to_image_offset", "pixel_convention")
TRUTH = HERE / "private/truth"


def require(ref, *, private_truth=False):
    path = (HERE / ref["path"]).resolve()
    if (not path.is_relative_to(HERE)
            or (path.is_relative_to(TRUTH) and not private_truth)
            or path.is_relative_to(HERE / "private/acquisition")):
        raise ValueError("assessment_artifact_outside_sealed_scope: " + str(path))
    current = identity(path)
    if any(current[key] != ref[key] for key in ("sha256", "bytes")):
        raise ValueError("sealed_file_identity_changed: " + str(path))
    return path


def packet(path):
    with np.load(path, allow_pickle=False) as archive:
        return {key: archive[key] for key in archive.files}


def same(first, second):
    return (first.shape == second.shape and first.dtype == second.dtype
            and first.tobytes() == second.tobytes())


def native_changed(before, after):
    return np.any(before["vertices_local"].view(np.uint32) != after["vertices_local"].view(np.uint32), axis=1)


def saved_state(record, *, private_truth=False):
    paths = {key: require(record[key], private_truth=private_truth) for key in STATE_FIELDS}
    receipt = read(paths["receipt"])
    if (receipt.get("status") != "read_actual_saved_blend"
            or receipt.get("input_unchanged") is not True
            or receipt.get("writer_arrays_or_receipts_read") is not False):
        raise ValueError("independent_saved_read_receipt_required")
    for key, field in (("blend", "input_blend"), ("readback", "readback_npz"),
                       ("scene", "scene_signature_json")):
        if paths[key] != require(receipt[field], private_truth=private_truth):
            raise ValueError("reader_path_does_not_match_freeze: " + key)
    arrays = packet(paths["readback"])
    local, world, matrix = (arrays[key] for key in ("vertices_local", "vertices_world", "matrix_world"))
    if (local.dtype != np.float32 or world.dtype != np.float64
            or local.shape != world.shape or local.ndim != 2 or local.shape[1] != 3
            or matrix.shape != (4, 4) or not all(np.isfinite(a).all() for a in (local, world, matrix))
            or not same(world, arrays["vertices"])
            or not np.array_equal(arrays["source_ids"], np.arange(len(local)))):
        raise ValueError("invalid_actual_saved_source_arrays")
    reconstructed = local.astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
    if not np.allclose(world, reconstructed, atol=1e-14, rtol=0):
        raise ValueError("actual_world_does_not_reconstruct_from_saved_native")
    return paths, arrays


def source_domain(value, name, count, *, nonempty=False):
    rows = np.asarray(value)
    if (rows.ndim != 1 or not np.issubdtype(rows.dtype, np.integer)
            or len(rows) != len(np.unique(rows))
            or (len(rows) and (rows.min() < 0 or rows.max() >= count))
            or (nonempty and not len(rows))):
        raise ValueError("invalid_source_domain: " + name)
    return rows.astype(np.int64, copy=False)


def magnitudes(displacement, rows, ell, changed=None):
    rows = np.asarray(rows, dtype=np.int64)
    if not len(rows):
        return dict(points=0, rms=None, p95=None, maximum=None, worst_source_id=None,
                    rms_over_ell=None, p95_over_ell=None, maximum_over_ell=None,
                    changed_native_points=0 if changed is not None else None)
    values = np.linalg.norm(displacement[rows], axis=1)
    rms = float(np.sqrt(np.mean(values**2)))
    p95, maximum = float(np.quantile(values, .95)), float(values.max())
    worst = int(rows[values == maximum].min()) if maximum else None
    return dict(points=len(rows), rms=rms, p95=p95, maximum=maximum, worst_source_id=worst,
                rms_over_ell=rms / ell, p95_over_ell=p95 / ell, maximum_over_ell=maximum / ell,
                changed_native_points=int(changed[rows].sum()) if changed is not None else None)


def rms_change(initial, final):
    a, b = initial["rms"], final["rms"]
    return dict(initial=initial, final=final,
                reduction_fraction=(a - b) / a if a and b is not None else None,
                absolute_rms_difference=None if a is None or b is None else b - a)


def edge_incidence(faces):
    """Sorted undirected IDs map to (face row, directed winding sign)."""
    result = {}
    for face_id, face in enumerate(faces):
        for a, b in zip(face, np.roll(face, -1)):
            a, b = int(a), int(b)
            edge = (min(a, b), max(a, b))
            result.setdefault(edge, []).append((face_id, 1 if a < b else -1))
    return dict(sorted(result.items()))


def open_topology(faces):
    incidence = edge_incidence(faces)
    boundary = [edge for edge, rows in incidence.items() if len(rows) == 1]
    nonmanifold = [edge for edge, rows in incidence.items() if len(rows) > 2]
    inconsistent = [edge for edge, rows in incidence.items()
                    if len(rows) == 2 and rows[0][1] == rows[1][1]]
    repeated = [int(k) for k, face in enumerate(faces) if len(set(map(int, face))) != 3]
    return dict(edges=len(incidence), boundary_edges=[list(e) for e in boundary],
                boundary_vertex_ids=sorted({v for e in boundary for v in e}),
                nonmanifold_edges=[list(e) for e in nonmanifold],
                inconsistent_shared_edge_winding=[list(e) for e in inconsistent],
                repeated_vertex_face_ids=repeated)


def open_mesh_checks(initial, actual):
    before, after = open_topology(initial["faces"]), open_topology(actual["faces"])
    checks = dict(
        source_is_open=bool(before["boundary_edges"]),
        no_nonmanifold_edges=not after["nonmanifold_edges"],
        consistent_two_face_winding=not after["inconsistent_shared_edge_winding"],
        no_repeated_vertex_faces=not after["repeated_vertex_face_ids"],
        original_boundary_edge_ids_preserved=before["boundary_edges"] == after["boundary_edges"],
        original_boundary_vertex_ids_preserved=before["boundary_vertex_ids"] == after["boundary_vertex_ids"],
    )
    return dict(checks=checks, passed=all(checks.values()), initial=before, actual=after,
                definition="An oriented open triangle surface is allowed. Closure and enclosed volume are inapplicable; shared source simplices are allowed contact, extra intersections are assessed independently.")


def wrap_angle(value):
    return float(math.atan2(math.sin(value), math.cos(value)))


def signed_dihedral(vertices, faces, edge, incidence=None):
    """Signed angle using sorted edge and forward/reverse incident faces."""
    a, b = sorted(map(int, edge))
    incidence = edge_incidence(faces) if incidence is None else incidence
    rows = incidence.get((a, b), [])
    if len(rows) != 2 or rows[0][1] == rows[1][1]:
        raise ValueError("marker_or_adjacent_edge_requires_two_consistently_oriented_faces")
    forward = next(row[0] for row in rows if row[1] == 1)
    reverse = next(row[0] for row in rows if row[1] == -1)
    triangles = vertices[faces[[forward, reverse]]]
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    sizes = np.linalg.norm(normals, axis=1)
    direction = vertices[b] - vertices[a]
    length = float(np.linalg.norm(direction))
    if not np.isfinite(sizes).all() or np.any(sizes <= 0) or not math.isfinite(length) or length <= 0:
        raise ValueError("marker_or_adjacent_angle_is_not_measurable")
    normals = normals / sizes[:, None]
    angle = math.atan2(float(np.dot(direction / length, np.cross(normals[0], normals[1]))),
                       float(np.dot(normals[0], normals[1])))
    return float(angle)


def fold_metrics(initial, actual, clean, marker_edge):
    faces = initial["faces"]
    if not same(faces, actual["faces"]) or not same(faces, clean["faces"]):
        raise ValueError("fold_measurement_requires_same_triangle_rows")
    edge = tuple(sorted(map(int, marker_edge)))
    incidence = edge_incidence(faces)
    rows = incidence.get(edge, [])
    if len(rows) != 2:
        raise ValueError("marked_edge_is_not_an_internal_two_face_edge")
    face_ids = sorted(row[0] for row in rows)
    marker_points = sorted(set(map(int, faces[face_ids].ravel())))
    adjacent = sorted({e for e, incident in incidence.items()
                       if e != edge and len(incident) == 2
                       and any(row[0] in face_ids for row in incident)})
    def measure(e):
        current = signed_dihedral(initial["vertices_world"], faces, e, incidence)
        candidate = signed_dihedral(actual["vertices_world"], faces, e, incidence)
        reference = signed_dihedral(clean["vertices_world"], faces, e, incidence)
        error, baseline_error = wrap_angle(candidate - reference), wrap_angle(current - reference)
        change = wrap_angle(candidate - current)
        return dict(edge=list(e), current_signed_rad=current, candidate_signed_rad=candidate,
                    clean_signed_rad=reference, wrapped_error_vs_clean_rad=error,
                    absolute_error_vs_clean_rad=abs(error), wrapped_change_vs_current_rad=change,
                    absolute_change_vs_current_rad=abs(change),
                    initial_absolute_error_vs_clean_rad=abs(baseline_error),
                    wrapped_error_vs_clean_deg=math.degrees(error),
                    absolute_error_vs_clean_deg=math.degrees(abs(error)),
                    wrapped_change_vs_current_deg=math.degrees(change))
    marker, neighbors = measure(edge), [measure(e) for e in adjacent]
    errors = np.asarray([row["absolute_error_vs_clean_rad"] for row in neighbors])
    summary = dict(edges=len(neighbors), rms_rad=float(np.sqrt(np.mean(errors**2))) if len(errors) else None,
                   p95_rad=float(np.quantile(errors, .95)) if len(errors) else None,
                   maximum_rad=float(errors.max()) if len(errors) else None)
    return dict(marker=marker, marker_face_ids=face_ids, marker_face_vertex_ids=marker_points,
                adjacent_unmarked_edges=neighbors, adjacent_unmarked_error=summary,
                convention="edge=minID->maxID; forward-face normal then reverse-face normal; atan2(edge_unit dot cross(n_forward,n_reverse), dot(n_forward,n_reverse)); differences wrapped by atan2(sin(delta),cos(delta))")


def payload_native(initial, payload_path, editable):
    payload = packet(payload_path)
    rows = source_domain(payload["source_ids"], "payload.source_ids", len(initial["vertices_local"]))
    if not np.isin(rows, editable).all():
        raise ValueError("payload_source_IDs_outside_public_I")
    modes = [key for key in ("positions_world", "displacements_world") if key in payload]
    if len(modes) != 1:
        raise ValueError("payload_requires_exactly_one_world_vector_mode")
    values = payload[modes[0]]
    if values.shape != (len(rows), 3) or not np.isfinite(values).all():
        raise ValueError("payload_requires_finite_world_vectors")
    requested = values if modes[0] == "positions_world" else initial["vertices_world"][rows] + values
    active = np.any(values != 0, axis=1) if modes[0] == "displacements_world" else np.any(requested != initial["vertices_world"][rows], axis=1)
    expected = initial["vertices_local"].copy()
    inverse = np.linalg.inv(initial["matrix_world"])
    expected[rows[active]] = (requested[active] @ inverse[:3, :3].T + inverse[:3, 3]).astype(np.float32)
    return expected


def image_metrics(references, candidates, primary_role=None):
    from fast_png import read_png_rgb
    reference = {row["role"]: row for row in references}
    candidate = {row["role"]: row for row in candidates}
    if (not references or len(reference) != len(references)
            or len(candidate) != len(candidates) or reference.keys() != candidate.keys()):
        raise ValueError("distinct_matching_frozen_reference_and_candidate_view_roles_required")
    rows = []
    for role, a in reference.items():
        b = candidate[role]
        if (set(a["camera"]) != set(CAMERA_KEYS) or b["camera"] != a["camera"]
                or a["camera"]["specification"]["name"] != role):
            raise ValueError("frozen_reference_camera_or_role_differs: " + role)
        pixels_a, pixels_b = (read_png_rgb(require(row["image"]).read_bytes()) for row in (a, b))
        width, height = a["camera"]["specification"]["resolution"]
        if pixels_a.shape != (height, width, 3) or pixels_a.shape != pixels_b.shape:
            raise ValueError("frozen_RGB_shape_does_not_match_camera: " + role)
        for declared, pixels in ((a, pixels_a), (b, pixels_b)):
            digest = hashlib.sha256(pixels.tobytes()).hexdigest()
            for key in ("RGB_sha256", "rgb_SHA256"):
                if key in declared and declared[key] != digest:
                    raise ValueError("declared_RGB_hash_differs_from_bound_raster")
            if declared.get("samples", pixels.size) != pixels.size:
                raise ValueError("declared_RGB_sample_count_differs_from_bound_raster")
        absolute_sum = int(np.abs(pixels_a.astype(np.int16) - pixels_b.astype(np.int16)).sum(dtype=np.int64))
        rows.append(dict(role=role, absolute_sum=absolute_sum, samples=int(pixels_a.size),
                         MAE_DN=absolute_sum / pixels_a.size,
                         reference=a["image"], candidate=b["image"],
                         reference_RGB_sha256=hashlib.sha256(pixels_a.tobytes()).hexdigest(),
                         candidate_RGB_sha256=hashlib.sha256(pixels_b.tobytes()).hexdigest()))
    fallback = primary_role is None
    primary_role = references[0]["role"] if fallback else primary_role
    if primary_role not in reference:
        raise ValueError("declared_primary_reference_role_is_missing")
    total, count = sum(r["absolute_sum"] for r in rows), sum(r["samples"] for r in rows)
    return dict(per_view=rows, absolute_sum=total, samples=count, MAE_DN=total / count,
                primary_reference_role=primary_role,
                primary_role_basis="first_frozen_reference" if fallback else "declared_nearest_reference",
                nearest_reference_view=next(row for row in rows if row["role"] == primary_role),
                selection_influenced_by_private_score=False,
                pixel_scope="whole bound 8-bit RGB rasters; integer absolute sum and scalar sample count")


def validate_cell(cell, condition, method, primary_role=None):
    if cell.get("condition") != condition or cell.get("method") != method:
        raise ValueError("four_cell_condition_or_method_label_disagrees")
    public_path, spec_path = require(cell["public_packet"]), require(cell["spec"])
    public, spec = packet(public_path), read(spec_path)
    ell = float(spec["ell"])
    if not math.isfinite(ell) or ell <= 0:
        raise ValueError("positive_finite_public_edge_scale_required")
    initial_paths, initial = saved_state(cell["initial"])
    actual_paths, actual = saved_state(cell["candidate"])
    if not all(same(public[key], initial[key]) for key in SAVED_ARRAYS):
        raise ValueError("public_packet_does_not_equal_actual_initial_saved_reopen")
    if actual["vertices_local"].shape != initial["vertices_local"].shape:
        raise ValueError("candidate_source_vertex_count_changed")
    count = len(initial["vertices_local"])
    F = source_domain(public["F_source_ids"], "F", count, nonempty=True)
    I = source_domain(public["I_ids"], "I", count, nonempty=True)
    if not np.isin(I, F).all():
        raise ValueError("public_I_must_be_inside_F")
    payload_path, solve_path = require(cell["payload"]), require(cell["solve"])
    solver = read(solve_path)
    solve_status = solver.get("status")
    if solve_status not in ("solved", "zero_signal", "failed"):
        raise ValueError("unknown_frozen_solver_status")
    expected = payload_native(initial, payload_path, I)
    changed = native_changed(initial, actual)
    direct = {"unchanged_" + key: same(initial[key], actual[key]) for key in (*NATIVE_TOPOLOGY, *TESSELLATION)}
    direct["actual_native_exactly_matches_frozen_payload"] = same(expected, actual["vertices_local"])
    outside = np.setdiff1d(initial["source_ids"], I)
    direct["outside_I_native_bitwise"] = not bool(changed[outside].any())
    if condition == "normal":
        direct["normal_control_all_source_native_bitwise"] = not bool(changed.any())
        direct["normal_control_all_source_world_bitwise"] = same(initial["vertices_world"], actual["vertices_world"])
    image = image_metrics(cell["reference"], cell["rendered"], primary_role)
    render_provenance = "frozen_PNG_identity_and_frozen_camera"
    if "render_evidence" in cell:
        evidence = cell["render_evidence"]
        if require(evidence["blend"]) != actual_paths["blend"]:
            raise ValueError("render_evidence_uses_a_different_candidate_blend")
        receipt = read(require(evidence["receipt"]))
        if (require(receipt["current_blend"]) != actual_paths["blend"]
                or receipt.get("scene_changes_saved") is not False
                or receipt.get("status") != "rendered_actual_saved_full_character"):
            raise ValueError("render_receipt_is_not_actual_frozen_candidate_geometry")
        from png_neutral import neutral_png
        raw_views = {row["specification"]["name"]: {key: value for key, value in row.items() if key != "name"}
                     for row in evidence["views"]}
        receipt_views = {row["specification"]["name"]: row for row in receipt["views"]}
        if raw_views != receipt_views or set(raw_views) != {row["role"] for row in cell["rendered"]}:
            raise ValueError("render_receipt_and_bound_view_evidence_differ")
        for row in cell["rendered"]:
            raw_row = raw_views[row["role"]]
            if {key: raw_row[key] for key in CAMERA_KEYS} != row["camera"]:
                raise ValueError("neutral_view_camera_differs_from_actual_render")
            raw = require(raw_row["image"]).read_bytes()
            neutral = require(row["image"]).read_bytes()
            if neutral != raw and neutral != neutral_png(raw):
                raise ValueError("neutral_PNG_does_not_match_exact_raw_render_critical_chunks")
        render_provenance = "actual_candidate_saved_blend_receipt_and_bound_view_images"
    return dict(record=cell, initial_paths=initial_paths, actual_paths=actual_paths,
                initial=initial, actual=actual, public=public, spec=spec,
                public_path=public_path, spec_path=spec_path, ell=ell, F=F, I=I,
                outside=outside, changed=changed, direct_checks=direct, image=image,
                render_provenance=render_provenance, payload_path=payload_path, solve_path=solve_path,
                solve_status=solve_status)


def compare_value(before, after):
    if before is None or after is None:
        return dict(before=before, after=after, absolute_difference=None, reduction_fraction=None)
    return dict(before=before, after=after, absolute_difference=after - before,
                reduction_fraction=(before - after) / before if before else None)


def validate_plan_and_epoch(seal, expected_status):
    if seal.get("cycle_id") != CYCLE or seal.get("status") != expected_status:
        raise ValueError("015_frozen_candidate_stage_required")
    epoch = seal.get("epoch")
    if type(epoch) not in (int, float) or not math.isfinite(epoch) or not 0 < epoch <= time.time():
        raise ValueError("valid_completed_freeze_epoch_required")
    plan_path = require(seal["plan"])
    plan = read(plan_path)
    if (plan.get("cycle_id") != CYCLE
            or any(plan.get(key) != value for key, value in (
                ("support_min", SUPPORT_REDUCTION_MIN), ("normal_limit", NORMAL_LIMIT),
                ("max_loss_pp", SUPPORT_LOSS_MAX)))):
        raise ValueError("015_quality_thresholds_disagree_with_contract")
    for ref in plan.get("code", []):
        require(ref)
    return plan_path, plan


def open_truth(descriptor_ref):
    opened_epoch = time.time()
    descriptor_path = require(descriptor_ref, private_truth=True)
    descriptor = read(descriptor_path)
    clean_paths, clean = saved_state(descriptor["clean"], private_truth=True)
    clean_roots = (TRUTH, HERE / "private/initial/normal")
    if not all(any(clean_paths[key].is_relative_to(root) for root in clean_roots)
               for key in ("blend", "readback", "scene")):
        raise ValueError("clean_saved_geometry_must_be_truth_or_actual_normal_initial_reopen")
    target_path = require(descriptor["target"], private_truth=True)
    if not target_path.is_relative_to(TRUTH):
        raise ValueError("private_target_must_belong_to_truth_directory")
    target = packet(target_path)
    count = len(clean["vertices_local"])
    for key in ("support_ids", "F_source_ids", "I_ids"):
        target[key] = source_domain(target[key], "target." + key, count, nonempty=True)
    if "clean_vertices_world" in target and not same(target["clean_vertices_world"], clean["vertices_world"]):
        raise ValueError("target_clean_coordinates_disagree_with_actual_saved_clean_reopen")
    return dict(epoch=opened_epoch, descriptor=descriptor_ref, descriptor_path=descriptor_path,
                clean_paths=clean_paths, clean=clean, target_path=target_path, target=target)


def validate_truth_domains(entries, truth, marker):
    clean, target = truth["clean"], truth["target"]
    support = np.sort(target["support_ids"])
    checks = {}
    marker_edge = source_domain(np.asarray(marker["edge"]), "marker.edge", len(clean["vertices_local"]), nonempty=True)
    if len(marker_edge) != 2:
        raise ValueError("exactly_two_marked_edge_source_IDs_required")
    incidence = edge_incidence(clean["faces"])
    edge = tuple(sorted(map(int, marker_edge)))
    marker_faces = sorted(row[0] for row in incidence.get(edge, []))
    if len(marker_faces) != 2 or marker_faces != sorted(marker["faces"]):
        raise ValueError("frozen_marker_faces_do_not_match_actual_source_edge")
    marker_points = np.unique(clean["faces"][marker_faces])
    for label, entry in entries.items():
        initial, actual = entry["initial"], entry["actual"]
        structure = all(same(initial[key], clean[key]) for key in (*NATIVE_TOPOLOGY, *TESSELLATION))
        checks[label + "_same_clean_source_mapping_and_topology"] = structure
        checks[label + "_public_F_equals_target_F"] = np.array_equal(np.sort(entry["F"]), np.sort(target["F_source_ids"]))
        checks[label + "_public_I_equals_target_I"] = np.array_equal(np.sort(entry["I"]), np.sort(target["I_ids"]))
        checks[label + "_support_inside_editable"] = bool(np.isin(support, entry["I"]).all())
        checks[label + "_marker_faces_inside_editable"] = bool(np.isin(marker_points, entry["I"]).all())
        changed_from_clean = np.flatnonzero(native_changed(clean, initial))
        if entry["record"]["condition"] == "normal":
            checks[label + "_normal_initial_exact_clean_native"] = same(initial["vertices_local"], clean["vertices_local"])
            checks[label + "_normal_initial_exact_clean_world"] = same(initial["vertices_world"], clean["vertices_world"])
        else:
            checks[label + "_actual_damage_support_matches_target"] = np.array_equal(changed_from_clean, support)
            checks[label + "_world_and_native_support_agree"] = np.array_equal(
                changed_from_clean, np.flatnonzero(np.any(initial["vertices_world"] != clean["vertices_world"], axis=1)))
            checks[label + "_marker_faces_untouched_in_damage"] = same(
                initial["vertices_local"][marker_points], clean["vertices_local"][marker_points])
        # Actual candidate structural failure remains a candidate failure; the
        # fixture's fixed source mapping itself must be valid to score the case.
        if actual["vertices_local"].shape != clean["vertices_local"].shape:
            raise ValueError("candidate_and_clean_full_source_shapes_disagree")
    checks["actual_support_nonempty"] = bool(len(support))
    checks["editable_normal_points_exist"] = bool(len(np.setdiff1d(target["I_ids"], support)))
    checks["support_disjoint_from_marker_two_faces"] = not bool(np.isin(support, marker_points).any())
    if not all(checks.values()):
        raise ValueError("fixture_or_truth_domain_invalid: " + ",".join(k for k, v in checks.items() if not v))
    return checks, support, marker_points


def score_cell(entry, clean, support, marker, *, diagnostic=False):
    started, cpu = time.perf_counter(), time.process_time()
    initial, actual, changed = entry["initial"], entry["actual"], entry["changed"]
    F, I, ell = entry["F"], entry["I"], entry["ell"]
    condition = entry["record"]["condition"]
    actual_support = support if condition == "damage" else np.empty(0, dtype=np.int64)
    ids = initial["source_ids"]
    normal_all, normal_I, normal_F = (np.setdiff1d(rows, actual_support) for rows in (ids, I, F))
    marker_faces = sorted(marker["faces"])
    marker_ids = np.unique(initial["faces"][marker_faces])
    domains = dict(normal_all_source=normal_all, normal_editable=normal_I, normal_ROI=normal_F,
                   normal_marker_face_vertices=np.intersect1d(normal_all, marker_ids),
                   normal_other_source=np.setdiff1d(normal_all, marker_ids),
                   normal_other_editable=np.setdiff1d(normal_I, marker_ids),
                   common_normal_editable_with_damage=np.setdiff1d(I, support))
    residual = actual["vertices_world"] - clean["vertices_world"]
    baseline = initial["vertices_world"] - clean["vertices_world"]
    delta = actual["vertices_world"] - initial["vertices_world"]
    support_change = rms_change(magnitudes(baseline, actual_support, ell), magnitudes(residual, actual_support, ell))
    ROI_change = rms_change(magnitudes(baseline, F, ell), magnitudes(residual, F, ell))
    normal_stats = {name: magnitudes(residual, rows, ell, changed) for name, rows in domains.items()}
    qa = evaluate_packets(entry["public_path"], entry["actual_paths"]["readback"], entry["public_path"],
                          entry["spec_path"], before_state_path=entry["initial_paths"]["scene"],
                          after_state_path=entry["actual_paths"]["scene"])
    open_surface = open_mesh_checks(initial, actual)
    technical_pass = qa["status"] == "pass" and open_surface["passed"] and all(entry["direct_checks"].values())
    solver_ok = entry["solve_status"] in ("solved", "zero_signal")
    fold = None
    fold_error = None
    try:
        fold = fold_metrics(initial, actual, clean, marker["edge"])
    except ValueError as error:
        fold_error = str(error)
    checks = dict(technical=technical_pass, computational_solver_completed=solver_ok,
                  marker_and_adjacent_angles_measurable=fold is not None)
    if condition == "normal":
        checks["normal_control_all_source_preserved"] = not bool(changed.any()) and same(initial["vertices_world"], actual["vertices_world"])
    else:
        reduction = support_change["reduction_fraction"]
        checks.update(support_RMSE_reduction_at_least_30_percent=(reduction is not None and reduction >= SUPPORT_REDUCTION_MIN),
                      full_ROI_RMSE_improves=ROI_change["final"]["rms"] < ROI_change["initial"]["rms"],
                      normal_editable_RMS_below_limit=(normal_stats["normal_editable"]["rms_over_ell"] is not None
                          and normal_stats["normal_editable"]["rms_over_ell"] <= NORMAL_LIMIT))
    seam = None
    if diagnostic:
        outside_support = np.setdiff1d(ids, support)
        seam_edges = np.asarray([edge for edge in edge_incidence(initial["faces"])
                                 if (edge[0] in set(support.tolist())) != (edge[1] in set(support.tolist()))], dtype=np.int64)
        if len(seam_edges):
            before_lengths = np.linalg.norm(initial["vertices_world"][seam_edges[:, 0]] - initial["vertices_world"][seam_edges[:, 1]], axis=1)
            displacement_difference = np.linalg.norm(delta[seam_edges[:, 0]] - delta[seam_edges[:, 1]], axis=1)
            gradient = displacement_difference / before_lengths
            after_lengths = np.linalg.norm(actual["vertices_world"][seam_edges[:, 0]] - actual["vertices_world"][seam_edges[:, 1]], axis=1)
            strain = (after_lengths - before_lengths) / before_lengths
            seam = dict(edges=seam_edges.tolist(), displacement_gradient_RMS=float(np.sqrt(np.mean(gradient**2))),
                        displacement_gradient_p95=float(np.quantile(gradient, .95)), displacement_gradient_maximum=float(gradient.max()),
                        absolute_edge_strain_maximum=float(np.abs(strain).max()))
        else:
            seam = dict(edges=[], displacement_gradient_RMS=None, displacement_gradient_p95=None,
                        displacement_gradient_maximum=None, absolute_edge_strain_maximum=None)
        checks["outside_true_support_native_bitwise"] = not bool(changed[outside_support].any())
        seam.update(outside_true_support_native_bitwise=checks["outside_true_support_native_bitwise"],
                    scope="Edges crossing the supplied true support; outside-support zeros are imposed by the diagnostic mask and do not count as learned localization.")
    return dict(condition=condition, method=entry["record"]["method"], ell=ell,
                solver_status=entry["solve_status"], computational_failure=not solver_ok,
                technical_pass=technical_pass, direct_checks=entry["direct_checks"], technical_QA=qa,
                open_surface_QA=open_surface, quality_checks=checks, contract_pass=all(checks.values()),
                failure_reasons=[k for k, value in checks.items() if not value],
                source_points=len(ids), ROI_points=len(F), editable_points=len(I), support_points=len(actual_support),
                support_3D_RMSE=support_change, full_ROI_3D_RMSE=ROI_change, normal=normal_stats,
                whole_editable_motion=magnitudes(delta, I, ell, changed),
                changed_native_points=int(changed.sum()), changed_native_source_ids=np.flatnonzero(changed).tolist(),
                changed_support_points=int(changed[actual_support].sum()),
                changed_normal_editable_points=int(changed[normal_I].sum()),
                outside_I_changed_points=int(changed[entry["outside"]].sum()),
                fold=fold, fold_measurement_error=fold_error, image=entry["image"],
                render_provenance=entry["render_provenance"], diagnostic_seam=seam,
                wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu)


def decide(cells):
    a, b = cells["damage_A"], cells["damage_B"]
    method_pass = {method: cells["normal_" + method]["contract_pass"] and cells["damage_" + method]["contract_pass"] for method in METHODS}
    a_reduction, b_reduction = (row["support_3D_RMSE"]["reduction_fraction"] for row in (a, b))
    comparable = a_reduction is not None and b_reduction is not None and a_reduction - b_reduction <= SUPPORT_LOSS_MAX
    a_normal, b_normal = (row["normal"]["normal_all_source"] for row in (a, b))
    rms = compare_value(a_normal["rms"], b_normal["rms"])
    peak = compare_value(a_normal["maximum"], b_normal["maximum"])
    a_angle = a["fold"]["marker"]["absolute_error_vs_clean_rad"] if a["fold"] else None
    b_angle = b["fold"]["marker"]["absolute_error_vs_clean_rad"] if b["fold"] else None
    angle = compare_value(a_angle, b_angle)
    angular_gain = a_angle is not None and b_angle is not None and b_angle < a_angle
    peak_nonincrease = peak["absolute_difference"] is not None and peak["absolute_difference"] <= 0
    rms_gain = rms["reduction_fraction"] is not None and rms["reduction_fraction"] >= NORMAL_RMS_GAIN_MIN
    normal_failure_key = "normal_editable_RMS_below_limit"
    a_only_normal_failure = (cells["normal_A"]["contract_pass"] and not a["quality_checks"].get(normal_failure_key, False)
                             and all(v for k, v in a["quality_checks"].items() if k != normal_failure_key))
    reasons = []
    benefit = False
    if method_pass["A"] and method_pass["B"]:
        branch = "both_methods_pass"
        benefit = comparable and rms_gain and peak_nonincrease and angular_gain
        if not benefit:
            reasons.append("B_does_not_meet_all_additional_geometry_benefit_conditions")
    elif method_pass["B"] and a_only_normal_failure:
        branch = "A_fails_only_normal_limit_B_passes"
        benefit = comparable and peak_nonincrease and angular_gain
        if not benefit:
            reasons.append("B_passes_common_quality_but_protection_benefit_conditions_fail")
    elif method_pass["B"]:
        branch = "B_passes_A_has_other_failures"
        reasons.append("A_failure_is_not_an_isolated_normal_limit_failure")
    elif method_pass["A"]:
        branch = "A_passes_B_fails"
        reasons.append("public_inputs_suffice_with_the_simpler_baseline")
    else:
        branch = "neither_method_passes"
        reasons.append("public_input_repair_failed_allow_one_true_support_diagnostic")
    public_sufficient = any(method_pass.values())
    preferred = "B" if benefit else "A" if method_pass["A"] else "B" if method_pass["B"] else None
    return method_pass, dict(branch=branch, public_input_sufficient=public_sufficient,
        diagnostic_required=not public_sufficient, preferred_method=preferred,
        B_additional_geometry_benefit=benefit,
        checks=dict(B_common_quality=method_pass["B"], support_repair_comparable=comparable,
                    full_normal_peak_not_increased=peak_nonincrease, marker_wrapped_error_reduced=angular_gain,
                    full_normal_RMS_relative_gain_at_least_10_percent=rms_gain),
        support_reduction_loss_A_minus_B=None if a_reduction is None or b_reduction is None else a_reduction - b_reduction,
        normal_all_source_RMS_comparison=rms, normal_all_source_peak_comparison=peak,
        marker_absolute_wrapped_error_rad_comparison=angle, reasons=reasons,
        scope="One asset, one region, one dent, deterministic methods. Geometric results do not measure artistic satisfaction, real user marking time, product utility, or generalization.")


def unchanged_control(entry, clean, support, marker, primary_role):
    initial, ell, F, I = entry["initial"], entry["ell"], entry["F"], entry["I"]
    condition = entry["record"]["condition"]
    actual_support = support if condition == "damage" else np.empty(0, dtype=np.int64)
    residual = initial["vertices_world"] - clean["vertices_world"]
    changed = np.zeros(len(initial["source_ids"]), dtype=bool)
    normals = {name: magnitudes(residual, np.setdiff1d(rows, actual_support), ell, changed)
               for name, rows in (("normal_all_source", initial["source_ids"]),
                                  ("normal_editable", I), ("normal_ROI", F))}
    views = entry["record"].get("current", entry["record"].get("initial_rendered"))
    return dict(provenance="actual_saved_initial_reopen_zero_edit_control", state=entry["record"]["initial"],
                ell=ell, source_points=len(changed), ROI_points=len(F), editable_points=len(I),
                support_points=len(actual_support), support_3D_RMSE=magnitudes(residual, actual_support, ell),
                full_ROI_3D_RMSE=magnitudes(residual, F, ell), normal=normals,
                changed_native_points=0, outside_I_changed_points=0,
                fold=fold_metrics(initial, initial, clean, marker["edge"]),
                image=image_metrics(entry["record"]["reference"], views, primary_role) if views else None,
                image_measurement_scope="bound_initial_rasters" if views else "initial_rasters_not_bound_in_main_cell")


def assess_main(seal_path):
    started, cpu = time.perf_counter(), time.process_time()
    seal_path = require(identity(seal_path))
    seal_identity, seal = identity(seal_path), read(seal_path)
    plan_path, plan = validate_plan_and_epoch(seal, "four_main_cells_frozen")
    expected = {condition + "_" + method for condition in CONDITIONS for method in METHODS}
    if set(seal.get("cells", {})) != expected:
        raise ValueError("exactly_normal_A_normal_B_damage_A_damage_B_must_be_frozen")
    primary_role = seal.get("nearest_reference_role", plan.get("nearest_reference_role"))
    entries = {condition + "_" + method: validate_cell(seal["cells"][condition + "_" + method],
               condition, method, primary_role) for condition in CONDITIONS for method in METHODS}
    shared_checks = {}
    for condition in CONDITIONS:
        a, b = entries[condition + "_A"], entries[condition + "_B"]
        shared_checks[condition + "_same_public_packet"] = a["public_path"] == b["public_path"]
        shared_checks[condition + "_same_specification"] = a["spec_path"] == b["spec_path"]
        shared_checks[condition + "_same_actual_initial"] = all(same(a["initial"][key], b["initial"][key]) for key in SAVED_ARRAYS)
        shared_checks[condition + "_same_reference_rows"] = a["record"]["reference"] == b["record"]["reference"]
        shared_checks[condition + "_same_ell"] = a["ell"] == b["ell"]
    if not all(shared_checks.values()):
        raise ValueError("A_B_differ_in_inputs_beyond_the_single_frozen_algorithm_variable")
    if identity(seal_path) != seal_identity:
        raise ValueError("main_freeze_changed_before_private_truth_open")
    truth = open_truth(seal["truth_descriptor"])
    if truth["epoch"] <= seal["epoch"]:
        raise ValueError("private_truth_must_be_opened_after_four_actual_candidates_are_frozen")
    fixture_checks, support, _ = validate_truth_domains(entries, truth, seal["marker"])
    cells = {name: score_cell(entry, truth["clean"], support, seal["marker"]) for name, entry in entries.items()}
    method_pass, decision = decide(cells)
    unchanged = {condition: unchanged_control(entries[condition + "_A"], truth["clean"], support,
                  seal["marker"], primary_role) for condition in CONDITIONS}
    if identity(seal_path) != seal_identity:
        raise ValueError("main_freeze_changed_during_independent_assessment")
    return dict(cycle_id=CYCLE, status="main_assessed", seal=seal_identity, plan=identity(plan_path),
                sealed_epoch=seal["epoch"], private_truth_opened_epoch=truth["epoch"],
                assessment_complete_epoch=time.time(), private_truth_descriptor=seal["truth_descriptor"],
                thresholds=dict(support_min=SUPPORT_REDUCTION_MIN, normal_limit=NORMAL_LIMIT,
                                max_loss_pp=SUPPORT_LOSS_MAX, additional_normal_RMS_gain_min=NORMAL_RMS_GAIN_MIN),
                shared_input_checks=shared_checks, fixture_checks=fixture_checks,
                actual_support_ids=support.tolist(), marker=seal["marker"],
                unchanged_controls=unchanged, cells=cells, method_pass=method_pass, decision=decision,
                diagnostic_required=decision["diagnostic_required"],
                actual_new_model_saves_measured_by_this_module=0,
                scope="Four sealed methods/conditions assessed from independent actual saved reopens; no re-solve, mutation, selection by image or private score, or additional main candidate.",
                wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu)


def assess_diagnostic(seal_path, main_results_path):
    started, cpu = time.perf_counter(), time.process_time()
    seal_path = require(identity(seal_path))
    seal_identity, seal = identity(seal_path), read(seal_path)
    if seal.get("cycle_id") != CYCLE or "cell" not in seal:
        raise ValueError("015_one_sealed_diagnostic_cell_required")
    epoch = seal.get("epoch")
    if type(epoch) not in (float, int) or not math.isfinite(epoch) or not 0 < epoch <= time.time():
        raise ValueError("valid_diagnostic_freeze_epoch_required")
    main_results_path = require(identity(main_results_path))
    main_result_identity, main_result = identity(main_results_path), read(main_results_path)
    if (main_result.get("cycle_id") != CYCLE or main_result.get("status") != "main_assessed"
            or main_result.get("diagnostic_required") is not True
            or epoch <= main_result["assessment_complete_epoch"]):
        raise ValueError("diagnostic_requires_failed_completed_main_assessment_first")
    main_path = require(seal["main"])
    if require(main_result["seal"]) != main_path:
        raise ValueError("diagnostic_freeze_and_completed_main_result_bind_different_main_candidates")
    main = read(main_path)
    _, plan = validate_plan_and_epoch(main, "four_main_cells_frozen")
    primary_role = main.get("nearest_reference_role", plan.get("nearest_reference_role"))
    entry = validate_cell(seal["cell"], "damage", "B", primary_role)
    original = main["cells"]["damage_B"]
    if (require(original["public_packet"]) != entry["public_path"]
            or require(original["spec"]) != entry["spec_path"]
            or original["initial"] != seal["cell"]["initial"]):
        raise ValueError("diagnostic_must_keep_the_original_damaged_input_spec_and_editable_denominator")
    if identity(main_results_path) != main_result_identity or identity(seal_path) != seal_identity:
        raise ValueError("main_results_or_diagnostic_freeze_changed_before_truth_open")
    truth = open_truth(main["truth_descriptor"])
    fixture_checks, support, _ = validate_truth_domains({"diagnostic_B": entry}, truth, main["marker"])
    result = score_cell(entry, truth["clean"], support, main["marker"], diagnostic=True)
    success = result["contract_pass"]
    if identity(main_results_path) != main_result_identity or identity(seal_path) != seal_identity:
        raise ValueError("diagnostic_assessment_changed_its_frozen_inputs")
    return dict(cycle_id=CYCLE, status="diagnostic_assessed", seal=seal_identity,
                main=seal["main"], main_results=main_result_identity,
                diagnostic_sealed_epoch=epoch, private_truth_opened_epoch=truth["epoch"],
                assessment_complete_epoch=time.time(), fixture_checks=fixture_checks, cell=result,
                diagnostic_pass=success,
                decision="localization_is_a_learning_candidate" if success else "reconsider_deformation_representation",
                main_candidates_changed=False,
                interpretation=("The same B deformation basis passed with the supplied true support; outside-support zeros were constructed by that mask. This motivates a localization candidate only."
                                if success else "Supplying the true support did not make this B solver meet the common recovery and mesh conditions; revisit the deformation representation before inferring a localization bottleneck."),
                wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-check", action="store_true")
    parser.add_argument("--diagnostic", action="store_true")
    parser.add_argument("--seal", type=Path)
    parser.add_argument("--main-results", default=Path("RESULTS.json"), type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.self_check:
        print(json.dumps(self_check()))
        return
    seal = (HERE / (args.seal or ("DIAGNOSTIC_FREEZE.json" if args.diagnostic else "MAIN_FREEZE.json"))).resolve()
    output = (HERE / (args.output or ("DIAGNOSTIC_RESULTS.json" if args.diagnostic else "RESULTS.json"))).resolve()
    if not output.is_relative_to(HERE) or output.exists():
        raise ValueError("assessment_requires_a_fresh_output_inside_015")
    result = assess_diagnostic(seal, (HERE / args.main_results).resolve()) if args.diagnostic else assess_main(seal)
    write(output, result)
    print(json.dumps(dict(status=result["status"], diagnostic_required=result.get("diagnostic_required"),
                          diagnostic_pass=result.get("diagnostic_pass"), output=str(output))))


def self_check():
    """Small synthetic/decision fixtures only; no asset or saved-result reads."""
    import ast
    import copy
    started, cpu = time.perf_counter(), time.process_time()
    checks = {}
    faces = np.array([[0, 1, 2], [1, 0, 3]], dtype=np.int64)
    def tiny(angle):
        radians = math.radians(angle)
        return np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0],
                         [0, -math.cos(radians), -math.sin(radians)]], dtype=np.float64)
    checks["oriented_dihedral_40_degrees"] = math.isclose(signed_dihedral(tiny(40), faces, [0, 1]), math.radians(40), abs_tol=1e-14)
    checks["nonuniform_deformation_angle_responds"] = math.isclose(
        wrap_angle(signed_dihedral(tiny(50), faces, [0, 1]) - signed_dihedral(tiny(40), faces, [0, 1])), math.radians(10), abs_tol=1e-14)
    checks["circular_shortest_difference"] = math.isclose(wrap_angle(math.radians(358)), math.radians(-2), abs_tol=1e-14)
    topology = open_topology(faces)
    checks["open_surface_accepted_without_closure"] = len(topology["boundary_edges"]) == 4 and not topology["nonmanifold_edges"] and not topology["inconsistent_shared_edge_winding"]
    bad = open_topology(np.array([[0, 1, 2], [0, 1, 3]]))
    checks["inconsistent_winding_detected"] = bad["inconsistent_shared_edge_winding"] == [[0, 1]]
    checks["zero_denominator_absolute_difference"] = compare_value(0.0, 0.01) == dict(before=0.0, after=.01, absolute_difference=.01, reduction_fraction=None)
    stats = magnitudes(np.array([[0, 0, 0], [0, .3, 0], [0, .3, 0]]), np.array([2, 1]), 2.)
    checks["metric_tie_uses_minimum_source_ID"] = stats["worst_source_id"] == 1 and stats["maximum_over_ell"] == .15
    def row(rms, peak, angle, normal_pass=True, reduction=.5):
        return dict(contract_pass=normal_pass, quality_checks=dict(technical=True, computational_solver_completed=True,
                    marker_and_adjacent_angles_measurable=True, support_RMSE_reduction_at_least_30_percent=True,
                    full_ROI_RMSE_improves=True, normal_editable_RMS_below_limit=normal_pass),
                    support_3D_RMSE=dict(reduction_fraction=reduction),
                    normal=dict(normal_all_source=dict(rms=rms, maximum=peak)),
                    fold=dict(marker=dict(absolute_error_vs_clean_rad=angle)))
    cells = dict(normal_A=dict(contract_pass=True), normal_B=dict(contract_pass=True),
                 damage_A=row(.1, .4, .2), damage_B=row(.08, .4, .1))
    _, decision = decide(cells)
    checks["both_pass_B_gain_branch"] = decision["B_additional_geometry_benefit"] and not decision["diagnostic_required"]
    rescued = copy.deepcopy(cells)
    rescued["damage_A"] = row(.1, .4, .2, normal_pass=False)
    _, decision = decide(rescued)
    checks["isolated_normal_failure_rescue_branch"] = decision["branch"] == "A_fails_only_normal_limit_B_passes" and decision["B_additional_geometry_benefit"]
    lossy = copy.deepcopy(cells)
    lossy["damage_B"] = row(.08, .4, .1, reduction=.47)
    _, decision = decide(lossy)
    checks["more_than_two_pp_repair_loss_blocks_benefit"] = not decision["B_additional_geometry_benefit"] and not decision["diagnostic_required"]
    failed = copy.deepcopy(cells)
    failed["damage_A"]["contract_pass"] = False
    failed["damage_B"]["contract_pass"] = False
    _, decision = decide(failed)
    checks["both_failed_require_one_diagnostic"] = decision["diagnostic_required"]
    checks["assess_source_AST_parses"] = isinstance(ast.parse(Path(__file__).read_text(encoding="utf8")), ast.Module)
    if not all(checks.values()):
        raise AssertionError("assessment_synthetic_check_failed: " + ",".join(k for k, v in checks.items() if not v))
    return dict(scope="synthetic fold, scalar statistics, decisions and AST only; no asset numerical run",
                passed=True, checks=checks, total=len(checks), wall_s=time.perf_counter() - started,
                CPU_s=time.process_time() - cpu)


if __name__ == "__main__":
    main()
