"""Cross-check the current ordinary Artec A/B calibration with prior 091 cold geometry."""
from pathlib import Path

import numpy as np

from freeze092 import PRIVATE, ROOT, assert_that, exact, pin, read, save
from score092 import read_geometry


def main():
    expected = ("calibration_002/A_main", "calibration_003/B_main")
    scores = ("ARTEC_CALIBRATION_092.json", "ARTEC_CANDIDATE_CALIBRATION_092.json")
    slots = [ROOT / "engineering" / name for name in expected]
    decisions = [read(path / "RESULT.json") for path in slots]
    archived = [read(PRIVATE / name) for name in scores]
    assert_that(all(s["status"] == "completed" and s["source_unchanged"] and s["closed"]["process_reaped"]
                  for s in decisions), "Wrong ordinary closure")
    assert_that(decisions[0]["genuine_original"] == decisions[1]["genuine_original"] and
                decisions[0]["gallery"] == decisions[1]["gallery"], "Different Artec inputs")
    two = [read_geometry(exact(s["draft"])) for s in archived]
    shared = {key: np.array_equal(two[0][key], two[1][key]) for key in two[0]}
    photo = [{role: exact(body).stat().st_size for role, body in row["trial"]["images"].items()} for row in decisions]
    photo_bytes = {role: pin(exact(decisions[0]["trial"]["images"][role]))["sha256"] ==
                   pin(exact(decisions[1]["trial"]["images"][role]))["sha256"] for role in photo[0]}
    equivalent = all(shared.values()) and all(photo_bytes.values()) and photo[0]==photo[1]
    fixed_keys = ("all", "near", "far", "same_091_archived_native_trial", "no_far_vertex_moved",
                  "moved_vertices", "total_motion_mm", "peak_motion_mm", "axial_point", "protections", "fold")
    fixed_equal = {key: archived[0][key] == archived[1][key] for key in fixed_keys}
    assert_that(equivalent and all(fixed_equal.values()) and all(s["same_091_archived_native_trial"] for s in archived),
                "An Artec ordinary arm did not retain the exact old geometry")
    out = PRIVATE/"ARTEC_EQUAL_DOSE_AB_092.json"
    save(out, {"actual_native_pair_equality": shared, "same_four_original_PNG_bytes": photo_bytes,
               "exact_old_scope_and_equal_dose": equivalent,
               "prior_geometry_and_score_facts": {key: archived[0][key] for key in fixed_keys},
               "three_native_partitions_and_protection_equal": fixed_equal,
               "ordinary_results": [pin(slot/"RESULT.json") for slot in slots],
               "independent_scores": [pin(PRIVATE/path) for path in scores]})
    print(pin(out))


if __name__ == "__main__":
    main()
