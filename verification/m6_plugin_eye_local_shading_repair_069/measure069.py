"""Reopen the actual Wind deliverable and compare the inherited 7-mm bilateral section."""
from pathlib import Path
from time import perf_counter_ns

from run069 import ROOT, BASE, old, need, pin, put, read
from present066 import bilateral


def main():
    started = perf_counter_ns()
    folder = ROOT / "shape/reopened_001"
    folder.mkdir(parents=True)
    pinned = read(ROOT / "ordinary/physical_002/wind/RESULT.json")
    need(pinned["status"] == "saved_verified", "No ordinary verified delivery")
    front = BASE / "presentation/wind_001/open_images/PRESENTATION.json"
    previous = read(front)["independent_bilateral"]["稿件 1"]
    case = read(ROOT / "intake/frozen_002/INPUTS.json")["cases"]["wind"]
    saved = Path(pinned["delivery"]["path"])
    actual = bilateral(folder / "candidate", saved, case["registration"])
    original = bilateral(folder / "baseline", case["asset"]["path"], case["registration"])
    before = read(old.checked(original["native"]))
    after = read(old.checked(actual["native"]))
    source_points_exact = (before["verified_current_same_material_rays"] == after["verified_current_same_material_rays"])
    fields = ("sides", "center_difference_target_minus_reference_mm", "paired_depth_relative_to_row_chord")
    previous_exact = all(original[key] == previous[key] for key in fields)
    put(folder / "RESULTS.json", {"ordinary": pin(saved), "baseline": case["asset"], "previous_metrics": pin(front),
        "original_existing_068_metrics_exact": previous_exact,
        "all_actual_material_points_and_visibility_exact": source_points_exact,
        "candidate": actual, "original": original, "wall_ns": perf_counter_ns() - started})
    need(source_points_exact and previous_exact, "Actual locked shape section changed")


if __name__ == "__main__":
    main()
