"""Release only the frozen two live-draft reads, including same-App transport custody."""
from pathlib import Path
import json
from unittest.mock import patch

import model063 as model
import relay063
import audit_app054 as wire
from gate062 import source_packets


ROOT, need, read, put, pin, checked = model.ROOT, model.need, model.read, model.put, model.pin, model.checked


def probe(leaf, *, recover=False):
    record=read(leaf/"RESULT.json")
    use=read(leaf/"PHASE_AND_BUDGET.json")
    need(record["status"]=="preflight_active_readonly_pass" and record["custody_pass"]
         and not any(record.get(key) for key in ("failure","revert_failure","counter_observer_failure"))
         and read(checked(record["owner_exit"]))["status"]=="pass","Real App active read/restore did not qualify")
    if recover:
        need("CLOSE.json" in record["native_or_custody_failure"] and record["observed_turn_submissions"] is None,
             "Recovery may cover only the missing individual child exit receipt")
        independent=leaf/"INDEPENDENT_REAP_RECHECK.json"
        receipt=read(independent)
        need(receipt["status"]=="actual_late_process_recheck" and receipt["application_exit"]==record["app_close"]
             and receipt["blender_exit"]=="pass","Unproven recovery of actual App and owned children")
        spawn_files={str(path):pin(path)["sha256"] for path in (leaf/"service_wire").glob("*/SPAWN.json")}
        need(spawn_files and spawn_files=={item["spawn"]:item["sha256"] for item in receipt["providers"]}
             and all(not row["remaining"] and (row["wrapper"],row["downstream"])==
                     (read(Path(row["spawn"]))["wrapper"],read(Path(row["spawn"]))["downstream"])
                     for row in receipt["providers"]),"Independent reap has incomplete provider identity")
        closed={"scope":"actual_reap_recorded_before_pid_reuse","receipt":pin(independent)}
    else:
        need(model.valid(record,True),"Recovered normal App slot not fully qualified")
        closed=record["relay_shutdown"]
    path=leaf/"app_protocol"
    sent,received,answers=wire.pairs(path)
    clocks=[mark for _,mark in wire.wire(path/"RX_TIMES.jsonl")]
    need(len(clocks)==len(received) and all((x["offset"],x["bytes"])==(y["offset"],y["bytes"])
         for x,(y,_) in zip(clocks,received,strict=True)) and not any(x.get("method") in {"turn/start","turn/steer"} for _,x in sent),
         "Zero-model App control prompted or lost its original clock rows")
    operator=use["operator"]
    denies=use["model"]["unbound_or_duplicate_relay_requests"]
    need(use["model_request_count"]==0 and len(denies)==1 and denies[0]["reason"]=="unbound_execution"
         and denies[0]["wire_sent_ns"] is None and len(operator)==7 and
         [call["arguments"].get("op") for call in operator]==[None,"bind","preview","measure_sparse","review","revert","measure_sparse"],
         "The owner/operator setup and model/readonly checks did not stay separate")
    same_pid={x["provider"]["wrapper_pid"] for x in operator}
    need(len(same_pid)==1,"Staged trial, review and restore must use one provider instance")
    sources=[source_packets(file.parent,model.SOURCE_SHA,denies[0]) for file in (leaf/"service_wire").glob("*/IN.jsonl")]
    have=[each["catalog"] for each in sources if each["catalog"] is not None]
    schema=read(leaf/"VISIBLE_CATALOG.json")[model.SERVER]
    need(have and all(offer==have[0] for offer in have),"App does not expose one genuine tools/list from stock provider")
    fields=wire.compare_catalog(schema,have[0])
    same_thread=record["opened"]["thread_id"]
    policy={(x["tool"],relay063.exact_arguments(x["arguments"])) for x in operator}
    allowed=lambda params:(params["name"],relay063.exact_arguments(params["arguments"])) in policy
    cases=[read(checked(item)) for item in record["calls"]]
    cases=[item for item in cases if model.ARCHIVE.body(item["reply"]).get("reason")!="r1_unbound_execution"]
    need(len(cases)==7,"Direct App denial or allowed calls are missing")
    seen=[]
    times={row["offset"]:row for row in clocks}
    ledger_by_hash={row["sha256"]:row for row in use["all"]}
    with patch.object(wire,"read_only",allowed):
        for case in cases:
            start,stop=case["begin_ns"],case["end_ns"]
            window=[(mark,req) for mark,req in sent if req.get("method")=="mcpServer/tool/call" and
                    start<=times[answers[req["id"]][0]["offset"]]["at_ns"]<=stop]
            narrowed=[{**entry,"business":[(mark,req,response) for mark,req,response in entry["business"] if
                       start<=ledger_by_hash[mark["sha256"]]["wire_sent_ns"]<=stop]} for entry in sources]
            seen.append(wire.prove_call(case,window,answers,times,narrowed,same_thread,{"requests":use["all"]}))
    received_reply=read(leaf/"ACTUAL_APP_MARK_READ.json")
    body=received_reply["body"]
    current=read(leaf/"REAL_ACTIVE_DRAFT.json")
    issued=read(leaf/"ACTUAL_LIVE_HANDOFF.json")
    need(current["preview"]["status"]=="previewed" and
         body["evaluated_geometry_sha256"]==current["preview"]["evaluated_geometry_sha256"] and
         body["preview_ref"]==current["preview"]["preview_ref"] and
         (received_reply["operation"]["scope_ref"],received_reply["operation"]["preview_ref"])==
           (issued["actual_issued_refs"]["scope_ref"],issued["actual_issued_refs"]["preview_ref"])
         and len(body["current_mark_readback"]["marks"])==2,"Real App did not consume original-scope detail of its true actual live draft")
    return {"status":"pass","actual_turns":0,"thread":same_thread,"operator_and_review_same_provider":list(same_pid),
            "coverage_draft":current["preview"]["evaluated_geometry_sha256"],"public_catalog_parity":fields,
            "actual_readonly_scope":pin(leaf/"ACTUAL_LIVE_HANDOFF.json"),"actual_transport_calls":seen,
            "denied_direct_preview":denies[0],"closure":closed,"raw":pin(leaf/"RESULT.json"),
            "post_native":record["reverted_native"],"recovered_original_missing_individual_close":recover}


def main():
    s01=ROOT/"preflight/app_001/s01"
    s02=ROOT/"preflight/app_002/s02"
    qualified={"s01":probe(s01,recover=True),"s02":probe(s02)}
    paths={key:pin(path) for key,path in {
        "first_preflight_driver_missing_close":s01/"RESULT.json","independent_reap":s01/"INDEPENDENT_REAP_RECHECK.json",
        "original_live_light_driver_misbinding":ROOT/"ordinary/live_light_001/A/RESULT.json",
        "initial_b_native_boolean_failure":ROOT/"ordinary/b_yanyite_001/B/RESULT.json",
        "first_recovered_app_recipe":ROOT/"preflight/app_002/RESULT.json","frozen_original_calls":ROOT/"audit/FROZEN_062_FIRST_REQUESTS_FOR_063.json",
        "numeric_light":ROOT/"geometry/LIGHT_HALF_ACTUAL_001.json","numeric_moderate":ROOT/"geometry/MODERATE_FULL_ACTUAL_001.json",
        "rubric":ROOT/"audit/FROZEN_063_RUBRIC.json","candidate_source":ROOT/"candidate_B_002/PRODUCT.json",
        "driver":Path(model.__file__),"relay":Path(relay063.__file__),"draft":Path(model.draft.__file__),
        "strong_a_yanyite":ROOT/"ordinary/a_yanyite_001/RESULT.json","strong_a_yunhex":ROOT/"ordinary/a_yunhex_001/RESULT.json",
        "candidate_yanyite":ROOT/"ordinary/b_yanyite_002/RESULT.json","candidate_yunhex":ROOT/"ordinary/b_yunhex_001/RESULT.json",
        "candidate_real_foreground":ROOT/"ordinary/b_occluded_001/RESULT.json"}.items()}
    source=read(checked(paths["candidate_source"]))
    need(source["commit"]==model.COMMIT and source["product"]["identity"]["source_sha256"]==model.SOURCE_SHA
        and model.PROMPT in json.dumps(read(checked(paths["rubric"])),ensure_ascii=False),"Frozen task/model source changed")
    need(len({item["coverage_draft"] for item in qualified.values()})==2,"Two ordinary held shape arms must differ")
    put(model.GATE,{"status":"pass","zero_model_turns":0,"prompt":model.PROMPT,"order":model.ORDER,"candidate":model.COMMIT,
                    "app":{slot:val["raw"] for slot,val in qualified.items()},"pins":paths,"qualifications":qualified,
                    "handoff":"Same ordinary text item containing only individually issued real session, scope, preview and target IDs",
                    "independent_slots":True})
    print(pin(model.GATE))


if __name__=="__main__":
    main()
