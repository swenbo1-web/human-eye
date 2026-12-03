"""Run the real ordinary explicit two-draft section and retained read-only controls."""
from __future__ import annotations

import argparse
from math import isclose
from pathlib import Path
import re
import traceback
from unittest.mock import patch

import numpy as np

import run059 as run
import candidate056 as photo
from candidate057 import mounted
from candidate058 import same_native_witness

ROOT, app, scene, previous = run.ROOT, run.app, run.scene, run.previous
need, put, read, pin, checked = run.need, run.put, run.read, run.pin, run.checked
TRUTH = ROOT / "geometry/DRAFT_TRUTH_001.json"
CASES = {
    "paired": ("balanced", "light", True, ("sections", "paired_summary", "paired_point_grid", "current_section")),
    "reversed": ("light", "balanced", True, ("sections",)),
    "same": ("balanced", "balanced", True, ("sections",)),
    "foreground": ("balanced", "light", True, ("sections",)),
    "photo_regression": ("balanced", "light", True, ("first_publish",)),
}


def close_mm(actual, expected):
    return isclose(actual, expected, rel_tol=0., abs_tol=1e-8)


def exact_draft(data, truth_stage, source_stage):
    native_array = checked(read(scene.INPUTS)["inputs"][source_stage]["array"])
    with np.load(native_array, allow_pickle=False) as arrays:
        native = {key: arrays[key] for key in ("triangles", "polygons", "material_slots")}
    need(close_mm(data["target_excess_sag_mm"], truth_stage["center_excess_sag_mm"])
         and close_mm(data["nasal_maximum_absolute_gap_mm"], truth_stage["height_gap_toward_other_mm"]),
         "This exact file's center or height gap differs from independent curves")
    for side in ("target", "reference"):
        observed = data[side]
        expected = truth_stage["both_eyes"][side]
        half = observed["nasal_half_maximum"]
        exact = expected["nasal_half_maximum"]
        witnesses = [point for row in exact["positions"] for point in row["locations"]]
        need(observed["status"] == half["status"] == "measured"
             and close_mm(observed["center_sag_mm"], expected["center_sag_mm"])
             and half["location"] in exact["location"] and half["unique"] is exact["unique"]
             and close_mm(half["outward_above_own_chord_mm"], exact["height_mm"])
             and any(close_mm(half["offset_from_center_mm"], point["offset_mm"])
                     and same_native_witness(half, point, native) for point in witnesses),
             "True source-bound closed half location, native face or value differs")
        crest = observed["nasal_crest"]
        if side == "target":
            need(crest["status"] == "measured" and crest["source"] == half["source"]
                 and all(row["drop_mm"] >= .008-1e-9 for row in crest["flanks"].values()),
                 "Established interior peak proof was lost")
        else:
            need(crest["status"] == "unknown" and crest["reason"] == "maximum_at_center_boundary",
                 "A genuine reference boundary was presented to callers as a true crest")


def capture(leaf, client, opened, info, result, label, ref, current, before):
    if label == "first_publish":
        with patch.object(photo.driver, "SESSION", run.SESSION):
            return photo.read_request(leaf, client, opened, info, result, label, ref, current, before)
    if label != "sections":
        return run.actual_old(leaf, client, opened, info, result, label, ref, current, before)
    args = {**run.paired_arguments(ref), "measurement_detail": "sections"}
    reply, body, receipt = run.earlier.earlier.run_wire(leaf, client, opened, result, args)
    packet = body["bilateral_change"]
    need(body["read_only"] and body["writes"] == packet["writes"] == 0 and not list(photo.shared_work(leaf)),
         "Paired comparative normal read acquired edit or disclosure authority")
    if leaf.name == "foreground":
        marker = leaf / "ACTUAL_FOREGROUND.json"
        need(reply["isError"] and body["status"] == packet["status"] == "unknown"
             and packet["reason"] == "historical_live_reopen_does_not_match_pinned_draft"
             and "section_comparison" not in packet and read(marker)["status"] == "pass",
             "Real current occluder or registration mismatch produced unsupported paired numbers")
        return {**receipt, "one_real_foreground": pin(marker), "unknown_reason": packet["reason"]}
    truth = read(TRUTH)
    known = read(scene.INPUTS)["inputs"]
    binding = packet["binding"]
    measured = packet["section_comparison"]
    need(not reply["isError"] and packet["status"] == "sampled" and measured["status"] == "measured"
         and measured["width_mm"] == 7.0 and measured["numeric_resolution_mm"] == .008
         and binding["current_file_sha256"] == known[current]["source"]["sha256"]
         and binding["before_file_sha256"] == known[before]["source"]["sha256"]
         and binding["current_stage"] == current and binding["before_stage"] == before
         and packet["patch"]["common"]["valid"] == 251 and packet["patch"]["common"]["total"] == 377,
         "Actual paired reply did not bind both correct saved endpoint file identities or rejected above coverage")
    exact_draft(measured["before"], truth["stages"][before], before)
    exact_draft(measured["current"], truth["stages"][current], current)
    expected = truth["comparisons"][{"paired": "forward", "reversed": "swapped", "same": "same_balanced"}[leaf.name]]
    expected_changes = {"target_excess_sag_mm": expected["center_excess_sag_delta_mm"],
                        "nasal_maximum_absolute_gap_mm": expected["height_gap_delta_mm"],
                        "target_nasal_maximum_height_mm": expected["nasal_half_maxima_delta_mm"]["target"]}
    actual = measured["current_minus_before"]
    need(set(actual) == set(expected_changes) and all(close_mm(actual[k], expected_changes[k]) for k in expected_changes)
         and (before != current or all(q == 0. for q in actual.values())), "Swap or same-draft signs or measures changed")
    receipt.update(sections=measured, work=packet["work"], added_section_work=measured["work"], binding=binding,
                   shared_domain=packet["patch"]["common"])
    return receipt


def preflight(generation, source):
    path = ROOT / "preflight" / generation
    path.mkdir(parents=True, exist_ok=False)
    cases = {}
    for name in CASES:
        leaf = path / name
        with (patch.object(app, "CONTROLS", CASES), patch.object(scene, "owned", mounted(scene.owned)),
              patch.object(app, "capture_call", capture), patch.object(app, "direct_wire", photo.exact_direct)):
            r = app.case(leaf, "B", source, name)
        test = {"status": "failed", "actual": pin(leaf/"RESULT.json")}
        try:
            need(previous.safe(r) and r.get("direct_wire") and r["status"] == "preflight_transport_read",
                 "Candidate actual ordinary outcome or resource custody failed")
            if name == "photo_regression":
                test["literal_056_links_reopened"] = photo.closure(leaf, r)
            test["status"] = "pass"
        except Exception:
            test["error"] = traceback.format_exc()
        cases[name] = test
        if not r.get("owner_exit") or r.get("app_cleanup_failure"):
            break
    passed = set(cases) == set(CASES) and all(row["status"] == "pass" for row in cases.values())
    put(path / "RESULT.json", {"status": "pass" if passed else "failed", "models": 0, "cases": cases,
                               "product": source, "truth": pin(TRUTH), "intake": pin(ROOT/"intake/PLAN.json")})
    return passed


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generation", required=True)
    cli.add_argument("--source", type=Path, required=True)
    cli.add_argument("--commit", required=True)
    options = cli.parse_args()
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", options.generation), "Invalid new result generation")
    run.prepare()
    src = options.source.resolve(strict=True)
    return preflight(options.generation, {"path": str(src), "product": scene.select(src, options.commit)})


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

