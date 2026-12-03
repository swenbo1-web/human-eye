"""Reassess the already closed balanced edge tie against sealed native triangles."""
from __future__ import annotations

import argparse

import candidate058 as bench
import run058 as run

ROOT, read, checked, put, pin, need = run.ROOT, run.read, run.checked, run.put, run.pin, run.need


def replay():
    aggregate_path = ROOT / "preflight/candidate_001/RESULT.json"
    original = read(aggregate_path)
    cases = original["cases"]
    need(original["status"] == "failed" and original["models"] == 0
         and [name for name, value in cases.items() if value["status"] != "pass"] == ["balanced"],
         "This evidence recovery is for the single closed balance-face tie only")
    before = checked(cases["balanced"]["actual"])
    actual = read(before)
    need(run.previous.safe(actual) and actual["observed_turn_submissions"] == 0 and actual["native_unchanged"]
         and actual["status"] == "not_run" and len(actual["calls"]) == 1
         and "Real half maximum differs from independent continuous source geometry" in actual["failure"],
         "Former status does not match the one already observed witness-choice error")
    call = read(checked(actual["calls"][0]))
    reply = call["reply"]
    body = run.previous.body(reply)
    data = body["opposite_eye_comparison"]
    archive = read(run.scene.INPUTS)["inputs"]["balanced"]
    wanted = read(bench.SECTION_TRUTH)["sections"]["balanced"]["target"]["nasal_half_maximum"]
    knot, = wanted["positions"][0]["locations"]
    need(not reply["isError"] and body["status"] == "reviewed" and body["read_only"] and body["writes"] == data["writes"] == 0
         and call["arguments"]["profile_detail"] == "opposite_eye" and data["binding"]["stage"] == "balanced"
         and data["binding"]["file_sha256"] == archive["source"]["sha256"] and set(knot["front_faces"]) == {50566, 50588}
         and data["section"]["target"]["nasal_half_maximum"]["source"]["source_triangle"] == 50566
         and knot["source"]["source_triangle"] == 50588 and knot["source"]["angled_triangle"] == 50566,
         "The actual alternate source is not the same posed and independently verified front/angle edge")
    sides = bench.check_lines(data["section"], "balanced")
    measurement = {"status": "reviewed", "artifact": actual["calls"][0], "ordinary_error": False,
                   "body_utf8_bytes": len(reply["content"][0]["text"].encode("utf8")),
                   "elapsed_ns": call["end_ns"]-call["begin_ns"], "sides": sides,
                   "works": data["work"], "source": data["binding"]}
    anchored = run.earlier.exact_direct(before.parent, actual)
    need(anchored["native"]["owned_exit_receipts"]["all_owned_closed"]
         and all("provider_response" in row for row in anchored["calls"]), "Earlier actual closed provider scope could not be checked")
    record = {**actual, "status": "preflight_transport_read", "direct_wire": anchored,
              "actual_reads": {"section": measurement}, "first_actual_attempt": pin(before),
              "audit_recovery": {"reason": "same exact section/edge, independently witnessed alternative front triangle",
                                 "actual_face": 50566, "first_audit_face": 50588, "shared_edge": [27779, 28111],
                                 "native": archive["array"], "independent_truth": pin(bench.SECTION_TRUTH),
                                 "actual_tools_reexecuted": False}}
    out = ROOT / "preflight/recovery_001"
    out.mkdir(parents=True, exist_ok=False)
    attachment = out / "BALANCED_REASSESSMENT.json"
    put(attachment, record)
    cases["balanced"] = {"status": "pass", "actual": pin(attachment), "original": pin(before)}
    put(out / "RESULT.json", {**original, "status": "pass", "original_aggregate": pin(aggregate_path),
                              "no_raw_rewrite_or_reexecution": True})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args()
    run.prepare()
    replay()

