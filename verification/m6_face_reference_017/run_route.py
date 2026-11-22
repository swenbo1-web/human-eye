"""One isolated numerical route from the common public c06 packet to three final images."""
import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import (PRIVATE, arrays, artifact, band_for, band_residual, exact, finish_images,
                     fresh, measure, np, pixel_band, read, require, run_blender, save_arrays,
                     scoped_generation)
from face_math import fit_baseline, evaluate_parameters, probe_plan, solve_response_update


def save_field(output, candidate, packet, spec):
    ids = np.asarray(candidate["source_ids"], dtype=np.int64)
    field = np.asarray(candidate["displacements_world"], dtype=np.float64)
    if (not exact(ids, packet["I_ids"]) or field.shape != (len(ids), 3)
            or not np.isfinite(field).all()
            or np.linalg.norm(field, axis=1).max() > min(spec["max_operation_displacement_m"],
                                                        spec["max_cumulative_displacement_m"])):
        raise ValueError("candidate_payload_outside_registered_field_or_motion_budget")
    return save_arrays(output, source_ids=ids, displacements_world=field)


def update_route(output, shared, packet, spec, state, initial_payload, timings):
    with measure(timings, "public_band_and_probe_freeze"):
        band = band_for(packet, shared)
        frozen = pixel_band.freeze_pixel_band(band, output / "band")
        band = pixel_band.load_pixel_band(require(frozen))
        plan = probe_plan(state)
        probes = [initial_payload]
        for number, q in enumerate(plan["probe_parameters"], start=1):
            probes.append(save_field(output / "probe_payloads" / f"{number}.npz",
                                     evaluate_parameters(state, q), packet, spec))
        fresh(output / "PROBE_FREEZE.json", dict(plan=plan, band=frozen, probes=probes))
    with measure(timings, "probe_native_batch"):
        jobs = [dict(payload=ref, directory=str(output / "probe_frames" / str(index)))
                for index, ref in enumerate(probes)]
        replay, action = run_blender("probes", shared["initial"], output / "probe_job",
            dict(cases=jobs, views=shared["views"][:2], allowed_ids_path=shared["public_packet"]["path"]))
    with measure(timings, "actual_probe_RGB_and_residual"):
        if (replay["status"] != "complete" or replay["initial"] != shared["initial"]
                or replay["rendered_frames"] != 12 or replay["Blender_launches"] != 1
                or replay["reused_rendered_frames"] != 0 or len(replay["cases"]) != 6):
            raise ValueError("unexpected_probe_frame_or_initial_cost")
        responses = []
        for index, case in enumerate(replay["cases"]):
            written = read(require(case["edit_receipt"]))
            rendered = read(require(case["render_receipt"]))
            if (index != case["index"] or case["payload"] != probes[index]
                    or written["submitted_payload"] != probes[index]
                    or written["input_blend"] != shared["initial"]
                    or written["output_blend"] != case["model"]
                    or rendered["current_blend"] != case["model"] or rendered["scene_changes_saved"]):
                raise ValueError("probe_actual_saved_file_not_bound")
            require(case["model"])
            _, rgb = finish_images(rendered["views"], shared["before"])
            responses.append(band_residual(rgb, band))
        responses = np.stack(responses)
        response_file = save_arrays(output / "responses.npz", residual=responses)
    with measure(timings, "single_bounded_RGB_response_step"):
        update = solve_response_update(state, responses[0], responses[1:])
        final = save_field(output / "final_field.npz", update["final"], packet, spec)
        record = fresh(output / "UPDATE.json", dict(optimizer=update, response_file=response_file,
            probe_batch=action, final_field=final, band=frozen))
    return final, record


def route(config):
    settings = read(config)
    output = config.parent
    if (output.parent != PRIVATE / "routes" or settings["route"] not in ("geometry", "response")
            or {p.name for p in output.iterdir()} != {"route.json", "worker.log"}):
        raise ValueError("requires_new_candidate_process_and_empty_run_directory")
    denied = scoped_generation(output)
    timings = {}
    with measure(timings, "load_public_inputs"):
        seed = read(require(settings["shared"]))
        packet = arrays(require(seed["public_packet"]))
        spec = read(require(seed["spec"]))
    with measure(timings, "independent_historical_geometry_fit"):
        state, fit = fit_baseline(packet["vertices_world"], packet["I_ids"], seed["before"][0]["camera"],
                                  local_scale=spec["ell"], source_ids=packet["source_ids"])
        initial_payload = save_field(output / "base_field.npz", fit, packet, spec)
        fit_receipt = fresh(output / "FIT.json", dict(fit=fit, payload=initial_payload))
    final_field, update_receipt = initial_payload, None
    if settings["route"] == "response":
        final_field, update_receipt = update_route(output, seed, packet, spec, state, initial_payload, timings)
    with measure(timings, "actual_sparse_final_save"):
        model = output / "model.blend"
        write_receipt, write_action = run_blender("write", seed["initial"], output / "write",
            dict(operation="edit", output_blend=str(model), edit_payload=final_field["path"],
                 allowed_ids_path=seed["public_packet"]["path"]))
        if (write_receipt["status"] != "saved" or write_receipt["submitted_payload"] != final_field
                or write_receipt["input_blend"] != seed["initial"]):
            raise ValueError("native_final_save_binding_failed")
        saved = artifact(model)
        if write_receipt["output_blend"] != saved:
            raise ValueError("saved_blend_identity_mismatch")
    with measure(timings, "actual_independent_final_reopen"):
        read_receipt, read_action = run_blender("read", saved, output / "read",
            dict(readback_npz=str(output / "readback.npz"), scene_signature_json=str(output / "scene.json")))
        if (read_receipt["status"] != "read_actual_saved_blend" or read_receipt["input_blend"] != saved
                or not read_receipt["input_unchanged"] or read_receipt["writer_arrays_or_receipts_read"]):
            raise ValueError("independent_reopen_binding_failed")
    with measure(timings, "actual_final_three_view_render"):
        rendered, render_action = run_blender("render", saved, output / "render",
            dict(output_dir=str(output / "raw_frames"), views=seed["views"]))
        if (rendered["current_blend"] != saved or rendered["scene_changes_saved"]
                or [row["specification"] for row in rendered["views"]] != seed["views"]):
            raise ValueError("native_final_render_binding_failed")
    with measure(timings, "final_RGB_packaging"):
        images, _ = finish_images(rendered["views"], [*seed["before"], dict(role="face_front")], output / "frames")
    if denied:
        raise PermissionError("candidate_attempted_unapproved_input")
    fresh(output / "FINAL.json", dict(status="saved_reopened_and_rendered", last_frame_ready_counter=time.perf_counter(),
        geometry_fit=fit_receipt, initial_payload=initial_payload, final_payload=final_field, update=update_receipt,
        initial=seed["initial"], model=saved, images=images, readback=read_receipt["readback_npz"],
        scene=read_receipt["scene_signature_json"], write=write_action, read=read_action, render=render_action,
        process_id=__import__("os").getpid(), timings=timings, outside_reads_attempted=len(denied)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    route(parser.parse_args().config.resolve(strict=True))
