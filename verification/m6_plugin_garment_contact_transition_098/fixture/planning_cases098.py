"""Audit the planning marginal observations against independent full finite-pair orientation."""
from pathlib import Path
import json
import os
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from boundary098 import (at, bits, open_asset, certify_crossing, exhaustive_finite, pin, save)

FROZEN_MANIFEST = "2bd394e28f63f33c901c4beafbee1d5a116d0682:verification/m6_garment_contact_transition_098/ROUNDING.json"


def independent_check(public, translated, output):
    original = json.loads(public.read_bytes())["cases"]["midpose"]
    current = json.loads(translated.read_bytes())["cases"]["shifted"]
    width = current["initial_frame"] - original["initial_frame"]
    data = subprocess.check_output(["git", "-C", str(HERE.parents[2]), "show", FROZEN_MANIFEST])
    previous = json.loads(data)
    with np.load(original["registration"]["path"], allow_pickle=False) as reg_npz:
        reg = {name: reg_npz[name] for name in reg_npz.files}
    expected = {}
    output_rows = []
    for case, hours, mode in ((original, 0., "original"), (current, width, "shifted")):
        source = Path(case["blend"]["path"])
        assert pin(source) == case["blend"]
        scene, actor, _, _ = open_asset(source, case, reg)
        views = []
        for documented in previous["rows"]:
            old = documented["frame"]
            frame = old + hours
            xy, matrix = at(scene, actor, frame)
            encoded, pairs = exhaustive_finite(xy, reg)
            memo = {}
            checked = [{"native_pair": pair["triangle_rows"], **certify_crossing(xy, pair, memo)}
                       for pair in encoded]
            if hours:
                assert checked == expected[old]
                assert bits(old) - bits(original["initial_frame"]) == bits(frame) - bits(case["initial_frame"])
            else:
                expected[old] = checked
            views.append({"source_frame": old, "actual_requested_and_reported_frame": frame,
                          "relative_binary32_ticks": bits(frame) - bits(case["initial_frame"]),
                          "reported_fixture_stable_vertex_plane_only": documented["four_vertex_orientation"]
                              ["same_orientation_for_all_four_rounding_cells"],
                          "registered_exact_encoded_pair_count": len(checked), "tri_aabb_pairs_read": pairs,
                          "all_certified_finite_pairs": all(p["full_finite_edge_certified_under_rounding"] for p in checked),
                          "finite_pair_endpoint_and_containment_proof": checked})
        output_rows.append({"source_case": mode, "asset": case["blend"], "scene_rate_fps": case["fps"],
                            "native_time_tick_in_seconds": float((np.nextafter(np.float32(case["initial_frame"]),
                                                                              np.float32(np.inf))
                                                        - np.float32(case["initial_frame"]))/case["fps"]),
                            "native_poses": views})
    save(output, {"audit_planning_source": FROZEN_MANIFEST, "actual_independent_native_proof": output_rows,
                  "scope": "These three planning stations are scored retrospectively. Their data is never visible to producer/runtime.",
                  "pid": os.getpid()})


if __name__ == "__main__":
    independent_check(*[Path(x).resolve() for x in sys.argv[sys.argv.index("--") + 1:]])
