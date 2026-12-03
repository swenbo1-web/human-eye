"""Verify the already closed old preview-ref refusal without opening another host."""
from __future__ import annotations

import argparse

import run059 as run

ROOT, read, checked, put, pin, need = run.ROOT, run.read, run.checked, run.put, run.pin, run.need


def reassess():
    initial = ROOT / "preflight/base_001/RESULT.json"
    old = read(initial)
    leaf_result = checked(old["actual"])
    leaf = leaf_result.parent
    original = read(leaf_result)
    need(old["status"] == "failed" and old["models"] == 0 and original["status"] == "not_run"
         and "Prior selector unexpectedly yielded usable same-scope values" in original["failure"]
         and run.previous.safe(original) and original["native_unchanged"] and original["observed_turn_submissions"] == 0
         and len(original["calls"]) == 5 and len(original["actual_reads"]) == 4,
         "Recovery is limited to the observed control expectation, with no missing raw calls or custody")
    call = read(checked(original["calls"][-1]))
    payload = run.previous.body(call["reply"])
    reason = "opposite_eye_current_scene_reference_required"
    need(call["arguments"]["preview_ref"] == "before" and call["reply"]["isError"]
         and payload == {"status": "unknown", "preview_ref": "current", "read_only": True, "writes": 0,
                         "opposite_eye_comparison": {"status": "unknown", "reason": reason, "section": {"status": "unknown"},
                                                     "patch": {"status": "unknown"}, "writes": 0}},
         "The old refusal has unexpected authority, actual source or claim")
    all_raw = run.earlier.earlier.exact_direct(leaf, original)
    need(len(all_raw["calls"]) == 5 and all("provider_response" in x for x in all_raw["calls"])
         and all_raw["native"]["owned_exit_receipts"]["all_owned_closed"], "Closed real wire sequence is incomplete")
    have = original["actual_reads"]
    need(not have["paired_summary"]["exposes_independent_half_maxima"]
         and not have["paired_point_grid"]["exposes_independent_half_maxima"]
         and have["local_profile"]["local_profile"]["meaning"] == "Same-view local shape relative to each endpoint chord."
         and all(key not in have["local_profile"]["local_profile"]["sections"]["horizontal_radius_div_2"]["before"]
                 for key in ("nasal_crest", "nasal_half_maximum")),
         "An alternate legitimate returned path already has the prior source-registered half-section")
    proof = {"artifact": original["calls"][-1], "status": payload["status"], "ordinary_error": True,
             "body_utf8_bytes": len(call["reply"]["content"][0]["text"].encode("utf8")),
             "elapsed_ns": call["end_ns"]-call["begin_ns"], "reason": reason}
    path = ROOT / "preflight/base_recovery_001"
    path.mkdir(parents=True, exist_ok=False)
    corrected = {**original, "status": "preflight_transport_read", "first_actual_receipt": pin(leaf_result),
                 "direct_wire": all_raw, "actual_reads": {**have, "attempt_prior_selector": proof},
                 "offline_reason": "The old true refusal includes an explicit unknown-only section rather than omitting its key."}
    put(path / "BASELINE_REASSESSMENT.json", corrected)
    put(path / "RESULT.json", {**old, "status": "pass", "actual": pin(path / "BASELINE_REASSESSMENT.json"),
                               "first_aggregate": pin(initial), "same_original_reads_only": True,
                               "supports_both_same_frame_section_maxima": False})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args()
    run.prepare()
    reassess()

