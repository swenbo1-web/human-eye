"""Verify reopened 016 results and seal all approach-specific evidence before delivery."""
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import HERE, identity, measure, read
from engine import artifact
from pixel_band import load_pixel_band, residual_vector
from presentation import build_presentation
from quality import geometry_quality
from study import ORDER, RULES, check_registration
from study_io import (CYCLE, OLD, PRIVATE, REVIEW, SHARED, TOPOLOGY, exact, fresh, load_npz,
                      pixels, require)
import numpy as np


def finite_world_quantization(before, after, payload, spec):
    ids, motion = payload["source_ids"], payload["displacements_world"]
    indices = np.flatnonzero(np.any(motion != 0., axis=1))
    affected = ids[indices]
    matrix = before["matrix_world"]
    expected = before["vertices_local"].copy()
    requested = before["vertices_world"][ids] + motion
    inverse = np.linalg.inv(matrix)
    expected[affected] = (requested[indices] @ inverse[:3, :3].T + inverse[:3, 3]).astype(np.float32)
    error = float(np.linalg.norm(after["vertices_world"][ids] - requested, axis=1).max())
    return dict(actual_native_equals_quantized_payload=exact(expected, after["vertices_local"]),
                max_world_save_quantization_error=error,
                within_public_save_precision=error <= spec["world_preservation_tol"])


def render_hash(array):
    value = np.ascontiguousarray(array)
    return hashlib.sha256(str(value.dtype).encode() + str(value.shape).encode() + value.tobytes()).hexdigest()


def inspect_endpoint(record, source, array, before, spec, scenes, method):
    endpoint_path = require(record["endpoint"])
    endpoint = read(endpoint_path)
    run = endpoint_path.parent
    if record["returncode"] != 0 or endpoint["status"] != "saved_reopened_and_rendered":
        raise ValueError("incomplete_native_endpoint")
    after = load_npz(endpoint["reopened"]["readback"])
    scene = read(require(endpoint["reopened"]["scene"]))
    geometry = geometry_quality(before, after, array, spec, scenes, scene)
    field = load_npz(endpoint["payload"])
    readback_binding = finite_world_quantization(before, after, field, spec)
    actual = endpoint["rendered"]["geometry_hashes"]
    expected = {f"{name}_sha256": render_hash(after[key]) for name, key in {
        "vertices_world": "vertices_world", "native_coordinates": "vertices_local",
        "actual_loop_triangles": "faces"}.items()}
    scene_receipt = read(require(endpoint["reopened"]["receipt"]))
    writer = read(require(endpoint["written"]["receipt"]))
    exact_scene = scenes["signature_sha256"] == scene["signature_sha256"]
    checks = dict(same_initial=endpoint["initial"] == source["initial"] == endpoint["written"]["input_blend"],
        actual_native_payload=readback_binding["actual_native_equals_quantized_payload"],
        world_save_precision=readback_binding["within_public_save_precision"],
        domain_outside_native_bitwise=geometry["checks"]["outside_I_local_float32_bitwise"],
        native_topology_and_transform=all(exact(before[key], after[key]) for key in TOPOLOGY),
        complete_scene_preserved=exact_scene, independent_read=scene_receipt["writer_arrays_or_receipts_read"] is False,
        edit_did_not_clamp_or_substitute=writer["clamping_or_direction_substitution"] is False,
        rendered_independently_read_geometry=actual == expected,
        render_and_read_match_written_file=endpoint["written"]["blend"] == endpoint["rendered"]["blend"] == endpoint["reopened"]["blend"],
        read_guard_never_needed_to_block_inputs=not endpoint["denied_reads"])
    fit = read(require(endpoint["fit"]))
    view_abs = {}
    final_rgb = {}
    for final, template in zip(endpoint["final_views"], source["reference"], strict=True):
        if final["role"] != template["role"] or final["camera"] != template["camera"]:
            raise ValueError("unmatched_final_RGB")
        rgb = pixels(final)
        final_rgb[final["role"]] = rgb
        view_abs[final["role"]] = int(np.abs(rgb.astype(np.int16) - pixels(template)).sum(dtype=np.int64))
    wall = record["wall_s"]
    timings = endpoint["timings"]
    result = dict(native_pass=all(checks.values()), checks=checks, geometry=geometry,
        readback_binding=readback_binding, per_view_descriptive_absolute_RGB_DN_sum=view_abs,
        fitted_geometry_optimizer=fit["fit"]["optimizer"], public_location=fit["localization"]["center_source_id"],
        T_wall_s=wall, breakdown=timings, subprocess_startup_receipts_and_remaining_wall_s=
            wall - sum(row["wall_s"] for row in timings.values()),
        numerical_processes=1, fresh_initial_fit_count=1, response_work_count=0,
        Blend_launches=3, final_frames=2, extra_probe_frames=0,
        final_render_native=endpoint["rendered"]["views"])
    if method == "response":
        update_receipt = read(run / "UPDATE.json")
        update = update_receipt["update"]
        probe_batch = read(require(update_receipt["batch_receipt"]))
        band = load_pixel_band(require(update_receipt["band"]))
        residual = residual_vector(final_rgb, band)
        result.update(response_state=update["status"], image_response_rank=update["image_response_rank"],
            combined_response_rank=update["rank"], response_outer_counts=update["counts"],
            response_work_count=1, Blend_launches=3 + probe_batch["Blender_launches"],
            extra_probe_frames=probe_batch["rendered_frames"], reused_probe_frames=probe_batch["reused_rendered_frames"],
            rendered_probe_cases=probe_batch["cases"], final_local_signed_RGB_squared=float(np.dot(residual, residual)),
            candidate_coordinate_payload_binding=update_receipt["final_payload"] == endpoint["payload"])
        if not result["candidate_coordinate_payload_binding"]:
            raise ValueError("final_response_update_differs_from_submitted_blender_payload")
    require(endpoint["written"]["blend"])
    return result, endpoint


def legacy_controls(ends):
    archive_index = {row["path"]: row for row in read(OLD / "MANIFEST.json")["files"]}

    def archived_npz(relative):
        file = OLD / relative
        tracked = archive_index[relative]
        if identity(file) != dict(tracked, path=str(file)):
            raise ValueError("015_archived_equivalence_bytes_changed")
        with np.load(file, allow_pickle=False) as array:
            return {key: array[key] for key in array.files}

    old_payload = archived_npz("private/runs/damage_B/payload.npz")
    old_native = archived_npz("private/runs/damage_B/reopened/readback.npz")
    origin = {method: load_npz(endpoint["origin"]) for method, endpoint in ends.items()}
    current_native = load_npz(ends["geometry"]["reopened"]["readback"])
    return dict(geometry_equals_015_public_route_payload=all(exact(old_payload[key], origin["geometry"][key])
                 for key in ("source_ids", "displacements_world")),
        fresh_rerun_origins_equal=all(exact(origin["geometry"][key], origin["response"][key])
            for key in ("source_ids", "displacements_world")),
        geometry_equals_015_public_route_native=all(exact(old_native[key], current_native[key])
            for key in (*TOPOLOGY, "vertices_local", "vertices_world", "faces", "triangle_polygon_ids")),
        stage="after both candidates saved, independently reopened and rendered",
        scored_truth_or_oracle_used=False)


def historical():
    path = OLD / "COSTS.json"
    cost = read(path)
    prep = {row["label"]: row["wall_s"] for row in cost["outer_phases"]
            if row["label"] in ("prepare_001", "prepare_resume_001")}
    return dict(source_015_costs=identity(path), prior_acquisition_shell=cost["acquisition_shell"],
                prior_prepare_attempts=prep, prior_all_asset_and_case_preparation_wall_s=sum(prep.values()),
                prior_broad_outer_all_phases_wall_s=cost["outer_measured_wall_s"],
                scope="Historic 015 preparation covered multiple aspects including controls; not attributable to this single hot reuse; never in 016 C or T.")


def verify_archive(rules):
    if identity(OLD / "MANIFEST.json") != rules["source_from_015"]:
        raise ValueError("015_manifest_changed")
    for ref in rules["public_sources"].values():
        path = OLD / ref["path"]
        if identity(path) != dict(ref, path=str(path)):
            raise ValueError("015_public_source_changed")


def private_inventory():
    return [identity(path) for path in sorted(PRIVATE.rglob("*")) if path.is_file()
            and path.name not in ("SEALED.json", "INVENTORY.json")]


def deliver():
    timings = {}
    rules, assignment = read(RULES), read(ORDER)
    check_registration(rules, assignment)
    executed = read(PRIVATE / "EXECUTED.json")
    prepared = read(PRIVATE / "PREPARED.json")
    source = read(require(prepared["source"]))
    results, ends = {}, {}
    with measure(timings, "post_candidate_technical_verification"):
        verify_archive(rules)
        array = load_npz(source["public_packet"])
        before = load_npz(source["initial_mesh"])
        spec = read(require(source["spec"]))
        scenes = read(require(source["initial_scene"]))
        for method, record in executed["results"].items():
            results[method], ends[method] = inspect_endpoint(record, source, array, before, spec, scenes, method)
        archive_equivalence = legacy_controls(ends)
        if sum(row["final_frames"] + row["extra_probe_frames"] for row in results.values()) != 16:
            raise ValueError("frozen_total_frame_count_mismatch")
        old_cost = historical()

    with measure(timings, "neutral_presentation"):
        numbering = assignment["presentation"]
        descriptor = dict(cycle_id=CYCLE, output_dir=str(REVIEW),
            panels={"reference": source["reference"], "before": source["current"],
                    **{number: ends[method]["final_views"] for number, method in numbering.items()}},
            models={number: ends[method]["written"]["blend"] for number, method in numbering.items()},
            crops={role: [box[key] for key in ("left", "top", "right", "bottom")] for role, box in source["crops"].items()}, local_scale=rules["presentation"]["local_scale"])
        descriptor_path = PRIVATE / "PRESENTATION_INPUT.json"
        presentation_path = PRIVATE / "PRESENTATION.json"
        if descriptor_path.exists():
            if read(descriptor_path) != descriptor:
                raise ValueError("recovery_would_change_the_neutral_presentation")
            panels = read(presentation_path)
            board_images = [board["image"] for board in panels["boards"].values()]
            for ref in (*board_images, *panels["models"].values()):
                require(ref)
        else:
            fresh(descriptor_path, descriptor)
            panels = build_presentation(descriptor)
            fresh(presentation_path, panels)

    with measure(timings, "inventory_and_cost_assembly"):
        recovery = read(PRIVATE / "RECOVERY.json")
        C = prepared["shared_wall_s"]
        T1, T2 = (results[method]["T_wall_s"] for method in ("geometry", "response"))
        common = C + T1 + T2
        prior_recovery_wall = sum(item["wall_s"] for item in recovery["attempts"])
        members = private_inventory()
        fresh(PRIVATE / "INVENTORY.json", dict(cycle_id=CYCLE, files=members, file_count=len(members)))
    timing_extra = dict(executed["extra"], **timings)
    disjoint = sum(row["wall_s"] for row in timing_extra.values()) + prior_recovery_wall
    seal = dict(cycle_id=CYCLE, status="sealed_pending_user_appearance_judgment",
        assignment=assignment, assignment_identity=artifact(ORDER), plan=identity(RULES), verification_program=identity(Path(__file__)),
        results=results, same_geometry_start_checks=archive_equivalence,
        measurement=dict(C_s=C, T1_s=T1, T2_s=T2, C_plus_T1_s=C + T1, C_plus_T2_s=C + T2,
            difference_T2_minus_T1_s=T2 - T1, percent_relative_to_C_plus_T1=(T2 - T1) / (C + T1) * 100.,
            percent_relative_to_T1=(T2 - T1) / T1 * 100., C_plus_T1_plus_T2_s=common,
            other_measured_nonoverlapping_s=disjoint, total_measured_experiment_wall_s=common+disjoint,
            shared_breakdown=prepared["timings"], additional_breakdown=timing_extra,
            recovery=recovery, historic=old_cost, user_appearance_evaluation_time=None,
            candidate_numerical_processes=sum(row["numerical_processes"] for row in results.values()),
            actual_Blender_launches=sum(row["Blend_launches"] for row in results.values()),
            rendered_frames=sum(row["final_frames"]+row["extra_probe_frames"] for row in results.values()),
            counts_scope="Successful route-local actual Blender launches and images, including all probes.",
            limits="One case, one independent run each, physical host cache not flushed. Component worker times are nested within external route walls. Manual development, tool idle time and user judgment are excluded."),
        model_counts=dict(training=0, new_model_sessions=0, paid_API=0, deployment=0),
        presentation_record=artifact(PRIVATE / "PRESENTATION.json"),
        inventory=artifact(PRIVATE / "INVENTORY.json"),
        truth_scope="No 015 private normal mesh, score or diagnosis read. Old lambda-one archived payload/reopen used only after freeze for fidelity verification.")
    fresh(PRIVATE / "SEALED.json", seal)
    files = []
    for name in ("01.png", "02.png", "1.blend", "2.blend"):
        files.append(identity(REVIEW / name))
    index = dict(cycle_id=CYCLE, status="ready_for_blinded_review", base_commit=rules["base_commit"],
        planning_commit=rules["planning_commit"], private_evidence_sha256=identity(PRIVATE / "SEALED.json")["sha256"],
        public_frozen_plan_sha256=identity(RULES)["sha256"], files=files,
        technical=dict(candidates_saved=2, candidates_independently_reopened=2, final_frames=4,
            native_verified_candidates=sum(row["native_pass"] for row in results.values()),
            full_technical_geometry_checks_pass=sum(row["geometry"]["status"] == "pass" for row in results.values()),
            source_equivalence_verified=all(value is True for key, value in archive_equivalence.items()
                if key.startswith(("geometry_", "fresh_"))),
            matching_public_references_verified=True, costs_measured_and_sealed=True,
            clean_015_public_assets_verified=True),
        artist_decision="pending", model_training_paid_and_deployed_counts=seal["model_counts"])
    fresh(HERE / "INDEX.json", index)
    print(json.dumps(dict(status=index["status"], technical=index["technical"])))


if __name__ == "__main__":
    deliver()

