"""Private restoration scoring of final actual saved-file readback packets."""

import hashlib
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from evaluate import packet
import numpy as np


def identity(path):
    path = Path(path).resolve()
    raw = path.read_bytes()
    return dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def distribution(values, ell):
    values = np.asarray(values, dtype=np.float64)
    if not len(values):
        return dict(points=0, RMSE_source_unit=None, p95_source_unit=None, maximum_source_unit=None, RMSE_over_ell=None, p95_over_ell=None, maximum_over_ell=None)
    return dict(points=len(values), RMSE_source_unit=float(np.sqrt(np.mean(values**2))),
                p95_source_unit=float(np.quantile(np.abs(values), .95)), maximum_source_unit=float(np.max(np.abs(values))),
                RMSE_over_ell=float(np.sqrt(np.mean(values**2)) / ell),
                p95_over_ell=float(np.quantile(np.abs(values), .95) / ell),
                maximum_over_ell=float(np.max(np.abs(values)) / ell))


def paired_metrics(initial_error, final_error, ids, ell):
    before = distribution(initial_error[ids], ell)
    after = distribution(final_error[ids], ell)
    baseline = before["RMSE_source_unit"]
    fraction = (baseline - after["RMSE_source_unit"]) / baseline if baseline else None
    return dict(before=before, after=after, RMSE_reduction_fraction=fraction)


def check_receipt(after_path, receipt_path):
    receipt = json.loads(Path(receipt_path).read_bytes())
    if receipt.get("status") != "read_actual_saved_blend" or receipt.get("input_unchanged") is not True:
        raise ValueError("actual_saved_blend_independent_read_receipt_required")
    readback = identity(after_path)
    expected = receipt["readback_npz"]
    if readback["sha256"] != expected["sha256"] or readback["bytes"] != expected["bytes"]:
        raise ValueError("scored_packet_does_not_match_saved_readback_receipt")
    saved = identity(receipt["input_blend"]["path"])
    if saved != receipt["input_blend"]:
        raise ValueError("scored_saved_blend_identity_changed")
    if receipt.get("writer_arrays_or_receipts_read") is not False:
        raise ValueError("readback_receipt_must_confirm_independent_mesh_export")
    return dict(independent_saved_readback_verified=True, reader_receipt=identity(receipt_path), saved_blend=saved)


NORMAL_RMS_OVER_ELL = .014506080599458708
SUPPORT_MINIMUM_REDUCTION = .30


def score_packet(after_path, target_path, output_path, *, ell, condition, receipt_path=None):
    if not np.isfinite(ell) or ell <= 0 or condition not in ("damaged", "normal"):
        raise ValueError("positive_case_ell_and_explicit_condition_required")
    started, cpu = time.perf_counter(), time.process_time()
    current, target = packet(after_path), packet(target_path)
    clean = np.asarray(target["clean_vertices_world"], dtype=np.float64)
    initial = np.asarray(target["initial_vertices_world"], dtype=np.float64)
    final = np.asarray(current["vertices_world"] if "vertices_world" in current else current["vertices"], dtype=np.float64)
    if clean.ndim != 2 or clean.shape[1] != 3 or clean.shape != initial.shape or clean.shape != final.shape:
        raise ValueError("private_target_and_saved_readback_coordinate_shape_mismatch")
    if not all(np.isfinite(value).all() for value in (clean, initial, final)):
        raise ValueError("private_score_coordinates_must_be_finite")
    ids = np.arange(len(clean), dtype=np.int64)
    if not np.array_equal(current["source_ids"], ids) or not np.array_equal(target["source_ids"], ids):
        raise ValueError("private_score_requires_preserved_full_source_index_mapping")
    domains = tuple(np.asarray(target[key]) for key in ("F_source_ids", "I_ids", "support_ids"))
    F, I, support = domains
    for name, selected in zip(("F", "I", "support"), domains):
        if selected.ndim != 1 or not np.issubdtype(selected.dtype, np.integer):
            raise ValueError("private_score_source_domain_not_integer_vector_" + name)
        if len(np.unique(selected)) != len(selected) or (len(selected) and (selected.min() < 0 or selected.max() >= len(clean))):
            raise ValueError("private_score_source_domain_out_of_range_or_duplicate_" + name)
    if not len(F) or not len(I) or not np.isin(I, F).all():
        raise ValueError("private_score_nonempty_editable_inside_observation_required")
    initial_delta, final_delta = initial - clean, final - clean
    saved_support = np.flatnonzero(np.any(initial_delta != 0, axis=1))
    if not np.isin(saved_support, support).all():
        raise ValueError("registered_support_must_cover_all_actual_saved_source_differences")
    if bool(len(support)) != (condition == "damaged"):
        raise ValueError("registered_condition_differs_from_actual_saved_support")
    normal = np.setdiff1d(F, support)
    normal_editable = np.setdiff1d(I, support)
    outside = np.setdiff1d(ids, I)
    initial_error = np.linalg.norm(initial_delta, axis=1)
    final_error = np.linalg.norm(final_delta, axis=1)
    actual_displacement = np.linalg.norm(final - initial, axis=1)
    domain_names = dict(support=f"support_{len(support)}", observation=f"observation_{len(F)}",
                        normal=f"normal_{len(normal)}", normal_editable=f"normal_editable_{len(normal_editable)}")
    metrics = {domain_names[name]: paired_metrics(initial_error, final_error, selected, ell)
        for name, selected in (("support", support), ("observation", F), ("normal", normal), ("normal_editable", normal_editable))}
    normal_misedit = distribution(actual_displacement[normal_editable], ell)
    support_reduction = metrics[domain_names["support"]]["RMSE_reduction_fraction"]
    observation = metrics[domain_names["observation"]]
    normal_rms = normal_misedit["RMSE_source_unit"]
    normal_limit = NORMAL_RMS_OVER_ELL * ell
    damaged = condition == "damaged"
    checks = dict(support_RMSE_decreases_at_least_30_percent=bool(support_reduction >= SUPPORT_MINIMUM_REDUCTION) if support_reduction is not None else None,
        observation_RMSE_decreases=bool(observation["after"]["RMSE_source_unit"] < observation["before"]["RMSE_source_unit"]) if damaged else None,
        normal_editable_displacement_RMS_within_relative_limit=bool(normal_rms <= normal_limit) if normal_rms is not None else None)
    provenance = check_receipt(after_path, receipt_path) if receipt_path else dict(independent_saved_readback_verified=False,
        reason="caller_supplied_packet_without_reader_receipt")
    axis_metrics = {}
    for axis, name in enumerate(("X", "Y", "Z")):
        axis_metrics[name] = {label: dict(error_to_clean=distribution(final_delta[selected, axis], ell),
            change_from_damaged=distribution((final - initial)[selected, axis], ell))
            for label, selected in (("support", support), ("observation", F), ("normal", normal), ("normal_editable", normal_editable))}
    output = Path(output_path).resolve()
    if not output.is_relative_to(HERE):
        raise ValueError("private_scoring_output_outside_current_batch")
    output.parent.mkdir(parents=True, exist_ok=True)
    points = output.with_name(output.stem + "_points.npz")
    np.savez_compressed(points, source_ids=ids, F_source_ids=F, I_ids=I, support_ids=support,
        normal_ids=normal, normal_editable_ids=normal_editable,
        initial_error_world=initial_delta, final_error_world=final_delta,
        initial_error_norm=initial_error, final_error_norm=final_error, displacement_world=final - initial,
        displacement_norm=actual_displacement)
    result = dict(cycle_id="M6-RENDER-TRANSFER-009", sample="external_transfer_case", condition=condition, unit="source_native_physical_length_unlabelled", checks=checks,
        restoration_quality_pass=bool(all(checks.values())) if damaged else None, metrics=metrics, domain_names=domain_names,
        support_provenance=dict(registered_source_damage_points=len(support), actual_saved_nonzero_points=len(saved_support),
            registered_support_quantized_to_zero_points=len(np.setdiff1d(support, saved_support)),
            registered_support_outside_editable_points=len(np.setdiff1d(support, I))),
        normal_editable_misedit=normal_misedit, normal_all_misedit=distribution(actual_displacement[normal], ell),
        outside_editable_displacement=distribution(actual_displacement[outside], ell),
        changed_vertices_world_above_1e_12_source_unit=int((actual_displacement > 1e-12).sum()),
        depth_and_axis_observations=dict(depth_axis="world_X_Y_Z_components", per_axis=axis_metrics,
            bounds_interpretation=f"{len(F)}-region world bounds; local camera directions derive from current F normals and tangent-PCA. Source physical units are unlabelled.",
            F_bbox_clean=dict(minimum=clean[F].min(axis=0).tolist(), maximum=clean[F].max(axis=0).tolist()),
            F_bbox_damaged=dict(minimum=initial[F].min(axis=0).tolist(), maximum=initial[F].max(axis=0).tolist()),
            F_bbox_final=dict(minimum=final[F].min(axis=0).tolist(), maximum=final[F].max(axis=0).tolist())),
        identities=dict(final_readback=identity(after_path), private_target=identity(target_path), point_evidence=identity(points)),
        provenance=provenance,
        coordinate_contract="Same-pose full-source IDs index world coordinates. Initial baseline is the actual saved damaged-file readback.",
        thresholds=dict(ell_source_unit=ell, normal_editable_RMS_limit_over_ell=NORMAL_RMS_OVER_ELL, support_RMSE_reduction_fraction=SUPPORT_MINIMUM_REDUCTION, normal_editable_displacement_RMS_source_unit=normal_limit,
            observation_RMSE_rule="strictly_below_damaged_baseline"),
        technical_quality="evaluated_separately_by_target_free_saved_geometry_QA",
        wall_s=time.perf_counter() - started, cpu_s=time.process_time() - cpu)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")
    return result
