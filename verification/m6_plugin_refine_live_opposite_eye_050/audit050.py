"""Independently audit M6 050 live geometry and ordinary tool receipts.

The numerical path uses only the native arrays collected in the actual Blender
session and the fixed 048 anatomical registration. It imports no product code.
"""
from __future__ import annotations

import argparse
from hashlib import file_digest, sha256
from itertools import product
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_opposite_eye_048"))
from registration048 import Registration, pixel_to_yz

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-LIVE-OPPOSITE-EYE-050")
PRIOR = ROOT.with_name("M6-PLUGIN-REFINE-OPPOSITE-EYE-048")
STAGES = ("base", "subtle", "light", "restored_subtle")
PREDECESSOR = {"base": "base", "subtle": "base", "light": "subtle", "restored_subtle": "base"}
HISTORICAL = {"base": "base", "subtle": "subtle", "light": "light", "restored_subtle": "subtle"}
ATTEMPTS = {"base": 0, "subtle": 1, "light": 2, "restored_subtle": 2}
TOLERANCE_MM = .008
LOCKED = (27778, 27779, 27781, 27789, 27792, 27793, 27796, 27797, 27815)
MEASURE_FIELDS = ("world", "triangles", "polygons", "material_slots")
STATIC_FIELDS = ("triangles", "polygons", "material_slots", "triangle_loops", "matrix", "native_base")
POSE_FIELDS = ("pid", "scene", "view_layer", "object", "mesh", "frame", "units_m",
               "registered_triangle", "registered_polygon", "registered_material_slot", "material_binding")
UNCHANGED_FIELDS = (*POSE_FIELDS, "source", "active_shape_key_index", "shape_keys_relative", "shape_keys",
                    "occluder_arrays", "observed_scene_objects")


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    path = path.resolve()
    with path.open("rb") as source:
        return {"path": str(path), "sha256": file_digest(source, "sha256").hexdigest(),
                "bytes": path.stat().st_size}


def require(value, message):
    if not value:
        raise ValueError(message)


def same_fields(a, b, fields):
    return all(np.array_equal(a[key], b[key]) for key in fields)


def digest_arrays(*values):
    """Reproduce the documented native digest from these independent input bytes."""
    state = sha256()
    for value in values:
        if value is None:
            state.update(b"<none>")
        else:
            state.update(repr((value.dtype.str, value.shape)).encode("ascii"))
            state.update(value.tobytes())
    return state.hexdigest()


def capture(leaf):
    original = read(leaf / "NATIVE.json")
    path = leaf / "NATIVE.npz"
    require(original["status"] == "captured" and not original["uncaptured_surface_reasons"]
            and pin(path) == original["array_file"], f"unverified intact native capture {leaf}")
    with np.load(path, allow_pickle=False) as stored:
        arrays = {key: stored[key] for key in stored.files}
    normals_file = leaf / "NORMALS.npz"
    if normals_file.is_file():
        with np.load(normals_file, allow_pickle=False) as normals:
            require("corner_normals" in normals.files and set(normals.files) <= {"corner_normals", "authored_normals"},
                    f"unverified normals sidecar {leaf}")
            arrays.update({key: normals[key] for key in normals.files})
    associations = original["occluder_arrays"]
    for index, key in enumerate(original["shape_keys"]):
        data = arrays[f"shape_key_{index}"]
        require(sha256(data.tobytes()).hexdigest() == key["coords_sha256"], f"key hash mismatch for {leaf}")
    scene = {"subject": {key: arrays[key] for key in MEASURE_FIELDS},
             "occluders": {name: {key: arrays[f"{name}__{key}"] for key in MEASURE_FIELDS} for name in associations}}
    geometry = None
    if "corner_normals" in arrays:
        geometry = digest_arrays(arrays["local"], arrays["native_base"], arrays["triangles"],
                                 arrays["triangle_loops"], arrays["polygons"], arrays["corner_normals"],
                                 arrays.get("authored_normals"), arrays["matrix"])
    return scene, arrays, original, geometry


def wire_rows(path):
    return {row["id"]: (row, line) for line in path.read_bytes().splitlines(keepends=True)
            for row in (json.loads(line),) if "id" in row}


class Wire:
    def __init__(self, leaf, transport="production"):
        self.leaf = leaf
        self.tx = wire_rows(leaf / transport / "TX.jsonl")
        self.rx = wire_rows(leaf / transport / "RX.jsonl")

    def match(self, tag):
        path = self.leaf / (tag + ".json")
        record = read(path)
        clock_path = Path(record["clock"]["path"])
        require(pin(clock_path) == record["clock"], f"clock pin mismatch: {tag}")
        slot = int(clock_path.name.split("_", 1)[0])
        request, sent = self.tx[slot]
        response, received = self.rx[slot]
        expect = {"name": record["tool"], "arguments": record["args"]}
        require(request["method"] == "tools/call" and request["params"] == expect,
                f"native client request mismatch: {tag}")
        reply = response["result"]
        text = [part["text"] for part in reply["content"] if part["type"] == "text"]
        require(len(text) == 1 and json.loads(text[0]) == record["body"] and reply["isError"] == record["is_error"],
                f"native client response mismatch: {tag}")
        clock = read(clock_path)
        require(clock["tx_bytes"] > 0 and clock["rx_bytes"] > 0 and clock["received_ns"] > clock["start_ns"],
                f"unusable client clock: {tag}")
        def same_byte_length(wire, n):
            return n in (len(wire), len(wire.rstrip(b"\r\n")) + 1)
        return record, {"request_id": slot, "receipt": pin(path), "start_ns": clock["start_ns"],
                        "received_ns": clock["received_ns"], "wall_ns": clock["received_ns"] - clock["start_ns"],
                        "tx_bytes": clock["tx_bytes"], "rx_bytes": clock["rx_bytes"],
                        "stdout_archive_lengths_match_clock": same_byte_length(sent, clock["tx_bytes"])
                        and same_byte_length(received, clock["rx_bytes"])}


def uncertainty(registration, rays, aligned_sag):
    variants = registration.variants()
    xx = np.linspace(variants[:, 0].min(), variants[:, 0].max(), 5)
    yy = np.linspace(variants[:, 1].min(), variants[:, 1].max(), 5)
    combined = [*variants, *map(np.asarray, product(xx, yy))]
    sift = []
    for pixel in combined:
        point = pixel_to_yz(pixel, registration.camera["front"])
        seen = [registration.sample(point + [offset / registration.scale, 0], "reference", rays)
                for offset in (-3.5, 0, 3.5)]
        if all(row["status"] == "measured" for row in seen):
            left, mid, right = [p["front"]["depth"] for p in seen]
            sift.append((left / 2 + right / 2 - mid) * registration.scale)
    return {"tested": len(combined), "qualified": len(sift),
            "interval": [aligned_sag - max(sift) - TOLERANCE_MM, aligned_sag - min(sift) + TOLERANCE_MM]
            if len(sift) == len(combined) else None}


def patch_runs(horizontal, vertical, available):
    rows = []
    for height, flags in zip(vertical, available, strict=True):
        ranges = []
        begin = None
        for index, visible in enumerate(np.r_[flags, False]):
            if visible and begin is None:
                begin = index
            elif not visible and begin is not None:
                ranges.append([float(horizontal[begin]), float(horizontal[index - 1])])
                begin = None
        rows.append([float(height), int(flags.sum()), ranges])
    return rows


def independently_measure(registration, scene):
    require(same_fields(registration.base["subject"], scene["subject"],
                        ("triangles", "polygons", "material_slots")), "live native topology differs from registration")
    sections, grids, rays = {}, {}, {}
    for side in ("reference", "target"):
        rays[side] = registration.ray_pair(scene, side)
        sections[side] = registration.exact(scene, side, rays[side])
        grids[side] = np.isfinite(registration.patch(side, rays[side])[0])
    common = grids["reference"] & grids["target"]
    result = {"sides": {side: exact["status"] for side, exact in sections.items()},
              "cover": int(common.sum()), "total": int(common.size),
              "rows": patch_runs(*registration.offsets, common)}
    if not all(section["status"] == "measured" for section in sections.values()):
        result["section_reasons"] = {side: section.get("reason") for side, section in sections.items()}
        return result
    profiles = {side: exact["continuous_front"] for side, exact in sections.items()}
    left, right = [profiles[side]["distance_centre_to_own_chord_mm"] for side in ("reference", "target")]
    profile = profiles["target"]["profile_vs_own_chord_mm"]
    location, height = max([(offset, dz) for offset, dz in profile if offset < 0], key=lambda point: (point[1], point[0]))
    result.update({"reference_mm": left, "target_mm": right, "excess_mm": right - left,
                   "crest_mm": height, "crest_location_mm": location,
                   "uncertainty": uncertainty(registration, rays["reference"], right),
                   "center_triangles": {side: x["landmarks"]["center"]["native_triangles"]
                                        for side, x in profiles.items()}})
    return result


def protect(registration, baseline, current, stage):
    before, after = baseline["world"], current["world"]
    moved = np.any(before != after, axis=1)
    protect = registration.reg["hard_regions"]
    any_hard = sorted(set().union(*protect.values()))
    ids = np.arange(len(before))
    left = before[:, 1] <= registration.inputs["reference_side_motion_only_world_y_cut"]
    transition = np.isin(ids, registration.reg["transition_vertices"])
    require(same_fields(baseline, current, STATIC_FIELDS), f"{stage} native source is not fixed")
    checks = {"all_vertices": len(ids), "moved": int(moved.sum()), "left_total": int(left.sum()),
              "hard_total": len(any_hard), "left_moved": int(moved[left].sum()),
              "hard_moved": int(moved[any_hard].sum()), "locked_moved": int(moved[list(LOCKED)].sum()),
              "outside_transition_moved": int(moved[~transition].sum()),
              "individual_hard_moved": {key: int(moved[values].sum()) for key, values in protect.items()}}
    require(not any(checks[key] for key in ("left_moved", "hard_moved", "locked_moved", "outside_transition_moved")),
            f"{stage} moved protected or unauthorized vertices")
    require(checks["moved"] == (0 if stage == "base" else 57), f"{stage} actual stroke population differs")
    return checks



def verify_numeric(packet, actual, original, previous):
    section = packet["section"]
    require(section["status"] == "measured" and section["width_mm"] == 7
            and section["numeric_resolution_mm"] == TOLERANCE_MM, "bilateral line or native guard not measured")
    crest = section["target"]["nasal_crest"]
    require(crest["status"] == "measured", "actual nasal crest unavailable")
    checks = {
        "reference": (section["reference"]["center_sag_mm"], actual["reference_mm"]),
        "target": (section["target"]["center_sag_mm"], actual["target_mm"]),
        "bilateral_delta": (section["target_excess_sag_mm"], actual["excess_mm"]),
        "nasal_crest": (crest["outward_above_own_chord_mm"], actual["crest_mm"]),
        "nasal_crest_location": (crest["offset_from_center_mm"], actual["crest_location_mm"]),
    }
    for side, measured in actual["center_triangles"].items():
        require(section[side]["center_source"]["source_triangle"] in measured, f"{side} native center face differs")
    require(packet["registration"]["reference_coarse_locator"]["source_triangle"] == 16730,
            "coarse reference substituted for measured reference")
    patch = packet["patch"]
    require(patch["width_mm"] == 7 and patch["height_mm"] == 3 and patch["sample_step_mm"] == .25
            and patch["required_minimum"] == .8 and patch["valid"] == actual["cover"]
            and patch["total"] == actual["total"] and patch["paired_valid_rows"] == actual["rows"],
            "actual common patch mask or width differs")
    require(patch["status"] == ("unknown" if actual["cover"] / actual["total"] < .8 else "covered_samples"),
            "reported patch conclusion exceeds independent common coverage")
    require(abs(patch["coverage"] - actual["cover"] / actual["total"]) <= 1e-12, "patch fraction inconsistent")
    limits = packet["registration_uncertainty"]
    independent = actual["uncertainty"]
    require(limits["tested"] == independent["tested"] and limits["qualified"] == independent["qualified"]
            and independent["interval"] is not None and limits["status"] == "sampled",
            "uncertainty sample or qualifying visibility denominator changed")
    for i, label in enumerate(("lower", "upper")):
        checks[f"uncertainty_{label}"] = limits["target_excess_sag_sampled_mm"][i], independent["interval"][i]
    for label, endpoint in (("relative_to_original", original), ("relative_to_previous", previous)):
        row = packet["comparison"][label]
        declared = packet["binding"][label.removeprefix("relative_to_")]
        require(row["status"] == "measured" and row["from"] == declared,
                f"{label} actual endpoint comparison unavailable or mislabeled")
        checks[f"{label}_before_excess"] = row["before_excess_sag_mm"], endpoint["excess_mm"]
        checks[f"{label}_current_excess"] = row["current_excess_sag_mm"], actual["excess_mm"]
        checks[f"{label}_excess_improvement"] = row["excess_sag_decrease_mm"], endpoint["excess_mm"] - actual["excess_mm"]
        checks[f"{label}_nasal_crest_change"] = row["nasal_crest_change_mm"], actual["crest_mm"] - endpoint["crest_mm"]
    errors = {key: abs(observed - expected) for key, (observed, expected) in checks.items()}
    require(all(np.isfinite(error) and error <= TOLERANCE_MM for error in errors.values()),
            f"measurement disagrees with independent geometry: {errors}")
    return errors


def native_equality(before, after, stage):
    _, a, first, first_hash = before
    _, b, second, second_hash = after
    require(a.keys() == b.keys() and same_fields(a, b, a), f"{stage} read changed native coordinates or maps")
    require(all(first[field] == second[field] for field in UNCHANGED_FIELDS), f"{stage} read changed scene or key metadata")
    require(first_hash == second_hash, f"{stage} read changed evaluated native identity")
    return first_hash


def historical_matches(registration, captures):
    archive = {}
    for stage, old in HISTORICAL.items():
        historical = PRIOR / "native" / old / "NATIVE.npz"
        meta = read(historical.with_name("NATIVE.json"))
        require(meta["source"]["sha256"] == registration.inputs["inputs"][old]["sha256"]
                and meta["array_file"] == pin(historical), f"prior capture changed for {old}")
        with np.load(historical, allow_pickle=False) as raw:
            same_evaluated = same_fields(captures[stage][1], raw, ("world", "local", *STATIC_FIELDS))
        archive[stage] = {"archive": pin(historical), "world_local_native_static_arrays_bit_equal": same_evaluated,
                          "can_quote_prior_geometry": same_evaluated}
    return archive


def endpoints(packet, geometry, preview, stage, prior):
    binding = packet["binding"]
    require(binding["current"]["evaluated_geometry_sha256"] == geometry[stage]
            and binding["original"]["evaluated_geometry_sha256"] == geometry["base"]
            and binding["previous"]["evaluated_geometry_sha256"] == geometry[prior],
            f"{stage} comparison source not the independently captured current/earlier geometry")
    require(binding["current"]["preview_ref"] == preview[stage]
            and binding["original"]["preview_ref"] in (None, "current")
            and binding["previous"]["preview_ref"] == preview[prior], f"{stage} mislabeled current/earlier draft identity")
    return binding


def check_native_reads(case, wire):
    registration = Registration(PRIOR)
    proof = registration.reg
    basis = None
    captures = {}
    platform = {}
    queries = {}
    protection = {}
    independently = {}
    tokens = {}
    for stage in STAGES:
        state = case / "states" / stage
        a = capture(state / "before_read")
        b = capture(state / "after_read")
        platform[stage] = native_equality(a, b, stage)
        captures[stage] = a
        baseline = captures["base"][1]
        metadata = a[2]
        states = [read(state / timing / "STATE.json") for timing in ("before_read", "after_read")]
        require(states[0]["scope"] == states[1]["scope"]
                and states[0]["expected_preview_ref"] == states[1]["expected_preview_ref"]
                and [row["native"] for row in states] == [a[2], b[2]],
                f"{stage} review changed preview, scope, or ordinary attempt ledger")
        require(states[0]["scope"]["ordinary_attempts"] == ATTEMPTS[stage],
                f"{stage} actual trial quota differs from the frozen sequence")
        require(all(metadata[key] == captures["base"][2][key] for key in POSE_FIELDS)
                and metadata["frame"] == proof["frame"] and metadata["object"] == proof["object_name"]
                and metadata["registered_triangle"] == proof["source_triangle"],
                f"{stage} changed registered source pose or host")
        source = metadata["source"]
        if basis is None:
            basis = source
        require(source == basis and source["sha256"] == registration.inputs["inputs"]["base"]["sha256"],
                f"{stage} not read from unchanged logical source")
        if Path(source["path"]).is_file():
            require(pin(Path(source["path"])) == basis, f"{stage} source changed on disk")
        protection[stage] = protect(registration, baseline, a[1], stage)
        query, costs = wire.match(stage.upper() + "_OPPOSITE_EYE")
        require(query["args"]["op"] == "review" and query["args"]["profile_detail"] == "opposite_eye",
                f"{stage} not the normal bilateral review operation")
        require(not query["is_error"] and query["body"]["status"] == "reviewed"
                and query["body"]["read_only"] and query["body"]["writes"] == 0
                and query["body"]["trial_attempt_consumed"] is False,
                f"{stage} ordinary native business review not successful")
        packet = query["body"]["opposite_eye_comparison"]
        require(packet["status"] == "measured" and packet["writes"] == 0 and not packet["requests_further_edit"],
                f"{stage} bilateral review not native read-only")
        token = packet["binding"]["current"]["preview_ref"]
        requested = query["args"]["preview_ref"]
        require(token == requested or stage == "base" and token in (None, "current", "base") and requested in ("base", "current"),
                f"{stage} reply current draft token differs from caller selection")
        require(states[0]["scope"]["preview_ref"] == (None if stage == "base" else token)
                and states[0]["session_id"] == query["args"]["session_id"],
                f"{stage} native held scope does not belong to ordinary caller's current transition")
        require(packet["binding"]["session_id"] == query["args"]["session_id"]
                and packet["binding"]["reference_ref"] == query["args"]["reference_ref"]
                and packet["binding"]["scope_ref"] == states[0]["scope"]["scope_ref"]
                and packet["binding"]["file_sha256"] == basis["sha256"]
                and packet["binding"]["object"] == metadata["object"]
                and packet["binding"]["frame"] == metadata["frame"],
                f"{stage} ordinary binding session or registered reference changed")
        tokens[stage] = token
        queries[stage] = (packet, costs)
        independently[stage] = independently_measure(registration, a[0])
    require(len({queries[s][0]["binding"]["session_id"] for s in STAGES}) == 1
            and len({queries[s][0]["binding"]["reference_ref"] for s in STAGES}) == 1,
            "main reviews were not in one actual session/reference")
    require(all(platform[stage] is not None for stage in STAGES), "native evaluated digest has incomplete normal provenance")
    require(tokens["subtle"] == tokens["restored_subtle"] != tokens["light"], "undo did not restore exact previous preview token")
    restored = captures["restored_subtle"][1]
    previous = captures["subtle"][1]
    require(previous.keys() == restored.keys() and same_fields(previous, restored, previous)
            and captures["subtle"][2]["shape_keys"] == captures["restored_subtle"][2]["shape_keys"],
            "restored final draft coordinates/shape-key geometry differ from actual earlier subtle draft")
    archive = historical_matches(registration, captures)
    witnessed = {}
    for state in STAGES:
        packet, costs = queries[state]
        own = independently[state]
        prior = PREDECESSOR[state]
        checked_binding = endpoints(packet, platform, tokens, state, prior)
        witnessed[state] = {"review": costs, "evaluated_geometry_sha256": platform[state], "binding": checked_binding,
                            "preview_ref": tokens[state], "predecessor": prior, "original": "base",
                            "comparison_errors_mm": verify_numeric(packet, own, independently["base"], independently[prior]),
                            "independent": own, "protection": protection[state], "041_overlap": archive[state],
                            "native_metadata": {variant: pin(case / "states" / state / variant / "NATIVE.json")
                                                for variant in ("before_read", "after_read")},
                            "normals_sidecars": {variant: pin(case / "states" / state / variant / "NORMALS.npz")
                                                  for variant in ("before_read", "after_read")},
                            "unchanged_by_read": True, "ops_write_count": 0}
    return witnessed


def check_closed(leaf, wire):
    closed = read(leaf / "production/CLOSED.json")
    require(closed["reader_closed"] and closed["exit_code"] == 0 and not closed["forced"],
            "ordinary protocol process did not close cleanly")
    calls = [request["params"]["arguments"] for request, _ in wire.tx.values()
             if request.get("method") == "tools/call" and request["params"]["name"] == "human_eye_local_refine"]
    op_names = [row["op"] for row in calls]
    require(op_names.count("preview") == 2 and op_names.count("revert") == 1
            and all(row.get("visible_lift_plan_ref") for row in calls if row["op"] == "preview")
            and not {"commit", "save"}.intersection(op_names), f"unexpected mutating operation history: {op_names}")
    delivery = leaf / "delivery"
    require(all(entry.name == ".local_refine_views" and entry.is_dir() for entry in delivery.iterdir()),
            "unexpected saved delivery outside private renderer workspace")
    render = []
    for snapshot in (delivery / ".local_refine_views").rglob("*.blend*"):
        process_path = snapshot.with_name("RENDER_PROCESS.json")
        process = read(process_path)
        require(snapshot.name == "render_snapshot.blend" and snapshot.parent.name == "before"
                and str(snapshot.resolve()) in process["argv"] and process["snapshot_sha256"] == pin(snapshot)["sha256"]
                and process["exit_code"] == 0 and process["reaped"] and process["profile_removed"],
                "unexpected Blend output or incomplete private renderer cleanup")
        render.append({"snapshot": pin(snapshot), "render_process": pin(process_path),
                       "snapshot_ns": process["snapshot_ns"], "background_wall_ns": process["background_wall_ns"]})
    owner = read(leaf / "OWNER_EXIT.json")
    require(owner["process_reaped"] and not owner["released_port"]["any_listener"], "Blender GUI not released")
    return {"reader_process_close": pin(leaf / "production/CLOSED.json"), "blender_owner_exit": pin(leaf / "OWNER_EXIT.json"),
            "local_refine_operation_sequence": op_names, "no_commit_or_save_request": True,
            "user_deliverables": 0, "private_existing_preview_render_snapshots": render}


def invalid_references(leaf, wire):
    tags = ("OLD_SUBTLE_WHILE_LIGHT", "REVERTED_LIGHT", "WRONG_SESSION", "LEFT_BIND_REFUSED")
    findings = {}
    actual, active_clock = wire.match("LIGHT_OPPOSITE_EYE")
    subtle, subtle_clock = wire.match("SUBTLE_OPPOSITE_EYE")
    restored, restored_clock = wire.match("RESTORED_SUBTLE_OPPOSITE_EYE")
    rewind, rewind_clock = wire.match("REVERT_LIGHT")
    require(rewind["body"]["status"] == "reverted" and rewind["args"]["preview_ref"] == actual["args"]["preview_ref"],
            "actual undone draft was not active light")
    for label in tags:
        record, costs = wire.match(label)
        body = record["body"]
        require(record["is_error"], f"{label} was not refused")
        if label == "LEFT_BIND_REFUSED":
            require(record["args"]["op"] == "bind" and body["status"] == "error"
                    and "local_refine_approved_source_face_mismatch" in body["error"], "reference acquired write binding")
            reason = body["error"]
        else:
            compared = body["opposite_eye_comparison"]
            require(body["status"] == "unknown" and body["writes"] == compared["writes"] == 0
                    and compared["section"]["status"] == "unknown"
                    and "target_excess_sag_mm" not in compared["section"] and "comparison" not in compared,
                    f"{label} exposed numbers for an unverified draft or session")
            if label == "OLD_SUBTLE_WHILE_LIGHT":
                require(record["args"]["preview_ref"] == subtle["args"]["preview_ref"]
                        and subtle_clock["request_id"] < active_clock["request_id"] < costs["request_id"] < rewind_clock["request_id"],
                        "old subtle was not actually queried while light active")
            elif label == "REVERTED_LIGHT":
                require(record["args"]["preview_ref"] == actual["args"]["preview_ref"]
                        and rewind_clock["request_id"] < restored_clock["request_id"] < costs["request_id"]
                        and restored["args"]["preview_ref"] != actual["args"]["preview_ref"],
                        "old light was not actually queried after restoration")
            else:
                args = dict(record["args"])
                require(args.pop("session_id") != actual["args"]["session_id"]
                        and args == {key: value for key, value in actual["args"].items() if key != "session_id"},
                        "wrong session control changed the registered review outside session identity")
            reason = compared["reason"]
        findings[label] = {"reason": reason, "receipt": costs}
    return findings


def baseline_gap(leaf, wire):
    baseline = Registration(PRIOR)
    report = read(leaf / "RESULT.json")
    require(report["status"] == "gap_confirmed" and report["saves"] == 0, "ordinary gap evidence incomplete")
    original = capture(leaf / "states/base/before_read")
    early = capture(leaf / "states/subtle/before_read")
    later = capture(leaf / "states/subtle/after_read")
    restored = capture(leaf / "states/restored_base/after_read")
    native_equality(early, later, "baseline subtle")
    require(same_fields(original[1], restored[1], original[1]), "old revert failed to recover original")
    refusal, clock = wire.match("LIVE_BILATERAL_NOT_AVAILABLE")
    single, valid_clock = wire.match("ORDINARY_SINGLE_SIDE")
    require(refusal["args"]["preview_ref"] == single["args"]["preview_ref"] == report["actual_preview"]
            and refusal["is_error"] and refusal["body"]["status"] == "unknown"
            and not single["is_error"] and single["body"]["local_profile"]["status"] == "measured",
            "same live draft did not prove the actual one-side/bilateral gap")
    measurement = independently_measure(baseline, early[0])
    return {"ordinary_live_bilateral": clock, "ordinary_live_single": valid_clock, "reverted_to_native_original": True,
            "edited_protected_vertices": protect(baseline, original[1], early[1], "subtle"),
            "independent_native_live_preview": measurement}


def external_foreground(leaf, wire):
    registration = Registration(PRIOR)
    current = leaf / "states/subtle"
    initial = capture(current / "before_read")
    shaded = capture(current / "with_foreground")
    rebound = capture(current / "after_read")
    native_equality(initial, rebound, "temporary occluder removed")
    require(same_fields(initial[1], shaded[1], initial[1]) and len(initial[0]["occluders"]) == 0
            and len(shaded[0]["occluders"]) == 1, "occluder control changed the subject instead of the scene forelayer")
    witness = read(leaf / "PHYSICAL_WITNESS.json")
    rays_before, rays_after = witness["initial"], witness["with_foreground"]
    require(witness["controlled_side"] == "reference" and rays_after["target"] == rays_before["target"]
            and rays_before["reference"]["object"] != rays_after["reference"]["object"],
            "actual Blender first-hit witness did not change only the reference")
    geom = independently_measure(registration, shaded[0])
    require(geom["sides"] == {"reference": "unknown", "target": "measured"},
            "independent native profile disagrees with which side foreground occluded")
    reply, cost = wire.match("EXTERNAL_FOREGROUND_REFUSED")
    body = reply["body"]
    impact = body["opposite_eye_comparison"]
    require(reply["is_error"] and body["status"] == "unknown" and body["preview_ref"] is None
            and body["writes"] == 0 and body["trial_attempt_consumed"] is False
            and impact["section"] == {"status": "unknown"} and "comparison" not in impact,
            "external context change exposed an obsolete draft measurement")
    control = read(leaf / "RESULT.json")
    require(control["status"] == "passed" and control["saves"] == 0, "external control not actually completed")
    return {"ordinary_response": cost, "unknown_reason": impact["reason"], "actual_first_hits": pin(leaf / "PHYSICAL_WITNESS.json"),
            "independent_occluded_native_guard": geom, "subject_unchanged_by_insertion_or_read": True,
            "ordinary_whole_scope_expired": True}


def saved_regression(leaf, wire):
    registration = Registration(PRIOR)
    archived = capture(PRIOR / "native/light")
    with (np.load(leaf / "NATIVE_BEFORE.npz", allow_pickle=False) as before,
          np.load(leaf / "NATIVE_AFTER.npz", allow_pickle=False) as after):
        require(before.files == after.files and same_fields(before, after, before.files)
                and same_fields(before, archived[1], before.files), "saved regression does not actually match reopened light")
    measured = independently_measure(registration, archived[0])
    reply, costs = wire.match("SAVED_049_REGRESSION")
    body = reply["body"]
    result = body["opposite_eye_comparison"]
    require(not reply["is_error"] and body["status"] == "reviewed" and body["preview_ref"] == "current"
            and body["writes"] == 0 and result["binding"]["stage"] == "light"
            and result["patch"]["paired_valid_rows"] == measured["rows"]
            and abs(result["section"]["target_excess_sag_mm"] - measured["excess_mm"]) <= TOLERANCE_MM,
            "saved regression departed from verified current native values")
    ordinary, ordinary_cost = Wire(leaf, "unregistered").match("UNREGISTERED_ORIGINAL_SUMMARY")
    require(not ordinary["is_error"] and ordinary["body"]["local_profile"]["status"] == "measured"
            and "opposite_eye_comparison" not in ordinary["body"], "unregistered native profile path regressed")
    return {"registered_saved": costs, "unregistered_single": ordinary_cost,
            "saved_native_matches_current_048_light": True, "independent_saved": measured}


def main(leaf, destination, phase=None):
    started = perf_counter_ns()
    leaf = leaf.resolve(strict=True)
    wire = Wire(leaf)
    result = {"status": "fail", "generation": str(leaf), "numerical_tolerance_mm": TOLERANCE_MM, "issues": {}}
    phases = {"baseline": (("actual_baseline_gap", baseline_gap),),
              "foreground": (("external_foreground", external_foreground),),
              "saved": (("saved_regression", saved_regression),),
              None: (("ordinary_native_and_numbers", check_native_reads), ("read_write_history", check_closed),
                     ("invalid_reference_and_write_controls", invalid_references))}[phase]
    for label, task in phases:
        try:
            result[label] = task(leaf, wire)
        except (OSError, KeyError, TypeError, IndexError, ValueError) as error:
            result["issues"][label] = str(error)
    if not result["issues"]:
        result["status"] = "pass"
    result["wall_ns"] = perf_counter_ns() - started
    with destination.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
    if result["issues"]:
        raise SystemExit(json.dumps(result["issues"], ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("destination", type=Path)
    mode = parser.add_mutually_exclusive_group()
    for phase in ("baseline", "foreground", "saved"):
        mode.add_argument("--" + phase, dest="phase", const=phase, action="store_const")
    args = parser.parse_args()
    main(args.case, args.destination, args.phase)

