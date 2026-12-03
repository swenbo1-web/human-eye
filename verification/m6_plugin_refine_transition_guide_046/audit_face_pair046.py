"""Score only the two independently reopened ordinary Face deliveries."""
from __future__ import annotations

import argparse
from math import fsum
from pathlib import Path
from time import perf_counter_ns

import numpy as np

import score046 as score

DOSE_PAIR_GUARD_MM = 0.006
OLD_SINGLE_STATE_GUARD_MM = 0.003


def alias_loops(arrays):
    if "loops" not in arrays and "triangle_loops" in arrays:
        arrays = {**arrays, "loops": arrays["triangle_loops"]}
    return arrays


def normalized_delivery(leaf, output, baseline):
    original = leaf / "RESULT.json"
    result = score.read(original)
    score.check(result["status"] == "saved_verified", "An actual independently reopened ordinary delivery is required")
    leaves = result["reopen"]
    base_file, historical_base = score.native(leaves["original_native"]["arrays"])
    artifact, capture = score.native(leaves["saved_native"]["arrays"])
    for case in (leaves["original_native"], leaves["saved_native"]):
        process = case["process"]
        receipt = score.read(score.verified(case["receipt"]))
        score.check(process["completed"] and process["source_unchanged"] and process["exit_code"] == 0
                    and process["pid"] == receipt["pid"], "Missing real native independent process proof")
    score.check(leaves["original_native"]["process"]["pid"] != leaves["saved_native"]["process"]["pid"],
                "The exact original and saved figures did not come from independent processes")
    base, state = alias_loops(historical_base), alias_loops(capture)
    for value in (base, state):
        score.same_identity(baseline, value)
    score.check(base["world"].tobytes() == baseline["world"].tobytes(),
                "The ordinary arm did not start from the frozen damaged coordinates")
    fields = ("world", "local", "triangles", "loops", "polygons", "matrix")
    score.check(all(state[key] is capture[key] for key in fields if key != "loops")
                and state["loops"] is capture["triangle_loops"], "Native adapter would alter data")
    with output.open("xb") as stream:
        np.savez_compressed(stream, **{key: state[key] for key in fields})
    _, readback = score.native(output)
    score.check(all(readback[key].tobytes() == state[key].tobytes() for key in fields), "Lossless archive conversion failed")
    return {"original_result": score.pin(original), "cold_native_original": score.pin(artifact),
            "cold_native_before": score.pin(base_file), "adapter_output": score.pin(output),
            "cold_saved_receipt": leaves["saved_native"]["receipt"],
            "topology_translation": {"loops": "same native triangle_loops array, exact frozen original bytes"}}, state


def scalar_excess(signed, areas, threshold):
    """Integral of a strict linear half-triangle threshold in source area."""
    clipped = []
    for values, area in zip(signed, areas, strict=True):
        low, middle, high = sorted(values)
        if high <= threshold:
            continue
        if low > threshold:
            ratio = 1.0
        elif middle <= threshold:
            ratio = ((high - threshold) / (high - low)) * ((high - threshold) / (high - middle))
        else:
            ratio = 1.0 - ((threshold - low) / (high - low)) * ((threshold - low) / (middle - low))
        clipped.append(ratio * area)
    return fsum(clipped)


def audit(frozen, a, b, output):
    started = perf_counter_ns()
    definition = score.read(frozen)
    _, original = score.native(definition["before"])
    _, truth = score.native(definition["truth"])
    output.mkdir(parents=True, exist_ok=False)
    arms, rows, arrays = {}, {}, {"before": original}
    for arm, source in (("A", a), ("B", b)):
        arms[arm] = output / (arm + "_LOSSLESS_SCORE_INPUT.npz")
        rows[arm], arrays[arm] = normalized_delivery(source, arms[arm], original)
    scored = output / "METRICS.json"
    score.compare(frozen, arms, scored)
    metrics = score.read(scored)
    vx = np.asarray(definition["domain"]["vertex_ids"])
    area = np.asarray(definition["domain"]["areas_mm2"])
    faces = original["triangles"]
    support = faces[definition["domain"]["face_ids"]]
    scale = definition["units_m"] * 1000
    axis = np.asarray(definition["normalized_outward_world"])
    band = definition["threshold_mm"]
    signed, sensitive = {}, {}
    for state, arrays_at_state in arrays.items():
        raw = (arrays_at_state["world"] - truth["world"]) * scale
        axial = raw @ axis
        signed[state] = {"vertices_underfilled": vx[axial[vx] < -band].tolist(),
                         "vertices_overfilled": vx[axial[vx] > band].tolist(),
                         "maximum_underfill_mm": max(0., -float(axial[vx].min())),
                         "maximum_overfill_mm": max(0., float(axial[vx].max())),
                         "underfill_area_mm2": scalar_excess(-axial[support], area, band),
                         "overfill_area_mm2": scalar_excess(axial[support], area, band)}
        result = score.area_metrics(raw, faces, definition["domain"], band, OLD_SINGLE_STATE_GUARD_MM)
        sensitive[state] = {k: result[k] for k in ("rms_mm", "rms_lower_with_metrology_mm", "rms_upper_with_metrology_mm",
                                                  "excess_area_bounds_with_metrology_mm2")}
    estimates = metrics["states"]
    delta = {
        label: abs(estimates["B"][metric] - estimates["A"][metric]) for label, metric in
        (("total_displacement_mm", "actual_total_displacement_mm"),
         ("max_vertex_displacement_mm", "actual_peak_displacement_mm"))
    }
    score.put(output / "NATIVE_PAIR.json", {"status": "paired_reopened_scored", "same_original_source_and_domain": True,
                  "frozen": score.pin(frozen), "independent_native_evidence": rows, "metrics": score.pin(scored),
                  "source_of_alias": score.pin(__file__), "axial_threshold_mm": band,
                  "signed_axial_on_fixed_native_domain": signed,
                  "additional_027_conservative_sensitivity": sensitive,
                  "A_B_absolute_dose_differences": delta, "dose_difference_guard_mm": DOSE_PAIR_GUARD_MM,
                  "within_0_006_mm_both_dose_numbers": all(x <= DOSE_PAIR_GUARD_MM for x in delta.values()),
                  "models": 0, "extra_blender_processes": 0, "wall_ns": perf_counter_ns() - started})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("frozen", "a", "b", "output"):
        parser.add_argument(name, type=Path)
    options = parser.parse_args()
    audit(options.frozen, options.a, options.b, options.output)
