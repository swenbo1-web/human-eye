"""Preserve noncompliant physical starts while collecting the capped slot's evidence."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit_r1 import (read_cost, read_interaction, summary, verified_prompt, validate_freeze)
from audit_capture import pin, read, save
import audit_interaction
from audit_interaction import native_components
from audit_versions import checked


def with_unforwarded_native_tail(attempt, tails):
    strict = audit_interaction.timed_file
    trusted_parent = attempt / "connector"

    def read_prefix(raw_path, clock_path):
        if raw_path.name != "RX.jsonl" or raw_path.parent.parent != trusted_parent:
            yield from strict(raw_path, clock_path)
            return
        with raw_path.open("rb") as stream:
            for line in clock_path.read_bytes().splitlines():
                item=json.loads(line)
                assert stream.tell() == item["offset"]
                raw = stream.read(item["bytes"])
                assert len(raw) == item["bytes"]
                yield {**item,"raw_sha256":sha256(raw).hexdigest(),"decoded":json.loads(raw)}
            offset=stream.tell()
            remainder=stream.read()
        leftover = []
        for line in remainder.splitlines(keepends=True):
            try:
                value=json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                value=None
            note={"offset":offset,"bytes":len(line),"sha256":sha256(line).hexdigest(),
                  "reply_id":value.get("id") if value else None,
                  "complete_json":value is not None,"not_a_verified_forwarded_app_reply":True}
            if value:
                payload=value.get("result") or {}
                note["stock_text"]=[r["text"] for r in payload.get("content",[]) if r["type"]=="text"]
            leftover.append(note)
            offset += len(line)
        if leftover:
            tails[str(raw_path)]={"raw":pin(raw_path),"clocked_prefix":pin(clock_path),
                                  "unclocked_native_raw_tail":leftover}

    return read_prefix


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("attempt","frozen","out"):
        cli.add_argument("--"+flag, type=Path, required=True)
    args = cli.parse_args()
    frozen=validate_freeze(args.frozen)
    result=read(args.attempt)
    attempt=args.attempt.parent
    normal = verified_prompt(result,attempt,frozen)
    turn=read(attempt/"turn_1/TURN.json")
    cap=frozen["per_turn_tool_cap"]
    assert len(turn["started_tool_attempts"])>cap and "Frozen 30-attempt cap exceeded" in turn["failure"]
    assert turn["deadline_ns"]-turn["posted_ns"]==frozen["per_turn_seconds"]*10**9
    assert normal["observed"]==1 and not result.get("delivery")
    baseline=read(checked(frozen["baseline_body"]))
    object_name=read(checked(baseline["survey"]))["survey"]["object"]
    init=checked(result["audit_initial"]["receipt"])
    permitted=checked(frozen["anatomy_scope"])
    args.out.mkdir(exist_ok=False)
    raw_path=args.out/"interaction"
    tails={}
    with patch.object(audit_interaction,"timed_file",with_unforwarded_native_tail(attempt,tails)):
        read_interaction(attempt,raw_path,init,object_name,permitted)
        original,_ = native_components(attempt)
    raw=read(raw_path/"RESULT.json")
    extras=[]
    for item in turn["started_tool_attempts"][cap:]:
        ident=item["item"]["id"]
        calls=[call for call in original if call["request"]["params"].get("_meta",{}).get("callId")==ident]
        assert len(calls)<=1
        raw_proof=({k:v for k,v in calls[0].items() if k not in ("request","reply")}
                   if calls else None)
        if calls:
            payload=calls[0]["reply"].get("result",{})
            raw_proof["is_error"]=payload.get("isError")
            raw_proof["text"]=[x["text"] for x in payload.get("content",[]) if x["type"]=="text"]
        extras.append({"tool":item["tool"],"item_id":ident,"app_started_ns":item["at_ns"],
                       "matched_closed_stock_reply":raw_proof,
                       "tool_completion_not_in_accepted_turn":not any(row["item_id"]==ident for row in raw["calls"]),
                       "matching_native_receipt_not_inferred_if_absent":True})
    save(args.out/"RESULT.json",{"status":"audited_with_fixed_cap_violation","attempt":pin(args.attempt),
         "observed_submission":normal,"process_costs":read_cost(attempt),"objective":summary(args.attempt,raw_path/"RESULT.json",baseline),
         "preserved_original_r1_audit_registration":pin(args.frozen),"audit_exception_source":pin(__file__),
         "fixed_actual_app_tool_cap":cap,"observable_app_starts":len(turn["started_tool_attempts"]),
         "accepted_completed_tool_records":len(raw["calls"]),"out_of_budget_actual_starts":extras,
         "unclocked_native_raw":list(tails.values()),
         "budget_passing_not_claimed":True})
    print(pin(args.out/"RESULT.json"))


if __name__ == "__main__":
    main()
