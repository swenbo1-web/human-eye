"""Resolve independent visual/semantic marks against the actual emitted inputs and live clocks."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit_capture import pin, read, save


TRUSTED = {"exact_content_blocks", "exact_serialized_content"}


def image_details(receipt, marks):
    calls = {row["index"]: row for row in receipt["calls"]}
    rows = []
    for mark in marks:
        call = calls[mark["call_index"]]
        matches = [item for item in call["images"] if item["native_png_or_jpeg"]["sha256"] == mark["image_sha256"]]
        if len(matches) != 1:
            raise ValueError("ambiguous_or_unobserved_blind_image")
        opinion = mark["local_orbit_clear"]
        if opinion not in (True, False, None):
            raise ValueError("image_clarity_must_be_true_false_or_unknown")
        cameras = mark["view_kinds"]
        if set(cameras) - {"front", "oblique", "other", "unknown"}:
            raise ValueError("unexpected_review_camera_type")
        typed = call["match"] == "exact_content_blocks" and call["app_direct_image_blocks"] > 0
        rows.append({"call_index": call["index"], "native_image": matches[0]["native_png_or_jpeg"],
                     "at_ns": call["app_received_ns"], "native_at_ns": call["raw"]["native_rx_ns"],
                     "app_typed_image": typed, "app_projection_match": call["match"],
                     "measured_local_clarity": opinion, "reviewed_views": cameras, "basis": mark["basis"]})
    ordered = sorted(rows,key=lambda item:item["at_ns"])
    earliest_direct = next((row for row in ordered if row["measured_local_clarity"] is True and row["app_typed_image"]), None)
    earliest_source = next((row for row in ordered if row["measured_local_clarity"] is True), None)
    views = {}
    for view in ("front", "oblique"):
        views[view] = next((row for row in ordered if row["app_typed_image"] and row["measured_local_clarity"] is True
                            and view in row["reviewed_views"]), None)
    return {"annotations": ordered, "first_direct_clear": earliest_direct, "first_native_clear": earliest_source,
            "first_direct_clear_by_view": views,
            "provider_internal_visibility": "not_exposed_by_the_interface"}


def visible_prefix(stream, prefix):
    actual = stream["text"]
    if not prefix or not actual.startswith(prefix):
        raise ValueError("semantic_mark_is_not_an_observed_message_prefix")
    if stream["exact_deltas"]:
        counter = 0
        for row in stream["deltas"]:
            counter += len(row["delta"])
            if counter >= len(prefix):
                return {"at_ns": row["at_ns"], "raw_frame": {key: value for key,value in row.items() if key != "delta"},
                        "method": "first_exact_delta_containing_full_prefix"}
    return {"at_ns": stream["complete"]["at_ns"], "raw_frame": stream["complete"],
            "method": "first_verified_message_completion"}


def semantic_details(receipt, marks):
    streams = {row["id"]: row for row in receipt["user_text_streams"]}
    calls = {row["index"]: row for row in receipt["calls"]}
    rows = []
    for mark in marks:
        message = streams[mark["message_id"]]
        timed = visible_prefix(message, mark["observed_message_prefix"])
        claimed = [calls[index] for index in mark["evidence_call_indices"]]
        source_before = bool(claimed) and all(call["app_received_ns"] <= timed["at_ns"] and
                                              call.get("match") in TRUSTED and not call.get("actual_error")
                                              for call in claimed)
        for field in ("correct_target_and_bounds", "layer_relationship_and_uncertainty"):
            if mark[field] not in (True, False, None):
                raise ValueError("semantic_verdict_must_be_true_false_or_unknown")
        rows.append({**mark, **timed, "noticeably_grounded_in_earlier_response": source_before,
                     "phase": message["phase"], "reading_used_actual_raw_utterance": True})
    rows.sort(key=lambda row:row["at_ns"])
    qualified = next((row for row in rows if row["correct_target_and_bounds"] is True
                      and row["layer_relationship_and_uncertainty"] is True
                      and row["noticeably_grounded_in_earlier_response"]), None)
    return {"annotations": rows, "first_grounded_complete": qualified,
            "earliest_grounded_target": next((row for row in rows if row["correct_target_and_bounds"] is True
                                                and row["noticeably_grounded_in_earlier_response"]), None),
            "earliest_grounded_layer": next((row for row in rows if row["layer_relationship_and_uncertainty"] is True
                                               and row["noticeably_grounded_in_earlier_response"]), None)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interaction", type=Path, required=True)
    parser.add_argument("--marks", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    actual, annotations = read(args.interaction), read(args.marks)
    if annotations["interaction_sha256"] != pin(args.interaction)["sha256"]:
        raise ValueError("marks_bound_to_other_inputs")
    visual = image_details(actual, annotations["images"])
    semantic = semantic_details(actual, annotations["messages"])
    t0 = actual["posted_ns"]
    evidence_time = (semantic["first_grounded_complete"] or {}).get("at_ns")
    first_image = (visual["first_direct_clear"] or {}).get("at_ns")
    draft = (actual.get("versions", {}).get("first_scope_qualified_draft") or {}).get("actual_nonzero_observed_at_ns")
    result = {"status": "marks_resolved", "first_direct_local_image_ns": first_image-t0 if first_image is not None else None,
              "first_grounded_complete_ns": evidence_time-t0 if evidence_time is not None else None,
              "first_scope_qualified_native_draft_ns": draft-t0 if draft is not None else None,
              "grounded_complete_to_draft_ns": draft-evidence_time if draft is not None and evidence_time is not None else None,
              "review": pin(args.marks), "raw_interaction": pin(args.interaction), "images": visual, "semantics": semantic,
              "aesthetic_vote_not_scored": True}
    save(args.out,result)
    print(pin(args.out))


if __name__ == "__main__":
    main()
