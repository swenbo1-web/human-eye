"""Offline, dependency-free reconstruction of decisive counterexamples.

Use python -ISB replay.py. No untrusted inputs, network or host processes.
"""
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit
import check_profile
import outcomes
import visible_region
import patch_check
import recheck
import secant
from integer_surface import need
from precision_advice import _tails

WEIGHT_SHA = "86c0de832f9e2f7c1cf8291527fa70df9fb0fd468b3ef928c034a45776722a63"


def check():
    area, peak = _tails([F(2, 5), F(2, 5), -F(1, 125)], F(1, 2), [True, True, False])
    need(peak == F(1, 255) and area == F(4, 5929))
    certified = audit.run()
    incompatibility = secant.development()
    need(incompatibility["incompatible_with_numeric_margin"])
    blob = (HERE/"witness.json").read_bytes().replace(b"\r\n", b"\n")
    need(sha256(blob).hexdigest() == WEIGHT_SHA)
    weights = recheck.replay(json.loads(blob))
    sample = next(x for x in weights["actual"].values() if x["nominal_worse"])
    return dict(
        off_axis=check_profile.check(),
        neighbourhood=visible_region.check(),
        across_faces=patch_check.replay(),
        decision=outcomes.check(),
        scope="synthetic axial graphs and one stored key per comparison, no authorization",
        triangle=dict(max_increase_mm=str(peak), harmed_area_fraction=str(area)),
        original_connectivity=certified["coarse"],
        changed_connectivity=certified["encoded"]["stored_values"]["1.0"],
        normal_floor=incompatibility,
        slider=dict(label=weights["label"], first_weight=sample["weight"],
                    worse_rms_vs_common_mm=sample["nominal"]["delta_rms_mm"],
                    certified_from_inclusive_two_rounds=weights["certified_from"],
                    failed_integer_ranges=weights["failed_ranges"]))


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, allow_nan=False))
