"""Execute one sealed case in a fresh numerical process."""
import argparse
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import HERE, measure, read
from background import run_job
from engine import artifact, edit, read_blend, render
from fit import solve_fit
from localize import locate
from pixel_band import build_pixel_band, freeze_pixel_band, load_pixel_band, residual_vector
from study_io import (OLD, PRIVATE, SHARED, exact, fresh, load_npz, render_pixels, require,
                      store_npz, view_inputs)
from update_math import evaluate_parameters, prepare_model, probe_plan, solve_response_update
import numpy as np


def install_guard(output):
    scope = [SHARED, output]
    forbidden = []

    def audit(event, args):
        value = args[0]
        if not isinstance(value, (bytes, str, Path)):
            return
        path = Path(os.fsdecode(value)).resolve()
        if event == "open":
            if path.is_relative_to(OLD):
                forbidden.append(path.name)
                raise PermissionError("archived_study_unavailable_to_candidate")
            if path.is_relative_to(PRIVATE) and not any(path.is_relative_to(p) for p in scope):
                relative = path.relative_to(PRIVATE)
                if (len(relative.parts) < 2 or relative.parts[0] not in ("jobs", "processes")
                        or not relative.parts[1].removeprefix("b_").startswith(output.name + "_")):
                    forbidden.append(path.name)
                    raise PermissionError("other_candidate_or_private_study_state_unavailable")

    def on_event(event, args):
        if event == "open":
            audit(event, args)

    sys.addaudithook(on_event)
    return forbidden


def payload(path, ids, moving, field, spec):
    field = np.asarray(field, dtype=np.float64)
    if (not exact(np.asarray(moving, dtype=np.int64), ids) or field.shape != (len(ids), 3)
            or not np.isfinite(field).all()):
        raise ValueError("unsound_displacement_payload")
    if np.linalg.norm(field, axis=1).max() > min(spec["max_operation_displacement_m"],
                                                  spec["max_cumulative_displacement_m"]):
        raise ValueError("public_edit_budget_exceeded")
    return store_npz(path, source_ids=ids, displacements_world=field)


def probes(output, source, array, spec, result, origin, timings):
    with measure(timings, "public_pixel_band"):
        band = build_pixel_band(array, view_inputs(source))
        if band["metadata"]["binding_sha256"] != source["presentation_band_commitment"]:
            raise ValueError("public_pixel_band_no_longer_matches_frozen_crop")
        frozen = freeze_pixel_band(band, output / "band")
        band = load_pixel_band(require(frozen))
    with measure(timings, "probe_parameter_and_payload_preparation"):
        model = prepare_model(array["vertices_world"], array["faces"], array["source_ids"],
                              marked_edge_source_ids=source["marker"]["edge"], fit_result=result)
        fixed = probe_plan(model)
        case_load = [origin]
        for index, q in enumerate(fixed["probe_parameters"], start=1):
            motion = evaluate_parameters(model, q)
            case_load.append(payload(output / "fields" / f"{index}.npz", array["I_ids"],
                motion["source_ids"], motion["displacements_world"], spec))
        fresh(output / "PROBE_FREEZE.json", dict(band=frozen, plan=fixed, payloads=case_load,
            shared_initial=source["initial"], frozen_before_probe_rendering=True))
    with measure(timings, "probe_blender"):
        job = dict(current_blend=str(require(source["initial"])), object_name="surface",
            views=source["views"], allowed_ids_path=str(require(source["public_packet"])),
            cases=[dict(payload=ref, directory=str(output / "probe_frames" / str(index)))
                   for index, ref in enumerate(case_load)])
        batch = run_job("probe_worker.py", job, output.name + "_probes", timeout_s=240)
    with measure(timings, "probe_pixel_residuals"):
        receipt = batch["receipt"]
        if (receipt["status"] != "complete" or receipt["initial"] != source["initial"]
                or receipt["rendered_frames"] != 12 or receipt["Blender_launches"] != 1
                or batch["process"]["status"] != "completed"):
            raise ValueError("incomplete_real_probe_execution")
        residuals = []
        for index, case in enumerate(receipt["cases"]):
            if case["index"] != index or case["payload"] != case_load[index]:
                raise ValueError("probe_order_or_payload_binding_changed")
            edit_receipt = read(require(case["edit_receipt"]))
            render_receipt = read(require(case["render_receipt"]))
            if (edit_receipt["input_blend"] != source["initial"]
                    or edit_receipt["output_blend"] != case["model"]
                    or edit_receipt["submitted_payload"] != case_load[index]
                    or render_receipt["current_blend"] != case["model"]
                    or render_receipt["source_original"] != source["initial"]
                    or render_receipt["scene_changes_saved"] is not False):
                raise ValueError("probe_saved_file_or_render_input_mismatch")
            require(case["model"])
            _, rgb = render_pixels(render_receipt["views"], source["current"])
            residuals.append(residual_vector(rgb, band))
        if len(residuals) != 6:
            raise ValueError("missing_actual_probe_response")
        responses = store_npz(output / "responses.npz", residuals=np.stack(residuals))
    with measure(timings, "single_bounded_response_update"):
        update = solve_response_update(model, residuals[0], np.stack(residuals[1:]))
        final = update["final"]
        final_payload = payload(output / "payload.npz", array["I_ids"], final["source_ids"],
                                final["displacements_world"], spec)
        fresh(output / "UPDATE.json", dict(band=frozen, responses=responses, update=update,
            final_payload=final_payload, batch_receipt=artifact(Path(batch["receipt_path"]))))
    return final_payload, update["status"]


def run(config):
    config = config.resolve(strict=True)
    settings = read(config)
    output = config.parent
    if output.parent != PRIVATE / "runs" or settings["route"] not in ("geometry", "response"):
        raise ValueError("one_owned_candidate_directory_required")
    if set(file.name for file in output.iterdir()) != {"INPUT.json", "process.log"}:
        raise ValueError("new_route_requires_empty_candidate_cache")
    timings = {}
    forbidden = install_guard(output)
    with measure(timings, "shared_input_load"):
        source = read(require(settings["shared"]))
        arrays = load_npz(source["public_packet"])
        spec = read(require(source["spec"]))
    with measure(timings, "public_localization"):
        center, zero, found, scores, view_info = locate(arrays, source["current"], source["reference"])
        if not found or zero:
            raise ValueError("expected_nonzero_015_public_damage")
    with measure(timings, "independent_geometry_fit"):
        fit = solve_fit(arrays["vertices_world"], arrays["faces"], arrays["source_ids"],
            editable_source_ids=arrays["I_ids"], context_source_ids=arrays["context_source_ids"],
            center_source_id=center, marked_edge_source_ids=source["marker"]["edge"],
            local_scale=spec["ell"], zero_image_signal=zero, angular_weight=1.0)
        if fit["status"] != "solved":
            raise ValueError("geometry_fit_unsolved")
        path = output / ("origin.npz" if settings["route"] == "response" else "payload.npz")
        origin = payload(path, arrays["I_ids"], fit["I_ids"], fit["displacements_world"], spec)
        fresh(output / "FIT.json", dict(fit=fit, geometry_payload=origin,
            localization=dict(center_source_id=center, views=view_info, scores=scores.tolist())))
    final_payload, state = origin, "geometry_fit"
    if settings["route"] == "response":
        final_payload, state = probes(output, source, arrays, spec, fit, origin, timings)
    with measure(timings, "native_final_write"):
        written = edit(require(source["initial"]), require(final_payload), require(source["public_packet"]),
                       output / "final", output.name + "_write")
    with measure(timings, "native_independent_reopen"):
        reopened = read_blend(require(written["blend"]), output / "final_read", output.name + "_read")
    with measure(timings, "final_actual_two_view_render"):
        rendered = render(require(reopened["blend"]), source["views"], output / "render", output.name + "_render")
    with measure(timings, "final_RGB_packaging"):
        final_views, _ = render_pixels(rendered["views"], source["current"], output / "final_images")
    if forbidden:
        raise PermissionError("unexpected_out_of_scope_candidate_read")
    fresh(output / "FINAL.json", dict(status="saved_reopened_and_rendered", final_state=state,
        initial=source["initial"], payload=final_payload, origin=origin, fit=artifact(output / "FIT.json"),
        written=written, reopened=reopened, rendered=rendered, final_views=final_views, timings=timings,
        numerical_PID=os.getpid(), Python=sys.version, numpy=np.__version__, denied_reads=forbidden))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    run(parser.parse_args().config)

