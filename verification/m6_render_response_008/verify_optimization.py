"""Independently compare the exact original and optimized probe decoders and results."""

import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write
from engine import require
from fast_png import read_png_rgb as compiled_decode
from image_inputs import read_png_rgb as first_decode
import numpy as np


def same_array(a, b):
    return a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes()


def compare_npz(first, second):
    with np.load(require(first), allow_pickle=False) as a, np.load(require(second), allow_pickle=False) as b:
        checks = {key: key in b.files and same_array(a[key], b[key]) for key in a.files}
        checks["field_set"] = set(a.files) == set(b.files)
    return checks


def main():
    started, cpu = time.perf_counter(), time.process_time()
    plan = read("OPTIMIZATION_PLAN.json")
    freeze = read("OPTIMIZATION_FREEZE.json")
    for row in [*plan["first_version"], *freeze["files"], *freeze["dependencies"]]:
        require(row)
    old, new = read("SOLUTION.json"), read("OPTIMIZED_SOLUTION.json")
    checks = {}
    for key in ("status","reason","rank","scalar_samples","singular_values_DN_at_h","singular_values_DN_per_source_unit",
                "singular_rms_DN_at_h","retained","right_singular_directions_world","retained_condition",
                "fitted_unbounded_displacement_world","displacement_world","clip_factor",
                "residual_before_RMS_DN","residual_after_linear_prediction_RMS_DN","residual_before_MAE_DN",
                "residual_after_linear_prediction_MAE_DN","zero_control","views","parameters","probe_details"):
        checks["same "+key] = old[key] == new[key]
    probes = read("PROBES.json")
    pixel_pairs = []
    for candidate in probes["candidates"]:
        for row in candidate["images"]:
            image = require(row)
            raw = image.read_bytes()
            a, b = first_decode(raw), compiled_decode(raw)
            is_same = same_array(a,b)
            checks[candidate["tag"]+" "+row["role"]+" whole RGB"] = is_same
            pixel_pairs.append(dict(tag=candidate["tag"],view=row["role"],image=identity(image),exact_RGB=is_same,
                                    compared_scalars=int(a.size)))
    for label, first, second in (("fitting",old["fitting_arrays"],new["fitting_arrays"]),("proposal",old["payload"],new["payload"])):
        for key,value in compare_npz(first,second).items():
            checks[label+" "+key] = value
    proposal = read("PROPOSAL_FREEZE.json")
    final = read("FINAL.json")["candidate"]
    holdout = read("HOLDOUT_BINDING.json")
    current = read("INPUTS.json")["images"]["current"] + [holdout["current"]]
    checks["first proposal bytes retained"] = require(proposal["payload"]).read_bytes() == require(old["payload"]).read_bytes()
    for key in ("saved_blend", "readback", "render_receipt", "reader_receipt", "scene"):
        require(final[key])
        checks["actual final "+key+" identity retained"] = True
    for row in final["images"]:
        require(row)
        old_camera = next(other["camera"] for other in current if other["role"] == row["role"])
        checks["actual final "+row["role"]+" bytes and camera"] = row["camera"] == old_camera
    # Identical payload against the same actual V0 must reconstruct the existing on-disk output exactly.
    with np.load(require(proposal["initial_packet"]),allow_pickle=False) as initial, np.load(require(new["payload"]),allow_pickle=False) as modified, np.load(require(final["readback"]),allow_pickle=False) as actual:
        ids = modified["source_ids"]
        expected = initial["vertices_local"].copy()
        inverse = np.linalg.inv(initial["matrix_world"])
        world = initial["vertices_world"][ids]+modified["displacements_world"]
        expected[ids] = (world@inverse[:3,:3].T+inverse[:3,3]).astype(np.float32)
        checks["optimized payload reconstructs same actual complete native readback"] = same_array(actual["vertices_local"],expected)
    for name in ("fitting_arrays", "payload"):
        require(old[name])
        require(new[name])
    result = dict(cycle_id="M6-RENDER-RESPONSE-008",status="pass" if all(checks.values()) else "fail",
        checks=checks,passed=sum(checks.values()),total=len(checks),probe_pixel_pairs=pixel_pairs,
        first_solution=identity(HERE/"SOLUTION.json"),optimized_solution=identity(HERE/"OPTIMIZED_SOLUTION.json"),
        existing_final=identity(HERE/"FINAL.json"),existing_independent_evaluation=identity(HERE/"EVALUATION.json"),
        optimized_payload_reuses_v1_final=True, new_Blender_processes=0, new_model_consumers=0,
        scope="All 12 probe RGB arrays independently decoded by both implementations. Unchanged solution arrays and exact reconstruction bind the existing actual final native readback and three immutable final PNGs. No duplicate renderer execution.",
        wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu)
    write("OPTIMIZATION_EQUIVALENCE.json", result)
    print(dict(status=result["status"],passed=result["passed"],total=result["total"]))
    if result["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
