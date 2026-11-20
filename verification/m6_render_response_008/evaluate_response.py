"""Verify a frozen 008 proposal before evaluating its actual saved geometry and images."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_calibration_transfer_007"
sys.path.insert(0, str(HERE))
from common import identity, write
from evaluate import evaluate_packets, packet
from score import distribution, score_packet
import numpy as np

CYCLE = "M6-RENDER-RESPONSE-008"
FIT_VIEWS = ("forearm_side", "forearm_45")
VIEWS = (*FIT_VIEWS, "forearm_front")
CAMERA_KEYS = ("specification", "camera_matrix_world", "world_to_image_affine_2_by_3",
               "world_to_image_offset", "pixel_convention")
OWNER = Path("C:/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime")
PILLOW_PYTHON = OWNER / "dependencies/python/python.exe"
LENGTH_FIELDS = ("maximum_world", "maximum_allowed_world", "save_precision_allowance",
                 "outside_I_maximum_world_abs", "world_X_maximum_change",
                 "F_depth_X_extent_before", "F_depth_X_extent_after",
                 "input_to_after_maximum_world", "maximum_operation_allowed_world")


def absolute(value, root=HERE):
    return (root / Path(value)).resolve()


def load_json(path):
    return json.loads(path.read_bytes())


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def bound(descriptor, root=HERE):
    path = absolute(descriptor["path"], root)
    actual = identity(path)
    check(all(actual[key] == descriptor[key] for key in ("bytes", "sha256")),
          "evidence_identity_changed_" + str(path))
    return path


def owned(path):
    check(path.is_relative_to(HERE), "artifact_must_belong_to_008_" + str(path))
    return path


def same_array(first, second):
    return first.dtype == second.dtype and first.shape == second.shape and first.tobytes() == second.tobytes()


def array_hash(value):
    array = np.ascontiguousarray(value)
    return hashlib.sha256(str(array.dtype).encode() + str(array.shape).encode() + array.tobytes()).hexdigest()


def sparse_field(initial, weights, payload, frozen):
    ids = weights["source_ids"]
    values = weights["weights"]
    submitted = payload["source_ids"]
    delta = payload["displacements_world"]
    check(same_array(ids, initial["source_ids"]), "weights_source_index_changed")
    check(values.shape == ids.shape and np.isfinite(values).all() and (values >= 0).all(),
          "weights_are_not_finite_nonnegative_full_source")
    positive = ids[values > 0]
    check(np.isin(positive, initial["I_ids"]).all(), "positive_weights_outside_editable_I")
    for key in ("B0_ids", "B1_ids", "protected_ids"):
        check(not np.isin(positive, initial[key]).any(), "boundary_weights_nonzero_" + key)
    vector = np.asarray(frozen["displacement_vector_world"], dtype=np.float64)
    check(vector.shape == (3,) and np.isfinite(vector).all(), "invalid_frozen_shared_vector")
    check(submitted.ndim == 1 and np.issubdtype(submitted.dtype, np.integer)
          and len(np.unique(submitted)) == len(submitted), "invalid_sparse_source_ids")
    check(np.isin(submitted, positive).all(), "submitted_ids_outside_positive_weight_set")
    check(np.array_equal(np.sort(submitted), positive) or not np.any(vector),
          "nonzero_vector_requires_all_positive_weight_ids")
    check(delta.shape == (len(submitted), 3)
          and np.allclose(delta, values[submitted, None] * vector, atol=1e-16, rtol=1e-13),
          "payload_does_not_match_frozen_shared_field")
    return submitted, delta, vector


def actual_file(reader_path, render_path, root):
    reader, render = load_json(reader_path), load_json(render_path)
    check(reader["status"] == "read_actual_saved_blend" and reader["input_unchanged"] is True
          and reader["writer_arrays_or_receipts_read"] is False, "invalid_actual_saved_reader")
    saved = bound(reader["input_blend"], root)
    scene = bound(reader["scene_signature_json"], root)
    mesh = bound(reader["readback_npz"], root)
    check(render["status"] == "rendered_actual_saved_full_character" and render["scene_changes_saved"] is False
          and render["geometry_scale"] == render["displacement_scale"] == 1
          and bound(render["current_blend"], root) == saved, "render_not_bound_to_same_actual_saved_model")
    data = packet(mesh)
    for key, hash_key in (("vertices_world", "vertices_world_sha256"),
                          ("vertices_local", "native_coordinates_sha256"),
                          ("faces", "actual_loop_triangles_sha256")):
        check(render[hash_key] == array_hash(data[key]), "rendered_geometry_differs_from_reader_" + key)
    return dict(saved=saved, scene=scene, mesh=mesh, data=data, render=render)


def exact_native(initial, actual, submitted, delta):
    inverse = np.linalg.inv(initial["matrix_world"])
    requested = initial["vertices_world"][submitted] + delta
    expected = initial["vertices_local"].copy()
    expected[submitted] = (requested @ inverse[:3, :3].T + inverse[:3, 3]).astype(np.float32)
    check(same_array(actual["vertices_local"], expected), "saved_native_not_exact_frozen_payload")
    for field in ("source_ids", "matrix_world", "poly_offsets", "poly_vertices", "faces", "triangle_polygon_ids"):
        check(same_array(initial[field], actual[field]), "native_invariant_changed_" + field)
    return True


def render_views(render, references, root):
    views = {row["specification"]["name"]: row for row in render["views"]}
    check(len(render["views"]) == len(views) and set(views) == set(VIEWS), "exact_three_local_render_views_required")
    result = {}
    for name in VIEWS:
        row = views[name]
        check({key: row[key] for key in CAMERA_KEYS} == references[name]["camera"],
              "actual_matched_camera_differs_" + name)
        result[name] = str(bound(row["image"], root))
    return result


def image_metrics(references, baseline, actual, directory):
    # Independent of the raw PNG reader used by generation.
    code = """import json, sys, time
from PIL import Image, ImageChops, ImageStat
started, cpu = time.perf_counter(), time.process_time()
rows = json.loads(sys.stdin.buffer.read())
def read(path):
    with Image.open(path) as image:
        if image.size != (640,640):
            raise ValueError('required 640x640 RGB views')
        return image.convert('RGB')
def integer_sum(first, second):
    return sum(int(x) for x in ImageStat.Stat(ImageChops.difference(first, second)).sum)
out = {}
for name, paths in rows.items():
    reference, baseline, actual = map(read, paths)
    out[name] = dict(baseline_absolute_error_sum=integer_sum(reference,baseline),
        final_absolute_error_sum=integer_sum(reference,actual), sample_count=640*640*3)
print(json.dumps(dict(views=out, wall_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu)))
"""
    inputs = {name: [references[name], baseline[name], actual[name]] for name in VIEWS}
    result = subprocess.run([str(PILLOW_PYTHON), "-I", "-B", "-X", "utf8", "-c", code],
                            input=json.dumps(inputs).encode(), capture_output=True)
    (directory / "PILLOW.stdout").write_bytes(result.stdout)
    (directory / "PILLOW.stderr").write_bytes(result.stderr)
    result.check_returncode()
    measurements = json.loads(result.stdout)
    per_view = {name: compare_sums(**row) for name, row in measurements["views"].items()}
    fitted = [measurements["views"][name] for name in FIT_VIEWS]
    pooled = compare_sums(**{key: sum(row[key] for row in fitted) for key in fitted[0]})
    return dict(per_view=per_view, fitting_pooled=pooled, holdout=per_view["forearm_front"],
                difference_rule="Entire 640×640 RGB view. Integer pooled absolute error and MAE in DN.",
                image_evaluation_wall_s=measurements["wall_s"], image_evaluation_worker_CPU_s=measurements["CPU_s"])


def compare_sums(baseline_absolute_error_sum, final_absolute_error_sum, sample_count):
    return dict(baseline_absolute_error_sum=baseline_absolute_error_sum, final_absolute_error_sum=final_absolute_error_sum,
                sample_count=sample_count, baseline_MAE_DN=baseline_absolute_error_sum/sample_count,
                final_MAE_DN=final_absolute_error_sum/sample_count,
                ratio_to_noop=final_absolute_error_sum/baseline_absolute_error_sum if baseline_absolute_error_sum else None,
                improved=final_absolute_error_sum < baseline_absolute_error_sum)


def counts(ids, support):
    tp = int(np.isin(ids, support).sum())
    return dict(points=len(ids), TP=tp, FP=len(ids)-tp, FN=len(support)-tp, recall=tp/len(support))


def coverage(fields, initial, support, changed):
    ids = initial["source_ids"]
    visible = fields["incident_visible"]
    attention = fields["per_view_attention"]
    editable = np.isin(ids, initial["I_ids"])
    check(tuple(fields["view_names"].tolist()) == FIT_VIEWS
          and visible.shape == attention.shape == (len(ids), len(FIT_VIEWS)),
          "unexpected_two_view_attention_fields")
    check(np.isfinite(attention).all() and (attention >= 0).all(), "invalid_attention")
    rows = {}
    for index, name in enumerate(FIT_VIEWS):
        rows[name] = dict(visible=counts(ids[visible[:, index].astype(bool)], support),
                          visible_editable=counts(ids[visible[:, index].astype(bool) & editable], support),
                          positive_attention=counts(ids[attention[:, index] > 0], support),
                          positive_attention_editable=counts(ids[(attention[:, index] > 0) & editable], support))
    return dict(by_view=rows,
                visible_union=counts(ids[np.any(visible, axis=1)], support),
                positive_attention_union=counts(ids[np.any(attention > 0, axis=1)], support),
                positive_attention_editable_union=counts(ids[np.any(attention > 0, axis=1) & editable], support),
                core=counts(fields["core_source_ids"], support),
                fitting_support=counts(fields["fit_support_source_ids"], support),
                positive_weights=counts(ids[fields["weights"] > 0], support),
                actual_saved_edit=counts(changed, support))


def oracle(weights, target_delta, d, support, observed, normal, ell, normal_limit, max_disp):
    # The support objective Hessian is sum(w_S^2) times identity. Projection
    # onto a norm ball is therefore an exact constrained minimum.
    support_weights = weights[support]
    normal_rms_factor = float(np.sqrt(np.mean(weights[normal] ** 2)))
    technical_cap = max_disp / float(weights.max()) if weights.max() else None
    normal_cap = normal_limit / normal_rms_factor if normal_rms_factor else None
    finite_caps = [value for value in (technical_cap, normal_cap) if value is not None]
    cap = min(finite_caps) if finite_caps else None
    denominator = float(support_weights @ support_weights)
    numerator = support_weights @ target_delta[support]
    best = numerator / denominator if denominator else np.zeros(3)
    best_norm = float(np.linalg.norm(best))
    projected = best * cap / best_norm if cap is not None and best_norm > cap else best
    baseline_rmse = distribution(np.linalg.norm(target_delta[support], axis=1))["RMSE_source_unit"]
    baseline_observed = distribution(np.linalg.norm(target_delta[observed], axis=1))["RMSE_source_unit"]

    def summary(vector):
        displacement = weights[:, None] * vector
        residual = target_delta - displacement
        support_stats = distribution(np.linalg.norm(residual[support], axis=1))
        observed_stats = distribution(np.linalg.norm(residual[observed], axis=1))
        norm = float(np.linalg.norm(vector))
        reduction = 1 - support_stats["RMSE_source_unit"] / baseline_rmse
        return dict(vector_world=vector.tolist(), vector_norm_source_unit=norm, vector_norm_over_ell=norm/ell,
                    support=support_stats, observation=observed_stats,
                    support_RMSE_reduction_fraction=reduction,
                    observation_RMSE_strictly_lower=observed_stats["RMSE_source_unit"] < baseline_observed,
                    normal_I_RMS_source_unit=normal_rms_factor*norm, normal_I_RMS_over_ell=normal_rms_factor*norm/ell)

    direction_norm = float(np.linalg.norm(d))
    ray = d / direction_norm if direction_norm else np.zeros(3)
    unconstrained_ray_magnitude = max(0., float(numerator @ ray) / denominator) if denominator else 0.
    ray_magnitude = min(unconstrained_ray_magnitude, cap) if cap is not None else unconstrained_ray_magnitude
    uncovered = support[support_weights == 0]
    missing_only = float(np.linalg.norm(target_delta[uncovered]) / np.sqrt(len(support)))
    bounded = summary(projected)
    return dict(scope="Post-freeze private geometric continuous diagnostic for the fixed nonnegative weights. Ideal world arithmetic ignores mesh contact, rendering and native quantization. No proposal or setting selected with this analysis.",
                unconstrained_shared_vector=summary(best), bounded_shared_vector=bounded,
                bounded_ray_of_actual_solver_vector=summary(ray_magnitude*ray) if direction_norm else None,
                final_ideal_shared_vector=summary(d), support_RMSE_upper_reduction_can_reach_30_percent=bool(
                    bounded["support_RMSE_reduction_fraction"] >= .30),
                weights_zero_on_support_points=len(uncovered), missing_support_RMSE_floor_source_unit=missing_only,
                missing_support_RMSE_floor_over_ell=missing_only/ell,
                maximum_allowed_shared_vector_norm_source_unit=cap,
                cap_from_displacement_budget_source_unit=technical_cap,
                cap_from_normal_I_RMS_source_unit=normal_cap)


def evaluate(args):
    started, cpu = time.perf_counter(), time.process_time()
    freeze_path = owned(absolute(args.freeze))
    frozen = load_json(freeze_path)
    check(frozen["status"] == "proposal_frozen" and 0 < frozen["frozen_epoch"] <= time.time(),
          "valid_proposal_freeze_required")
    freeze_identity = identity(freeze_path)
    payload_path = owned(bound(frozen["payload"]))
    weights_path = owned(bound(frozen["weights"]))
    initial_path = bound(frozen["initial_packet"])
    initial, fields, payload = packet(initial_path), packet(weights_path), packet(payload_path)
    submitted, delta, vector = sparse_field(initial, fields, payload, frozen)
    reader_path, render_path = owned(absolute(args.reader)), owned(absolute(args.render))
    final = actual_file(reader_path, render_path, HERE)
    exact_native(initial, final["data"], submitted, delta)
    writer_identity = None
    if args.writer:
        writer_path = owned(absolute(args.writer))
        writer = load_json(writer_path)
        check(writer["status"] == "saved" and writer["submitted_mode"] == "displacements_world"
              and writer["submitted_source_ids"] == submitted.tolist()
              and bound(writer["submitted_payload"]) == payload_path and bound(writer["output_blend"]) == final["saved"],
              "writer_receipt_does_not_bind_frozen_payload_to_actual_file")
        writer_identity = identity(writer_path)

    # The independent final hash and saved-native checks precede opening any
    # withheld front image or private scoring target.
    check(identity(freeze_path) == freeze_identity, "proposal_freeze_changed_before_heldout_inspection")
    independently_verified_epoch = time.time()
    prior_bind_path = PRIOR / "SOURCE_INPUT_BINDING.json"
    prior_bind = load_json(prior_bind_path)
    prior_initial = {key: bound(row, PRIOR) for key, row in prior_bind["initial"].items()}
    check(prior_bind["initial"]["packet"]["sha256"] == frozen["initial_packet"]["sha256"],
          "frozen_initial_packet_differs_from_007")
    if args.writer:
        check(identity(bound(writer["input_blend"]))["sha256"] == prior_bind["initial"]["blend"]["sha256"],
              "writer_initial_blend_differs_from_007")
    spec = load_json(prior_initial["spec"])
    no_op_path = PRIOR / "CALIBRATION_v2_raw_proposal.json"
    no_op = next(row for row in load_json(no_op_path)["candidates"] if row["alpha"] == 0)
    baseline = actual_file(bound(no_op["reader_receipt"], PRIOR), bound(no_op["render_receipt"], PRIOR), PRIOR)
    exact_native(initial, baseline["data"], np.empty(0, dtype=np.int64), np.empty((0,3)))
    check(no_op["technical_status"] == "pass", "007_no_op_technical_verification_required")
    qa = evaluate_packets(initial_path, final["mesh"], initial_path, prior_initial["spec"],
                          before_state_path=prior_initial["scene"], after_state_path=final["scene"])
    output = owned(absolute(args.output))
    directory = HERE / "private/evaluation" / output.stem
    directory.mkdir(parents=True, exist_ok=True)
    quality_path = directory / "QUALITY.json"
    write(quality_path, qa)
    references = {row["role"].removeprefix("normal_"): row for row in prior_bind["images"]["normal"]}
    holdout_started = time.time()
    metrics = image_metrics({name:str(bound(references[name], PRIOR)) for name in VIEWS},
                            render_views(baseline["render"], references, PRIOR),
                            render_views(final["render"], references, HERE), directory)
    for row in no_op["image"]["per_view"]:
        check(row["absolute_error_sum"] == metrics["per_view"][row["view"]]["baseline_absolute_error_sum"],
              "007_no_op_pixels_do_not_reproduce_baseline_error_" + row["view"])
    private_started = time.time()
    target_binding_path = PRIOR / "SCORING_BINDING.json"
    target = bound(load_json(target_binding_path)["target"], PRIOR)
    target_fields = packet(target)
    check(same_array(target_fields["initial_vertices_world"], initial["vertices_world"])
          and np.array_equal(target_fields["F_source_ids"], initial["F_source_ids"])
          and np.array_equal(target_fields["I_ids"], initial["I_ids"]),
          "private_target_initial_geometry_or_domains_differ")
    score_path = directory / "SCORE.json"
    share = score_packet(final["mesh"], target, score_path, receipt_path=reader_path)
    points = packet(score_path.with_name("SCORE_points.npz"))
    support, F, I = (points[name] for name in ("support_ids", "F_source_ids", "I_ids"))
    changed = points["source_ids"][points["displacement_norm"] > 1e-12]
    ell = float(spec["ell"])
    diagnostics = oracle(fields["weights"], -points["initial_error_world"], vector, support, F,
                         points["normal_editable_ids"], ell, float(spec["normal_editable_RMS_limit"]),
                         min(spec["max_operation_displacement_m"], spec["max_cumulative_displacement_m"]))
    score = dict(share, cycle_id=CYCLE)
    score["displacement_distributions"] = {
        name: distribution(points["displacement_norm"][ids]) for name, ids in (
            ("support_43", support), ("observation_384", F), ("normal_341", points["normal_ids"]),
            ("normal_editable_231", points["normal_editable_ids"]),
            ("outside_editable", np.setdiff1d(points["source_ids"], I)))}
    result = dict(cycle_id=CYCLE, status="measured", unit=share["unit"], ell_source_unit=ell,
                  stage=args.stage, technical_status=qa["status"],
                  restoration_quality_pass=share["restoration_quality_pass"], image_metrics=metrics,
                  geometry=score, coverage=coverage(fields, initial, support, changed), geometry_diagnostics=diagnostics,
                  technical=dict(checks=qa["checks"], geometry=qa["geometry"], transition=qa["transition"],
                                 displacement=qa["displacement"], lengths_over_ell={name:qa["displacement"][name]/ell
                                     for name in LENGTH_FIELDS}),
                  evaluation_provenance=dict(frozen_proposal=freeze_identity, frozen_epoch=frozen["frozen_epoch"],
                      independently_verified_epoch=independently_verified_epoch, holdout_read_started_epoch=holdout_started,
                      private_target_read_started_epoch=private_started, actual_candidate_saved_blend=identity(final["saved"]),
                      actual_candidate_reader_receipt=identity(reader_path), actual_candidate_render_receipt=identity(render_path),
                      actual_candidate_writer_receipt=writer_identity, historical_007_noop_index=identity(no_op_path),
                      historical_007_noop_saved_blend=identity(baseline["saved"]),
                      historical_007_noop_reader_receipt=no_op["reader_receipt"],
                      historical_007_noop_render_receipt=no_op["render_receipt"],
                      current_input_binding=identity(prior_bind_path), private_scoring_binding=identity(target_binding_path),
                      quality=identity(quality_path), score=identity(score_path), exact_frozen_native_readback=True),
                  new_Blender_processes=0, new_model_consumers=0,
                  wall_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu)
    check(identity(freeze_path) == freeze_identity, "proposal_freeze_changed_during_evaluation")
    write(output, result)
    print(json.dumps(dict(status=result["status"], technical=result["technical_status"],
                          restoration=result["restoration_quality_pass"], fitting_views_improved=metrics["fitting_pooled"]["improved"],
                          holdout_improved=metrics["holdout"]["improved"], wall_s=result["wall_s"]), ensure_ascii=False))


def self_test():
    weights = np.array([1., 2., .25, 0.])
    target_delta = np.array([[0., 2., 0.], [0., 5., 0.], [0., 0., 0.], [0., 1., 0.]])
    record = oracle(weights, target_delta, np.array([1., 0., 0.]), np.array([0,1,3]),
                    np.arange(4), np.array([2]), 1., .25, 4.)
    check(record["unconstrained_shared_vector"]["vector_world"] == [0., 2.4, 0.], "synthetic_oracle_wrong")
    check(record["bounded_shared_vector"]["vector_world"] == [0., 1., 0.], "synthetic_normal_cap_wrong")
    check(record["bounded_ray_of_actual_solver_vector"]["vector_world"] == [0., 0., 0.], "synthetic_ray_wrong")
    check(record["weights_zero_on_support_points"] == 1, "synthetic_missing_weight_wrong")
    check(compare_sums(0, 1, 100)["ratio_to_noop"] is None, "synthetic_zero_ratio_wrong")
    print("5 synthetic checks passed, no case data or images read")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", type=Path)
    parser.add_argument("--reader", type=Path)
    parser.add_argument("--render", type=Path)
    parser.add_argument("--writer", type=Path)
    parser.add_argument("--output", type=Path, default=Path("EVALUATION.json"))
    parser.add_argument("--stage", default="first_version")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    elif not all((args.freeze, args.reader, args.render)):
        parser.error("--freeze, --reader and --render are required for actual evaluation")
    else:
        evaluate(args)


if __name__ == "__main__":
    main()
