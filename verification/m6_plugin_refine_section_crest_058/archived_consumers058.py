"""Check original 050 live analytics and frozen 051/052 work against saved recovery arrays."""
from math import isclose
from pathlib import Path

import numpy as np

from geometry058 import ROOT, assets, check_pin, pin, put, read, require
from audit051 import Wire, archive_states, capture, movement_report, ortho_registration, same_fields

RUNS = ROOT.parent
LIVE = RUNS / "M6-PLUGIN-REFINE-LIVE-OPPOSITE-EYE-050"
BALANCE = RUNS / "M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051"
BOUNDED = RUNS / "M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052"
CUSTODY = ("world", "local", "triangles", "triangle_loops", "polygons", "material_slots", "matrix", "native_base")
EPSILON = 1e-8


def equal(actual, expected):
    return isclose(actual, expected, rel_tol=0., abs_tol=EPSILON)


def live_regression(truth, saved):
    host = LIVE / "ordinary/candidate_001"
    wire = Wire(host)
    all_checks = {}
    known = dict(zip(("base", "subtle", "light", "restored_subtle"), ("base", "subtle", "light", "subtle"), strict=True))
    previous = {"base": "base", "subtle": "base", "light": "subtle", "restored_subtle": "base"}
    for label, mapped in known.items():
        before = capture(host / "states" / label / "before_read")
        after = capture(host / "states" / label / "after_read")
        require(same_fields(before[1], after[1], before[1]) and
                before[2]["shape_keys"] == after[2]["shape_keys"] and
                same_fields(before[1], saved[mapped][1], CUSTODY) and
                before[2]["shape_keys"] == saved[mapped][2]["shape_keys"],
                "050 current shape changed on read or fails to match saved source")
        packet, tape = wire.match(label.upper() + "_OPPOSITE_EYE")
        payload = packet["body"]
        paired = payload["opposite_eye_comparison"]
        require(paired["status"] == "measured" and payload["writes"] == paired["writes"] == 0,
                "050 archived live read was not a verified measurement")
        current = truth[mapped]

        def bilateral(row):
            return row["target"]["center_sag_mm"] - row["reference"]["center_sag_mm"]

        def real_crest(row):
            eye = row["target"]
            require(eye["interior_peak"]["status"] == "verified_at_maximum", "050 nasal consumers lost actual internal support")
            return eye["nasal_half_maximum"]["height_mm"]

        outputs = {}
        for key, basis in (("relative_to_original", "base"), ("relative_to_previous", previous[label])):
            older = truth[basis]
            change = paired["comparison"][key]
            expected_sag = bilateral(older) - bilateral(current)
            expected_crest = real_crest(current) - real_crest(older)
            require(change["status"] == change["nasal_crest_status"] == "measured"
                    and equal(change["before_excess_sag_mm"], bilateral(older))
                    and equal(change["current_excess_sag_mm"], bilateral(current))
                    and equal(change["excess_sag_decrease_mm"], expected_sag)
                    and equal(change["nasal_crest_change_mm"], expected_crest),
                    "050 live change no longer agrees with nose side or both full target chords")
            outputs[key] = {"basis": basis, "target_excess_sag_decrease_mm": expected_sag,
                            "target_crest_height_change_mm": expected_crest}
        all_checks[label] = {"wire": tape, "meaningful_selections": outputs,
                             "native_before": before[2]["array_file"], "native_after": after[2]["array_file"],
                             "saved_identity_stage": mapped}
    return all_checks


def solver_regression(truth, saved):
    old = BALANCE / "ordinary/candidate_003"
    new = BOUNDED / "ordinary/candidate_001"
    frozen_path = BALANCE / "audit/FROZEN.json"
    frozen = read(frozen_path)
    forecast_path = BALANCE / "audit/FROZEN_SOLVER_FORECAST.json"
    forecast = read(forecast_path)
    for stage, native in forecast["native_sources"].items():
        for artifact in native.values():
            check_pin(artifact)
        require(native["NATIVE.npz"] == saved[stage][2]["array_file"], "051 frozen solver input is a different draft")
    ancestry = archive_states()

    # The original physical write was rolled back. Recheck the saved preceding
    # shape in the old archive at every observed transaction boundary.
    trace = BALANCE / "audit/ACTUAL_TRANSACTION_AUDIT_001.json"
    prior = read(trace)
    require(prior["status"] == "pass", "missing fixed 051 transient transaction")
    restored = []
    for item in prior["actual_current_prior_exact"]["evidence"]:
        where = check_pin(item).parent
        current = capture(where)
        require(same_fields(current[1], ancestry["subtle"][1], CUSTODY)
                and current[2]["shape_keys"] == ancestry["subtle"][2]["shape_keys"], "051 subtle restore differs")
        restored.append(current[2]["array_file"])

    view = truth["balanced"]["target"]
    peak = view["nasal_half_maximum"]["height_mm"]
    lowest = min(height for _, height in view["curve_mm"])
    highest = max(height for _, height in view["curve_mm"])
    observed_plans = []
    for owner in (old, new):
        packet, tape = Wire(owner).match("BALANCE_PLAN")
        plan = packet["body"]
        forecast_geometry = plan["visible_support"]["center_nose_balance"]["rounded_forecast"]
        actual = forecast_geometry["actual"]
        checks = forecast_geometry["checks"]
        require(plan["writes"] == 0 and all(checks.values()) and
                equal(actual["nasal_crest_mm"], peak) and equal(actual["center_sag_mm"], view["center_sag_mm"])
                and equal(actual["lowest_relative_height_mm"], lowest)
                and equal(actual["highest_relative_height_mm"], highest),
                "051 or 052 frozen rounded plan fails exact corrected profile or original guards")
        observed_plans.append({"wire": tape, "coordinate_derived_limits": checks,
                               "reported_nasal_crest_height_mm": actual["nasal_crest_mm"],
                               "reported_center_sag_mm": actual["center_sag_mm"],
                               "reported_full_line_extrema_mm": [actual["lowest_relative_height_mm"], actual["highest_relative_height_mm"]]})
    offline = forecast["verification"]
    require(all(offline["checks"].values()) and equal(offline["actual"]["nasal_crest_mm"], peak),
            "archived offline forecast differs from old product and cold geometry")

    live = capture(new / "states/balanced/after_read")
    cold = saved["balanced"]
    require(live[2]["pid"] != cold[2]["pid"] and
            same_fields(live[1], cold[1], live[1]) and live[2]["shape_keys"] == cold[2]["shape_keys"],
            "052 selected and independently reopened draft differ")
    guards = movement_report(ortho_registration(), ancestry["base"], ancestry["light"], cold, frozen)
    require(guards["pass"], "052 independently reopened coordinates violate 051 guard")
    return {"051_original_transaction": pin(trace), "051_preceding_subtle_arrays": restored,
            "051_frozen_forecast": pin(forecast_path), "051_frozen_limits": pin(frozen_path),
            "051_052_ordinary_plans": observed_plans, "selected_live_array": live[2]["array_file"],
            "052_independent_reopened_array": cold[2]["array_file"], "052_guard_recompute": guards,
            "claim": "The 051 live trial was refused and its original prior state recovered. The matching 052 evaluated design was later written and independently reopened. This 058 audit makes no new edits or solves."}


def main():
    truth_path = ROOT / "geometry/SECTION_TRUTH_001.json"
    truth = read(truth_path)["sections"]
    saved = assets()
    output = {"status": "pass", "independent_058_sections": pin(truth_path),
              "050_live_report_replay": live_regression(truth, saved),
              "051_052_saved_and_plans": solver_regression(truth, saved),
              "new_scene_writes": 0}
    put(ROOT / "geometry/ARCHIVED_CONSUMERS_001.json", output)


if __name__ == "__main__":
    main()
