"""Exercise endpoint-inclusive and true-crest results on the ordinary saved scenes."""
from __future__ import annotations

import argparse
from math import isclose, isfinite
from pathlib import Path
import re
import traceback
from unittest.mock import patch

import numpy as np

import run058 as run
import candidate056 as photo
from candidate057 import mounted
from geometry057 import check_reply as frozen_points

ROOT, app, scene, previous = run.ROOT, run.app, run.scene, run.previous
need, read, put, pin, checked = run.need, run.read, run.put, run.pin, run.checked
ROLES = ("reference", "target")
POINT_TRUTH = run.earlier.ROOT / "geometry/POINT_TRUTH_001.json"
SECTION_TRUTH = ROOT / "geometry/SECTION_TRUTH_001.json"
SECTION_TRUTH_SHA = "e214865d5d972a50eb3de9f613d58e1fc26bc1f6699b4b07d6b929ad904bdcf8"
CASES = {
    "light": ("light", "base", True, ("section",)),
    "balanced": ("balanced", "base", True, ("section",)),
    "subtle": ("subtle", "base", True, ("section",)),
    "foreground": ("light", "base", True, ("section",)),
    "foreign": ("light", "base", True, ("foreign_section",)),
    "selected_point": ("light", "base", True, ("paired_points",)),
    "same": ("light", "light", True, ("paired_points",)),
    "photo_regression": ("light", "base", True, ("first_publish",)),
}


def source_point(record):
    weight = record["barycentric"]
    return (type(record["source_triangle"]) is int and type(record["source_polygon"]) is int
            and type(record["material_slot"]) is int and len(record["source_vertices"]) == 3
            and len(weight) == 3 and all(isfinite(key) and -.000001 <= key <= 1.000001 for key in weight)
            and isclose(sum(weight), 1, rel_tol=0, abs_tol=1e-6))


def same_native_witness(mark, expected, native):
    source, wanted = mark["source"], expected["source"]
    face = source["source_triangle"]
    if face not in expected["front_faces"] or source["material_slot"] != wanted["material_slot"]:
        return False
    if (list(native["triangles"][face]) != source["source_vertices"] or int(native["polygons"][face]) != source["source_polygon"]
            or int(native["material_slots"][face]) != source["material_slot"]):
        return False
    actual = dict(zip(source["source_vertices"], source["barycentric"], strict=True))
    truth = dict(zip(wanted["source_vertices"], wanted["barycentric"], strict=True))
    return all(isclose(actual.get(vertex, 0.), truth.get(vertex, 0.), rel_tol=0., abs_tol=1e-8)
               for vertex in actual.keys() | truth.keys())


def check_lines(section, current):
    need(section["status"] == "measured" and section["width_mm"] == 7. and section["numeric_resolution_mm"] == .008,
         "Continuous section reference length or physical precision changed")
    sides = {}
    need(pin(SECTION_TRUTH)["sha256"] == SECTION_TRUTH_SHA, "Independent full source section changed")
    independent = read(SECTION_TRUTH)["sections"][current]
    archive = checked(read(scene.INPUTS)["inputs"][current]["array"])
    with np.load(archive, allow_pickle=False) as raw:
        native = {field: raw[field] for field in ("triangles", "polygons", "material_slots")}
    for name in ROLES:
        line = section[name]
        half, peak = (line[key] for key in ("nasal_half_maximum", "nasal_crest"))
        need(half["status"] == "measured" and -3.5-2e-8 <= half["offset_from_center_mm"] <= 2e-8
             and isfinite(half["outward_above_own_chord_mm"]) and source_point(half["source"])
             and isclose(half["toward_nose_mm"], -half["offset_from_center_mm"], rel_tol=0., abs_tol=1e-9),
             "The measured half maximum did not have an in-range coordinate or native witness")
        truth = independent[name]["nasal_half_maximum"]
        location, = truth["location"]
        all_witnesses = [row for block in truth["positions"] for row in block["locations"]]
        need(truth["unique"] and half["location"] == location
             and isclose(half["outward_above_own_chord_mm"], truth["height_mm"], rel_tol=0., abs_tol=1e-8)
             and any(isclose(half["offset_from_center_mm"], row["offset_mm"], rel_tol=0., abs_tol=1e-8)
                     and same_native_witness(half, row, native) for row in all_witnesses), "Real half maximum differs from independent continuous source geometry")
        if name == "reference":
            need(peak["status"] == "unknown" and peak["reason"] == "maximum_at_center_boundary"
                 and "outward_above_own_chord_mm" not in peak and abs(half["offset_from_center_mm"]) <= 2e-8
                 and isclose(half["outward_above_own_chord_mm"], -line["center_sag_mm"], rel_tol=0., abs_tol=2e-8)
                 and half["source"]["source_triangle"] == line["center_source"]["source_triangle"]
                 and all(isclose(a,b, rel_tol=0., abs_tol=1e-8) for a,b in zip(
                     half["source"]["barycentric"], line["center_source"]["barycentric"], strict=True)),
                 "A monotone-to-center half-section was still called an internal crest")
        else:
            need(peak["status"] == "measured" and peak["source"] == half["source"]
                 and isclose(peak["offset_from_center_mm"], half["offset_from_center_mm"], rel_tol=0., abs_tol=2e-8)
                 and isclose(peak["outward_above_own_chord_mm"], half["outward_above_own_chord_mm"], rel_tol=0., abs_tol=2e-8),
                 "The established target inner crest was not preserved")
            flanks = peak["flanks"]
            need(set(flanks) == {"toward_nose", "toward_center"} and
                 -3.5 <= flanks["toward_nose"]["offset_from_center_mm"] < peak["offset_from_center_mm"]
                 < flanks["toward_center"]["offset_from_center_mm"] <= 0.,
                 "Measured interior crest does not have two ordered flanks inside the half span")
            for witness in flanks.values():
                need(source_point(witness["source"]) and witness["drop_mm"] >= .008-1e-12 and
                     isclose(witness["drop_mm"],
                             peak["outward_above_own_chord_mm"] - witness["outward_above_own_chord_mm"],
                             rel_tol=0., abs_tol=1e-8), "A saved-frame flank lacks real source or above-resolution drop")
        sides[name] = {"half_maximum": half, "interior_crest": peak,
                       "center_sag_mm": line["center_sag_mm"], "center_source": line["center_source"]}
    return sides


def capture(leaf, client, opened, info, result, label, ref, current, baseline):
    if label == "first_publish":
        with patch.object(photo.driver, "SESSION", run.SESSION):
            return photo.read_request(leaf, client, opened, info, result, label, ref, current, baseline)
    args = {"op": "review", "profile_detail": "opposite_eye", "preview_ref": "current",
            "session_id": run.SESSION, "reference_ref": ref}
    if label == "foreign_section":
        past = read(leaf.parent / "subtle/VISIBLE_CATALOG.json")[run.SERVER][run.TOOL]
        foreign = past["inputSchema"]["properties"]["reference_ref"]["const"]
        need(foreign != ref, "Wrong-source control did not exercise a genuinely different saved anchor/ref")
        args["reference_ref"] = foreign
    if label == "paired_points":
        args.update(profile_detail="opposite_eye_change", measurement_detail="points")
    reply, body, timing = run.earlier.run_wire(leaf, client, opened, result, args)
    need(body["read_only"] and body["writes"] == 0 and "originals_delivery" not in body and not photo.shared_work(leaf),
         "Ordinary readonly section request delivered files or acquired edit authority")
    if label == "paired_points":
        name = "same_light" if current == baseline == "light" else "base_to_light"
        need(not reply["isError"] and body["status"] == "reviewed", "Previously valid 057 saved point route refused")
        truth = read(POINT_TRUTH)["cases"][name]
        verdict = frozen_points(body, truth)
        timing["original_point_truth"] = {**verdict, "truth": pin(POINT_TRUTH),
                                          "file": body["bilateral_change"]["binding"]["current_file_sha256"]}
        return timing
    report = body["opposite_eye_comparison"]
    need(report["writes"] == 0, "Compound readonly reply allowed modification")
    if leaf.name in {"foreground", "foreign"}:
        ref_section = report.get("section", {}).get("reference") or {}
        outcome = ref_section.get("nasal_half_maximum") or {}
        need((report.get("status") == "unknown" or report.get("section", {}).get("status") == "unknown"
              or ref_section.get("status") == "unknown" or outcome.get("status") == "unknown")
             and not ("outward_above_own_chord_mm" in outcome or ref_section.get("nasal_crest", {}).get("status") == "measured"),
             "Unverified or occluded reference claimed a numeric maximum")
        need(report.get("reason") or report.get("section", {}).get("reason") or ref_section.get("reason")
             or outcome.get("reason"), "No explanation for withheld comparison")
        if leaf.name == "foreground":
            real = read(leaf / "ACTUAL_FOREGROUND.json")
            need(real["status"] == "pass", "No real reference-first foreground obstruction")
            timing["physical_occlusion"] = pin(leaf / "ACTUAL_FOREGROUND.json")
        timing["unknown_reason"] = (report.get("reason") or report.get("section", {}).get("reason") or
                                    ref_section.get("reason") or outcome.get("reason"))
    else:
        native = read(scene.INPUTS)["inputs"]
        binding = report["binding"]
        need(not reply["isError"] and body["status"] == "reviewed" and binding["stage"] == current
             and binding["file_sha256"] == native[current]["source"]["sha256"] and binding["session_id"] == run.SESSION,
             "The actual ordinary crest had wrong selected file or pose")
        timing.update(sides=check_lines(report["section"], current), source=binding, works=report["work"])
    return timing


def launch(generation, source):
    out = ROOT / "preflight" / generation
    out.mkdir(parents=True, exist_ok=False)
    finished = {}
    for name in CASES:
        leaf = out / name
        with (patch.object(app, "CONTROLS", CASES), patch.object(scene, "owned", mounted(scene.owned)),
              patch.object(app, "capture_call", capture), patch.object(app, "direct_wire", run.earlier.exact_direct)):
            result = app.case(leaf, "B", source, name)
        test = {"status": "failed", "actual": pin(leaf / "RESULT.json")}
        try:
            need(previous.safe(result) and result.get("direct_wire") and result["status"] == "preflight_transport_read",
                 "Candidate actual ordinary read/custody gate did not pass")
            if name == "photo_regression":
                test["056_actual_links_open_after_close"] = photo.closure(leaf, result)
            test["status"] = "pass"
        except Exception:
            test["error"] = traceback.format_exc()
        finished[name] = test
        if not result.get("owner_exit") or result.get("app_cleanup_failure"):
            break
    complete = set(finished) == set(CASES) and all(row["status"] == "pass" for row in finished.values())
    put(out / "RESULT.json", {"status": "pass" if complete else "failed", "models": 0, "product": source,
                             "cases": finished, "input_plan": pin(ROOT / "intake/PLAN.json")})
    return complete


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generation", required=True)
    cli.add_argument("--source", type=Path, required=True)
    cli.add_argument("--commit", required=True)
    opts = cli.parse_args()
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", opts.generation), "Invalid new candidate preflight generation")
    run.prepare()
    frozen = opts.source.resolve(strict=True)
    actual = scene.select(frozen, opts.commit)
    return launch(opts.generation, {"path": str(frozen), "product": actual})


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

