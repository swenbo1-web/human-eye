"""Independently assess two sealed saved repair candidates against private geometry."""

import argparse
import hashlib
import math
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write
from evaluate import evaluate_packets
from image_inputs import read_png_rgb
import numpy as np


CYCLE = "M6-LOCAL-REPAIR-PAIR-012"
LABELS = ("A", "B")
NATIVE_TOPOLOGY = ("source_ids", "poly_offsets", "poly_vertices", "matrix_world")
TESSELLATION = ("faces", "triangle_polygon_ids")
SAVED_ARRAYS = (*NATIVE_TOPOLOGY, *TESSELLATION, "vertices", "vertices_world", "vertices_local")
STATE_FIELDS = ("blend", "readback", "scene", "receipt")
TRUTH = HERE / "private/truth"
ACQUISITION = HERE / "private/acquisition"
THRESHOLDS = {
    "normal_limit": 0.014506080599458708,
    "support_reduction_min": 0.30,
    "rms_gap_max": 0.01,
}


def require(ref, *, private_truth=False):
    path = (HERE / ref["path"]).resolve()
    if (not path.is_relative_to(HERE) or path.is_relative_to(ACQUISITION)
            or (not private_truth and path.is_relative_to(TRUTH))):
        raise ValueError(f"assessment_artifact_outside_its_sealed_scope: {path}")
    observed = identity(path)
    if any(observed[key] != ref[key] for key in ("sha256", "bytes")):
        raise ValueError(f"sealed_file_identity_changed: {path}")
    return path


def packet(path):
    with np.load(path, allow_pickle=False) as data:
        return {key: data[key] for key in data.files}


def same(first, second):
    return (first.shape == second.shape and first.dtype == second.dtype
            and first.tobytes() == second.tobytes())


def saved_state(record, *, private_truth=False):
    paths = {key: require(record[key], private_truth=private_truth) for key in STATE_FIELDS}
    if private_truth and not all(paths[key].is_relative_to(TRUTH) for key in ("blend", "readback", "scene")):
        raise ValueError("private_normal_geometry_requires_the_sealed_truth_directory")
    receipt = read(paths["receipt"])
    if (receipt.get("status") != "read_actual_saved_blend"
            or receipt.get("input_unchanged") is not True
            or receipt.get("writer_arrays_or_receipts_read") is not False):
        raise ValueError(f"independent_saved_read_receipt_required: {paths['receipt']}")
    for field, name in (("blend", "input_blend"), ("readback", "readback_npz"),
                        ("scene", "scene_signature_json")):
        if paths[field] != require(receipt[name], private_truth=private_truth):
            raise ValueError(f"independent_reader_path_does_not_match_seal: {field}")
    arrays = packet(paths["readback"])
    local = arrays["vertices_local"]
    world = arrays["vertices_world"]
    matrix = arrays["matrix_world"]
    if (local.dtype != np.float32 or world.dtype != np.float64
            or local.shape != world.shape or local.ndim != 2 or local.shape[1] != 3
            or matrix.shape != (4, 4) or not all(np.isfinite(a).all() for a in (local, world, matrix))
            or not same(world, arrays["vertices"])):
        raise ValueError(f"invalid_saved_readback_arrays: {paths['readback']}")
    rebuilt = (matrix @ np.column_stack((local, np.ones(len(local)))).T).T[:, :3]
    if not np.allclose(world, rebuilt, atol=1e-14, rtol=0):
        raise ValueError(f"saved_world_does_not_reconstruct_from_native: {paths['readback']}")
    return paths, arrays


def geometry_domains(public, count):
    domains = {}
    for key in ("F_source_ids", "I_ids", "B0_ids", "B1_ids", "protected_ids"):
        rows = public[key]
        if (rows.ndim != 1 or not np.issubdtype(rows.dtype, np.integer)
                or len(rows) != len(np.unique(rows)) or (len(rows) and (rows.min() < 0 or rows.max() >= count))):
            raise ValueError(f"invalid_public_source_domain: {key}")
        domains[key] = rows
    observation, editable = domains["F_source_ids"], domains["I_ids"]
    if not len(editable) or not np.isin(editable, observation).all():
        raise ValueError("nonempty_editable_domain_must_be_inside_observation_domain")
    return observation, editable, domains["protected_ids"]


def view_pixels(row):
    path = require(row["image"])
    pixels = read_png_rgb(path.read_bytes())
    spec = row["camera"]["specification"]
    width, height = spec["resolution"]
    if (spec["name"] != row["role"] or pixels.shape != (height, width, 3)
            or row["samples"] != pixels.size or row["rgb_SHA256"] != hashlib.sha256(pixels.tobytes()).hexdigest()):
        raise ValueError(f"sealed_RGB_or_camera_does_not_match_picture: {row['role']}")
    return pixels.astype(np.int16)


def check_ranking(seal, plan, rms, editable_count, ell):
    ranking = seal["ranking"]
    sources = seal["sources"]
    references = sources["reference"]
    if len(references) != 2 or [row["camera"]["specification"] for row in references] != seal["public_frame"]["views"]:
        raise ValueError("two_sealed_reference_PNGs_must_match_frozen_fitting_cameras")
    reference_pixels = [view_pixels(row) for row in references]
    pixel_counts = [pixels.size for pixels in reference_pixels]
    samples_per_view = plan["image_scalar_samples_per_view"]
    if ranking["view_sample_count"] != samples_per_view or pixel_counts != [samples_per_view] * 2:
        raise ValueError("sealed_view_sample_count_does_not_match_reference_RGB")
    if ranking["total_sample_count"] != sum(pixel_counts) or sum(pixel_counts) != plan["image_scalar_samples_total"]:
        raise ValueError("sealed_total_sample_count_does_not_match_reference_RGB")
    candidate_views = {
        "initial": sources["initial_images"],
        **{label: seal["candidates"][label]["rendered"]["views"] for label in LABELS},
    }
    totals = {}
    for label, rows in candidate_views.items():
        scores = ranking["per_view"][label]
        totals[label] = 0
        for view, reference, expected, score in zip(rows, references, reference_pixels, scores, strict=True):
            actual = view_pixels(view)
            if (view["camera"] != reference["camera"] or view["role"] != reference["role"]
                    or actual.shape != expected.shape):
                raise ValueError(f"sealed_candidate_reference_shape_or_camera_changed: {label}")
            error = int(np.abs(actual - expected).sum(dtype=np.int64))
            independent_row = dict(view=view["role"], absolute_sum=error, samples=int(actual.size),
                                   MAE_DN=error / actual.size, candidate=view["image"], reference=reference["image"])
            if score != independent_row or type(score["absolute_sum"]) is not int:
                raise ValueError(f"recomputed_RGB_absolute_sum_or_image_binding_differs: {label}/{view['role']}")
            totals[label] += error
    if totals != ranking["absolute_sums"] or any(type(value) is not int for value in ranking["absolute_sums"].values()):
        raise ValueError("recomputed_whole_RGB_absolute_sums_differ")
    winner = None if totals["A"] == totals["B"] else min(LABELS, key=totals.__getitem__)
    if ranking["winner"] != winner:
        raise ValueError("sealed_rank_does_not_match_RGB_absolute_sums")
    if (ranking["same_I_points"] != editable_count
            or any(not math.isclose(ranking["actual_RMS_over_ell"][label], rms[label] / ell,
                                    rel_tol=1e-8, abs_tol=1e-12) for label in LABELS)):
        raise ValueError("sealed_RMS_or_editable_denominator_does_not_match_reopened_geometry")
    largest = max(rms.values())
    gap = abs(rms["A"] - rms["B"]) / largest if largest else None
    recorded_gap = ranking["relative_RMS_gap"]
    if gap is None:
        consistent = recorded_gap in (None, 0)
    else:
        consistent = isinstance(recorded_gap, (int, float)) and math.isclose(
            recorded_gap, gap, rel_tol=1e-8, abs_tol=1e-12)
    if not consistent:
        raise ValueError("sealed_RMS_gap_does_not_match_reopened_geometry")
    return winner, gap


def native_changed(before, after):
    return np.any(before["vertices_local"].view(np.uint32) != after["vertices_local"].view(np.uint32), axis=1)


def magnitudes(displacement, rows, ell):
    if not len(rows):
        return dict(points=0, rms=None, p95=None, maximum=None,
                    rms_over_ell=None, p95_over_ell=None, maximum_over_ell=None)
    values = np.linalg.norm(displacement[rows], axis=1)
    rms, p95, maximum = float(np.sqrt(np.mean(values**2))), float(np.quantile(values, 0.95)), float(values.max())
    return dict(points=len(rows), rms=rms, p95=p95, maximum=maximum,
                rms_over_ell=rms / ell, p95_over_ell=p95 / ell, maximum_over_ell=maximum / ell)


def rms_change(before, after):
    baseline, final = before["rms"], after["rms"]
    return dict(initial=before, final=after,
                reduction_fraction=(baseline - final) / baseline if baseline and final is not None else None)


def assess(seal_path):
    started, cpu = time.perf_counter(), time.process_time()
    seal_identity = identity(seal_path)
    seal = read(seal_path)
    if seal.get("cycle_id") != CYCLE or seal.get("status") != "sealed":
        raise ValueError("012_sealed_pair_required_before_private_assessment")
    epoch = seal["epoch"]
    if type(epoch) not in (int, float) or not 0 < epoch <= time.time():
        raise ValueError("invalid_sealed_pair_epoch")
    plan_path = require(seal["plan"])
    plan = read(plan_path)
    if plan["cycle_id"] != CYCLE or any(plan[key] != value for key, value in THRESHOLDS.items()):
        raise ValueError("012_frozen_quality_thresholds_disagree")
    spec_path = require(seal["spec"])
    spec = read(spec_path)
    ell = float(spec["ell"])
    if not math.isfinite(ell) or ell <= 0:
        raise ValueError("positive_public_ell_required")
    public_path = require(seal["public_packet"])
    public = packet(public_path)
    initial_paths, initial = saved_state(seal["sources"]["initial"])
    if not all(same(initial[key], public[key]) for key in SAVED_ARRAYS):
        raise ValueError("public_packet_does_not_equal_actual_initial_reopen")
    count = len(initial["vertices_local"])
    if not np.array_equal(initial["source_ids"], np.arange(count)):
        raise ValueError("full_ordered_source_index_mapping_required")
    observation, editable, protected = geometry_domains(public, count)
    outside = np.setdiff1d(initial["source_ids"], editable)
    if set(seal["candidates"]) != set(LABELS):
        raise ValueError("two_frozen_candidates_A_and_B_required")
    payloads = read(require(seal["payloads_before_applying"]))
    if (payloads["epoch"] >= epoch or require(payloads["plan"]) != plan_path
            or require(payloads["public_packet"]) != public_path):
        raise ValueError("payloads_must_be_frozen_first_for_the_same_public_initial_mesh")
    candidates = {}
    for label in LABELS:
        record = seal["candidates"][label]
        if require(record["payload"]) != require(payloads["candidates"][label]["payload"]):
            raise ValueError(f"saved_candidate_payload_differs_from_frozen_proposal: {label}")
        paths, actual = saved_state(record)
        if require(record["rendered"]["render"]["blend"]) != paths["blend"]:
            raise ValueError(f"ranked_render_does_not_use_reopened_candidate_blend: {label}")
        if actual["vertices_local"].shape != initial["vertices_local"].shape:
            raise ValueError(f"candidate_full_source_size_changed: {label}")
        delta = actual["vertices_world"] - initial["vertices_world"]
        changed = native_changed(initial, actual)
        if (record["actual_changed_ids"] != np.flatnonzero(changed).tolist()
                or record["actual_changed_count"] != int(changed.sum())
                or record["outside_I_changed"] != int(changed[outside].sum())):
            raise ValueError(f"sealed_changed_points_differ_from_reopened_geometry: {label}")
        candidates[label] = dict(paths=paths, arrays=actual, delta=delta, changed=changed,
                                 total=magnitudes(delta, editable, ell))
    rms = {label: candidate["total"]["rms"] for label, candidate in candidates.items()}
    ranking = seal["ranking"]
    winner, gap = check_ranking(seal, plan, rms, len(editable), ell)
    if identity(seal_path) != seal_identity:
        raise ValueError("pair_seal_changed_before_truth_open")

    private_open_epoch = time.time()
    descriptor = read(require(seal["private_truth_descriptor"], private_truth=True))
    _, clean = saved_state(descriptor, private_truth=True)
    common_source = {key: same(initial[key], clean[key]) for key in NATIVE_TOPOLOGY}
    if not all(common_source.values()) or clean["vertices_local"].shape != initial["vertices_local"].shape:
        raise ValueError("private_clean_source_mapping_or_topology_differs_from_initial")
    support = np.flatnonzero(native_changed(initial, clean))
    if not np.array_equal(support, np.flatnonzero(np.any(initial["vertices_world"] != clean["vertices_world"], axis=1))):
        raise ValueError("world_and_native_actual_damage_support_disagree")
    normal = np.setdiff1d(editable, support)
    pre = initial["vertices_world"] - clean["vertices_world"]
    baseline_support = magnitudes(pre, support, ell)
    baseline_observation = magnitudes(pre, observation, ell)

    results = {}
    for label, candidate in candidates.items():
        actual, paths, delta = candidate["arrays"], candidate["paths"], candidate["delta"]
        residual = actual["vertices_world"] - clean["vertices_world"]
        changed = candidate["changed"]
        support_change = rms_change(baseline_support, magnitudes(residual, support, ell))
        observation_change = rms_change(baseline_observation, magnitudes(residual, observation, ell))
        normal_stats = magnitudes(delta, normal, ell)
        direct_checks = {f"unchanged_{key}": same(initial[key], actual[key]) for key in NATIVE_TOPOLOGY}
        direct_checks.update(outside_I_native_bitwise=not bool(changed[outside].any()),
                             protected_native_bitwise=not bool(changed[protected].any()))
        result_checks = dict(
            support_reduction=(support_change["reduction_fraction"] is not None
                               and support_change["reduction_fraction"] >= plan["support_reduction_min"]),
            whole_ROI_improves=observation_change["final"]["rms"] < baseline_observation["rms"],
            normal_limit=(normal_stats["rms_over_ell"] is not None
                          and normal_stats["rms_over_ell"] <= plan["normal_limit"]),
        )
        qa = evaluate_packets(public_path, paths["readback"], public_path, spec_path,
                              before_state_path=initial_paths["scene"], after_state_path=paths["scene"])
        technical_pass = qa["status"] == "pass" and all(direct_checks.values())
        tp, fp = int(changed[support].sum()), int(changed.sum() - changed[support].sum())
        results[label] = dict(
            technical_pass=technical_pass, direct_checks=direct_checks,
            exact_tessellation_arrays=all(same(initial[key], actual[key]) for key in TESSELLATION),
            technical_QA=qa, checks=result_checks, support_3D_RMSE=support_change,
            whole_ROI_3D_RMSE=observation_change, normal_editable_displacement=normal_stats,
            whole_editable_displacement=candidate["total"], changed_native_points=int(changed.sum()),
            normal_editable_changed_points=int(changed[normal].sum()), outside_I_changed_points=int(changed[outside].sum()),
            TP=tp, FP=fp, FN=int(len(support) - tp),
            failure_reasons=[key for key, passed in {"technical": technical_pass, **result_checks}.items() if not passed],
            contract_pass=technical_pass and all(result_checks.values()),
        )
    joint = dict(
        actual_support_exists_and_inside_editable=bool(len(support) and np.isin(support, editable).all()),
        normal_editable_exists=bool(len(normal)),
        both_nonzero=all(value > 0 for value in rms.values()),
        changed_supports_differ=not np.array_equal(candidates["A"]["changed"], candidates["B"]["changed"]),
        no_private_read_attempt_during_pair=seal["public_checks"]["no_private_data_open_attempts"] is True,
        matched_total_RMS=gap is not None and gap <= plan["rms_gap_max"],
        both_technical_pass=all(row["technical_pass"] for row in results.values()),
        both_support_and_ROI_improve=all(row["checks"]["support_reduction"] and row["checks"]["whole_ROI_improves"]
                                          for row in results.values()),
        exactly_one_normal_limit_failure=bool(len(normal)
                                             and results["A"]["checks"]["normal_limit"] != results["B"]["checks"]["normal_limit"]),
    )
    good = next((label for label in LABELS if results[label]["checks"]["normal_limit"]), None)
    if not all(joint.values()):
        status = "contrast_not_formed"
    elif winner is None:
        status = "unknown"
    else:
        status = "supports" if good == winner else "falsifies"
    return dict(
        cycle_id=CYCLE, status=status, usable_pair=all(joint.values()), pair_denominator=1,
        image_winner=winner, passing_normal_candidate=good if joint["exactly_one_normal_limit_failure"] else None,
        seal=seal_identity, plan=identity(plan_path), sealed_epoch=epoch, private_truth_opened_epoch=private_open_epoch,
        private_truth_descriptor=seal["private_truth_descriptor"], thresholds=THRESHOLDS, ell=ell,
        public_source_points=count, observation_points=len(observation), editable_points=len(editable),
        actual_support_points=len(support), normal_editable_points=len(normal),
        actual_damaged_source_ids=support.tolist(), normal_editable_source_ids=normal.tolist(),
        common_source_checks=common_source, initial=dict(support_3D_RMSE=baseline_support, whole_ROI_3D_RMSE=baseline_observation,
                                                         image_absolute_sum=ranking["absolute_sums"]["initial"]),
        ranking=ranking, actual_RMS_gap=gap, contrast_checks=joint,
        contrast_failure_reasons=[key for key, passed in joint.items() if not passed],
        candidates=results, wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seal", default=HERE / "SEALED_PAIR.json", type=Path)
    parser.add_argument("--output", default=HERE / "ASSESSMENT.json", type=Path)
    args = parser.parse_args()
    seal = (HERE / args.seal).resolve()
    output = (HERE / args.output).resolve()
    if not output.is_relative_to(HERE) or output.exists():
        raise ValueError("assessment_requires_a_fresh_output_path_inside_012")
    result = assess(seal)
    write(output, result)
    print(result["status"], output)


if __name__ == "__main__":
    main()
