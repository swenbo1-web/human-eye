"""Join the two frozen dose regimes to the actually repeated old stroke."""
from argparse import ArgumentParser
from pathlib import Path

from freeze093 import LOCK, PRIVATE, assert_that, pin, read, save


def compare(paths):
    groups = {name: read(path) for name, path in paths.items()}
    archive = groups["OLD"]
    assert_that(archive["actual_same_mesh_as_092"] and archive["all_protections_pass"],
                "The experiment requires an independently verified actual A")
    a = archive["measurement"]["area_score"]["unmarked"]
    seed = {"files": {name: pin(path) for name, path in paths.items()}, "private_score_domain": pin(LOCK),
            "fixed_old_unmarked_improvement_U": a["axial_rms_gain_U"]}
    contenders = {}
    for name in ("MATCHED_PEAK", "ORIGINAL_CAP"):
        arm = groups[name]
        if arm["status"] != "cold_reopened_native_score":
            contenders[name] = {"status": arm["status"], "no_scored_saving": True,
                                "ordinary_status": arm.get("ordinary_status"), "recommend_natural": False}
            continue
        area = arm["measurement"]["area_score"]["unmarked"]
        limits = arm["actual_dose"]
        score = arm["strict_geometry_gate"]
        contenders[name] = {
            "status": arm["status"], "total_scene_mm": limits["total_scene_mm"], "peak_scene_mm": limits["peak_scene_mm"],
            "same_total_as_A_at_native_resolution": limits["same_total"],
            "same_peak_as_A_at_native_resolution": limits["same_peak"],
            "difference_can_be_called_same_dose_same_peak": limits["same_total"] and limits["same_peak"],
            "actual_cold_area_gain_U": area["axial_rms_gain_U"],
            "net_cold_area_gain_over_A_U": area["axial_rms_gain_U"] - a["axial_rms_gain_U"],
            "five_frozen_transition_gains": [row["gain"] for row in score["full_line_evidence"]["line_p"]],
            "acceptance_gates": score["gates"], "safety_passed": arm["all_protections_pass"],
            "recommend_natural": arm["eligible_for_natural_subject_to_real_app_and_controls"],
        }
    return {**seed, "actual_contenders": contenders,
            "any_qualified_to_try_ordinary_app_subject_to_control_checks": any(
                row["recommend_natural"] for row in contenders.values())}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--matched-peak", type=Path, default=PRIVATE / "MATCHED_PEAK_ACTUAL_093.json")
    cli.add_argument("--original-cap", type=Path, default=PRIVATE / "ORIGINAL_CAP_ACTUAL_093.json")
    cli.add_argument("--output", type=Path, default=PRIVATE / "ACTUAL_DOSE_AND_TRANSITION_093.json")
    args = cli.parse_args()
    out = args.output
    paths = {"OLD": PRIVATE / "OLD_ACTUAL_093.json", "MATCHED_PEAK": args.matched_peak, "ORIGINAL_CAP": args.original_cap}
    assert_that(all(path.resolve().is_relative_to(PRIVATE.resolve()) for path in (*paths.values(), out)),
                "Independent 093 evidence only")
    save(out, compare(paths))
    print(pin(out))
