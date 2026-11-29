"""Verify the already sealed, unsubmitted 013 driver failure denominator."""

from __future__ import annotations

import json
from pathlib import Path

from fixture_freeze import ROOT, pin, read, save
from fixture_score import checked


def verify():
    generation=ROOT/"runtime/formal_001/RESULT.json"
    order=read(generation)
    assert len(order["slots"])==8 and order["model_turns_submitted"]==0
    receipts=[]
    for row in order["slots"]:
        assert row["observed_turn_submissions"]==0 and not row["slot_consumed"] and len(row["attempts"])==2
        for binding in row["attempts"]:
            path=checked(binding)
            doc=read(path)
            assert doc["status"]=="fail" and doc["failure_stage"]=="launch_and_confirm_tool_boundary"
            assert doc["failure"].endswith("ValueError: unexpected original isolation settings\n")
            assert not doc["submission_intent"] and doc["observed_turn_submissions"]==0
            assert not (path.parent/"SUBMISSION_INTENT.json").exists()
            tx=path.parent/"app_protocol/TX.jsonl"
            if tx.is_file():
                assert not any(json.loads(line).get("method")=="turn/start" for line in tx.read_bytes().splitlines())
            native=doc["gui_close"]
            assert native["process_reaped"] and not native["released_port"]["any_listener"]
            assert native["exit_code"]==0 and not native.get("forced") and native["source_unchanged"]
            receipts.append(dict(attempt=binding,slot=row["id"],arm=row["arm"],
                actual_private_gui_pid=doc["owned_blender_pid"],traces_started_after_submission=0,
                attempt_wall_ns=doc["end_ns"]-doc["began_ns"],gui_exit_ns=native["elapsed_ns"],
                app_not_constructed=True, normal_proven_gui_exit=True))
    out=ROOT/"scoring/INFRASTRUCTURE_001.json"
    return save(out,dict(status="retained_pre_submission_failure",slots=8,model_submissions=0,
        raw=pin(generation),controller_wall_ns=order["end_ns"]-order["began_ns"],
        attempt_wall_ns_sum=sum(row["attempt_wall_ns"] for row in receipts),
        all_owned_guis_reaped=len(receipts),attempts=receipts))


if __name__=="__main__":
    print(verify())
