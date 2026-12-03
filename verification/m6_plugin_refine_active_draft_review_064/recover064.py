"""Prove closure and count the original s02 turn without reopening any resource."""
from datetime import datetime, timezone
from time import perf_counter_ns

import model064 as model


def main():
    work=model.ROOT/"formal/formal_001"
    leaf=work/"s02"
    result=model.read(leaf/"RESULT.json")
    turn=model.read(leaf/"turn_1/TURN.json")
    owner=model.read(leaf/"OWNER_EXIT.json")
    why=result["native_or_custody_failure"]
    model.need(result["status"]=="answered" and result["observed_turn_submissions"] is None and
        result["native_custody_pass"] and "Recorded private PID 13448 is still present" in why and
        not any(result.get(key) for key in ("failure","revert_failure","counter_observer_failure")) and
        owner["status"]=="pass" and owner["exit_code"]==0 and owner["process_reaped"] and
        not owner["released_port"]["any_listener"],"Only original transient process proof should be recovered")
    raw=model.submission(leaf,result["opened"],False)
    model.need(raw==1 and turn["status"]=="pass","Actual original unsteered model turn not captured")
    closed={file.parent.name:{"spawn":model.pin(file),**model.APP.clean_relay(file.parent,result["app_close"])}
            for file in (leaf/"service_wire").glob("*/SPAWN.json")}
    model.need(len(closed)==2 and any(13448 in row.get("pids_absent",[]) for row in closed.values()),
               "Prior private provider was not verified absent")
    out=leaf/"LATE_CUSTODY_RECHECK_001.json"
    model.put(out,{"status":"original_s02_turn_and_clean_late_reap_verified","actual_submissions":raw,
        "utc":datetime.now(timezone.utc).isoformat(),"clock_ns":perf_counter_ns(),
        "provider_reap":closed,"original_held_aggregate":model.pin(work/"RESULT.json"),
        "previous_unmutated_slot":model.pin(leaf/"RESULT.json"),"actual_start_tail":model.pin(leaf/"app_protocol/TX.jsonl"),
        "actual_terminal_tail":model.pin(leaf/"turn_1/TURN.json"),"budget":model.pin(leaf/"PHASE_AND_BUDGET.json"),
        "owned_blender":model.pin(leaf/"OWNER_EXIT.json"),"new_app_or_blender_processes":0,"new_model_submissions":0})
    print(model.pin(out))


if __name__=="__main__":
    main()
