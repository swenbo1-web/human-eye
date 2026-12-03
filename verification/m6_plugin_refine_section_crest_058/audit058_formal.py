"""Tie anonymous crest answers to the actual registered, same-model readbacks."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from random import SystemRandom
import sys
from unittest.mock import patch

from freeze058 import HERE, ORDER, PROMPT, ROOT, pin, read, write
from audit058_engineering import TRUTH, authentic_input, bound_section, check_sections

for previous in ("m6_plugin_refine_paired_point_detail_057", "m6_plugin_refine_paired_review_entry_055"):
    sys.path.insert(0, str(HERE.parent / previous))
from audit057_formal import actual_attempts, actual_guide, model_traffic
import formal055 as former
import audit054_wire as wire
import audit054_blind as blind


def actual_visible(leaf):
    layout = tuple((slot, arm, "section") for slot, arm in ORDER)
    with patch.object(former, "ORDER", layout), patch.object(former, "PROMPTS", {"section": PROMPT}):
        return former.visible(leaf)


def anonymous(frozen_raw, out):
    blind.require((frozen_raw / "RESULT.json").is_file() and not out.exists(), "turns not closed or already blinded")
    leaves = [frozen_raw / slot for slot, _ in ORDER if (frozen_raw / slot / "turn_1" / "TURN.json").is_file()
              and read(frozen_raw / slot / "RESULT.json")["observed_turn_submissions"] == 1]
    blind.require(leaves, "no consumed turn with immutable raw visible data")
    SystemRandom().shuffle(leaves)
    with patch.object(blind, "visible_from_raw", actual_visible):
        for leaf in leaves:
            blind.anonymize(leaf, out)
    write(out / "BLIND_READY.json", {"source_schedule": pin(frozen_raw / "RESULT.json"), "consumed": len(leaves), "intended": len(ORDER)})


def section_facts(section, fragment):
    extracted = list(wire._objects(fragment))
    recognized = set()
    for name in ("target", "reference"):
        side = section[name]
        for key in ("nasal_half_maximum", "nasal_crest"):
            geometry = side.get(key)
            if geometry is not None and any(row in (side, section, geometry) or row.get(name) == side or row.get(key) == geometry
                                            for row in extracted):
                recognized.add(name + "_" + key)
    return recognized


def include_model(leaf, source, packets, associated, inbound):
    full = []
    for packet, call in zip(packets, associated, strict=True):
        args = packet["args"]
        if (packet["tool"] != wire.LOCAL or args.get("op") != "review" or args.get("profile_detail") != "opposite_eye"
                or not call["origin_is_actual_same_model_turn"] or not packet["provider_reply"] or packet["provider_reply"].get("isError")):
            continue
        report = bound_section({"arguments": args, "reply": packet["provider_reply"]}, source)
        shot = report["section"]
        source_verified = (check_sections(report, "light") if shot.get("status") == "measured"
                           and all("nasal_half_maximum" in shot[name] for name in ("target", "reference")) else None)
        when = call["provider_call"]["wire_returned_ns"]
        received = []
        provider_group = call["origin"]["model_call_id"]
        for model_call_id, items in inbound.items():
            for frame in items:
                stamp, text = frame["clock"], frame["text"]
                if stamp["at_ns"] < when:
                    continue
                facts = section_facts(shot, text)
                if facts:
                    received.append({"frame": stamp, "fact_fields": sorted(facts), "ordinal": frame["part"],
                                     "same_provider_exec": model_call_id == provider_group, "model_call_id": model_call_id,
                                     "body_text_sha256": sha256(text.encode("utf-8")).hexdigest(), "body_text_bytes": len(text.encode("utf-8"))})
        full.append({"actual_provider": call["provider_call"], "original_section": shot, "measurement_binding": report["binding"],
                     "independent_native_verification": source_verified,
                     "bytes": call["reply_bytes"], "actual_same_thread_model_receipts": received})
    return full


def assess_language(annotated, exact):
    claims = annotated["independent_claims"]
    result = {}
    for name in ("target", "reference"):
        role = claims.get(name, {})
        meaning = role.get("meaning", {})
        expected = exact[name]["nasal_half_maximum"]
        known = expected["positions"][0]["locations"][0]
        height, offset = meaning.get("height_mm"), meaning.get("offset_toward_nose_mm")
        places = meaning.get("height_decimal_places", 2)
        numeric = (type(height) in (int, float) and type(places) is int and places >= 1
                   and abs(height-expected["height_mm"]) <= max(.008, .5*10**-places)
                   and type(offset) in (int, float) and abs(offset-abs(known["offset_mm"])) <= .06)
        location = meaning.get("half_maximum_location") in expected["location"]
        crest = meaning.get("peak_or_boundary_correct") is True
        result[name] = bool(role.get("supported_in_final_text") and numeric and location and crest)
    result["full_own_7mm_chord_scope"] = bool(claims.get("chord", {}).get("supported_in_final_text")
                                              and claims["chord"]["meaning"].get("full_own_chord") is True)
    return result


def earliest_sufficient(readbacks):
    expected = {"target_nasal_half_maximum", "target_nasal_crest", "reference_nasal_half_maximum", "reference_nasal_crest"}
    arrivals = []
    for read in readbacks:
        if not read["independent_native_verification"]:
            continue
        all_facts = set()
        for row in sorted(read["actual_same_thread_model_receipts"], key=lambda item: item["frame"]["at_ns"]):
            all_facts.update(row["fact_fields"])
            if expected <= all_facts:
                arrivals.append(row["frame"]["at_ns"])
                break
    return min(arrivals, default=None)


def verify(leaf, anonymous_root, ident, out, additional):
    result = read(leaf / "RESULT.json")
    turn = read(leaf / "turn_1" / "TURN.json")
    posted, _, final = actual_visible(leaf)
    label = anonymous_root / "sealed" / (ident + ".json")
    annotation = read(label)
    mapping = read(anonymous_root / "mapping" / (ident + ".json"))
    blind.require(mapping["same_slot"] == str(leaf.resolve()) and mapping["exact_app_bytes"] == pin(leaf / "app_protocol" / "RX.jsonl")
                  and mapping["sealed_anonymous_public"] == annotation["blinded_text"] == pin(anonymous_root / "blind" / (ident + ".json")),
                  "formal diagnosis not joined from separately sealed anonymous visible text")
    source = authentic_input(leaf, "light")
    native = wire.stable_native(leaf, result)
    packets, budget = wire.ledger(leaf, result)
    attempts = actual_attempts(leaf, result, turn, budget)
    calls, inbound, images = model_traffic(leaf, result, turn, packets)
    proof = include_model(leaf, source, packets, calls, inbound)
    native_truth = read(TRUTH)["sections"]["light"]
    sufficient = earliest_sufficient(proof)
    if additional:
        data = read(additional)
        blind.require(data["actual_app_raw"] == pin(leaf / "app_protocol" / "RX.jsonl") and data["native_truth"] == pin(TRUTH)
                      and data["status"] == "eligible_complete_two_sided_same_source_evidence", "alternate genuine geometry evidence does not bind")
        scoped = {stamp["offset"]: (stamp, raw) for stamp, raw in blind.frames(leaf / "app_protocol")}
        first_proof = []
        for row in data["receipts"]:
            frame, raw = scoped[row["frame"]["offset"]]
            p = raw["params"]
            blind.require(frame == row["frame"] and p["threadId"] == result["opened"]["thread_id"] and p["turnId"] == turn["turn_id"]
                          and p["item"]["call_id"] == row["call_id"] and raw.get("method") == "rawResponseItem/completed",
                          "alternative actual model evidence wrong thread, timing or frame")
            first_proof.append(frame["at_ns"])
        if first_proof:
            sufficient = min(sufficient, max(first_proof)) if sufficient is not None else max(first_proof)
    grade = assess_language(annotation, native_truth)
    contradictions = annotation["final_contradictions"]
    first_complete = None
    if final and sufficient and grade["target"] and grade["reference"] and not contradictions:
        times = [annotation["independent_claims"][name]["first_seen_since_question_ms"] for name in ("target", "reference")]
        if min(times) * 1.e6 + posted >= sufficient:
            first_complete = max(times)
        elif turn["final_ns"] >= sufficient:
            first_complete = (turn["final_ns"] - posted) / 1.e6
    first = min((row["first_ns"] for row in attempts["app_frames"].values()), default=None)
    usage = wire.prior.prior.last_turn_usage(leaf, result, turn)
    terminal = usage["terminal"][-1]["clock"]["at_ns"] if usage["terminal"] else None
    at = lambda ns: (ns - posted) / 1.e6 if ns is not None else None
    write(out, {"status": "grounded_pass" if first_complete is not None else "incomplete_or_unproved", "slot": leaf.name,
                "arm": dict(ORDER)[leaf.name], "claimed_language_matches": grade, "final_contradictions": contradictions,
                "blind_seal": pin(label), "scene_identity": source, "native_custody": native,
                "calls": calls, "attempts": attempts, "section_actual_intake": proof,
                "actual_user_task_ms": first_complete, "additional_authentic_model_input": pin(additional) if additional else None,
                "timing_ms": {"first_actual_scene": at(first), "first_grounded_model_evidence": at(sufficient), "first_correct_visible": first_complete,
                              "final": at(turn["final_ns"]), "terminal": at(terminal), "reaped": at(native["resources_observed_released_ns"])},
                "full_window_ns": result["wall_ns"], "actual_guide": actual_guide(leaf, result, turn), "usage": usage,
                "all_actual_model_pngs": images, "wire_bytes": {"tx": sum(row["request_bytes"] for row in calls), "rx": sum(row["reply_bytes"] for row in calls)}})


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("blind", "seal", "verify"))
    cli.add_argument("--leaf", type=Path)
    cli.add_argument("--anon", type=Path)
    cli.add_argument("--decision", type=Path)
    cli.add_argument("--id")
    cli.add_argument("--additional", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.phase == "blind":
        anonymous(args.leaf, args.out)
    elif args.phase == "seal":
        blind.seal(args.anon, args.decision, args.out)
    else:
        verify(args.leaf, args.anon, args.id, args.out, args.additional)
