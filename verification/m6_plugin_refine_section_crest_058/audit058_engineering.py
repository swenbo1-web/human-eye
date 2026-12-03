"""Bind ordinary App sections and protected regressions to independent native evidence."""
from math import isclose
from pathlib import Path
import sys

import numpy as np

from freeze058 import ARCHIVE, HERE, POINT, PRODUCT, ROOT, pin, read, write

for previous in ("m6_plugin_refine_user_openable_originals_056", "m6_plugin_refine_paired_point_detail_057"):
    sys.path.insert(0, str(HERE.parent / previous))
from audit056 import direct_app, publication, wire
from audit057_engineering import point_data
from open_originals056 import open_exact
from audit054_blind import require


TRUTH = ROOT / "geometry" / "SECTION_TRUTH_001.json"
SECTION_TOL_MM = 1.e-7


def body(call):
    return wire._packet_body(call["reply"])


def authentic_input(leaf, current, before="base"):
    known = read(ARCHIVE / "intake" / "INPUTS.json")["inputs"]
    cfg = read(leaf / "LIVE_SAVED_053.json")["local_refine"]
    ordered = tuple(known[stage]["source"]["sha256"] for stage in (before, current))
    opened = (pin(Path(cfg["review_file"]["path"]))["sha256"], pin(Path(cfg["input_blend"]))["sha256"])
    require(opened == ordered == (cfg["review_file"]["sha256"], cfg["input_sha256"]), "actual current/paired saved draft bytes differ from preregistered identity")
    return {"current_file": ordered[1], "paired_file": ordered[0], "session": cfg["session_id"]}


def bound_section(call, source):
    reply = body(call)
    report = reply.get("opposite_eye_comparison") or {}
    binding = report.get("binding") or {}
    args = call["arguments"]
    require(args["op"] == "review" and args.get("profile_detail") == "opposite_eye" and report.get("writes") == reply.get("writes") == 0
            and reply.get("read_only") is True and binding.get("file_sha256") == source["current_file"]
            and binding.get("session_id") == source["session"] == args.get("session_id")
            and binding.get("reference_ref") == args.get("reference_ref"), "current eyes within the same authenticated saved read-only draft not proved")
    return report


def preflight_rows(leaf):
    result = read(leaf / "RESULT.json")
    state = wire.stable_native(leaf, result)
    wire_calls = direct_app(leaf, result)
    steps = result.get("actual_reads", {})
    names = list(steps) if len(steps) == len(wire_calls) else [f"actual_{i+1}" for i in range(len(wire_calls))]
    return result, state, dict(zip(names, wire_calls, strict=True))


def old_counterexample(leaf, out):
    result, custody, calls = preflight_rows(leaf)
    require(result["product"]["commit"] == PRODUCT and len(calls) == 1, "baseline required one actual A ordinary read")
    (call, real_app), = calls.values()
    active = authentic_input(leaf, "light")
    report = bound_section(call, active)
    reference = report["section"]["reference"]
    target = report["section"]["target"]
    peak = reference["nasal_crest"]
    if report["section"]["status"] != "measured" or peak["status"] != "measured" or target["nasal_crest"]["status"] != "measured":
        raise ValueError("old exact condition did not reproduce same known measurements")
    displaced_old = peak["outward_above_own_chord_mm"]
    center = -reference["center_sag_mm"]
    require(isclose(displaced_old, .221653849793134, abs_tol=SECTION_TOL_MM) and isclose(center, .250160629383136, abs_tol=SECTION_TOL_MM)
            and center-displaced_old > report["section"]["numeric_resolution_mm"]
            and reference["center_source"]["source_triangle"] == peak["source"]["source_triangle"] == 16734,
            "legacy exact center did not contradict old claimed nasal-half peak on identical source triangle")
    write(out, {"status": "pass_old_contradiction_reproduced", "scene": active, "same_actual_app_dispatch": real_app,
                "body": report, "legacy_reference_nose_node_mm": displaced_old, "reference_center_mm": center,
                "center_exceeds_legacy_mm": center-displaced_old,
                "before_after_native": custody["unchanged_before"], "ended_owners": custody["owned_exit_receipts"],
                "limit": "One higher center falsifies the old reported nasal-half maximum. The entire half maximum and the strictly interior higher point require separate independent native proof."})


def normalized(source):
    if isinstance(source, list):
        return [normalized(x) for x in source]
    if isinstance(source, dict):
        return {key: normalized(val) for key, val in source.items() if not key.endswith("_ns") and key not in {"reference_ref", "session_id"}}
    return source


def source_witness(geometry, source, expected):
    triangle = source["source_triangle"]
    weights = np.asarray(source["barycentric"], dtype=float)
    require(triangle in expected["front_faces"] and np.all(weights >= -1.e-8) and abs(weights.sum()-1.0) <= 1.e-8
            and source["source_polygon"] == int(geometry["polygons"][triangle])
            and source["material_slot"] == int(geometry["material_slots"][triangle])
            and tuple(source["source_vertices"]) == tuple(geometry["triangles"][triangle]),
            "returned point does not have an original first-hit native triangle and admissible weights")
    world = weights @ geometry["world"][geometry["triangles"][triangle]]
    require(np.max(np.abs(world - expected["source"]["world"])) <= 1.e-9, "native barycentric evidence does not recover source location")
    return {"source_triangle": triangle, "source_polygon": source["source_polygon"], "own_angle_face_from_independent_ray": expected["source"]["angled_triangle"],
            "location_error_mm": 1000.0 * float(np.max(np.abs(world - expected["source"]["world"])))}


def authenticated_position(stage_shape, reported, expected):
    require(abs(reported["offset_from_center_mm"] - expected["offset_mm"]) <= SECTION_TOL_MM
            and abs(reported["toward_nose_mm"] + expected["offset_mm"]) <= SECTION_TOL_MM
            and abs(reported["outward_above_own_chord_mm"] - expected["height_mm"]) <= SECTION_TOL_MM,
            "closed-half result does not bind to the independent continuous native value")
    return source_witness(stage_shape, reported["source"], expected)


def check_sections(report, stage):
    known = read(ARCHIVE / "intake" / "INPUTS.json")["inputs"][stage]["array"]
    archive = read(TRUTH)["sections"][stage]
    section = report["section"]
    require(section["status"] == "measured" and section["width_mm"] == 7.0 and section["numeric_resolution_mm"] == .008,
            "candidate changed the true measured section, full chord or resolution")
    observed = {}
    with np.load(wire.checked(known), allow_pickle=False) as geometry:
        for side in ("target", "reference"):
            expected = archive[side]
            actual = section[side]
            maximum = actual["nasal_half_maximum"]
            native = expected["nasal_half_maximum"]
            require(maximum["status"] == "measured" and maximum["location"] in native["location"]
                    and maximum["unique"] == native["unique"] and abs(actual["center_sag_mm"] - expected["center_sag_mm"]) <= SECTION_TOL_MM,
                    "actual closed aperture maximum or center meaning changed")
            ref, = native["positions"][0]["locations"]
            shape_proof = authenticated_position(geometry, maximum, ref)
            crest = actual["nasal_crest"]
            drop = {}
            if expected["interior_peak"]["status"] == "verified_at_maximum":
                require(crest["status"] == "measured" and maximum["location"] == "interior", "real target inside crest became unavailable")
                authenticated_position(geometry, crest, ref)
                for kind, key in (("toward_nose", "nasal_side"), ("toward_center", "center_side")):
                    found = crest["flanks"][kind]
                    native_side = expected["interior_peak"]["two_sided_relief"][0][key]
                    check = authenticated_position(geometry, found, native_side)
                    require(found["drop_mm"] > .008 and abs(found["drop_mm"] - (native["height_mm"] - native_side["height_mm"])) <= SECTION_TOL_MM,
                            "true interior crest does not have both proven drops beyond resolution")
                    drop[kind] = {"drop_mm": found["drop_mm"], "source": check}
            else:
                require(crest["status"] == "unknown" and crest["reason"] == "maximum_at_center_boundary",
                        "reference center boundary was again labelled as a measured internal crest")
            observed[side] = {"maximum": maximum, "proof": shape_proof, "interior_peak": crest["status"], "drops": drop,
                              "true_lower_local_peak_exists": bool(expected["smaller_interior_rises"])}
    return observed


def open_photo(leaf, out):
    _, scope, entries = preflight_rows(leaf)
    visible = [(call, raw) for call, raw in entries.values() if body(call).get("originals_delivery", {}).get("files")]
    (call, genuine), = visible
    scene = authentic_input(leaf, "light")
    directory = (leaf / "review-originals").resolve(strict=True)
    current = publication({"provider_reply": call["reply"]}, scene, {row["sha256"]: row for row in scope["private_render_artifacts"]}, directory)
    actual = {row["role"]: open_exact(row["markdown_target"], row, directory, closed_ns=scope["resources_observed_released_ns"],
                 fresh_receipt_dir=out.parent / "photo_058_after_owner_exit") for row in current}
    require(set(actual) == {"target_angle_preview", "portrait_preview"}
            and all(result["status"] == "opened_exact_png" for result in actual.values()), "056 actual ordinary original regressed")
    write(out, {"status": "pass", "exact_genuine_app": genuine, "actual_wic_decodes": actual, "archived_scene": scene,
                "owned_exit": scope["owned_exit_receipts"], "live_desktop_or_human_click": None})


def candidate(root, out):
    old = read(ROOT / "audit" / "OLD_COUNTEREXAMPLE_APP_001.json")
    checked = {}
    for stage in ("light", "balanced", "subtle"):
        leaf = root / stage
        result, native, reads = preflight_rows(leaf)
        (call, proof), = reads.values()
        verified = bound_section(call, authentic_input(leaf, stage))
        require(not call["reply"]["isError"], "registered actual section unavailable")
        measured = check_sections(verified, stage)
        if stage == "light":
            old_body = old["body"]
            require(all(normalized(old_body[field]) == normalized(verified[field]) for field in
                        ("patch", "registration_uncertainty", "registration", "binding", "requests_further_edit")),
                    "identical real archived stage changed ordinary noncrest data")
            for side in ("target", "reference"):
                old_side = old_body["section"][side]
                now_side = verified["section"][side]
                require(all(old_side[key] == now_side[key] for key in old_side if key != "nasal_crest"),
                        "continuous old section / center measurements changed outside declared maximum and crest")
        checked[stage] = {"raw_runner_status": result["status"], "exact_actual_app": proof, "native_closed": native["owned_exit_receipts"],
                          "source_checked": verified["binding"], "paired_own_half": measured,
                          "scene_work": verified["work"], "ordinary_utf8_bytes": len(call["reply"]["content"][0]["text"].encode("utf-8"))}
    for mode in ("foreground", "foreign"):
        leaf = root / mode
        _, native, reads = preflight_rows(leaf)
        (call, proof), = reads.values()
        raw = body(call)
        report = raw["opposite_eye_comparison"]
        section = report.get("section") or {}
        reference = section.get("reference") or {}
        maximum = reference.get("nasal_half_maximum") or {}
        require(raw["read_only"] and raw["writes"] == report["writes"] == 0
                and any(row.get("status") == "unknown" for row in (report, section, reference, maximum))
                and maximum.get("outward_above_own_chord_mm") is None
                and (reference.get("nasal_crest") or {}).get("status") != "measured", "ordinary unverified reference leaked a measured peak")
        observation = None
        if mode == "foreground":
            path = leaf / "ACTUAL_FOREGROUND.json"
            view = read(path)
            require(view["with_foreground"]["reference"]["object"] != view["initial"]["reference"]["object"]
                    and view["with_foreground"]["target"] == view["initial"]["target"], "no independent actual left-reference first layer obstruction")
            observation = pin(path)
        checked[mode] = {"actual_app": proof, "the_actual_case": observation, "closed": native["owned_exit_receipts"], "actual_report": report}
    previous = read(POINT / "geometry" / "POINT_TRUTH_001.json")["cases"]
    for mode, old_stage, pair in (("selected_point", "base", "base_to_light"), ("same", "light", "same_light")):
        leaf = root / mode
        _, native, reads = preflight_rows(leaf)
        (call, proof), = reads.values()
        report = body(call)["bilateral_change"]
        scene = authentic_input(leaf, "light", old_stage)
        require(scene["current_file"] == report["binding"]["current_file_sha256"] and scene["paired_file"] == report["binding"]["before_file_sha256"]
                and call["arguments"].get("measurement_detail") == "points" and not call["reply"]["isError"], "057 valid point route scope/operation changed")
        audit = point_data(report, previous[pair])
        if mode == "same":
            require(audit["actual_numeric_zeros"] == 251, "unchanged numeric zeros and unavailable values merged")
        checked[mode] = {"actual_app": proof, "source": scene, "057_saved_point_result": audit, "closed": native["owned_exit_receipts"]}
    photo = out.parent / "PHOTO_058_INDEPENDENT_001.json"
    if not photo.exists():
        open_photo(root / "photo_regression", photo)
    checked["photo_regression"] = pin(photo)
    write(out, {"status": "pass", "models": 0, "preflight": checked,
                "independent_exact_source_and_analytic_controls": pin(TRUTH), "legacy_online_comparison": pin(ROOT / "audit" / "OLD_COUNTEREXAMPLE_APP_001.json"),
                "shared_edge_policy": "Accept a chosen original first-hit face on a proved equal-boundary edge only when its actual barycentric world location matches the independent physical point."})


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("old", "photo", "candidate"))
    cli.add_argument("--leaf", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    {"old": old_counterexample, "photo": open_photo, "candidate": candidate}[args.phase](args.leaf, args.out)
