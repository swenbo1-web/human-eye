"""Seal 016 R1 technical receipts with the original four-cell denominator."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit_r1 import ORDER, ROOT, validate_freeze
from audit_capture import pin, read, save
from audit_versions import checked


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    audit=ROOT/"engineering/audit"
    formal=ROOT/"runtime/formal_001/RESULT.json"
    registered=audit/"registration_001/RESULT.json"
    frozen=validate_freeze(registered)
    matrix=read(formal)
    assert [(spot["id"],spot["arm"]) for spot in matrix["slots"]]==list(ORDER)
    assert matrix["model_turns_submitted"]==3 and all(spot["observed_turn_submissions"]==1 for spot in matrix["slots"])
    receipt_dirs={"s02":"s02_attempt_001","s03":"s03_attempt_001","s04":"s04_under_cap_incident_002"}
    stages=[]
    for slot in matrix["slots"]:
        key=slot["id"]
        root=audit/"live_r1"/receipt_dirs[key]
        local,path=read(root/"RESULT.json"),root/"MARKED.json"
        marks=read(path)
        outcome=local["objective"]
        assert checked(slot["receipt"])==checked(local["attempt"])
        actual=read(checked(outcome["interaction"]))
        assert checked(marks["interaction"])==checked(outcome["interaction"])
        assert actual["matched_tool_calls"]==actual["app_count"]
        assert not actual["final_ns"]
        inspection=ROOT/"inspection"/key/"RESULT.json"
        reopened=read(inspection)
        assert reopened["slot"]==key
        if key=="s04":
            assert reopened["status"]=="no_saved_result" and local["observable_app_starts"]==31
            assert local["fixed_actual_app_tool_cap"]==30
            cap={"app_physical_starts":31,"finished_clocked_before_stop":local["accepted_completed_tool_records"],
                 "last_action_executed_but_app_result_not_observed":True}
        else:
            assert reopened["status"]=="independently_reopened"
            cap=None
        prior=[c for c in actual["calls"] if c["tool"]=="observe_eye_region"]
        options={"s02":["DELIVERY_JOIN.json"],"s03":["DRAFT_AND_OBSERVER.json","DELIVERY_JOIN.json"],"s04":["DRAFT_SEQUENCE.json"]}
        stages.append({"id":key,"role":"standalone" if key=="s02" else "same_003_pair",
               "actual_started_tools":len(actual["started_tool_attempts"]),
               "actual_clocked_completed_tools":actual["app_count"],
               "observation_actual_calls":len(prior),
               "observation_typed_image_calls":sum(bool(c["app_direct_image_blocks"]) for c in prior),
               "first_tool_reply_ns":min(c["app_received_ns"] for c in actual["calls"])-actual["posted_ns"],
               "precise_time_from_prompt_ns":marks["from_prompt_ns"],"technical":pin(root/"RESULT.json"),
               "grounded_stage_marks":pin(path),"additional_raw_clocks":[pin(root/name) for name in options[key]],
               "stage_boundary":cap,"inspection":pin(inspection),"openable_saved_file":reopened["status"]=="independently_reopened",
               "model_final_seen":False,
               "wall_ns_owned_including_cleanup":outcome["wall_ns_including_startup_and_actual_cleanup"],
               "token_usage_last_actual_non_terminal":outcome["usage"],
               "tool_recognized_errors":outcome["actual_tool_text_or_protocol_errors"],
               "tools_images_and_cost":{n:outcome[n] for n in ("ordinary_tool_reply_wall_ns_sum",
                   "observer_actual_loopback_wall_ns_sum","audit_after_execute_tcp_wall_ns_sum","image_bytes",
                   "images_emitted_count","actual_app_projection_bytes")}})
    b,a = stages[1:]
    difference={}
    for field in ("front_first_clear","first_grounded_region"):
        difference[field]=a["precise_time_from_prompt_ns"][field]-b["precise_time_from_prompt_ns"][field]
    args.out.parent.mkdir(exist_ok=True)
    save(args.out,{"status":"objective_closed_with_preserved_failures",
                    "actual_formal":pin(formal),"protocol":pin(registered),"source":pin(__file__),
                    "preflight_live_source":pin(audit/"preflight_003/RESULT.json"),
                    "preflight_independent_reopens":pin(ROOT/"fixtures/preflight_reopen_003/RESULT.json"),
                    "prior_s01":frozen["historical"],"R1_slots":stages,"submitted":4,"denominator":4,
                    "full_answer_and_file_task_completions":0,"real_openable_files":2,
                    "only_remaining_same_003_pair":["s03","s04"],"complete_comparable_pairs":0,
                    "private_descriptive_stage_deltas_ns":difference,
                    "differences_do_not_establish_full_task_speed_or_satisfaction":True,
                    "user_blind_appearance_status":"pending",
                    "presentation_identity_private":pin(ROOT/"presentation_002/private/RESULT.json")})
    print(pin(args.out))


if __name__=="__main__":
    main()
