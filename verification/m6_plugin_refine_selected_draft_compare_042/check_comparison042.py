"""Exercise the 042 readout arithmetic on the two qualified 041 native profiles."""

import argparse
from copy import deepcopy
from hashlib import file_digest
from pathlib import Path
import json
import math
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from human_eye_plugin.local_refine_visible_trial import section_delta


ARCHIVE = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041/engineering/candidate_001")


def pin(path):
    with path.open("rb") as handle:
        return {"path": str(path), "sha256": file_digest(handle, "sha256").hexdigest(), "bytes": path.stat().st_size}


def main(destination):
    paths = {dose: ARCHIVE / f"wind_open_{dose}/EXPLICIT_PARTIAL_PREVIEW.json" for dose in ("subtle", "light")}
    receipt = {dose: json.loads(path.read_bytes())["body"]["local_profile"] for dose, path in paths.items()}
    a, b = receipt["subtle"], receipt["light"]
    for key in ("registered_triangle", "origin_world", "units_m", "comparison_uncertainty_mm",
                "material_drift_limit_mm"):
        assert a[key] == b[key]
    limit = a["material_drift_limit_mm"]
    error = a["comparison_uncertainty_mm"]
    rows = {}
    for key in a["sections"]:
        before, after = a["sections"][key], b["sections"][key]

        def delta(p, q, original=False):
            return section_delta(p, q, from_original=original, uncertainty=error, drift_limit=limit)

        outcome = {"forward": delta(before, after), "reverse": delta(after, before),
                   "cumulative_to_light": delta(after, after, original=True),
                   "same_endpoint": delta(before, before)}
        if key.startswith("horizontal"):
            fwd, rev, cum, zero = outcome.values()
            assert {row["status"] for row in outcome.values()} == {"measured"}
            assert fwd["shape_change"] == "shallower_at_center" and rev["shape_change"] == "deeper_at_center"
            assert fwd["center_sag_decrease_mm"] == -rev["center_sag_decrease_mm"]
            assert cum["center_sag_decrease_mm"] == after["center_sag_decrease_mm"]
            assert zero["center_sag_decrease_mm"] == 0
            changed_origin = deepcopy(before)
            changed_origin["before"]["center_sag_mm"] += .001
            beyond = {**before, "max_material_tangent_drift_mm": limit}
            absent = {k: v for k, v in before.items() if k != "max_material_tangent_drift_mm"}
            for damaged in (None, changed_origin, beyond, absent):
                assert delta(damaged, after)["status"] == "unknown"
            outcome["unqualified"] = {"missing_endpoint": delta(None, after),
                                      "changed_baseline": delta(changed_origin, after),
                                      "drift_above_original_limit": delta(beyond, after),
                                      "missing_drift_proof": delta(absent, after)}
        else:
            assert {row["status"] for row in outcome.values()} == {"unknown"}
        rows[key] = outcome
    main_section = rows["horizontal_radius_div_2"]
    assert math.isclose(main_section["forward"]["center_sag_decrease_mm"], .25174264080166874, abs_tol=1e-12)
    assert math.isclose(main_section["cumulative_to_light"]["center_sag_decrease_mm"], .4576775406718912, abs_tol=1e-12)
    with destination.open("x", encoding="utf8") as handle:
        json.dump({"status": "pass", "calibration_not_live_scope": {key: pin(path) for key, path in paths.items()},
                   "sections": rows, "comparison_uncertainty_mm": error, "drift_limit_mm": limit},
                  handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


if __name__ == "__main__":
    opts = argparse.ArgumentParser(description=__doc__)
    opts.add_argument("output", type=Path)
    main(opts.parse_args().output)
