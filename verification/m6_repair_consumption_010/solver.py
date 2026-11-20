"""Fit one shared displacement vector to two matched-view render responses."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import measure, write
from fast_png import read_png_rgb
from weights import abs_identity, checked_case
import numpy as np


VIEWS = ("forearm_side", "forearm_45")
PROBE_ORDER = tuple((axis + suffix, index, sign)
    for index, axis in enumerate("xyz") for suffix, sign in (("plus", 1), ("minus", -1)))
PARAMETERS = dict(h_over_ell=.08, pixel_dilation_radius=4, singular_min_relative=.08,
    singular_min_rms_DN_at_h=.05, max_d_over_ell=.35)
IMAGE_SHAPE = (640, 640, 3)


def absolute(path):
    path = Path(path)
    return (path if path.is_absolute() else HERE / path).resolve()


def read_bytes(path, log, purpose, expected=None):
    path = absolute(path)
    data = path.read_bytes()
    observed = dict(path=path.relative_to(HERE).as_posix() if path.is_relative_to(HERE) else str(path),
        bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    if expected and any(observed[key] != expected[key] for key in ("bytes", "sha256")):
        raise ValueError("bound_input_changed_" + purpose)
    log.append(dict(purpose=purpose, file=observed))
    return data


def read_document(name, log):
    return json.loads(read_bytes(name, log, str(name)))


def read_arrays(descriptor, log, purpose, keys):
    with np.load(io.BytesIO(read_bytes(descriptor["path"], log, purpose, descriptor)), allow_pickle=False) as arrays:
        return {key: arrays[key] for key in keys}


def camera_rows(rows, prefix):
    expected = {prefix + "_" + view for view in VIEWS}
    if len(rows) != len(VIEWS) or {row["role"] for row in rows} != expected:
        raise ValueError("exact_two_fitting_views_required_" + prefix)
    by_role = {row["role"]: row for row in rows}
    return [by_role[prefix + "_" + view] for view in VIEWS]


def chebyshev_dilation(mask, radius):
    width = 2 * radius + 1
    expanded = mask
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (radius, radius)
        padded = np.pad(expanded, pad, mode="constant")
        expanded = np.lib.stride_tricks.sliding_window_view(padded, width, axis=axis).any(axis=-1)
    return expanded


def local_samples(weights, triangle_ids, face_maps, radius):
    active_triangles = (weights[triangle_ids] > 0).any(axis=1)
    masks, observations = [], []
    for view, face_map in zip(VIEWS, face_maps):
        mapped = face_map >= 0
        visible = np.zeros_like(mapped, dtype=bool)
        visible[mapped] = active_triangles[face_map[mapped]]
        dilated = chebyshev_dilation(visible, radius)
        rows, cols = np.nonzero(dilated)
        bounding_box = [int(cols.min()), int(rows.min()), int(cols.max()) + 1, int(rows.max()) + 1] if len(rows) else None
        observations.append(dict(view=view, visible_weighted_face_pixels=int(visible.sum()),
            sampled_pixels=int(dilated.sum()), sampled_RGB_scalars=int(3 * dilated.sum()),
            sample_bounding_box_xyxy_exclusive=bounding_box))
        masks.append(dilated)
    return np.stack(masks), observations


def solve_response(signed_probe_difference, target_residual, step, bound):
    """Fit d/h in DN per full h, truncate SVD directions, then apply a radial bound."""
    response_at_step = signed_probe_difference.astype(np.float64) * .5
    residual = target_residual.astype(np.float64)
    U, singular, Vt = np.linalg.svd(response_at_step, full_matrices=False)
    rms = singular / np.sqrt(len(residual)) if len(residual) else singular.copy()
    peak = float(singular[0]) if len(singular) else 0.
    retained = (singular > 0) & (singular >= PARAMETERS["singular_min_relative"] * peak) & (rms >= PARAMETERS["singular_min_rms_DN_at_h"])

    # Make reported axis directions reproducible up to numerical ties.
    for column, direction in enumerate(Vt):
        if direction[np.argmax(np.abs(direction))] < 0:
            direction *= -1
            U[:, column] *= -1

    def fit(values):
        amplitudes = (U[:, retained].T @ values) / singular[retained]
        d = step * (Vt[retained].T @ amplitudes)
        length = float(np.linalg.norm(d))
        factor = min(1., bound / length) if length else 1.
        clipped = d * factor if length else np.zeros(3)
        return d, clipped, factor

    raw, displacement, factor = fit(residual)
    _, zero, zero_factor = fit(np.zeros_like(residual))
    predicted = response_at_step @ (displacement / step)
    after = residual - predicted
    stats = dict(rank=int(retained.sum()), scalar_samples=len(residual),
        singular_values_DN_at_h=singular.tolist(), singular_values_DN_per_source_unit=(singular / step).tolist(),
        singular_rms_DN_at_h=rms.tolist(), retained=retained.tolist(), right_singular_directions_world=Vt.tolist(),
        retained_condition=float(singular[retained][0] / singular[retained][-1]) if retained.any() else None,
        fitted_unbounded_displacement_world=raw.tolist(), displacement_world=displacement.tolist(), clip_factor=factor,
        residual_before_RMS_DN=float(np.sqrt(np.mean(residual ** 2))) if len(residual) else None,
        residual_after_linear_prediction_RMS_DN=float(np.sqrt(np.mean(after ** 2))) if len(residual) else None,
        residual_before_MAE_DN=float(np.mean(np.abs(residual))) if len(residual) else None,
        residual_after_linear_prediction_MAE_DN=float(np.mean(np.abs(after))) if len(residual) else None,
        zero_control=dict(status="pass" if np.array_equal(zero, np.zeros(3)) else "fail",
            same_response_and_rank=True, rank=int(retained.sum()), displacement_world=zero.tolist(),
            clip_factor=zero_factor))
    return displacement, predicted, stats


def solve_case(case):
    case = checked_case(case)
    started, cpu = time.perf_counter(), time.process_time()
    timings, inputs = {}, []
    output_record = case / "SOLUTION.json"
    if output_record.exists():
        raise FileExistsError("preserve_existing_case_solution")
    with measure(timings, "manifest_fields_and_packet_reads"):
        plan = read_document(HERE / "PLAN.json", inputs)
        if {key: plan["solver"][key] for key in PARAMETERS} != PARAMETERS:
            raise ValueError("solver_parameters_differ_from_prefrozen_plan")
        source = read_document(case / "INPUTS.json", inputs)
        fields_meta = read_document(case / "WEIGHTS.json", inputs)
        if source["case_id"] != case.name or fields_meta["case_id"] != case.name:
            raise ValueError("solver_input_case_binding_changed")
        if source["cycle_id"] != "M6-REPAIR-CONSUMPTION-010":
            raise ValueError("solver_requires_010_case_binding")
        decoder_identity = abs_identity(HERE / "fast_png.py")
        if any(decoder_identity[key] != source["probe_RGB_decoder_reference"][key] for key in ("bytes", "sha256")):
            raise ValueError("compiled_decoder_identity_differs_from_frozen_008")
        frozen_input = fields_meta.get("input_binding")
        observed = inputs[-2]["file"]
        if frozen_input is None or any(frozen_input[key] != observed[key] for key in ("bytes", "sha256")):
            raise ValueError("weight_fields_bound_to_different_input_manifest")
        if any(fields_meta["binding"]["plan"][key] != inputs[0]["file"][key] for key in ("bytes", "sha256")):
            raise ValueError("weight_fields_bound_to_different_root_plan")
        probes = read_document(case / "PROBES.json", inputs)
        if tuple(source["view_names"]) != VIEWS:
            raise ValueError("fitting_source_view_order_changed")
        fields = read_arrays(fields_meta["fields"], inputs, "frozen_weight_raster_and_RGB_fields", (
            "source_ids", "weights", "triangle_source_ids", "pixel_center_face_ids", "current_rgb", "reference_rgb"))
        packet = read_arrays(source["initial"]["packet"], inputs, "fixed_current_mesh_topology_and_I",
            ("source_ids", "faces", "I_ids"))
        current_rows = camera_rows(source["images"]["current"], "current")
        reference_rows = camera_rows(source["images"]["normal"], "normal")
        fit_rows = list(zip(current_rows, reference_rows))
        for (current, reference), view in zip(fit_rows, VIEWS):
            if current["camera"] != reference["camera"] or current["camera"]["specification"]["name"] != view:
                raise ValueError("current_reference_camera_mismatch_" + view)

    ell = float(source["ell"])
    if not np.isfinite(ell) or ell <= 0:
        raise ValueError("finite_positive_local_edge_length_required")
    step = PARAMETERS["h_over_ell"] * ell
    emitted_step = probes["step_source_unit"]
    if emitted_step != step:
        raise ValueError("actual_probe_step_differs_from_prefrozen_step")
    weights = fields["weights"]
    ids = packet["source_ids"]
    editable = packet["I_ids"]
    if not np.array_equal(ids, fields["source_ids"]) or not np.issubdtype(ids.dtype, np.integer):
        raise ValueError("bound_weight_source_ids_differ_from_current")
    if not np.array_equal(ids, np.arange(len(ids))):
        raise ValueError("solver_requires_preserved_full_source_index_order")
    if weights.shape != ids.shape or not np.isfinite(weights).all() or np.any((weights < 0) | (weights > 1)):
        raise ValueError("finite_nonnegative_bounded_weight_vector_required")
    positive_ids = ids[weights > 0]
    if not len(editable) or not np.isin(positive_ids, editable).all():
        raise ValueError("weights_must_be_zero_outside_nonempty_I")
    triangle_ids = fields["triangle_source_ids"]
    if not np.array_equal(triangle_ids, packet["faces"]) or not np.issubdtype(triangle_ids.dtype, np.integer):
        raise ValueError("bound_raster_triangles_differ_from_current_topology")
    face_maps = fields["pixel_center_face_ids"]
    if face_maps.shape != (len(VIEWS), *IMAGE_SHAPE[:2]) or not np.issubdtype(face_maps.dtype, np.integer):
        raise ValueError("two_fixed_current_raster_face_maps_required")
    if face_maps.min() < -1 or face_maps.max() >= len(triangle_ids):
        raise ValueError("raster_face_IDs_outside_current_topology")
    current_rgb, reference_rgb = fields["current_rgb"], fields["reference_rgb"]
    for rgb in (current_rgb, reference_rgb):
        if rgb.dtype != np.uint8 or rgb.shape != (len(VIEWS), *IMAGE_SHAPE):
            raise ValueError("bound_original_RGB_arrays_wrong_dtype_or_shape")

    with measure(timings, "fixed_local_pixel_sampling"):
        mask, view_stats = local_samples(weights, triangle_ids, face_maps, PARAMETERS["pixel_dilation_radius"])
        residual = reference_rgb[mask].reshape(-1).astype(np.int16) - current_rgb[mask].reshape(-1).astype(np.int16)
    candidates = probes["candidates"]
    if [(row["tag"], row["axis"], row["sign"]) for row in candidates] != list(PROBE_ORDER):
        raise ValueError("probe_order_must_match_fixed_signed_world_axes")
    signed_responses, probe_details = [], []
    decoded_bytes = 0
    for candidate in candidates:
        tag, axis, sign = (candidate[key] for key in ("tag", "axis", "sign"))
        with measure(timings, "probe_payload_validation"):
            payload = read_arrays(candidate["payload"], inputs, "rendered_probe_payload_" + tag, ("source_ids", "displacements_world"))
            probe_ids = payload["source_ids"]
            if (probe_ids.ndim != 1 or not np.issubdtype(probe_ids.dtype, np.integer)
                or not np.isin(probe_ids, editable).all() or len(np.unique(probe_ids)) != len(probe_ids)):
                raise ValueError("probe_payload_IDs_outside_editable_domain_" + tag)
            expected_ids = positive_ids if len(positive_ids) else np.asarray([editable.min()], dtype=ids.dtype)
            expected = np.zeros((len(expected_ids), 3), dtype=np.float64)
            expected[:, axis] = sign * step * weights[expected_ids]
            if not np.array_equal(probe_ids, expected_ids) or not np.array_equal(payload["displacements_world"], expected):
                raise ValueError("probe_payload_is_not_the_signed_weighted_basis_" + tag)
        image_rows = camera_rows(candidate["images"], "current")
        samples = []
        for index, (probe, (current, reference)) in enumerate(zip(image_rows, fit_rows)):
            if probe["camera"] != current["camera"]:
                raise ValueError("probe_camera_differs_from_frozen_current_" + tag)
            probe_path = absolute(probe["path"])
            if not probe_path.is_relative_to(case) or probe_path.stem != VIEWS[index]:
                raise ValueError("probe_PNG_must_belong_to_current_batch_and_fitting_view")
            with measure(timings, "probe_PNG_read_and_hash"):
                raw = read_bytes(probe_path, inputs, "probe_" + tag + "_" + VIEWS[index], probe)
            with measure(timings, "probe_RGB_decode"):
                pixels = read_png_rgb(raw)
                if pixels.shape != IMAGE_SHAPE or pixels.dtype != np.uint8:
                    raise ValueError("probe_must_be_fixed_640_square_RGB")
                decoded_bytes += pixels.nbytes
            samples.append(pixels[mask[index]].reshape(-1).astype(np.int16))
        signed_responses.append(np.concatenate(samples))
        probe_details.append(dict(tag=tag, axis=axis, sign=sign, views=image_rows,
            validated_weighted_axis_payload=True))

    with measure(timings, "signed_response_SVD_and_residual_solve"):
        response = np.column_stack([signed_responses[i] - signed_responses[i + 1] for i in (0, 2, 4)])
        # The displacement clip also enforces the actual per-vertex operation budget.
        maximum_weight = float(weights.max())
        limit = min(PARAMETERS["max_d_over_ell"] * ell, ell / maximum_weight) if maximum_weight else 0.
        displacement, predicted, result = solve_response(response, residual, step, limit)
    if result["zero_control"]["status"] != "pass":
        raise RuntimeError("zero_residual_control_nonzero_update")
    maximum_actual_requested = float(np.linalg.norm(displacement)) * maximum_weight
    if maximum_actual_requested > ell:
        raise RuntimeError("solver_operation_budget_exceeded")
    status, reason = "proposal_ready", None
    if not len(positive_ids):
        status, reason = "no_op", "no_positive_editable_weights"
    elif not len(residual):
        status, reason = "no_op", "no_current_visible_weighted_face_samples"
    elif not result["rank"]:
        status, reason = "no_op", "no_singular_direction_meets_frozen_signal_thresholds"
    elif not np.any(displacement):
        status, reason = "no_op", "no_nonzero_residual_projection_on_identifiable_directions"
    # The actual writer requires a nonempty array even for the explicit no-op.
    submitted = positive_ids if len(positive_ids) else np.asarray([editable.min()], dtype=ids.dtype)
    delta = weights[submitted, None] * displacement
    output = case / "solution"
    output.mkdir(parents=True, exist_ok=True)
    fit_path, payload = output / "fit_arrays.npz", output / "weighted_delta.npz"
    with measure(timings, "serialize_solver_arrays_and_payload"):
        temporary_fit, temporary_payload = fit_path.with_suffix(".next.npz"), payload.with_suffix(".next.npz")
        np.savez_compressed(temporary_fit, sampled_pixel_mask=mask, signed_plus_minus_RGB_DN=response,
            signed_reference_minus_current_RGB_DN=residual, bounded_linear_prediction_RGB_DN=predicted,
            fitting_view_names=np.asarray(VIEWS), step_source_unit=step, ell_source_unit=ell,
            displacement_world=displacement)
        np.savez_compressed(temporary_payload, source_ids=submitted, displacements_world=delta)
        temporary_fit.replace(fit_path)
        temporary_payload.replace(payload)
    with measure(timings, "bound_output_hashes"):
        fit_identity, payload_identity = abs_identity(fit_path), abs_identity(payload)

    write(output_record, dict(cycle_id="M6-REPAIR-CONSUMPTION-010", case_id=case.name, status=status, reason=reason, **result,
        canonical_zero_placeholder=not len(positive_ids),
        placeholder_source_id=int(submitted[0]) if not len(positive_ids) else None,
        actual_probe_RGB_decoder_source=decoder_identity,
        unit=source["unit"], ell_source_unit=ell, step_source_unit=step, step_over_ell=step / ell,
        probe_step_manifest_checked=True, displacement_over_ell=(displacement / ell).tolist(),
        displacement_vector_maximum_source_unit=limit, maximum_requested_vertex_displacement_source_unit=maximum_actual_requested,
        maximum_requested_vertex_displacement_over_ell=maximum_actual_requested / ell,
        positive_weight_points=len(positive_ids), submitted_points=len(submitted), parameters=PARAMETERS,
        local_sampling="Current raster visible faces incident to a positive editable weight, then fixed Chebyshev dilation; all sampled RGB scalars have equal weight.",
        matrix_rule="Signed RGB difference of positive minus negative probe over 2h, fitted to signed reference minus current by truncated SVD with radial clipping.",
        views=view_stats, fitting_arrays=fit_identity, payload=payload_identity, probe_details=probe_details,
        direct_data_reads=inputs, original_RGB_reused_from_weight_fields=True,
        original_RGB_bindings=[row for pair in fit_rows for row in pair], probe_PNGs_read=len(candidates) * len(VIEWS),
        probe_RGB_arrays_decoded=len(candidates) * len(VIEWS), probe_decoded_RGB_bytes=decoded_bytes,
        timings=timings, wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu,
        holdout_and_private_target_read_by_solver=False))
    print(json.dumps(dict(case_id=case.name, status=status, reason=reason, rank=result["rank"], d=displacement.tolist(),
        samples=len(residual), zero_control=result["zero_control"]["status"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    solve_case(parser.parse_args().case)
