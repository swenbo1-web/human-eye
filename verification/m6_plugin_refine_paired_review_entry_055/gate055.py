"""Compare the actual zero-model A/B App preflights before releasing formal slots."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from time import perf_counter_ns

from PIL import Image

import run055 as driver

ROOT = driver.ROOT
need, pin, read, checked, put = driver.need, driver.pin, driver.read, driver.checked, driver.put
ALLOWED_CATALOG_CHANGES = {
    ("description",),
    ("inputSchema", "properties", "profile_detail", "description"),
    ("inputSchema", "properties", "reference_ref", "description"),
}
TIME_FIELDS = {"wall_ns", "current_capture_wall_ns", "background_wall_ns", "snapshot_ns", "crop_ns", "render_ns"}
FORMAL_TASKS = ("numeric", "mixed", "photos")


def catalogue(case, left, right):
    catalogs = [read(leaf / "VISIBLE_CATALOG.json")[driver.SERVER] for leaf in (left, right)]
    a, b = catalogs
    need(set(a) == set(b) == driver.previous.ALLOW, "The genuine service changed the seven visible names")
    need(all(a[name] == b[name] for name in a if name != driver.TOOL), "An unrelated tool changed")
    first, second = (tools[driver.TOOL] for tools in catalogs)
    changed = []
    for key in sorted(ALLOWED_CATALOG_CHANGES):
        old, new = first, second
        for part in key[:-1]:
            old, new = old.get(part, {}), new.get(part, {})
        if old.get(key[-1]) != new.get(key[-1]):
            changed.append({"path": key, "A": old.pop(key[-1]), "B": new.pop(key[-1])})
    if driver.CONTROLS[case][2]:
        need({row["path"] for row in changed} == ALLOWED_CATALOG_CHANGES,
             "Eligible ordinary App did not display exactly the three intended strings")
        text = next(row["B"] for row in changed if row["path"] == ("description",))
        need(all(s in text for s in ("op=review", "profile_detail=opposite_eye_change", "preview_ref=current", "reference_ref",
                                     "view_preview", "pictures-only", "profile_detail=opposite_eye"))
             and not re.search(r"fengchi|wind|50570|\.blend|[A-Za-z]:[/\\]", text, re.IGNORECASE),
             "Actual expanded ordinary catalog contains missing guidance or private fixture details")
    else:
        need(not changed, "A changed description reached an unqualified ordinary session")
    refs = []
    for tool in (first, second):
        ref = tool["inputSchema"]["properties"].get("reference_ref", {}).pop("const", None)
        if driver.CONTROLS[case][2]:
            need(type(ref) is str and re.fullmatch(r"opposite-eye:[0-9a-f]{64}", ref), "An active private registration is missing")
        refs.append(ref)
    need(first == second, "Actual ordinary tool schema/parameters beyond descriptions changed")
    return {"text_differences": changed, "original_constraints_equal": True,
            "all_7_provider_definitions_same_as_app": True, "session_local_opaque_references": refs}


def stable_body(body, differences, side, ref, parent=()):
    if isinstance(body, dict):
        out = {}
        for key, value in body.items():
            location = (*parent, key)
            scoped = (key == "scope_ref" and isinstance(value, str)
                      and re.fullmatch(r"saved-review:[0-9a-f]{32}", value))
            time = key in TIME_FIELDS and type(value) is int
            pid = key == "pid" and parent[:2] == ("work", "workers") and type(value) is int
            opaque = key == "reference_ref" and parent in {
                ("bilateral_change", "binding"), ("opposite_eye_comparison", "binding")} and ref is not None
            native_raster_digest = (len(parent) == 3 and parent[0] == "images"
                                    and parent[2] == "native_full_render" and key == "sha256")
            if opaque:
                need(value == ref, "Result was bound to a different private reference than the same App schema")
            if scoped or time or pid or opaque or native_raster_digest:
                differences.append({"side": side, "field": list(location), "value": value})
            else:
                out[key] = stable_body(value, differences, side, ref, location)
        return out
    if isinstance(body, list):
        return [stable_body(value, differences, side, ref, (*parent, index)) for index, value in enumerate(body)]
    return body


def check_native_rasters(first, second):
    result = {}
    for role in first["roles"]:
        before, after = (source["roles"][role] for source in (first, second))
        a, b = (receipt["native_full_render"][0] for receipt in (before, after))
        with Image.open(checked(a)) as image_a, Image.open(checked(b)) as image_b:
            need(image_a.mode == image_b.mode and image_a.size == image_b.size
                 and image_a.tobytes() == image_b.tobytes(), "Decoded source render pixels differ")
            native_fields = sorted(key for key in image_a.info.keys() | image_b.info.keys()
                                   if image_a.info.get(key) != image_b.info.get(key))
        need(set(native_fields) <= {"File", "Date", "Time", "RenderTime"},
             "Native source changed an image metadata field beyond source path and clocks")
        result[role] = {"A": a, "B": b, "same_decoded_original_pixels": True, "only_file_tags": native_fields}
    return result


def compare_calls(case, leaves, rows, refs):
    calls = [row["calls"] for row in rows]
    need(len(calls[0]) == len(calls[1]) == len(driver.CONTROLS[case][3]), "Ordinary read counts differ")
    results = {}
    for label, a, b in zip(driver.CONTROLS[case][3], *calls, strict=True):
        first, second = source = [read(checked(stamp)) for stamp in (a, b)]
        arguments = []
        for packet, ref in zip(source, refs, strict=True):
            current = dict(packet["arguments"])
            if "reference_ref" in current:
                need(ref and current.pop("reference_ref") == ref, "Request did not use its App's own registered reference")
            arguments.append(current)
        need(arguments[0] == arguments[1] and first["server"] == second["server"] == driver.SERVER
             and first["tool"] == second["tool"] == driver.TOOL, "Ordinary request selected different arguments")
        raw_a, raw_b = (x["reply"] for x in source)
        need({k:v for k,v in raw_a.items() if k != "content"} == {k:v for k,v in raw_b.items() if k != "content"}
             and raw_a["content"][1:] == raw_b["content"][1:], "Original enclosing facts or actual PNG blocks differ")
        differences = []
        values = [stable_body(driver.previous.body(raw), differences, side, ref)
                  for raw, side, ref in zip((raw_a, raw_b), ("A", "B"), refs, strict=True)]
        need(values[0] == values[1], f"Ordinary A/B body differs after explicit clock/PID/scope normalization in {case}/{label}")
        result = {"A": a, "B": b, "stable_body_equal": True,
                  "nonsemantic_values": differences, "exact_image_blocks": len(raw_a["content"])-1,
                  "actual_app_wall_ns": [row["end_ns"]-row["begin_ns"] for row in source]}
        if label == "view":
            pictures = [read(leaf / "RUNTIME_IMAGE_EVIDENCE.json") for leaf in leaves]
            need(all(photo["actual_app_image_blocks"] and photo["actual_current_near_and_full"] for photo in pictures),
                 "Both arms need actual current original-pixel crop and full-image transport")
            result.update(typed_apps_images=True, native_pixel_checks=check_native_rasters(*pictures),
                          actual_pictures=[pin(leaf / "RUNTIME_IMAGE_EVIDENCE.json") for leaf in leaves],
                          user_open_action_source=[photo["verified_user_open_action"] for photo in pictures])
        results[label] = (result, values[0])
    return results


def verify_geometry(label, expected, body):
    value = body["bilateral_change"]
    section = value["patch"]
    common, counts = section["common"], expected["counts"]
    nominal = section["nominal"]
    need(value["binding"]["before_stage"] == expected["before"] and value["binding"]["current_stage"] == expected["current"]
         and value["binding"]["frame"] == expected["pair_identity"]["frame"] and
         common["valid"] == counts["common_valid"] and common["total"] == counts["nominal_total"] and
         common["missing_same_layer_or_visibility"] == counts["missing_same_layer"] and
         common["missing_same_row_endpoints"] == counts["missing_row_ends"] and
         (nominal["closer"], nominal["farther"], nominal["within_numeric_resolution"]) ==
         (counts["improved"], counts["worse"], counts["within_resolution"]) and
         section["status"] == counts["whole_patch_status"], f"Independent coverage differs for {label}")
    for api_name, private_name in (("center", "center"), ("largest_nominal_decline", "noncenter")):
        point, truth = value["representatives"][api_name], expected[private_name]
        need(abs(point["nominal"]["change_toward_reference_mm"] - truth["nominal"]["signed_improvement_mm"]) < 2e-8
             and point["toward_temple_mm"] == truth["offset_mm"]["toward_temple"]
             and point["up_mm"] == truth["offset_mm"]["up"]
             and point["perturbations"]["status"] == {"stable_nearer": "stable_closer"}.get(
                 truth["alignment"]["status"], truth["alignment"]["status"]),
             f"Independent numerical point or alignment class differs in {label}/{api_name}")
    return {"pair_identity": value["binding"], "common": common, "nominal": nominal,
            "representative_classes": {name: point["perturbations"]["status"] for name, point in value["representatives"].items()}}


def entry(main, photos, output):
    start = perf_counter_ns()
    truth_path = ROOT / "geometry/TRUTH.json"
    truth = read(truth_path)
    need(truth["contract"] == driver.CONTRACT.split(":", 1)[0], "Independent raw truth is not cycle 055")
    sources, reports, case_results = {}, {}, {}
    for arm in ("A", "B"):
        main_aggregate, photo_aggregate = (ROOT / "preflight" / run / arm / "RESULT.json" for run in (main, photos))
        ordinary, media = read(main_aggregate), read(photo_aggregate)
        need(ordinary["status"] == media["status"] == "pass" and ordinary["models"] == media["models"] == 0
             and ordinary["product"] == media["product"], "Same-arm real App receipts are not qualified")
        reports[arm] = {**ordinary["cases"], **media["cases"]}
        sources[arm] = ordinary["product"]
    for name in driver.CONTROLS:
        leaves = [checked(reports[arm][name]["receipt"]).parent for arm in ("A", "B")]
        receipts = [read(leaf / "RESULT.json") for leaf in leaves]
        need(all(row["status"] == "preflight_transport_read" and row["observed_turn_submissions"] == 0
                 and driver.previous.safe(row) and row["direct_wire"]["models"] == 0
                 and row["direct_wire"]["native"]["owned_exit_receipts"]["all_owned_closed"] for row in receipts),
             f"App/GUI/relay preflight custody not proven in {name}")
        differences = catalogue(name, *leaves)
        calls = compare_calls(name, leaves, receipts, differences["session_local_opaque_references"])
        result = {"how": {"A": reports["A"][name]["receipt"], "B": reports["B"][name]["receipt"]},
                  "catalogue": differences, "calls": {label: row[0] for label, row in calls.items()},
                  "blender_coordinates_and_readonly": True, "closed_owned_wall_ns": [row["wall_ns"] for row in receipts]}
        if name in ("numeric", "mixed"):
            expected = truth["cases"]["numbers" if name == "numeric" else "numbers_and_photos"]
            result["independent_native_agreement"] = verify_geometry(name, expected, calls["paired"][1])
        case_results[name] = result
    result = {"status": "pass", "models": 0, "sources": sources, "comparison": case_results,
              "preflight": {arm: {task: reports[arm][task]["receipt"] for task in FORMAL_TASKS} for arm in reports},
              "ordinary_original_image_transport_verified": True, "preflight_user_open_action_observed": False,
              "geometry": pin(truth_path), "geometry_inputs": pin(ROOT / "geometry/INPUTS.json"),
              "rubric": pin(ROOT / "audit/FROZEN_055_RUBRIC.json"),
              "photo_addendum": pin(ROOT / "audit/PHOTO_BINDING_ADDENDUM_001.json"),
              "independent_app_equivalence": pin(ROOT / "audit/APP_EQUIVALENCE_001.json"),
              "elapsed_ns": perf_counter_ns()-start, "comparator": pin(Path(__file__))}
    put(output, result)
    return result


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--main", default="app_001")
    arg.add_argument("--photos", default="images_001")
    arg.add_argument("--out", type=Path, required=True)
    options = arg.parse_args()
    entry(options.main, options.photos, options.out)


if __name__ == "__main__":
    main()

