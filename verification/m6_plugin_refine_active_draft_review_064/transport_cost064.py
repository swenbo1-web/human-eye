"""Recompute actual no-handoff slot, native route, and operator/reader costs."""
from pathlib import Path
import argparse

import numpy as np

import model064 as model


def same(left,right):
    with np.load(left,allow_pickle=False) as a,np.load(right,allow_pickle=False) as b:
        return set(a.files)==set(b.files) and all(np.array_equal(a[k],b[k]) for k in a.files)


def spent(listing):
    return sum(row["wire_returned_ns"]-row["wire_sent_ns"] for row in listing if row["wire_returned_ns"] is not None)


def slot(leaf,state):
    get=model.read
    result=get(leaf/"RESULT.json")
    turn=get(leaf/"turn_1/TURN.json")
    budget=get(leaf/"PHASE_AND_BUDGET.json")
    catalog=get(leaf/"THREAD_START.json")
    owner=get(leaf/"OWNER_EXIT.json")
    need=model.need
    late=leaf/"LATE_CUSTODY_RECHECK_001.json"
    late_proof=get(late) if late.is_file() else None
    recovered=late_proof and late_proof["status"]=="original_s02_turn_and_clean_late_reap_verified" and \
        late_proof["previous_unmutated_slot"]==model.pin(leaf/"RESULT.json")
    need((model.okay(result,False) or recovered) and result["status"]=="answered" and owner["status"]=="pass" and
         owner["exit_code"]==0 and not owner["released_port"]["any_listener"] and not result["app_close"]["pids"] and
         not result["outside_context_injected"] and not catalog["thread"]["turns"] and not catalog["instructionSources"] and
         model.submission(leaf,result["opened"],False)==1,"One real complete reader slot without handoff required")
    actual_before=leaf/("NATIVE_ACTIVE_DRAFT.npz" if state=="live" else "NATIVE_BEFORE.npz")
    need(same(actual_before,leaf/"NATIVE_AFTER_READER.npz") and same(leaf/"NATIVE_BEFORE.npz",leaf/"NATIVE_AFTER_REVERT.npz"),
         "Actual reader or final operator changed custody unexpectedly")
    over=budget["model"]
    by_hash={row["provider"]["sha256"]:row for row in over["attempts"] if (row["provider"] or {}).get("wire_sent_ns") is not None}
    model_calls=[]
    for ip in (leaf/"service_wire").glob("*/IN.jsonl"):
        outputs={msg["id"]:msg for _,msg in model.run.inherited.wire(ip.with_name("OUT.jsonl")) if "id" in msg}
        for mark,p in model.run.inherited.wire(ip):
            joined=by_hash.get(mark["sha256"])
            if joined is None:
                continue
            request=p["params"]
            args=request["arguments"]
            need(model.relay.formal_read(request),"Model accessed a mutation operation")
            packet=outputs[p["id"]]["result"]
            body=model.ARCHIVE.body(packet)
            model_calls.append({"tool":request["name"],"arguments":args,"request":mark,"read_status":body.get("status"),
                "actual_native_work":body.get("read_cost"),"draft_proof_state":body.get("current_draft_review",{}).get("status"),
                "provider_wire":model.pin(ip),"at_provider_return_ns":joined["provider"]["wire_returned_ns"]})
    need(len(model_calls)==len(by_hash),"Formal slot lost an actual model business request")
    protocol=leaf/"app_protocol"
    token_notices=[]
    image_parts=[]
    for (mark,message),(_,record) in zip(model.run.inherited.wire(protocol/"RX.jsonl"),
                                       model.run.inherited.wire(protocol/"RX_TIMES.jsonl"),strict=True):
        need((mark["offset"],mark["bytes"])==(record["offset"],record["bytes"]),"App raw clock pairing failed")
        p=message.get("params") or {}
        if (p.get("threadId"),p.get("turnId"))!=(result["opened"]["thread_id"],turn["turn_id"]):
            continue
        if message.get("method")=="thread/tokenUsage/updated":
            token_notices.append({"at_ns":record["at_ns"],"total":p["tokenUsage"]["total"]})
        if message.get("method")=="rawResponseItem/completed" and p.get("item",{}).get("type") in {
                "custom_tool_call_output","function_call_output"}:
            output=p["item"].get("output")
            if isinstance(output,list):
                image_parts.extend({"raw":mark,"at_ns":record["at_ns"],"part":i} for i,x in enumerate(output) if x.get("type")=="input_image")
    preparation=[row["provider"] for row in budget["operator"] if row["phase"]=="setup"]
    cleanup=[row["provider"] for row in budget["operator"] if row["phase"]=="post"]
    return {"actual_draft_prep":state,"actual_model_calls":model_calls,"prep_operations":len(preparation),"post_operations":len(cleanup),
            "actual_model_attempts":over["unique_combined_attempts"],"actual_forwarded":over["forwarded"],
            "actual_spent_prepare_provider_ns":spent(preparation),"actual_spent_cleanup_provider_ns":spent(cleanup),
            "actual_spent_model_provider_ns":spent([x["provider"] for x in by_hash.values()]),
            "posted_ns":turn["posted_ns"],"final_ns":turn["final_ns"],"terminal_ns":turn["turn_terminal_ns"],
            "wall_ns_with_operator":result["wall_ns"],"total_usage_through_close":token_notices[-1],
            "usage_notices_after_turn_end":sum(row["at_ns"]>turn["turn_terminal_ns"] for row in token_notices),
            "model_image_parts":image_parts,"owner_port_released":owner["released_port"]["port"],
            "unchanged_during_reader":True,"reverted_exactly_overall":True,
            "source_original_close_failed_then_rechecked":model.pin(late) if recovered else None,
            "real_source_files":{name:model.pin(leaf/name) for name in ("RESULT.json","NATIVE_BEFORE.npz","NATIVE_AFTER_READER.npz",
                                                                  "NATIVE_AFTER_REVERT.npz","turn_1/TURN.json",
                                                                  "PHASE_AND_BUDGET.json","OWNER_EXIT.json")}}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("output",type=Path)
    opts=p.parse_args()
    model.put(opts.output,{"status":"actual_transport_cost_custody_pass","actual_model_turns":2,"new_paid_api_calls":0,
        "cash_visibility":"unobserved","cases":{name:slot(opts.directory/name,expected) for name,expected in model.ORDER.items()}})
    print(model.pin(opts.output))
