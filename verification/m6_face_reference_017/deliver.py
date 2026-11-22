"""Verify the actual c06 endpoint bytes and seal the blind mapping and cost records."""
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import (CYCLE, HERE, NINE, PAYLOAD, PRIVATE, SHARED, TEN, arrays, artifact, band_residual,
                     exact, fresh, measure, native_digest, np, pixel_band, raw_pixels, read, require)
from study import ASSIGNMENT, CANDIDATES, PLAN, archive_index, check_plan, verify_old


def check_saved(endpoint, shared, original, initial_scene, spec):
    written = read(require(endpoint["write"]["receipt"]))
    independently = read(require(endpoint["read"]["receipt"]))
    rendered = read(require(endpoint["render"]["receipt"]))
    model = endpoint["model"]
    if any(row.get(key) != model for row, key in ((written, "output_blend"),
            (independently, "input_blend"), (rendered, "current_blend"))):
        raise ValueError("literal_saved_file_identity_mismatch")
    require(model)
    after = arrays(require(endpoint["readback"]))
    final_field = arrays(require(endpoint["final_payload"]))
    ids, motion = final_field["source_ids"], final_field["displacements_world"]
    if not np.array_equal(original["source_ids"], np.arange(len(original["source_ids"]))):
        raise ValueError("source_rows_require_010_identity_mapping")
    selected = np.any(motion != 0., axis=1)
    outside = ~np.isin(original["source_ids"], ids)
    requested = original["vertices_world"][ids] + motion
    inverse = np.linalg.inv(original["matrix_world"])
    expected = original["vertices_local"].copy()
    expected[ids[selected]] = (requested[selected] @ inverse[:3, :3].T + inverse[:3, 3]).astype(np.float32)
    error = float(np.linalg.norm(after["vertices_world"][ids] - requested, axis=1).max())
    max_distance = float(np.linalg.norm(after["vertices_world"] - original["vertices_world"], axis=1).max())
    saved_scene = read(require(endpoint["scene"]))
    structure = ("source_ids", "poly_offsets", "poly_vertices", "matrix_world", "faces", "triangle_polygon_ids")
    checks = dict(initial_match=written["input_blend"] == endpoint["initial"] == shared["initial"],
        native_unchanged_outside_public_I=exact(original["vertices_local"][outside], after["vertices_local"][outside]),
        topology_and_source_mapping=all(exact(original[key], after[key]) for key in structure),
        scene=initial_scene["signature_sha256"] == saved_scene["signature_sha256"],
        native_roundtrip_exact=exact(expected, after["vertices_local"]),
        below_native_world_save_tolerance=error <= spec["world_preservation_tol"],
        within_motion_budget=max_distance <= spec["max_cumulative_displacement_m"] + spec["world_preservation_tol"],
        independent_fresh_reader=independently["writer_arrays_or_receipts_read"] is False,
        actual_render_from_reopened_geometry=all(rendered[rendered_key] == native_digest(after[read_key])
          for rendered_key, read_key in (("vertices_world_sha256", "vertices_world"),
              ("native_coordinates_sha256", "vertices_local"), ("actual_loop_triangles_sha256", "faces"))),
        archive_and_display_reference_reads_denied_by_route=endpoint["outside_reads_attempted"] == 0)
    return dict(passed=all(checks.values()), checks=checks, max_save_error=error,
                max_actual_delta=max_distance, saved_model=model, independently_read=endpoint["readback"])


def verify_routes(executed, shared):
    index = archive_index(TEN)
    old = verify_old(TEN, PAYLOAD + ".npz", index[PAYLOAD + ".npz"])
    historic = arrays(old)
    original = arrays(require(shared["original_readback"]))
    initial_scene = read(require(shared["scene"]))
    spec = read(require(shared["spec"]))
    compare, technical, clocks, states = {}, {}, {}, {}
    for method, record in executed["candidate_records"].items():
        endpoint = read(require(record["endpoint"]))
        current = arrays(require(endpoint["initial_payload"]))
        compare[method] = all(exact(historic[k], current[k]) for k in ("source_ids", "displacements_world"))
        technical[method] = check_saved(endpoint, shared, original, initial_scene, spec)
        worker = record["worker"]
        wall = endpoint["last_frame_ready_counter"] - worker["launch_counter"]
        if not (0 < wall <= worker["wall_s"]):
            raise ValueError("invalid_cross_process_wall_time")
        fit = read(require(endpoint["geometry_fit"]))["fit"]
        clocks[method] = dict(T_wall_s=wall, outer_worker_wall_s=worker["wall_s"],
            receipt_and_exit_wall_s=worker["wall_s"] - wall, stages=endpoint["timings"],
            final_Blender_launches=3, final_frames=3, probe_Blender_launches=0, probe_frames=0,
            inner_historical_solver=fit["optimizer"], actual_last_frame_ready_marker=endpoint["last_frame_ready_counter"])
        state = dict(geometry_equivalent_to_historical_payload=compare[method])
        if endpoint["update"] is not None:
            update_record = read(require(endpoint["update"]))
            update = update_record["optimizer"]
            native = read(require(update_record["probe_batch"]["receipt"]))
            if update_record["final_field"] != endpoint["final_payload"]:
                raise ValueError("submitted_final_response_payload_not_bound")
            band = pixel_band.load_pixel_band(require(update_record["band"]))
            colors = {row["role"]: raw_pixels(row["image"]) for row in endpoint["images"][:2]}
            final_signed = band_residual(colors, band)
            state.update(response=endpoint["update"], update_status=update["status"],
                actual_final_local_RGB_squared=float(np.dot(final_signed, final_signed)))
            clocks[method].update(probe_Blender_launches=native["Blender_launches"],
                                  probe_frames=native["rendered_frames"], response_outer_steps=1)
        states[method] = state
    return technical, compare, clocks, states, artifact(old)


def history():
    preparation = NINE / "PREPARATION_face_damage.json"
    repack = TEN / "INPUT_PREPARATION.json"
    historical = read(preparation)
    prep_ten = read(repack)
    return dict(source="Sumner and Popović, 2004, face-poses/face-reference.obj, same registered local research source",
        originally_prepared_case_009=dict(record=artifact(preparation), wall_s=historical["wall_s"],
            new_Blender_processes=historical["new_Blender_processes"]),
        subsequent_010_all_eight_slots_shared=dict(record=artifact(repack), wall_s=prep_ten.get("wall_s"),
            new_Blender_processes=prep_ten.get("new_Blender_processes")),
        scope="Historical nested costs excluded from 017. Shared 010 preparation cannot be assigned to c06 alone.")


def publish():
    timings = {}
    plan = read(PLAN)
    check_plan(plan)
    executed = read(CANDIDATES)
    assignment = read(ASSIGNMENT)
    registration = read(PRIVATE / "REGISTRATION.json")
    prepared = read(PRIVATE / "PREPARED.json")
    shared = read(require(prepared["shared"]))
    display = read(PRIVATE / "shared_display" / "DISPLAY.json")
    display_worker = read(PRIVATE / "DISPLAY_PROCESS.json")
    orientation_worker = read(PRIVATE / "ORIENTATION_PROCESS.json")
    orientation_path = PRIVATE / "upright_presentation" / "ORIENTATION.json"
    orientation = read(orientation_path)
    if orientation_worker["returncode"] != 0 or not orientation["fitting_board_byte_identical"]:
        raise ValueError("upright_review_packaging_not_verified")
    if (not executed["complete"] or display_worker["returncode"] != 0
            or display["candidate_seal"] != artifact(CANDIDATES)):
        raise ValueError("two_sealed_generations_and_actual_independent_display_required")
    with measure(timings, "nonoverlapping_post_candidate_technical_verification"):
        if artifact(TEN / "MANIFEST.json")["sha256"] != plan["historical_010_manifest_sha256"]:
            raise ValueError("binding_manifest_changed")
        for ref in plan["public_010_input"].values():
            verify_old(TEN, ref["path"], ref)
        checks, equivalence, clocks, states, old = verify_routes(executed, shared)
        historical = history()
    with measure(timings, "private_evidence_inventory"):
        inventory = [artifact(path) for path in sorted(PRIVATE.rglob("*")) if path.is_file()]
        inv = fresh(PRIVATE / "INVENTORY.json", dict(cycle_id=CYCLE, files=inventory, count=len(inventory)))
        review_files = [artifact(PRIVATE / "review" / name)
                        for name in ("01.png", "02.png", "03.png", "1.blend", "2.blend")]
        if {path.name for path in (PRIVATE / "review").iterdir()} != {
                "01.png", "02.png", "03.png", "1.blend", "2.blend"}:
            raise ValueError("extra_display_artifact")
    shared_c = prepared["wall_s"] + display["timings"]["shared_full_face_reference_and_before"]["wall_s"]
    first_layout = display["timings"]["anonymous_panels_guide_and_model_copies"]["wall_s"]
    arrangement = first_layout + orientation_worker["wall_s"]
    t1, t2 = (clocks[method]["T_wall_s"] for method in ("geometry", "response"))
    recovery_path = PRIVATE / "RECOVERY.json"
    recoveries = read(recovery_path)["attempts"] if recovery_path.exists() else []
    extra_s = dict(registration=registration["wall_s"],
        route_intake=sum(row["wall_s"] for row in executed["extra"].values()),
        post_T_route_process_exit=sum(row["receipt_and_exit_wall_s"] for row in clocks.values()),
        display_process_outside_measured_shared_and_layout=display_worker["wall_s"] -
            sum(row["wall_s"] for row in display["timings"].values()),
        recovery=sum(row["wall_s"] for row in recoveries),
        **{k: value["wall_s"] for k, value in timings.items()})
    total_frames = display["shared_full_face_frames"] + sum(
        row["final_frames"] + row["probe_frames"] for row in clocks.values())
    total_launches = display["shared_full_face_launches"] + sum(
        row["final_Blender_launches"] + row["probe_Blender_launches"] for row in clocks.values())
    if total_frames != 20 or total_launches != 9:
        raise ValueError("actual_frame_or_process_count_differs_from_frozen_budget")
    seal = fresh(PRIVATE / "SEALED.json", dict(cycle_id=CYCLE, judgment="pending",
        plan=artifact(PLAN), assignment=assignment, assignment_identity=artifact(ASSIGNMENT),
        candidate_freeze=artifact(CANDIDATES), inventory=inv, native_verification=checks,
        baseline_equivalence=equivalence, post_seal_historical_payload=old, states=states,
        candidate_costs=clocks, resource_counts=plan["resources"], recoveries=recoveries,
        display=artifact(PRIVATE / "shared_display" / "DISPLAY.json"), upright_display=artifact(orientation_path),
        post_seal_verification_program=artifact(Path(__file__)),
        measurement=dict(C_s=shared_c, T1_s=t1, T2_s=t2, C_plus_T1_s=shared_c+t1, C_plus_T2_s=shared_c+t2,
            delta_T2_minus_T1_s=t2-t1, delta_percent_relative_to_standalone_geometry=100*(t2-t1)/(shared_c+t1),
            delta_percent_relative_to_T1=100*(t2-t1)/t1, shared_binding_s=prepared["wall_s"],
            shared_post_seal_frames_wall_s=display["timings"]["shared_full_face_reference_and_before"]["wall_s"],
            layout_wall_s=arrangement, first_layout_wall_s=first_layout,
            upright_display_rotation_repack_wall_s=orientation_worker["wall_s"], other_nonoverlapping_wall_s=extra_s,
            total_measured_experiment_wall_s=shared_c+t1+t2+arrangement+sum(extra_s.values()),
            actual_Blender_launches=total_launches, actual_Blender_new_frames=total_frames,
            historical=historical, user_judgment_wall_s=None,
            scope="Timing starts before a fresh route process and ends at final images ready after native save, independent reopen and three-view render. Component times are nested. OS cache is uncontrolled. Single reuse case, one run each.")))
    index = dict(cycle_id=CYCLE, base=plan["base"], planning_contract=plan["planning_commit"],
        state="ready_for_blinded_appearance_review", plan_sha256=artifact(PLAN)["sha256"],
        sealed_evidence_sha256=seal["sha256"], private_inventory_sha256=inv["sha256"],
        local_only_files=[dict(path="private/review/" + Path(item["path"]).name,
                            bytes=item["bytes"], sha256=item["sha256"]) for item in review_files],
        technical=dict(actual_saves=2, independently_reopened=2, native_integrity_passes=sum(row["passed"] for row in checks.values()),
            baseline_payload_equivalence_to_010_count=sum(equivalence.values()),
            post_seal_independent_reference_render=True, matched_full_face_and_fitting_views=True,
            cost_measured_and_sealed=True),
        artist_decision="pending", resources=plan["resources"])
    fresh(HERE / "INDEX.json", index)
    print(json.dumps(dict(status=index["state"], technical=index["technical"])))


if __name__ == "__main__":
    publish()
