"""Recompute actual preparation, model and rollback costs from closed 063 slots."""
from pathlib import Path
import argparse
import json

import numpy as np

import run063 as run
import relay063


def exact(left, right):
    with np.load(left,allow_pickle=False) as a,np.load(right,allow_pickle=False) as b:
        return set(a.files)==set(b.files) and all(np.array_equal(a[k],b[k]) for k in a.files)


def durations(rows):
    return sum(row["wire_returned_ns"]-row["wire_sent_ns"] for row in rows if row["wire_returned_ns"] is not None)


def custody(leaf):
    application=run.read(leaf/"RESULT.json")
    turn=run.read(leaf/"turn_1/TURN.json")
    full=run.read(leaf/"PHASE_AND_BUDGET.json")
    latest=run.read(leaf/"OWNER_EXIT.json")
    refs=run.read(leaf/"ACTUAL_LIVE_HANDOFF.json")
    draft=run.read(leaf/"REAL_ACTIVE_DRAFT.json")
    model=full["model"]
    run.need(application["observed_turn_submissions"]==1 and application["custody_pass"] and latest["status"]=="pass" and
             latest["exit_code"]==0 and not latest["released_port"]["any_listener"] and not application["app_close"]["pids"],
             "Actual formal thread or host custody incomplete")
    run.need(exact(leaf/"NATIVE_ACTIVE_DRAFT.npz",leaf/"NATIVE_AFTER_MODEL_OR_CONTROL.npz") and
             exact(leaf/"NATIVE_BEFORE.npz",leaf/"NATIVE_AFTER_REVERT.npz"),"Closed actual trial geometry was modified or unrestored")
    protocol=leaf/"app_protocol"
    thread=application["opened"]["thread_id"]
    receive=[]
    token_usage=[]
    image_parts=[]
    for (mark,packet), (_,stamp) in zip(run.wire(protocol/"RX.jsonl"),run.wire(protocol/"RX_TIMES.jsonl"),strict=True):
        run.need((mark["offset"],mark["bytes"])==(stamp["offset"],stamp["bytes"]),"App clock stream lost an actual line")
        p=packet.get("params") or {}
        if (p.get("threadId"),p.get("turnId"))!=(thread,turn["turn_id"]):
            continue
        if packet.get("method")=="thread/tokenUsage/updated":
            token_usage.append({"at_ns":stamp["at_ns"],"counts":p["tokenUsage"]["total"]})
        if packet.get("method")=="rawResponseItem/completed" and p.get("item",{}).get("type") in {
                "custom_tool_call_output","function_call_output"}:
            output=p["item"].get("output")
            if isinstance(output,list):
                image_parts.extend({"raw":mark,"at_ns":stamp["at_ns"],"item":p["item"].get("id"),"index":i}
                                   for i,value in enumerate(output) if value.get("type")=="input_image")
    metered={row["provider"]["sha256"]:row for row in model["attempts"] if (row["provider"] or {}).get("wire_sent_ns") is not None}
    for path in (leaf/"service_wire").glob("*/IN.jsonl"):
        for mark, request in run.wire(path):
            matched=metered.get(mark["sha256"])
            if matched is None:
                continue
            p=request["params"]
            run.need(relay063.formal_read(p),"Actual model used a mutation action")
            receive.append({"tool":p["name"],"arguments":p["arguments"],"raw_app_exec_item":matched["execution_id"],
                            "provider_returned_ns":matched["provider"]["wire_returned_ns"],"input_line":mark,
                            "phase":"formal_readonly","service_in":run.pin(path)})
    run.need(len(receive)==len(metered),"Unmatched actual provider frames")
    setup=[op["provider"] for op in full["operator"] if op["phase"]=="setup"]
    after=[op["provider"] for op in full["operator"] if op["phase"]=="post"]
    run.need([op["arguments"].get("op") for op in full["operator"]]==[None,"bind","preview","revert","measure_sparse"] and
             len({r["wrapper_pid"] for r in setup+after+[x["provider"] for x in metered.values()]})==1,
             "Same production provider did not carry creation, model read and original reverse operation")
    return {"kind":application["kind"],"user_post_ns":turn["posted_ns"],"first_model_user_final_ns":turn["final_ns"],
            "terminal_ns":turn["turn_terminal_ns"],"independent_app_slot_wall_ns":application["wall_ns"],
            "operator_preparation_provider_ns":durations(setup),"operator_cleanup_provider_ns":durations(after),
            "model_provider_ns":durations([x["provider"] for x in metered.values()]),
            "apps_provider_round_trips":model["forwarded"],"combined_model_business_attempts":model["unique_combined_attempts"],
            "operator_calls":full["operator_request_count"],"actual_usage_latest_since_post_and_through_close":token_usage[-1],
            "actual_usage_notices_after_terminal":sum(x["at_ns"]>turn["turn_terminal_ns"] for x in token_usage),
            "model_only_read_instances":receive,"actual_model_image_parts":image_parts,"same_provider":True,
            "active_draft_id":refs["actual_issued_refs"]["preview_ref"],"actual_control_geometry_sha256":draft["preview"]["evaluated_geometry_sha256"],
            "active_native_preserved_during_model_and_reverted_exactly":True,
            "wire_bytes":{path.name:path.stat().st_size for path in (protocol/"TX.jsonl",protocol/"RX.jsonl",protocol/"RX_TIMES.jsonl")},
            "source_archives":{filename:run.pin(leaf/filename) for filename in (
                "RESULT.json","PHASE_AND_BUDGET.json","OWNER_EXIT.json","turn_1/TURN.json",
                "OPERATOR_REVERT.json","ACTUAL_LIVE_HANDOFF.json")}}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("formal",type=Path)
    cli.add_argument("output",type=Path)
    opts=cli.parse_args()
    values={slot:custody(opts.formal/slot) for slot in ("s01","s02")}
    run.put(opts.output,{"status":"actual_closed_transport_and_cost","formal_turns":2,"per_slot":values,
                        "paid_api_calls":0,"cash_visibility":"unobserved","native_preview_instances":2,"ops_reverted":2})
    print(run.pin(opts.output))
