"""Compare the locked 014 outputs with the independent replay and bound untouched error."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from screen import screen


def verify(verification):
    root = verification / "m6_protected_contour_014"
    legacy = verification / "m6_image_correspondence_005/private"
    replay = screen(verification)
    assert replay == json.loads((HERE / "SCREEN.json").read_bytes())
    delivered = json.loads((root / "RESULTS.json").read_bytes())
    contour = json.loads((root / "CONTOUR.json").read_bytes())
    assert contour["line"] == replay["editable_line_ids"]
    assert contour["ring"] == replay["editable_ring_ids"]
    assert contour["anchors"] == replay["station_ids"]
    assert delivered["selected"] is None and delivered["status"] == "stopped_at_numeric_screen"
    freeze = json.loads((root / "NUMERIC_FREEZE.json").read_bytes())
    assert freeze["epoch"] < delivered["private_target_open_epoch"]
    ref = freeze["trial_native_arrays"]
    path = Path(ref["path"])
    assert hashlib.sha256(path.read_bytes()).hexdigest() == ref["sha256"]
    with np.load(legacy / "consumer_cases/repair/input.npz") as source:
        initial, editable, matrix = source["vertices_local"], source["I_ids"], source["matrix_world"]
    with np.load(legacy / "final_verify/v2_repair_facts/readback.npz") as final:
        original = final["vertices_local"]
    with np.load(legacy / "construction/normal_readback.npz") as truth:
        healthy = editable[np.all(initial[editable] == truth["vertices_local"][editable], axis=1)]
    locked = original.copy()
    locked[contour["line"]] = initial[contour["line"]]
    tapered = locked.copy()
    ring = contour["ring"]
    tapered[ring] = (locked[ring].astype(float) + initial[ring].astype(float)) / 2
    with np.load(path, allow_pickle=False) as archive:
        for name, expected in (("unchanged", initial), ("original", original), ("hard_lock", locked), ("half_ring", tapered)):
            assert expected.dtype == archive[name].dtype == np.float32
            assert expected.tobytes() == archive[name].tobytes()
    untouched = np.setdiff1d(healthy, np.union1d(contour["line"], ring))
    displacement = (original[untouched].astype(float) - initial[untouched].astype(float)) @ matrix[:3, :3].T
    fixed_error_mm2 = float(np.sum(displacement ** 2) * 1e6)
    return dict(identical_arrays=4, healthy=len(healthy), healthy_outside_line_and_ring=len(untouched),
                untouched_squared_error_mm2=fixed_error_mm2,
                lower_bound_on_whole_normal_RMS_mm=(fixed_error_mm2 / len(healthy)) ** .5,
                acceptance_limit_mm=.1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("verification", type=Path)
    print(json.dumps(verify(parser.parse_args().verification), indent=2, allow_nan=False))
