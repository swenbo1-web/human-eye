"""Recover only the wrong-expectation control from its already closed actual wire."""
from __future__ import annotations

import argparse
from pathlib import Path

import run057 as run
from candidate056 import exact_direct

ROOT, read, checked, put, pin, need = run.ROOT, run.read, run.checked, run.put, run.pin, run.need


def reassess():
    original_path = ROOT / "preflight/candidate_001/RESULT.json"
    out = ROOT / "preflight/recovery_001"
    out.mkdir(parents=True, exist_ok=False)
    original = read(original_path)
    cases = original["cases"]
    need(original["status"] == "failed" and original["models"] == 0
         and [name for name, row in cases.items() if row["status"] != "pass"] == ["foreign"],
         "This recovery is only for the one observed diagnostic expectation")
    old = checked(cases["foreign"]["actual"])
    source = old.parent
    measured = read(old)
    need(measured["status"] == "not_run" and "opposite_eye_session_mismatch" in measured["failure"]
         and measured["native_unchanged"] and measured["observed_turn_submissions"] == 0
         and len(measured["calls"]) == 2 and run.previous.safe(measured), "Wrong expectation case has unresolved custody")
    old_tool = run.scene.old.git("show", f"{run.A_COMMIT}:human_eye_plugin/local_refine.py").decode("utf8")
    expected = ("opposite_eye_reference_mismatch_or_expired", "opposite_eye_session_mismatch")
    rows = []
    for label, stamp, reason in zip(("foreign_ref", "wrong_session"), measured["calls"], expected, strict=True):
        trace = read(checked(stamp))
        body = run.previous.body(trace["reply"])
        need(f'return unavailable("{reason}")' in old_tool and trace["reply"]["isError"] and body == {
            "status": "unknown", "preview_ref": None, "read_only": True, "writes": 0,
            "bilateral_change": {"status": "unknown", "reason": reason, "writes": 0}
        }, "The old ordinary paired route did not lawfully refuse the reattached request")
        rows.append({"label": label, "exact_app_artifact": stamp, "reason": reason, "old_A_source_same_reason": True})
    catalogue = read(source / "VISIBLE_CATALOG.json")[run.SERVER][run.TOOL]["inputSchema"]["properties"]
    first, second = (read(checked(stamp))["arguments"] for stamp in measured["calls"])
    prior_leaf = checked(cases["s01_p05"]["actual"]).parent
    earlier = read(prior_leaf / "VISIBLE_CATALOG.json")[run.SERVER][run.TOOL]["inputSchema"]["properties"]
    need(first["reference_ref"] == earlier["reference_ref"]["const"]
         and first["reference_ref"] != catalogue["reference_ref"]["const"] and first["session_id"] == run.SESSION
         and second["reference_ref"] == catalogue["reference_ref"]["const"] and second["session_id"] == run.SESSION+"-expired",
         "The two actual rejects were not for the intended independent scope/scene identities")
    wire = exact_direct(source, measured)
    need(len(wire["calls"]) == 2 and all("provider_response" in packet for packet in wire["calls"])
         and wire["native"]["owned_exit_receipts"]["all_owned_closed"]
         and not list((source / "review-originals").rglob("*.png")),
         "Actual prior refusal/provider/cleanup or protected output is not independently bound")
    corrected = {**measured, "status": "preflight_transport_read", "direct_wire": wire, "original_actual": pin(old),
                 "normalized_recovery_reason": "runner expected generic scope error instead of original paired session refusal",
                 "recovered_existing_raw_calls": rows, "model_or_host_reexecuted": False}
    node = out / "FOREIGN_REASSESSMENT.json"
    put(node, corrected)
    cases["foreign"] = {**cases["foreign"], "status": "pass", "actual": pin(node), "original": pin(old)}
    put(out / "RESULT.json", {**original, "status": "pass", "original_aggregate": pin(original_path),
                              "did_not_rerun_actual_tools": True})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args()
    run.prepare()
    reassess()

