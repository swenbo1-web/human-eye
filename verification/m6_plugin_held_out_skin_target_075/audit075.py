"""Check ordinary Artec replies against their independently frozen counterparts."""
from math import isclose
from pathlib import Path
from time import perf_counter_ns

from blind075 import ROOT, pin, read, store


CASES = ("wide", "narrow", "foreground", "healthy", "different_light")


def check_slot(case):
    actual = ROOT / "ordinary" / "g02" / "artec" / case / "RESULT.json"
    frozen = ROOT / ("predictions_002" if case in CASES[:3] else "predictions_003") / "artec" / case / "ESTIMATE.json"
    data = read(actual)
    wanted = read(frozen)["summary"]
    reply = data["first"]
    assert data["status"] == "verified_ordinary_read_only" and data["native_geometry_unchanged"]
    assert reply["writes"] == 0 and reply["geometry_edit_authorized"] is False
    assert reply["target_status"] == wanted["target_status"] == "target_unknown_or_unneeded"
    assert reply["native_resolution_qualifies"] == wanted["native_resolution_qualifies"]
    assert reply["native_coverage"] == wanted["native_coverage"]
    for method, row in reply["estimators"].items():
        expected = wanted["estimators"][method]
        assert row["center"]["status"] == expected["center"]["status"]
        for field in ("supported_inward_area_u2", "supported_outward_area_u2", "usable_area_u2"):
            # Blender's public camera matrix is float32, while the independent
            # fixture's registered plane uses exact saved chart coordinates.
            assert isclose(row[field], expected[field], abs_tol=1e-5), (case, method, field, row[field], expected[field])
    if case == "wide":
        assert data["originals_after_close"] and {r["role"] for r in data["pictures"]} == {"portrait", "target_angle"}
    return data, {"ordinary": pin(actual), "frozen": pin(frozen), "capture_ns": reply["capture_ns"],
                  "ordinary_evaluation_ns": reply["compute_ns"], "elapsed_ns": data["wall_ns"],
                  "coverage": reply["native_coverage"], "current_candidate_not_qualified": True}


def run():
    started = perf_counter_ns()
    slots, audit = {}, {}
    for case in CASES:
        slots[case], audit[case] = check_slot(case)
    healthy, light = (slots[k]["first"] for k in ("healthy", "different_light"))
    assert healthy["source_geometry_sha256"] == light["source_geometry_sha256"]
    assert healthy["estimators"] == light["estimators"]
    assert healthy["native_coverage"] == light["native_coverage"]
    assert healthy["assessment_ref"] != light["assessment_ref"]
    assert slots["foreground"]["first"]["native_coverage"]["target_visible"] < slots["wide"]["first"]["native_coverage"]["target_visible"]
    return store(ROOT / "ORDINARY_AUDIT.json", {"passed": True, "case_results": audit, "healthy_and_light_fit_exact": True,
        "appearance_is_independent": True, "foregound_coverage_reduced": True, "wall_ns": perf_counter_ns()-started})


if __name__ == "__main__":
    print(run())
