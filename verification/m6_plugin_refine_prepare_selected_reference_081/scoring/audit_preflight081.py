"""Cross-check actual App receipt and production dispatch for the one-call preparation."""
from argparse import ArgumentParser
from pathlib import Path

from evidence081 import PREPARE,ROOT,actions,app_basis,pin,read,save,wire
from audit_app081 import phase_audit
from audit_preflight080 import inspect


def registered_operation(actual):
    entries = []
    for call in actual["calls"]:
        params = call["request"]["arguments"]
        if params.get("op") != PREPARE:
            continue
        value = call["body"]
        entries.append({"app_id":call["id"],"outcome":value.get("status"),"is_error":call["is_error"],
                        "native_outbound_reply_indices":call["proof_native_reply_indices"],"actual_no_move":value.get("moved_vertex_count") == 0,
                        "remaining":value.get("trial_attempts_remaining"),"new_images":len(call["app_received_png"]),
                        "text_bytes":call["app_reply_text_bytes"],"failed_stage":value.get("failed_stage"),
                        "offer":list(actions(value,"preview")),"request":params})
    return entries


def real_phase_test(leaf):
    calls,images,ledger = app_basis.service(leaf,wire.gallery("artec"))
    turns = app_basis.legacy.turns(leaf)
    events = app_basis.client_trace(leaf,calls,images,turns)
    phases = phase_audit("artec_B",leaf,{"actual_client_events":events})
    first,second = (row for _,row in turns)
    requests = [frame["params"] for _,frame,_ in wire.lines(leaf/"app_protocol/TX.jsonl") if frame.get("method")=="turn/start"]
    closure = read(leaf/"RESULT.json")
    blocked = [row for row in phases["actual_edit_phase_dispatches"] if row["question"]==1 and row["operation"]==PREPARE]
    prepared = [row for row in calls if row["operation"]==PREPARE and row["status"]=="prepared" and not row["is_error"]]
    deliveries = [{"execution_id":reply["execution_id"],"app_turn_id":reply["app_turn_id"],"at_ns":reply["at_ns"],
                   "mode":reply["kind"],"text_bytes":reply["text_bytes"],"text_sha256":reply["text_sha256"]}
                   for reply in events["model_text"] if reply["question"]==2 and any(row["execution_id"]==reply["execution_id"] for row in prepared)]
    return {"actual_auxiliary_turns":len(requests),"same_actual_thread":len({row["threadId"] for row in requests})==1 and len(requests)==2,
            "first_terminal_before_next_post":first["turn_terminal_ns"]<second["posted_ns"],
            "actual_q1_edit_requests":blocked,"denied_q1_at_provider":bool(blocked) and not any(row["forwarded"] for row in blocked),
            "actual_q2_preparation_wire_and_model":[{"id":row["execution_id"],"wire_returned_ns":row["wire_returned_ns"],
                "ordinary_body":row["body"],"model_input":[proof for proof in deliveries if proof["execution_id"]==row["execution_id"]]}
                for row in prepared],"independent_native_state_unchanged":closure["native_before"]==closure["native_after"],
            "first_ack":pin(leaf/"METER_ADVANCE_AFTER_FIRST_TURN.json"),"phase_summary":phases,
            "reply_costs":pin(leaf/"COSTS.json") if (leaf/"COSTS.json").is_file() else None,
            "actual_good_png_model_input_count":sum(bool(frame["match"]) for frame in events["model_images"]),
            "service_forwarded":ledger.get("forwarded"),"model_phase_gate_not_formal":True}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("roots",nargs="*",type=Path)
    cli.add_argument("--qualification",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    args = cli.parse_args()
    slots = []
    for directory in args.roots:
        for path in sorted(directory.glob("*/RESULT.json")):
            if (path.parent/"app_protocol/RX.jsonl").is_file() and read(path).get("case") in ("artec","wind"):
                facts = inspect(path.parent)
                slots.append({**facts,"actual_prepare_observations":registered_operation(facts)})
    proof = real_phase_test(args.qualification) if args.qualification else None
    save(args.out,{"raw_run":str(ROOT),"isolated_client_preflight":True,"slots":slots,"real_auxiliary_phase_qualification":proof})
    print({"slots":len(slots),"actual_prepare_receipts":sum(len(item["actual_prepare_observations"]) for item in slots)})
