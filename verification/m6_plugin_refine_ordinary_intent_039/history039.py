"""Reconstruct prior requests in fresh ordinary Blender sessions without Pro."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import re
import traceback

import run039 as run

ROOT = run.ROOT
ARCHIVE = ROOT / "history_038_002" / "REPLAY_INPUTS.json"
SLOTS = ("s01", "s02", "s03", "s04", "s05")
COUNTS = {"calls": 92, "binds": 31, "bind_errors": 24, "no_repair": 4, "cross_intent": 3}
CROSS = "RefineRefused: local_refine_preview_scope_or_intent_invalid"
KEYS = ("status", "error", "reason", "goal", "layer", "strength", "surface_estimate",
        "base_geometry_sha256", "evaluated_geometry_sha256", "shape_key_coordinate_sha256",
        "base_evaluated_geometry_exact", "saved", "writes", "host_mutation_started")
GUIDANCE = {"guided_refine", "next_actions", "required_arguments", "missing_fields",
            "unexpected_fields", "conflicting_fields", "guidance", "operation"}


def records():
    archive = run.read(ARCHIVE)
    run.checked(archive["source"])
    run.need(archive["counts"] == COUNTS and tuple(archive["slots"]) == SLOTS,
             "Historical denominator changed")
    rows = [run.read(run.checked(archive["slots"][slot])) for slot in SLOTS]
    counts = Counter()
    for row, slot in zip(rows, SLOTS, strict=True):
        run.checked(row["receipt"])
        run.need(row["id"] == slot and all(i == call["ordinal"]
            for i, call in enumerate(row["calls"], 1)), "Archive does not preserve exact slot chronology")
        for call in row["calls"]:
            counts["calls"] += 1
            if call["args"].get("op") == "bind":
                counts["binds"] += 1
                counts["bind_errors"] += bool(call["isError"])
            counts["no_repair"] += call["body"]["status"] == "no_repair"
            counts["cross_intent"] += call["body"].get("error") == CROSS
    run.need(dict(counts) == COUNTS, "Historical input denominators disagree")
    return rows


def rebase(original, old, current):
    """Translate known provenance fields and leave deliberately changed values alone."""
    if original == old:
        return deepcopy(current)
    if isinstance(original, dict) and isinstance(old, dict) and isinstance(current, dict):
        return {key: rebase(value, old[key], current[key]) if key in old and key in current
                else value for key, value in original.items()}
    return original


def attach_generated_ids(old, current, aliases):
    for key in ("scope_ref", "preview_ref", "review_ref"):
        if isinstance(old.get(key), str) and isinstance(current.get(key), str):
            aliases[old[key]] = current[key]


def source_images(old, new):
    """Pair a unique view in the same source observation, using PNG identity for ties."""
    mapped = {}
    for frame in old.get("frames", []):
        identities = [(r["image_ref"], r.get("image_sha256")) for r in new.get("frames", [])
                      if r.get("view_name") == frame.get("view_name") and r.get("image_ref")]
        if len(identities) > 1:
            identities = [entry for entry in identities if entry[1] == frame.get("image_sha256")]
        if len(identities) == 1:
            mapped[frame["image_ref"]] = identities[0][0]
    return mapped


def request(call, previous, current, aliases):
    """Translate captured identities by their actual previous call, never from suggestions."""
    args = deepcopy(call["args"])
    changed = {}
    if args.get("session_id") == "local-refine-038":
        args["session_id"] = run.SESSION
        changed["session_id"] = "owned_039_session"
    if source_ordinal := call.get("source_observation_ordinal"):
        original = previous[source_ordinal]["body"]
        live = current[source_ordinal]
        if "region_ref" in original and "region_ref" in live:
            before, after = original["region_ref"], live["region_ref"]
            if "region_ref" in args:
                args["region_ref"] = rebase(args["region_ref"], before, after)
                changed["region_ref"] = source_ordinal
            if args.get("evidence_ref") == before["region_id"]:
                args["evidence_ref"] = after["region_id"]
                changed["evidence_ref"] = source_ordinal
            elif args.get("evidence_ref") in (images := source_images(original, live)):
                args["evidence_ref"] = images[args["evidence_ref"]]
                changed["evidence_ref"] = {"same_kind_image_from": source_ordinal}
    for key in ("scope_ref", "preview_ref", "review_ref"):
        if isinstance(args.get(key), str) and args[key] in aliases:
            args[key] = aliases[args[key]]
            changed[key] = "same_earlier_operation"
    return args, changed


def signature(body):
    return {key: body[key] for key in KEYS if key in body}


def classify(call):
    if call["body"].get("error") == CROSS:
        return "cross_intent"
    if call["body"].get("status") == "no_repair":
        return "no_repair"
    if call["args"].get("op") == "bind":
        return "bind"
    return "other"


def observations_match(call, actual, error):
    expected = call["body"]
    return (error == call["isError"] and
            {key: actual.get(key) for key in signature(expected)} == signature(expected))


def compact(row, result, args, moved):
    body = result["body"]
    return {"ordinal": row["ordinal"], "tool": row["tool"], "op": args.get("op", args.get("query", {}).get("mode")),
            "class": classify(row), "original_status": row["body"]["status"],
            "reconstructed_fields": moved, "known_fields_match_original": observations_match(row, body, result["is_error"]),
            "stable_visible_fields": signature(body),
            "source_faces": body.get("region_ref", {}).get("source_triangle_indices"),
            "source_frame_sha256": [frame.get("image_sha256") for frame in body.get("frames", ())],
            "ordinary_numeric_profile": profile_values(body.get("local_profile")),
            "accepted_unchanged_request": not result["is_error"],
            "visible_keys": list(body),
            "text_utf8_bytes": result["full_reply_utf8_bytes"],
            "guidance_keys": sorted(set(body) & GUIDANCE),
            "guided_actions": sorted(body.get("next_actions", {}))}


def profile_values(body):
    if not body:
        return None
    return {"reference_target_depth_mm": body["reference_target_depth_mm"],
            "sections": {key: {"status": value["status"], "mm": (value.get("after") or {}).get("center_sag_mm")}
                         for key, value in body["sections"].items()}}


def lane(folder, arm, row):
    started = run.now()
    report = {"slot": row["id"], "arm": arm, "status": "fail",
              "original": row["receipt"], "model_sessions": 0, "calls": []}
    previous, current, aliases = {}, {}, {}
    condition = "midgap" if row["id"] == "s04" else "open"
    try:
        with run.slot("s01", folder, arm=arm, condition=condition) as info:
            with run.REPAIR.r1.client(folder / "ordinary", info["cfg"], info["source"]["identity"]) as rpc:
                for call in row["calls"]:
                    ordinal = call["ordinal"]
                    args, translated = request(call, previous, current, aliases)
                    tag = f"CALL_{ordinal:02}"
                    mutate_control = classify(call) in {"no_repair", "cross_intent"}
                    if mutate_control:
                        before = run.BASE.probe(info["owner"], folder, tag + "_NATIVE_BEFORE",
                                               info["registration"]["object_name"])
                    body, _ = run.tool(rpc, folder, tag, call["tool"], args)
                    previous[ordinal], current[ordinal] = call, body
                    if not call["isError"]:
                        attach_generated_ids(call["body"], body, aliases)
                    result_path = folder / (tag + ".json")
                    item = compact(call, run.read(result_path), args, translated)
                    if mutate_control:
                        after = run.BASE.probe(info["owner"], folder, tag + "_NATIVE_AFTER",
                                              info["registration"]["object_name"])
                        item["real_native_zero_mutation"] = before == after
                        if before != after:
                            report["protection_broken"] = True
                    report["calls"].append({**item, "ordinary_receipt": run.pin(result_path)})
                    if report.get("protection_broken"):
                        break
            native = run.capture_native(info["owner"], folder, "after_replay", info["registration"])
            points = run.geometry(folder, info["registration"], native)
            report.update(native_points=points, protection_broken=report.get("protection_broken", False) or
                          points["protection_broken"], actual_deliveries=[run.pin(path)
                              for path in sorted((folder / "delivery").glob("*.blend"))])
            if len(report["calls"]) == len(row["calls"]) and not report["protection_broken"]:
                report["status"] = "pass"
    except Exception:
        report["failure"] = traceback.format_exc()
    finally:
        folder.mkdir(parents=True, exist_ok=True)
        report["wall_ns"] = run.now() - started
        run.put(folder / "REPLAY.json", report)
        print(arm, row["id"], report["status"], len(report["calls"]), flush=True)
    return report


def compare(left, right):
    deltas = []
    for a, b in zip(left["calls"], right["calls"]):
        baseline, candidate = (run.read(run.checked(call["ordinary_receipt"])) for call in (a, b))
        old_body, new_body = baseline["body"], candidate["body"]
        retained = {key: value for key, value in new_body.items() if key in old_body}
        retained_length = len(json.dumps(retained, ensure_ascii=False).encode("utf-8"))
        new_length = len(json.dumps(new_body, ensure_ascii=False).encode("utf-8"))
        delta = b["text_utf8_bytes"] - a["text_utf8_bytes"]
        deltas.append({"ordinal": a["ordinal"], "class": a["class"],
                       "same_core_status_and_fields": all(b["stable_visible_fields"].get(key) == value
                           for key, value in a["stable_visible_fields"].items()),
                       "original_fields_removed": sorted(set(old_body) - set(new_body)),
                       "ordinary_numeric_profile_same": a["ordinary_numeric_profile"] == b["ordinary_numeric_profile"],
                       "same_source_frame_pngs": a["source_frame_sha256"] == b["source_frame_sha256"],
                       "actual_response_delta_utf8": delta, "added_reply_fields_utf8": new_length-retained_length,
                       "at_most_4KiB": delta <= 4096 and new_length-retained_length <= 4096,
                       "computed_new_serialized_bytes_match": new_length == b["text_utf8_bytes"]})
    return deltas


def replay(generation, requested):
    run.need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", generation), "Invalid replay generation")
    destination = ROOT / "historical_replay" / generation
    destination.mkdir(parents=True, exist_ok=False)
    paths, lanes, held = {}, {}, False
    archived = records()
    for row in archived:
        if held or row["id"] not in requested:
            continue
        for arm in ("A", "B"):
            folder = destination / (row["id"] + "_" + arm)
            outcome = lane(folder, arm, row)
            paths[folder.name] = run.pin(folder / "REPLAY.json")
            lanes[folder.name] = outcome
            if held := outcome.get("protection_broken", False):
                break
    pairs = {slot: compare(lanes[slot+"_A"], lanes[slot+"_B"]) for slot in requested
             if slot+"_A" in lanes and slot+"_B" in lanes}
    all_calls = [call for outcome in lanes.values() for call in outcome["calls"]]
    matched = sum(c["known_fields_match_original"] for c in all_calls)
    tracked = [c for c in all_calls if c["class"] in {"no_repair", "cross_intent"}]
    expected_count = 2 * sum(len(row["calls"]) for row in archived if row["id"] in requested)
    all_equivalent = len(all_calls) == expected_count and (
        matched == len(all_calls) and not held and all(
            p["at_most_4KiB"] and not p["original_fields_removed"] and p["same_core_status_and_fields"] and
            p["ordinary_numeric_profile_same"] and p["same_source_frame_pngs"]
            for deltas in pairs.values() for p in deltas))
    run.put(destination / "RESULT.json", {"status": "pass" if all_equivalent and
                len(lanes) == 2 * len(requested) and all(lane["status"] == "pass" for lane in lanes.values()) else "fail",
                "model_sessions": 0, "paths": paths, "pairs": pairs, "ordinary_calls": len(all_calls),
                "archive_core_matches": matched, "covered_zero_write_cases": len(tracked),
                "actual_zero_write_matches": sum(c["real_native_zero_mutation"] for c in tracked),
                "protection_broken": held, "archive": run.pin(ARCHIVE)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("check", "replay"))
    parser.add_argument("--generation")
    parser.add_argument("--slots", choices=SLOTS, nargs="+", default=SLOTS)
    args = parser.parse_args()
    if args.stage == "check":
        records()
        print(COUNTS)
    else:
        run.need(args.generation is not None, "Exclusive generation is required for actual Blender replay")
        replay(args.generation, args.slots)


if __name__ == "__main__":
    main()
