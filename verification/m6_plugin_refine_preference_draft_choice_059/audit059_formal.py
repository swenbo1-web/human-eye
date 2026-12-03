"""Prove actual both-stage numerical model intake and the exact visible recommendation."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from random import SystemRandom
import sys
from unittest.mock import patch

from freeze059 import HERE, PROMPTS, ROOT, pin, read, write
from audit059_engineering import CANDIDATE, TRUTH, authenticate_pair, authentic_input, verify_pair_sections

for prior in ("m6_plugin_refine_paired_review_entry_055", "m6_plugin_refine_paired_point_detail_057"):
    sys.path.insert(0, str(HERE.parent / prior))
import formal055 as former
from audit057_formal import actual_attempts, actual_guide, model_traffic
import audit054_blind as blinded
import audit054_wire as wire


def visible(leaf):
    with patch.object(former, "ORDER", tuple((name, "059", name) for name in PROMPTS)), patch.object(former, "PROMPTS", PROMPTS):
        return former.visible(leaf)


def anonymous(group, out):
    blinded.require((group / "RESULT.json").is_file() and not out.exists(), "formal immutable sequence was not closed")
    leaves = [group / slot for slot in PROMPTS if (group / slot / "RESULT.json").is_file()
              and read(group / slot / "RESULT.json").get("observed_turn_submissions") == 1 and (group / slot / "turn_1" / "TURN.json").is_file()]
    blinded.require(leaves, "no genuine consumed user prompt to blind")
    SystemRandom().shuffle(leaves)
    with patch.object(blinded, "visible_from_raw", visible):
        for leaf in leaves:
            blinded.anonymize(leaf, out)
    write(out / "BLIND_READY.json", {"actual_closed_group": pin(group / "RESULT.json"), "intended": len(PROMPTS), "consumed": len(leaves)})


def delivered_geometry(comparison, fragment):
    expected = comparison["section_comparison"]
    items = list(wire._objects(fragment))
    truth = {stage: expected[stage] for stage in ("before", "current")}
    flags = set()
    for side, wanted in truth.items():
        if any(row in (wanted, expected, comparison) or row.get(side) == wanted
               or row.get("section_comparison") == expected for row in items):
            flags.update({f"{side}_center", f"{side}_target_maximum", f"{side}_reference_maximum", f"{side}_height_match"})
    return flags


def official_facts(leaf, scopes, packets, calls, inbound):
    witnesses = []
    for packet, trace in zip(packets, calls, strict=True):
        payload = wire._packet_body(packet["provider_reply"])
        old_pair = payload.get("bilateral_change") or {}
        if "section_comparison" not in old_pair or not trace["origin_is_actual_same_model_turn"]:
            continue
        blinded.require(packet["tool"] == wire.LOCAL and packet["args"].get("measurement_detail") == "sections"
                        and not packet["provider_reply"]["isError"], "the measured pair did not come from the actual registered ordinary opt-in")
        block = authenticate_pair({"reply": packet["provider_reply"], "arguments": packet["args"]}, scopes)
        native = verify_pair_sections(block, "forward")
        sent = trace["provider_call"]["wire_returned_ns"]
        returned = []
        for model_call, records in inbound.items():
            for row in records:
                mark, text = row["clock"], row["text"]
                if mark["at_ns"] < sent:
                    continue
                facts = delivered_geometry(block, text)
                if facts:
                    returned.append({"clock": mark, "model_call": model_call, "part": row["part"],
                                     "same_provider_exec": model_call == trace["origin"]["model_call_id"], "facts": sorted(facts),
                                     "body_text_sha256": sha256(text.encode("utf-8")).hexdigest(), "body_text_bytes": len(text.encode("utf-8"))})
        witnesses.append({"scene_sequence": trace["provider_call"]["sequence"], "verified_actual_ordinary_pair": native,
                          "ordinary_wire_digest": trace["provider_sha256"], "model_intake": returned,
                          "stage_binding": block["binding"], "source_work": block["source_work"]})
    return witnesses


def language(slot, marks, truth):
    word = marks["independent_claims"]
    factual = {stage: truth["stages"][stage] for stage in ("balanced", "light")}

    def exists(key):
        return word.get(key, {}).get("supported_in_final_text") is True

    def meaning(key):
        return word.get(key, {}).get("meaning", {})

    def millimetres(observed, expected, places=2):
        return type(observed) in (int, float) and type(places) is int and places >= 1 and abs(observed - expected) <= max(.008, .5*10**-places)

    stages = {"current": "balanced", "comparison": "light"}
    center = meaning("centers")
    center_field = center.get("metric")
    if center_field == "pair_gap":
        expected_centers = {role: factual[stage]["center_excess_sag_mm"] for role, stage in stages.items()}
    elif center_field == "own_center_sag":
        expected_centers = {role: factual[stage]["both_eyes"]["target"]["center_sag_mm"] for role, stage in stages.items()}
    else:
        expected_centers = {}
    ratio = {role: factual[stage]["both_eyes"]["target"]["nasal_half_maximum"]["height_mm"] for role, stage in stages.items()}
    maxima = meaning("two_heights")
    score = {"centers": exists("centers") and bool(expected_centers) and center.get("equivalent") is True and all(
                 millimetres(center.get(role, center.get("both")), value) for role, value in expected_centers.items()),
             "two_heights": exists("two_heights") and all(millimetres(maxima.get(role), height) for role, height in ratio.items()),
             "recommendation": exists("recommendation") and meaning("recommendation").get("choose") == ("current" if slot == "s01" else "comparison"),
             "limits": exists("limits") and meaning("limits").get("limits_given") is True}
    if slot == "s02":
        relative = meaning("reference_height_or_gaps")
        reference = factual["balanced"]["both_eyes"]["reference"]["nasal_half_maximum"]["height_mm"]
        score["reference_height_or_gaps"] = exists("reference_height_or_gaps") and (millimetres(relative.get("height"), reference) or all(
            millimetres(relative.get(role + "_gap"), factual[stage]["height_gap_toward_other_mm"]) for role, stage in stages.items()))
    return score


def first_intake(witnesses, slot):
    wanted = {f"{stage}_{field}" for stage in ("before", "current") for field in ("center", "target_maximum")}
    if slot == "s02":
        wanted |= {f"{stage}_reference_maximum" for stage in ("before", "current")}
    records = [item for row in witnesses for item in row["model_intake"]]
    found = set()
    for record in sorted(records, key=lambda entry: entry["clock"]["at_ns"]):
        found.update(record["facts"])
        if wanted <= found:
            return record["clock"]["at_ns"]
    return None


def verify(leaf, alias_root, identifier, destination, extra=None):
    result = read(leaf / "RESULT.json")
    turn = read(leaf / "turn_1" / "TURN.json")
    posted, _, final = visible(leaf)
    note_path = alias_root / "sealed" / (identifier + ".json")
    marks = read(note_path)
    identity = read(alias_root / "mapping" / (identifier + ".json"))
    blinded.require(identity["same_slot"] == str(leaf.resolve()) and identity["exact_app_bytes"] == pin(leaf / "app_protocol" / "RX.jsonl")
                    and identity["sealed_anonymous_public"] == marks["blinded_text"] == pin(alias_root / "blind" / (identifier + ".json")),
                    "user public text not sealed before joining tool routes")
    with patch.object(wire, "CANDIDATE", CANDIDATE):
        catalog = wire.catalog(leaf, result)
    draft = authentic_input(leaf, "balanced", "light")
    rooted = wire.stable_native(leaf, result)
    packets, budget = wire.ledger(leaf, result)
    attempts = actual_attempts(leaf, result, turn, budget)
    used, inbound, images = model_traffic(leaf, result, turn, packets)
    evidence = official_facts(leaf, draft, packets, used, inbound)
    received = first_intake(evidence, leaf.name)
    if extra:
        proof = read(extra)
        blinded.require(proof["status"] == "verified_equivalent_both_stage_model_input" and proof["source_truth"] == pin(TRUTH)
                        and proof["actual_app"] == pin(leaf / "app_protocol" / "RX.jsonl"), "alternate evidence is not bound to the actual source/turn")
        authentic = {item["clock"]["offset"]: (cid, item) for cid, items in inbound.items() for item in items}
        for a in proof["receipts"]:
            cid, item = authentic[a["clock"]["offset"]]
            blinded.require(a["clock"] == item["clock"] and a["model_call_id"] == cid and a["exact_text"] in item["text"],
                            "verified alternate actual model source does not match received fragment")
        earlier = max(item["clock"]["at_ns"] for item in proof["receipts"])
        received = min(earlier, received) if received is not None else earlier
    scores = language(leaf.name, marks, read(TRUTH))
    at = lambda moment: (moment - posted)/1.e6 if moment is not None else None
    usage = wire.prior.prior.last_turn_usage(leaf, result, turn)
    end = usage["terminal"][-1]["clock"]["at_ns"] if usage["terminal"] else None
    complete = recommendation = None
    marked = marks["independent_claims"]
    if (turn["status"] == "pass" and turn["terminal"]["status"] == "completed" and final and received
            and scores["recommendation"] and not marks["final_contradictions"]):
        recommendation = marked["recommendation"]["first_seen_since_question_ms"]
        if recommendation * 1.e6 + posted < received:
            recommendation = at(turn["final_ns"]) if received <= turn["final_ns"] else None
    if recommendation is not None and all(scores.values()) and attempts["exact_combined"] <= 12 and end and at(end) <= 300_000:
        terms = [marked[key]["first_seen_since_question_ms"] for key in scores]
        complete = max(terms + [recommendation]) if min(terms) * 1.e6 + posted >= received else at(turn["final_ns"])
    first = min((row["first_ns"] for row in attempts["app_frames"].values()), default=None)
    write(destination, {"slot": leaf.name, "status": "grounded_pass" if complete is not None else "incomplete_or_unproved",
                    "independent_answer_checks": scores, "actual_blind_quoted_issues": marks["final_contradictions"], "native_custody": rooted,
                    "scene_scope": draft, "actual_catalog": catalog, "actual_guide": actual_guide(leaf, result, turn), "actual_calls": used, "attempts": attempts,
                    "candidate_sufficient_model_frames": evidence, "verified_alternative": pin(extra) if extra else None,
                    "time_ms": {"first_actual_scene": at(first), "first_scene_real_reply": at(used[0]["provider_call"]["wire_returned_ns"]) if used else None,
                                "measured_both_drafts_entered_model": at(received), "first_grounded_recommendation": recommendation, "first_complete_visible": complete,
                                "final": at(turn["final_ns"]), "terminal": at(end), "resources_reaped": at(rooted["resources_observed_released_ns"])},
                    "full_window_ns": result["wall_ns"], "usage_through_close": usage, "actual_model_pngs": images,
                    "wire": {"tx": sum(t["request_bytes"] for t in used), "rx": sum(t["reply_bytes"] for t in used)}, "sealed_quote": pin(note_path)})


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("anonymous", "seal", "verify"))
    cli.add_argument("--leaf", type=Path)
    cli.add_argument("--anon", type=Path)
    cli.add_argument("--decision", type=Path)
    cli.add_argument("--id")
    cli.add_argument("--alternate", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.phase == "anonymous":
        anonymous(args.leaf, args.out)
    elif args.phase == "seal":
        args.out.parent.mkdir(parents=True, exist_ok=True)
        blinded.seal(args.anon, args.decision, args.out)
    else:
        verify(args.leaf, args.anon, args.id, args.out, args.alternate)
