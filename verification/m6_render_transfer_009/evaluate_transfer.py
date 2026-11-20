"""Score actual saved transfer outputs after all four proposal records are sealed."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
CAT = HERE.parent / "m6_render_response_008"
PRIOR = HERE.parent / "m6_calibration_transfer_007"
sys.path.insert(0, str(HERE))
from common import identity, write
from evaluate import evaluate_packets, packet
from score import NORMAL_RMS_OVER_ELL, distribution, score_packet
import numpy as np

CYCLE = "M6-RENDER-TRANSFER-009"
CASES = {"horse_damage": "damaged", "horse_normal": "normal", "face_damage": "damaged", "face_normal": "normal"}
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
    check(path.is_relative_to(HERE), "artifact_must_belong_to_009_" + str(path))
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
    check(delta.shape == (len(submitted), 3) and np.isfinite(delta).all(), "invalid_sparse_displacements")
    if not len(positive):
        editable = initial["I_ids"]
        check(len(editable) and len(submitted) == 1 and submitted[0] == editable.min(),
              "zero_weights_require_canonical_minimum_editable_placeholder")
        check(not np.any(vector) and not np.any(delta), "zero_weights_require_exact_zero_vector_and_payload")
    else:
        check(np.array_equal(np.sort(submitted), np.sort(positive)),
              "submitted_ids_must_equal_positive_weight_set")
        check(np.allclose(delta, values[submitted, None] * vector, atol=1e-16, rtol=1e-13) if np.any(vector) else not np.any(delta),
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
    if np.any(delta):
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
    return dict(points=len(ids), TP=tp, FP=len(ids)-tp, FN=len(support)-tp, recall=tp/len(support) if len(support) else None)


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
    if not len(support):
        return dict(scope="Continuous support objective is undefined for empty actual damage support.",
                    support_points=0, support_RMSE_upper_reduction_can_reach_30_percent=None,
                    weights_zero_on_support_points=0, missing_support_RMSE_floor_source_unit=None,
                    missing_support_RMSE_floor_over_ell=None)
    support_weights = weights[support]
    normal_rms_factor = float(np.sqrt(np.mean(weights[normal] ** 2))) if len(normal) else 0.
    technical_cap = max_disp / float(weights.max()) if weights.max() else None
    normal_cap = normal_limit / normal_rms_factor if normal_rms_factor else None
    finite_caps = [value for value in (technical_cap, normal_cap) if value is not None]
    cap = min(finite_caps) if finite_caps else None
    denominator = float(support_weights @ support_weights)
    numerator = support_weights @ target_delta[support]
    best = numerator / denominator if denominator else np.zeros(3)
    best_norm = float(np.linalg.norm(best))
    projected = best * cap / best_norm if cap is not None and best_norm > cap else best
    baseline_rmse = distribution(np.linalg.norm(target_delta[support], axis=1), ell)["RMSE_source_unit"]
    baseline_observed = distribution(np.linalg.norm(target_delta[observed], axis=1), ell)["RMSE_source_unit"]

    def summary(vector):
        displacement = weights[:, None] * vector
        residual = target_delta - displacement
        support_stats = distribution(np.linalg.norm(residual[support], axis=1), ell)
        observed_stats = distribution(np.linalg.norm(residual[observed], axis=1), ell)
        norm = float(np.linalg.norm(vector))
        reduction = 1 - support_stats["RMSE_source_unit"] / baseline_rmse if baseline_rmse else None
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
                    bounded["support_RMSE_reduction_fraction"] is not None and bounded["support_RMSE_reduction_fraction"] >= .30),
                weights_zero_on_support_points=len(uncovered), missing_support_RMSE_floor_source_unit=missing_only,
                missing_support_RMSE_floor_over_ell=missing_only/ell,
                maximum_allowed_shared_vector_norm_source_unit=cap,
                cap_from_displacement_budget_source_unit=technical_cap,
                cap_from_normal_I_RMS_source_unit=normal_cap)



def reference_rows(render):
    return {row["specification"]["name"]: {
        "camera": {key: row[key] for key in CAMERA_KEYS},
        "image": row["image"],
    } for row in render["views"]}


def check_proposal(frozen, initial_root):
    check(frozen["status"] == "proposal_frozen" and 0 < frozen["frozen_epoch"] <= time.time(),
          "valid_proposal_freeze_required")
    payload_path = bound(frozen["payload"], initial_root)
    weights_path = bound(frozen["weights"], initial_root)
    initial_path = bound(frozen["initial_packet"], initial_root)
    initial, fields, payload = packet(initial_path), packet(weights_path), packet(payload_path)
    submitted, delta, vector = sparse_field(initial, fields, payload, frozen)
    return initial_path, initial, fields, payload_path, submitted, delta, vector


def inspect_final(reader, render, writer, root, initial, initial_blend, payload_path, submitted, delta):
    final = actual_file(reader, render, root)
    exact_native(initial, final["data"], submitted, delta)
    write_record = load_json(writer)
    check(write_record["status"] == "saved" and write_record["submitted_mode"] == "displacements_world"
          and write_record["submitted_source_ids"] == submitted.tolist()
          and bound(write_record["submitted_payload"], root) == payload_path
          and bound(write_record["output_blend"], root) == final["saved"],
          "writer_receipt_does_not_bind_frozen_payload_to_actual_file")
    check(identity(bound(write_record["input_blend"], root))["sha256"] == identity(initial_blend)["sha256"],
          "writer_initial_blend_differs_from_case_baseline")
    return final


def analyse(*, case_id, condition, frozen, freeze_path, initial_path, initial, initial_scene, spec_path,
            fields, submitted, delta, vector, final, baseline, reference_rows_by_view, reference_root,
            target_binding, target_root, output, evidence, reader, target_reference=None, legacy_baseline=None, final_root=HERE):
    started, cpu = time.perf_counter(), time.process_time()
    freeze_identity = identity(freeze_path)
    baseline_same = exact_native(initial, baseline["data"], np.empty(0, dtype=np.int64), np.empty((0, 3)))
    spec = load_json(spec_path)
    ell = float(spec["ell"])
    check(np.isfinite(ell) and ell > 0, "invalid_current_case_ell")
    if "ell" in frozen:
        check(frozen["ell"] == ell, "frozen_proposal_and_case_spec_ell_mismatch")
    intended_limit = ell * NORMAL_RMS_OVER_ELL
    check(spec.get("normal_editable_RMS_limit", intended_limit) == intended_limit, "normal_limit_changed_in_case_spec")
    qa = evaluate_packets(initial_path, final["mesh"], initial_path, spec_path,
                          before_state_path=initial_scene, after_state_path=final["scene"])
    output = owned(output)
    directory = output.parent / output.stem
    directory.mkdir(parents=True, exist_ok=True)
    quality_path = directory / "QUALITY.json"
    write(quality_path, qa)

    check(identity(freeze_path) == freeze_identity, "frozen_proposal_changed_before_holdout")
    independently_verified_epoch = time.time()
    holdout_started = time.time()
    images = {name: str(bound(reference_rows_by_view[name]["image"], reference_root)) for name in VIEWS}
    metrics = image_metrics(images, render_views(baseline["render"], reference_rows_by_view, reference_root),
                            render_views(final["render"], reference_rows_by_view, final_root), directory)
    if legacy_baseline:
        for row in legacy_baseline:
            check(row["absolute_error_sum"] == metrics["per_view"][row["view"]]["baseline_absolute_error_sum"],
                  "legacy_007_no_op_pixels_do_not_reproduce_baseline_" + row["view"])
    private_started = time.time()
    target = bound(target_binding, target_root)
    target_fields = packet(target)
    check(same_array(target_fields["initial_vertices_world"], initial["vertices_world"])
          and np.array_equal(target_fields["F_source_ids"], initial["F_source_ids"])
          and np.array_equal(target_fields["I_ids"], initial["I_ids"]),
          "private_target_initial_geometry_or_domains_differ")
    if target_reference is not None:
        check(same_array(target_fields["clean_vertices_world"], target_reference["data"]["vertices_world"])
            and np.array_equal(target_fields["source_ids"], target_reference["data"]["source_ids"]),
            "private_normal_target_differs_from_reference_saved_readback")
    score_path = directory / "SCORE.json"
    score = score_packet(final["mesh"], target, score_path, ell=ell, condition=condition, receipt_path=reader)
    points = packet(score_path.with_name("SCORE_points.npz"))
    support, F, I = (points[name] for name in ("support_ids", "F_source_ids", "I_ids"))
    initial_native, actual_native = initial["vertices_local"], final["data"]["vertices_local"]
    changed = points["source_ids"][np.any(initial_native.view(np.uint32) != actual_native.view(np.uint32), axis=1)]
    normal = points["normal_editable_ids"]
    diagnostics = oracle(fields["weights"], -points["initial_error_world"], vector, support, F, normal, ell,
                         intended_limit, min(spec["max_operation_displacement_m"], spec["max_cumulative_displacement_m"]))
    names = score["domain_names"]
    score["displacement_distributions"] = {
        name: distribution(points["displacement_norm"][ids], ell) for name, ids in (
            (names["support"], support), (names["observation"], F), (names["normal"], points["normal_ids"]),
            (names["normal_editable"], normal), ("outside_editable", np.setdiff1d(points["source_ids"], I)))}
    native_zero = same_array(initial_native, actual_native)
    zero_movement = not len(changed) and not np.any(points["displacement_norm"])
    no_operation = not np.any(delta) and native_zero and zero_movement
    independent_zero = all(row["baseline_absolute_error_sum"] == 0 for row in metrics["per_view"].values())
    final_zero = all(row["final_absolute_error_sum"] == 0 for row in metrics["per_view"].values())
    technical_pass = qa["status"] == "pass"
    normal_checks = dict(full_source_native_unchanged=native_zero, actual_changes_zero=zero_movement,
                         all_three_final_RGB_sums_zero=final_zero, technical_QA_pass=technical_pass)
    damage_checks = dict(score["checks"], technical_QA_pass=technical_pass)
    gates = normal_checks if condition == "normal" else damage_checks
    result = dict(cycle_id=CYCLE, case_id=case_id, condition=condition, status="measured",
                  unit=score["unit"], ell_source_unit=ell, technical_status=qa["status"],
                  restoration_quality_pass=score["restoration_quality_pass"], acceptance_checks=gates,
                  case_pass=bool(all(gates.values())), operation_status="zero_operation" if no_operation else "modified",
                  normal_reference_diagnostic=dict(independent_baseline_render_difference_present=not independent_zero,
                    final_render_difference_present=not final_zero,
                    per_view_baseline_absolute_error_sum={name: row["baseline_absolute_error_sum"] for name, row in metrics["per_view"].items()},
                    note="Independent current and normal render differences are reported without a tolerance substitution.") if condition == "normal" else None,
                  image_metrics=metrics, geometry=score, coverage=coverage(fields, initial, support, changed),
                  geometry_diagnostics=diagnostics,
                  technical=dict(checks=qa["checks"], geometry=qa["geometry"], transition=qa["transition"],
                                 displacement=qa["displacement"], lengths_over_ell={name: qa["displacement"][name]/ell for name in LENGTH_FIELDS}),
                  evaluation_provenance=dict(evidence, frozen_proposal=freeze_identity, frozen_epoch=frozen["frozen_epoch"],
                      independently_verified_epoch=independently_verified_epoch, holdout_read_started_epoch=holdout_started,
                      private_target_read_started_epoch=private_started, actual_candidate_saved_blend=identity(final["saved"]),
                      actual_baseline_saved_blend=identity(baseline["saved"]),
                      quality=identity(quality_path), score=identity(score_path), exact_frozen_native_readback=True,
                      exact_actual_baseline_native=baseline_same, private_target=identity(target)),
                  new_Blender_processes=0, new_model_consumers=0,
                  wall_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu)
    check(identity(freeze_path) == freeze_identity, "proposal_freeze_changed_during_evaluation")
    write(output, result)
    return result


def all_case_seal(path):
    seal = load_json(owned(path))
    check(seal["status"] == "all_cases_frozen" and 0 < seal["frozen_epoch"] <= time.time(),
          "all_four_proposals_must_be_frozen_before_evaluation")
    rows = {row["case_id"]: row for row in seal["cases"]}
    check(len(seal["cases"]) == len(rows) and set(rows) == set(CASES),
          "sealed_case_ids_must_be_exact_fixed_four")
    for case_id, row in rows.items():
        record = owned(bound(row["proposal"]))
        frozen = load_json(record)
        check(row["condition"] == CASES[case_id] and frozen["case_id"] == case_id
            and row["status"] == frozen["status"] and frozen["status"] in ("proposal_frozen", "generation_failed")
            and 0 < frozen["frozen_epoch"] <= seal["frozen_epoch"], "invalid_fixed_case_terminal_freeze_" + case_id)
        if frozen["status"] == "proposal_frozen":
            for key in ("payload", "weights", "initial_packet"):
                owned(bound(frozen[key]))
    return seal, rows


def evaluate_case(args):
    started, cpu = time.perf_counter(), time.process_time()
    seal_path = owned(absolute(args.all_freeze))
    seal, rows = all_case_seal(seal_path)
    seal_identity = identity(seal_path)
    row = rows[args.case]
    freeze_path = owned(bound(row["proposal"]))
    frozen = load_json(freeze_path)
    output = owned(absolute(args.output))
    if row["status"] == "generation_failed":
        result = dict(cycle_id=CYCLE, case_id=args.case, condition=row["condition"], status="generation_failed",
                      case_pass=False, technical_status=None, restoration_quality_pass=None,
                      evaluation_provenance=dict(all_cases_freeze=seal_identity, case_failure=identity(freeze_path)),
                      new_Blender_processes=0, new_model_consumers=0,
                      wall_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu)
        write(output, result)
        return result
    check(args.binding and args.final, "bound_case_reference_baseline_and_final_required")
    binding_path, final_path = owned(absolute(args.binding)), owned(absolute(args.final))
    check(owned(bound(row["evaluation_binding"])) == binding_path, "private_evaluation_binding_changed")
    binding = load_json(binding_path)
    check(binding["case_id"] == args.case and binding["condition"] == row["condition"], "evaluation_case_label_changed")
    initial_path, initial, fields, payload_path, submitted, delta, vector = check_proposal(frozen, HERE)
    initial_refs = {key: owned(bound(descriptor)) for key, descriptor in binding["initial"].items()}
    check(initial_path == initial_refs["packet"], "frozen_proposal_not_bound_to_case_initial_packet")

    candidate = load_json(final_path)["candidate"]
    reader, render, writer = (owned(bound(candidate[key + "_receipt"])) for key in ("reader", "render", "writer"))
    final = inspect_final(reader, render, writer, HERE, initial, initial_refs["blend"], payload_path, submitted, delta)
    ref_config = binding["reference"]
    ref_render_path = owned(bound(ref_config["render_receipt"]))
    if ref_config.get("reader_receipt"):
        target_reference = actual_file(owned(bound(ref_config["reader_receipt"])), ref_render_path, HERE)
        ref_render = target_reference["render"]
    else:
        target_reference = None
        ref_render = load_json(ref_render_path)
        check(ref_render["status"] == "rendered_actual_saved_full_character"
              and ref_render["scene_changes_saved"] is False, "invalid_reference_render_receipt")
    baseline = actual_file(owned(bound(binding["baseline"]["reader_receipt"])),
                           owned(bound(binding["baseline"]["render_receipt"])), HERE)
    check(baseline["saved"] == initial_refs["blend"], "baseline_render_not_bound_to_actual_case_initial_blend")
    check(bound(ref_render["current_blend"]) != baseline["saved"], "reference_and_current_must_be_separately_saved")
    refs = reference_rows(ref_render)
    check(set(refs) == set(VIEWS) and len(ref_render["views"]) == len(VIEWS), "reference_must_include_exact_three_views")
    check(identity(seal_path) == seal_identity, "all_case_freeze_changed_before_reveal")
    evidence = dict(all_case_freeze=seal_identity, all_case_frozen_epoch=seal["frozen_epoch"], case_evaluation_binding=identity(binding_path),
        actual_candidate_reader_receipt=identity(reader), actual_candidate_render_receipt=identity(render), actual_candidate_writer_receipt=identity(writer),
        actual_reference_render_receipt=identity(ref_render_path), final_index=identity(final_path))
    return analyse(case_id=args.case, condition=row["condition"], frozen=frozen, freeze_path=freeze_path, initial_path=initial_path, initial=initial,
        initial_scene=initial_refs["scene"], spec_path=initial_refs["spec"], fields=fields, submitted=submitted, delta=delta, vector=vector,
        final=final, baseline=baseline, reference_rows_by_view=refs, reference_root=HERE, target_binding=binding["target"], target_root=HERE,
        output=output, evidence=evidence, reader=reader, target_reference=target_reference)


CAT_MANIFEST_SHA256 = "459e9b2e533985f8e6e5079d87b1cf846b7068ad011725076b059975f0b65f4b"


def archived_cat(output):
    manifest_path = CAT / "MANIFEST.json"
    check(identity(manifest_path)["sha256"] == CAT_MANIFEST_SHA256, "archived_008_manifest_changed")
    manifest = {row["path"]: row for row in load_json(manifest_path)["files"]}
    audited = {}
    for name in ("PROPOSAL_FREEZE.json", "FINAL.json", "EVALUATION.json",
                 "OPTIMIZATION_EQUIVALENCE.json", "OPTIMIZED_SOLUTION.json"):
        audited[name] = bound(manifest[name], CAT)
    freeze_path = audited["PROPOSAL_FREEZE.json"]
    frozen = load_json(freeze_path)
    initial_path, initial, fields, payload, submitted, delta, vector = check_proposal(frozen, CAT)
    optimized = load_json(audited["OPTIMIZED_SOLUTION.json"])
    optimized_payload = packet(bound(optimized["payload"], CAT))
    check(same_array(submitted, optimized_payload["source_ids"]) and same_array(delta, optimized_payload["displacements_world"]),
          "archived_008_compiled_payload_differs_from_frozen_nonzero_proposal")
    check(np.any(vector) and np.any(delta) and len(submitted) == 131, "archived_008_nonzero_fixture_changed")
    candidate = load_json(audited["FINAL.json"])["candidate"]
    reader, render, writer = (bound(candidate[key + "_receipt"], CAT) for key in ("reader", "render", "writer"))
    binding = load_json(PRIOR / "SOURCE_INPUT_BINDING.json")
    initial_refs = {key: bound(descriptor, PRIOR) for key, descriptor in binding["initial"].items()}
    check(initial_path == initial_refs["packet"], "archived_008_frozen_initial_packet_changed")
    final = inspect_final(reader, render, writer, CAT, initial, initial_refs["blend"], payload, submitted, delta)
    no_op_index = PRIOR / "CALIBRATION_v2_raw_proposal.json"
    no_op = next(row for row in load_json(no_op_index)["candidates"] if row["alpha"] == 0)
    baseline = actual_file(bound(no_op["reader_receipt"], PRIOR), bound(no_op["render_receipt"], PRIOR), PRIOR)
    check(no_op["technical_status"] == "pass", "archived_007_no_op_technical_verification_required")
    refs = {row["role"].removeprefix("normal_"): dict(camera=row["camera"], image=row)
            for row in binding["images"]["normal"]}
    target_file = PRIOR / "SCORING_BINDING.json"
    result = analyse(case_id="archived_cat_008", condition="damaged", frozen=frozen, freeze_path=freeze_path,
                     initial_path=initial_path, initial=initial, initial_scene=initial_refs["scene"], spec_path=initial_refs["spec"],
                     fields=fields, submitted=submitted, delta=delta, vector=vector, final=final, baseline=baseline,
                     reference_rows_by_view=refs, reference_root=PRIOR,
                     target_binding=load_json(target_file)["target"], target_root=PRIOR, output=output,
                     evidence=dict(archived_008_manifest=identity(manifest_path), old_actual_evaluation=identity(audited["EVALUATION.json"]),
                         archived_008_compiled_payload=identity(bound(optimized["payload"], CAT)),
                         baseline_007_no_op=identity(no_op_index), evaluation_scope="Historical archived 008 fixture only."),
                     reader=reader, legacy_baseline=no_op["image"]["per_view"], final_root=CAT)
    old = load_json(audited["EVALUATION.json"])
    checks = {key: result[key] == old[key] for key in
              ("technical_status", "restoration_quality_pass", "coverage", "technical", "geometry_diagnostics")}
    for key in ("per_view", "fitting_pooled", "holdout", "difference_rule"):
        checks["image_metrics." + key] = result["image_metrics"][key] == old["image_metrics"][key]
    for key in ("unit", "checks", "metrics", "normal_editable_misedit", "normal_all_misedit", "outside_editable_displacement",
                "changed_vertices_world_above_1e_12_source_unit", "depth_and_axis_observations", "thresholds", "displacement_distributions"):
        checks["geometry." + key] = result["geometry"][key] == old["geometry"][key]
    checks["archived_cat_nonzero_exact_native"] = result["evaluation_provenance"]["exact_frozen_native_readback"]
    checks["archived_cat_acceptance_pass"] = result["case_pass"]
    return checks, result


def rejection_control(action, expected_error):
    try:
        action()
    except ValueError as error:
        return str(error) == expected_error
    return False


def zero_controls(directory):
    ids = np.arange(5, dtype=np.int64)
    vertices = np.zeros((5,3), dtype=np.float32)
    initial = dict(source_ids=ids, I_ids=np.array([3,2]), F_source_ids=np.array([1,2,3]),
                   B0_ids=np.array([0,1]), B1_ids=np.array([4]), protected_ids=np.array([0,1,4]),
                   vertices_local=vertices, vertices_world=vertices.astype(np.float64), matrix_world=np.eye(4),
                   poly_offsets=np.array([0,3]), poly_vertices=np.array([1,2,3]),
                   faces=np.array([[1,2,3]]), triangle_polygon_ids=np.array([0]))
    fields = dict(source_ids=ids, weights=np.zeros(len(ids)))
    frozen = dict(displacement_vector_world=[0.,0.,0.])
    placeholder = dict(source_ids=np.array([2]), displacements_world=np.zeros((1,3)))
    submitted, delta, vector = sparse_field(initial, fields, placeholder, frozen)
    checks = dict(canonical_minimum_editable_id_accepted=submitted.tolist() == [2] and not np.any(delta) and not np.any(vector),
                  exact_native_zero_accepted=exact_native(initial, initial, submitted, delta))
    for name, candidate in (("protected", [1]), ("outside_index", [9]), ("noncanonical_editable", [3]),
                            ("missing", []), ("multiple", [2,3])):
        patch = dict(source_ids=np.array(candidate, dtype=np.int64), displacements_world=np.zeros((len(candidate),3)))
        checks["rejected_" + name + "_placeholder"] = rejection_control(
            lambda: sparse_field(initial, fields, patch, frozen), "zero_weights_require_canonical_minimum_editable_placeholder")
    forged = dict(placeholder, displacements_world=np.array([[1e-20,0.,0.]]))
    checks["rejected_forged_nonzero_placeholder_payload"] = rejection_control(
        lambda: sparse_field(initial, fields, forged, frozen), "zero_weights_require_exact_zero_vector_and_payload")
    checks["rejected_forged_nonzero_frozen_vector"] = rejection_control(
        lambda: sparse_field(initial, fields, placeholder, dict(displacement_vector_world=[1e-20,0.,0.])),
        "zero_weights_require_exact_zero_vector_and_payload")
    moved = vertices.copy()
    moved[2,1] = 1e-7
    checks["rejected_actual_native_change_for_zero_placeholder"] = rejection_control(
        lambda: exact_native(initial, dict(initial, vertices_local=moved), submitted, delta), "saved_native_not_exact_frozen_payload")

    directory.mkdir(parents=True, exist_ok=True)
    packet_path, target_path = directory/"actual.npz", directory/"clean.npz"
    np.savez_compressed(packet_path, **initial)
    np.savez_compressed(target_path, clean_vertices_world=initial["vertices_world"],
        initial_vertices_world=initial["vertices_world"], source_ids=ids,
        F_source_ids=initial["F_source_ids"], I_ids=initial["I_ids"], support_ids=np.empty(0,dtype=np.int64))
    score = score_packet(packet_path, target_path, directory/"SCORE.json", ell=.02, condition="normal")
    empty = score["metrics"]["support_0"]
    checks["normal_empty_support_and_null_recovery"] = empty["before"]["points"] == empty["after"]["points"] == 0 and (
        empty["before"]["RMSE_source_unit"] is empty["after"]["RMSE_source_unit"] is empty["RMSE_reduction_fraction"] is None)
    checks["normal_unrated_damage_gate"] = score["restoration_quality_pass"] is score["checks"]["support_RMSE_decreases_at_least_30_percent"] is None
    checks["normal_zero_misedit_measured"] = score["normal_editable_misedit"]["RMSE_source_unit"] == 0
    checks["empty_support_recall_is_undefined"] = counts(np.empty(0,dtype=np.int64), np.empty(0,dtype=np.int64))["recall"] is None
    checks["normal_oracle_is_undefined"] = oracle(fields["weights"], initial["vertices_world"], vector,
        np.empty(0,dtype=np.int64), initial["F_source_ids"], initial["I_ids"], .02, .02*NORMAL_RMS_OVER_ELL, .02)[
        "support_RMSE_upper_reduction_can_reach_30_percent"] is None
    checks["zero_baseline_image_ratio_is_undefined"] = compare_sums(0, 0, 100)["ratio_to_noop"] is None
    damaged = initial["vertices_world"].copy()
    damaged[1,0] = .001
    support_target = directory / "support_quantization.npz"
    np.savez_compressed(support_target, clean_vertices_world=initial["vertices_world"],
        initial_vertices_world=damaged, source_ids=ids, F_source_ids=initial["F_source_ids"],
        I_ids=initial["I_ids"], support_ids=np.array([1,2]))
    damage_score = score_packet(packet_path, support_target, directory/"SCORE_quantized.json", ell=.02, condition="damaged")
    checks["support_keeps_quantized_and_protected_source_damage"] = (
        damage_score["metrics"]["support_2"]["before"]["points"] == 2
        and damage_score["support_provenance"]["registered_support_quantized_to_zero_points"] == 1
        and damage_score["support_provenance"]["registered_support_outside_editable_points"] == 1)
    return checks


def preflight():
    started, cpu = time.perf_counter(), time.process_time()
    directory = HERE / "private/evaluation_preflight"
    if (HERE / "ZERO_CAT_PREFLIGHT.json").exists():
        archive = directory / ("prior_pass_" + str(len(list(directory.glob("prior_pass_*.json")))) + ".json")
        archive.write_bytes((HERE / "ZERO_CAT_PREFLIGHT.json").read_bytes())
        directory = directory / ("run_" + archive.stem.removeprefix("prior_pass_"))
    controls = zero_controls(directory/"zeros")
    historical_path = directory/"ARCHIVED_CAT_REEVALUATION.json"
    historical, archived = archived_cat(historical_path)
    checks = {**controls, **historical}
    result = dict(cycle_id=CYCLE, status="pass" if all(checks.values()) else "fail", checks=checks,
                  passed=sum(checks.values()), total=len(checks),
                  controls_passed=sum(controls.values()), controls_total=len(controls),
                  archived_cat_passed=sum(historical.values()), archived_cat_total=len(historical),
                  archived_cat_reevaluation=identity(historical_path), archived_original=identity(CAT/"EVALUATION.json"),
                  archived_cat_support_reduction=archived["geometry"]["metrics"]["support_43"]["RMSE_reduction_fraction"],
                  allowed_scope="Synthetic zero/rejection controls and archived 008 actual readback, images and scoring only.",
                  no_new_case_holdout_or_target_read=True, new_Blender_processes=0, new_model_consumers=0,
                  wall_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu)
    write("ZERO_CAT_PREFLIGHT.json", result)
    print(json.dumps({key: result[key] for key in ("status", "passed", "total", "controls_passed", "archived_cat_passed")}))
    check(result["status"] == "pass", "zero_and_archived_cat_preflight_failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cat-preflight", action="store_true")
    parser.add_argument("--case", choices=tuple(CASES))
    parser.add_argument("--all-freeze", default="ALL_PROPOSALS_FREEZE.json")
    parser.add_argument("--binding")
    parser.add_argument("--final")
    parser.add_argument("--output")
    args = parser.parse_args()
    if args.cat_preflight:
        preflight()
    else:
        if args.case is None or args.output is None:
            parser.error("--case and --output required for sealed case evaluation")
        result = evaluate_case(args)
        print(json.dumps({key: result[key] for key in ("case_id", "status", "case_pass", "technical_status", "restoration_quality_pass")}))


if __name__ == "__main__":
    main()
