"""Recompute the frozen public optical intervals and the native hold boundaries."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from human_eye_plugin.local_refine_sparse import _camera_frame, _projected_interval, project_pixel

from author060 import qualify
from public_geometry060 import file_pin, write


def read(path):
    return json.loads(path.read_bytes())


def check(root, output):
    base = root / "annotation_001"
    zone = base / "frozen_public"
    public = read(zone / "PUBLIC_FREEZE.json")
    scene, registration, marks, guide, edges, status = qualify(root, read(base / "CHOICES_CURRENT.json"))
    assert registration == read(zone / "REGISTRATION.json") and marks == public["marks"]
    assert guide == read(zone / "TRANSITION_GUIDE.json") and edges == public["guide_edges_both_faces"]
    assert all(status[key] == public[key] for key in status)
    cameras = read(base / "narrow_002/current/CAMERAS.json")
    targets = read(zone / "SPARSE_TARGETS.json")["guides"][0]["points"]
    axis_mm = np.asarray(registration["view_direction_outward"]) / (1000 * registration["units_m"])
    affected = set(public["unsupported_marker_vertices"])
    allowed = set(registration["transition_vertices"])
    hard = {vid: name for name, ids in registration["hard_regions"].items() for vid in ids}
    neighbourhood = {vertex: sorted({int(a if b == vertex else b) for a, b in scene.edges if vertex in (a, b)})
                     for vertex in affected}
    numeric = []
    for mark, target in zip(marks, targets, strict=True):
        intervals = {}
        for role in ("front", "target_angle"):
            camera = cameras[role]["camera_readback"]
            inverse, _, rates = _camera_frame(camera)
            baseline, _ = project_pixel(camera, mark["world"])
            velocity = (inverse @ axis_mm)[:2] * rates
            interval = _projected_interval(baseline, velocity, target["target_pixels"][role])
            assert interval is not None
            intervals[role] = {"rate_px_per_mm": velocity.tolist(), "interval_mm": [float(v) if np.isfinite(v) else None
                                                                                  for v in interval]}
        available = [row["interval_mm"] for row in intervals.values()]
        low = max(a for a, _ in available if a is not None)
        high = min(b for _, b in available if b is not None)
        assert high - low <= .21 and low > .105
        numeric.append({"triangle": mark["triangle"], "views": intervals, "common_interval_mm": [low, high],
                        "zero_weight_corners": sorted(affected.intersection(mark["vertices"]))})
    write(output, {"status": "public_targets_optically_resolved_but_not_writable",
                   "frozen_input": file_pin(zone / "PUBLIC_FREEZE.json"), "public_visibility": status,
                   "targets": numeric, "unsupported_original_neighbours": {
                       vertex: {"hard_neighbours": {v: hard[v] for v in adjacent if v in hard},
                                "other_outside_permission_neighbours": [v for v in adjacent if v not in hard and v not in allowed]}
                       for vertex, adjacent in neighbourhood.items()},
                   "safeguard": "Binding and source visibility give no authority to move a zero-support control.",
                   "blender_or_preview_used_by_this_replay": False})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    check(args.root, args.output)
