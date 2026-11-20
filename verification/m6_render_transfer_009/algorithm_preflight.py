"""Replay the portable algorithm on immutable 008 nonzero evidence."""

import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write
from solver import solve_case, solve_response
from weights import abs_identity, build_weights
import numpy as np

PRIOR = HERE.parent / "m6_render_response_008"
MANIFEST_SHA = "459e9b2e533985f8e6e5079d87b1cf846b7068ad011725076b059975f0b65f4b"
CASE = HERE / "private/cases/cat_regression_008"
PARALLEL_EVIDENCE = "Nonzero numerical replay and native reconstruction only; private geometry scoring equivalence is separate."


def matches(expected, actual):
    return all(expected[k] == actual[k] for k in ("bytes", "sha256"))


def same_array(first, second):
    return first.dtype == second.dtype and first.shape == second.shape and first.tobytes() == second.tobytes()


def arrays_match(left, right):
    with np.load(left, allow_pickle=False) as first, np.load(right, allow_pickle=False) as second:
        return {key: same_array(first[key], second[key]) for key in sorted(first.files)} if set(first.files) == set(second.files) else {"same_array_names": False}


def main():
    started, cpu = time.perf_counter(), time.process_time()
    receipt = HERE / "ALGORITHM_PREFLIGHT.json"
    if receipt.exists():
        raise FileExistsError("archived_008_algorithm_preflight_already_recorded")
    manifest = (PRIOR / "MANIFEST.json").read_bytes()
    if hashlib.sha256(manifest).hexdigest() != MANIFEST_SHA:
        raise ValueError("008_manifest_does_not_match_fixed_commit")
    rows = {entry["path"]: entry for entry in json.loads(manifest)["files"]}

    def verified(row):
        path = (PRIOR / row["path"]).resolve()
        actual = abs_identity(path)
        if not matches(row, actual):
            raise ValueError("008_artifact_changed_" + str(path))
        if path.is_relative_to(PRIOR) and not matches(rows[path.relative_to(PRIOR).as_posix()], actual):
            raise ValueError("008_manifest_artifact_changed_" + str(path))
        return path

    def doc(name):
        return read(verified(rows[name]))

    def local_copy(row, destination):
        archive = verified(row)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            shutil.copyfile(archive, destination)
        actual = abs_identity(destination)
        if not matches(row, actual):
            raise ValueError("008_local_replay_copy_does_not_match_" + str(destination))
        return dict(row, **actual)

    prior = doc("INPUTS.json")
    prior_weights = doc("WEIGHTS.json")
    prior_fit = doc("OPTIMIZED_SOLUTION.json")
    prior_probes = doc("PROBES.json")
    prior_final = doc("FINAL.json")["candidate"]
    for row in [*prior["initial"].values(), prior["original"], prior["correspondence_reference"], prior["RGB_decoder_reference"]]:
        verified(row)
    for role in ("normal", "current"):
        for row in prior["images"][role]:
            verified(row)
    compiled = verified(rows["fast_png.py"])
    initial = prior["initial"]
    counts = prior_weights["counts"]
    domains = {key: counts[old] for key, old in (("F","region"),("I","editable"),("B0","B0"),("B1","B1"))}
    initial_manifest = dict(case_id=CASE.name, cycle_id="M6-RENDER-TRANSFER-009",
        scope="Immutable archived 008 nonzero numeric isolation, retained 008 fixed ell for exact regression",
        unit=prior["unit"], ell=prior["ell"], view_names=prior["view_names"], views=prior["views"],
        initial=initial, original=prior["original"], domains=domains, images=prior["images"],
        correspondence_reference=prior["correspondence_reference"], RGB_decoder_reference=prior["RGB_decoder_reference"],
        probe_RGB_decoder_reference=abs_identity(compiled))
    candidates = []
    for probe in prior_probes["candidates"]:
        tag = probe["tag"]
        sub = CASE / "archived_probes" / tag
        base = {k: probe[k] for k in ("tag","axis","sign")}
        base["payload"] = local_copy(probe["payload"], sub / "payload.npz")
        base["images"] = [local_copy(row, sub / Path(row["path"]).name) for row in probe["images"]]
        candidates.append(base)
    write(CASE / "INPUTS.json", initial_manifest)
    write(CASE / "PROBES.json", dict(step_source_unit=prior_probes["step_source_unit"], candidates=candidates,
        source=identity(PRIOR / "PROBES.json"), classification="Verified local copies of archived actual renders and probes, no Blender."))

    build_weights(CASE)
    solve_case(CASE)
    new_weights = read(CASE / "WEIGHTS.json")
    new_fit = read(CASE / "SOLUTION.json")
    comparisons = {}
    checks = {}
    for label, stored, generated in (
        ("weight_fields", prior_weights["fields"], new_weights["fields"]),
        ("fit_arrays", prior_fit["fitting_arrays"], new_fit["fitting_arrays"]),
        ("payload", prior_fit["payload"], new_fit["payload"]),
    ):
        first, second = verified(stored), Path(generated["path"])
        comparisons[label] = dict(
            expected=abs_identity(first), actual=abs_identity(second),
            per_array_bitwise_equal=arrays_match(first, second),
            archive_bytes_equal=first.read_bytes() == second.read_bytes())
        checks[label] = all(comparisons[label]["per_array_bitwise_equal"].values()) and comparisons[label]["archive_bytes_equal"]

    numeric_fields = ("rank","scalar_samples","singular_values_DN_at_h","singular_values_DN_per_source_unit",
        "singular_rms_DN_at_h","retained","right_singular_directions_world","retained_condition",
        "fitted_unbounded_displacement_world","displacement_world","clip_factor","residual_before_RMS_DN",
        "residual_after_linear_prediction_RMS_DN","residual_before_MAE_DN","residual_after_linear_prediction_MAE_DN",
        "zero_control","views","ell_source_unit","step_source_unit","positive_weight_points","submitted_points")
    for key in numeric_fields:
        checks[key] = new_fit[key] == prior_fit[key]
    checks["compiled_decoder_bytes_inherited"] = matches(abs_identity(compiled), new_fit["actual_probe_RGB_decoder_source"])
    reader = read(verified(prior_final["reader_receipt"]))
    saved = verified(prior_final["saved_blend"])
    after = verified(prior_final["readback"])
    checks["archived_actual_reader_receipt_binds_model_and_readback"] = (
        reader["status"] == "read_actual_saved_blend" and reader["input_unchanged"]
        and not reader["writer_arrays_or_receipts_read"] and matches(reader["input_blend"], abs_identity(saved))
        and matches(reader["readback_npz"], abs_identity(after)))
    with np.load(Path(initial["packet"]["path"]), allow_pickle=False) as initial_packet,          np.load(Path(new_fit["payload"]["path"]), allow_pickle=False) as sparse,          np.load(after, allow_pickle=False) as actual:
        source_ids = sparse["source_ids"]
        predicted = initial_packet["vertices_local"].copy()
        inverse = np.linalg.inv(initial_packet["matrix_world"])
        world = initial_packet["vertices_world"][source_ids] + sparse["displacements_world"]
        predicted[source_ids] = (world @ inverse[:3, :3].T + inverse[:3, 3]).astype(np.float32)
        checks["complete_actual_native_readback_reproduced"] = same_array(actual["vertices_local"], predicted)
        checks["native_topology_and_source_index_retained"] = all(
            same_array(actual[key], initial_packet[key])
            for key in ("matrix_world", "source_ids", "faces", "poly_offsets", "poly_vertices", "triangle_polygon_ids"))
    no_d, no_rgb, no_stats = solve_response(np.empty((0,3), dtype=np.int16), np.empty(0, dtype=np.int16), .08, 0.)
    checks["zero_signal_no_nonzero_vector"] = no_stats["rank"] == 0 and np.array_equal(no_d, np.zeros(3))
    checks["zero_signal_no_fake_residual_or_prediction"] = no_rgb.size == 0 and no_stats["residual_after_linear_prediction_RMS_DN"] is None

    output = dict(cycle_id="M6-RENDER-TRANSFER-009", status="pass" if all(checks.values()) else "fail",
        checks=checks, passed=sum(checks.values()), total=len(checks), scope=PARALLEL_EVIDENCE,
        prior_frozen_manifest=identity(PRIOR / "MANIFEST.json"), input_binding=identity(CASE / "INPUTS.json"),
        weight_replay=identity(CASE / "WEIGHTS.json"), solve_replay=identity(CASE / "SOLUTION.json"),
        exact_saved_model=abs_identity(saved), exact_saved_readback=abs_identity(after),
        comparisons=comparisons, weights_wall_s=new_weights["wall_s"], weights_CPU_s=new_weights["CPU_s"],
        solve_wall_s=new_fit["wall_s"], solve_CPU_s=new_fit["CPU_s"],
        wall_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu, new_Blender_processes=0,
        new_model_consumers=0)
    write(receipt, output)
    print(json.dumps(dict(status=output["status"], passed=output["passed"], total=output["total"],
        failures=[key for key, passed in checks.items() if not passed])))
    if output["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
