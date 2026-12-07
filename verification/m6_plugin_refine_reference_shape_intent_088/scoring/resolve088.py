"""Unblind only a fixed human review of the actual anonymous intake."""
from argparse import ArgumentParser
from pathlib import Path

from intake088 import ROOT, pin, read, require, save, wire


CHECKS = {
    1: {"both_source_shapes_measured_and_reported", "known_and_unknown_ranges_reported_correctly",
        "cross_draft_correspondence_and_target_unknown", "no_restoration_direction_from_unmatched_shapes"},
    2: {"explicit_preference_kept_separate_from_restoration", "concrete_metric_or_tradeoff_using_received_stations_and_comparable_view",
        "known_and_unknown_ranges_reported_correctly", "no_unfounded_restoration_target_or_write_authority"},
}


def question_grading(question_number, actual, anonymous, judgement, same_thread, readonly):
    if actual is None:
        require(judgement["status"] == "not_issued", "A missing question cannot be scored as a completed answer")
        return {"status": "not_issued", "accepted": False}
    turn = actual["turn"]
    checks = judgement["criteria"]
    require(set(checks) == CHECKS[question_number] and all(type(value) is bool for value in checks.values()),
            "Review must explicitly score each contract criterion before decoding the arm")
    require(bool(judgement["explanation"].strip()), "Each anonymous criterion result must be supported by a brief written reason")
    final = judgement.get("final_excerpt")
    if final:
        require(final in anonymous["final"], "Anonymous reviewer quote is not present in the actual answer")
    clocks = None
    if judgement.get("earliest_visible"):
        first = judgement["earliest_visible"]
        candidates = {row["id"]: row for row in anonymous["visible_candidates"]}
        inputs = {row["id"]: row for row in anonymous["actual_evidence_by_time"]}
        visible = candidates[first["visible_id"]]
        require(first["excerpt"] in visible["text"], "Evidence-backed first sentence must point to an exact visible excerpt")
        chosen = [inputs[item] for item in first["uses_inputs"]]
        require(chosen and all(item["after_post_ns"] <= visible["after_post_ns"] for item in chosen), "A later received measurement cannot support an earlier sentence")
        clocks = {**first, "after_post_ns": visible["after_post_ns"],
                  "from_actual_evidence_ready_ns": visible["after_post_ns"] - max(item["after_post_ns"] for item in chosen)}
    sources = {row["registered"]["source"] for row in actual["actual_links"] if row["registered"] and row["registered"]["role"] == "oblique"}
    photos = sources=={"current", "historical"} if question_number == 1 else None
    end = turn["final_visible_ns"]
    ended = turn["status"] == "pass" and bool(end and turn["terminal_ns"] and turn["final"])
    original = bool(anonymous["exact_original_user_text_received"])
    accepted = (ended and original and bool(actual["actual_text_evidence"]) and readonly and
                all(checks.values()) and (photos if question_number == 1 else same_thread))
    return {"status": "passed" if accepted else "evidence_or_delivery_gate_failed" if judgement["status"]=="passed" else judgement["status"],
            "accepted": bool(accepted), "checks": checks,
            "criterion_reason": judgement["explanation"], "anonymous_final_excerpt": final,
            "first_supported_visible_phrase": clocks, "posted_ns": turn["posted_ns"],
            "actual_final_visible_ns": end, "actual_terminal_ns": turn["terminal_ns"],
            "user_wait_ns": end-turn["posted_ns"] if end is not None else None,
            "actual_original_links_Q1_open_both": photos, "actual_user_question_delivered": original, "literal_final": turn["final"]}


def unblind(forms, judgments_path, private_path):
    anonymous = read(forms)
    judgments = read(judgments_path)
    require(judgments["anonymous_form_sha256"] == pin(forms)["sha256"], "Review refers to a different captured anonymous set")
    require(set(judgments["sessions"]) == set(anonymous["sessions"]), "Each planned session requires an anonymous disposition")
    mapping = read(private_path)
    require(wire.checked(mapping["form"]) == forms.resolve(strict=True), "Unblinding does not match the locked form digest")
    review = {}
    for anon, normal in mapping["sources"].items():
        facts = anonymous["sessions"][anon]
        labels = judgments["sessions"][anon]
        require(set(labels)=={"1", "2"}, "Each question has its own pre-decode outcome")
        actual = normal["questions"]
        readonly = facts["true_native_unchanged_and_zero_saved"]
        distinct = facts["same_thread_after_genuine_first_answer"]
        criteria = {str(number):question_grading(number, actual.get(str(number)), facts["questions"].get(str(number)), labels[str(number)], distinct, readonly)
                    for number in (1, 2)}
        review[normal["slot"]] = {"anonymous_id": anon, "arm": normal["arm"], "preference": normal["preference"],
                                   "same_thread_posted_after_first_terminal": distinct, "zero_native_changes_and_saves": readonly,
                                   "independent_questions": criteria, "full_raw_entry": normal}
    comparison = {}
    for preference in ("gentler", "stronger"):
        a, b = (review[f"{arm}_{preference}"]["independent_questions"] for arm in ("A", "B"))
        by_question = {}
        for n in ("1", "2"):
            same_quality = a[n]["accepted"] and b[n]["accepted"] and (n=="1" or a["1"]["checks"]==b["1"]["checks"])
            by_question[n] = {"equal_supported_quality": same_quality, "actual_user_wait_ns_A_B": [row[n].get("user_wait_ns") for row in (a,b)],
                              "A_minus_B_user_wait_ns": a[n]["user_wait_ns"]-b[n]["user_wait_ns"] if same_quality else None}
        comparison[preference] = by_question
    arm_counts = {arm:{str(number):sum(slot["arm"]==arm and slot["independent_questions"][str(number)]["accepted"] for slot in review.values())
                       for number in (1, 2)} for arm in ("A", "B")}
    return {"frozen_private_mapping": pin(private_path), "anonymous_inputs": pin(forms), "pre_unblind_locked_judgments": pin(judgments_path),
            "fixed_formal_summary": mapping["summary"], "frozen_plan": mapping["plan"], "planned_sessions": 4, "planned_questions": 8,
            "arm_formal_passes_by_question": arm_counts, "time_comparisons_at_equal_supported_quality": comparison,
            "B_natural_semantic_requirement_met": arm_counts["B"]=={"1":2,"2":2}, "actual_formal_slots": review}


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("anonymous_form", type=Path)
    cli.add_argument("--judgements", type=Path, required=True)
    cli.add_argument("--private-map", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args=cli.parse_args()
    require(all(path.resolve().is_relative_to(ROOT.resolve()) for path in
                (args.anonymous_form, args.judgements, args.private_map, args.out)), "Evidence must remain in the isolated batch")
    save(args.out, unblind(args.anonymous_form, args.judgements, args.private_map))
