"""Check whether local rounding cells separate the actual after-write named pairs."""
from pathlib import Path
import json
import os
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from boundary098 import at, open_asset, orientation_interval, exhaustive_finite, pin, save
from score098 import registry


def pair_certificate(points, sleeve, arm, seen):
    axes = []
    for first, second in ((sleeve, arm),(arm,sleeve)):
        intervals = [orientation_interval(points, (*first, i), seen) for i in second]
        signs = [x["strict_sign_certified"] for x in intervals]
        axes.append({"bounding_plane_corners": first, "other_triangle_vertices": second, "corner_intervals": intervals,
                     "whole_opposite_triangle_strictly_on_one_side_at_all_rounding_cells":
                         bool(signs[0] and signs[0] == signs[1] == signs[2])})
    return axes


def main(public, detached, output, case):
    ordinary_source = json.loads(public.read_bytes())["cases"][case]
    block = json.loads((detached / "BINDING.json").read_bytes())
    ref = block["single_rebuilt_scratch_file"]
    asset = Path(ref["path"])
    assert pin(asset) == ref and not block["max_updated_world_point_mismatch_m"]
    reg = registry(ordinary_source)
    scene, actor, _, _ = open_asset(asset, ordinary_source, reg)
    ordinary = block["independent_first_failure_finite_result"]
    scene_frame = ordinary["failure_frame"]
    local, _ = at(scene, actor, scene_frame)
    actual_encoded, candidate_count = exhaustive_finite(local, reg)
    memo = {}
    resolved, unresolved = [], []
    explanations = []
    for sr, ar in ordinary["ordinary_finite_sensitive_pairs"]:
        a, = np.flatnonzero(reg["sleeve_rows"] == sr)
        b, = np.flatnonzero(reg["arm_rows"] == ar)
        pair = [sr, ar]
        support = pair_certificate(local, reg["sleeve_triangles"][a].tolist(), reg["arm_triangles"][b].tolist(), memo)
        separate = any(axis["whole_opposite_triangle_strictly_on_one_side_at_all_rounding_cells"] for axis in support)
        (resolved if separate else unresolved).append(pair)
        explanations.append({"pair":pair, "rounding_cell_separation_axes":support})
    save(output, {"source_binding": pin(detached / "BINDING.json"), "native_result_scratch": ref,
                  "frame": scene_frame, "encoded_finite_strict_crossings": len(actual_encoded),
                  "local_aabb_pair_denominator": candidate_count, "source_sensitive_pairs": ordinary["ordinary_finite_sensitive_pairs"],
                  "strict_clearance_proven_for_all_coords_in_each_local_rounding_cell": resolved,
                  "no_certificate_found_with_either_face_plane": unresolved,
                  "rational_local_orientation_intervals": explanations, "pid": os.getpid()})


if __name__ == "__main__":
    *paths, case = sys.argv[sys.argv.index("--")+1:]
    main(*[Path(p).resolve() for p in paths], case=case)
