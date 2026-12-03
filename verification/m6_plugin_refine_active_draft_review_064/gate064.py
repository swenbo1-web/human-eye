"""Check the real no-handoff Codex App and release only the two original read-only questions."""
from pathlib import Path
import json
from unittest.mock import patch

import model064 as model
import audit_app054 as wire
from gate062 import source_packets
from relay063 import exact_arguments


ROOT, need, read, put, pin, checked=model.ROOT,model.need,model.read,model.put,model.pin,model.checked
SOURCE="a90be6dda7b9d40fa5ff6aedca70b62b51e96c2c2ffe5b129f9efb18ca4d1d65"
COMMIT="9d4f62e0250a81d656786c0ff23fe1e20be3b521"


def prove(leaf,state):
    result=read(leaf/"RESULT.json")
    need(model.okay(result,True) and not result["outside_context_injected"],"Live App reader preflight failed")
    wire_folder=leaf/"app_protocol"
    sent,incoming,answers=wire.pairs(wire_folder)
    clocks=[row for _,row in wire.wire(wire_folder/"RX_TIMES.jsonl")]
    need(len(clocks)==len(incoming) and all((clock["offset"],clock["bytes"])==(mark["offset"],mark["bytes"])
         for clock,(mark,_) in zip(clocks,incoming,strict=True)), "App frames do not match actual wall clock rows")
    operations=[frame["method"] for _,frame in sent if "method" in frame]
    need(not any(method.startswith("turn/") or "inject" in method for method in operations),"No-model App introduced user/model context")
    _,start=wire.one(sent,"thread/start")
    actual=answers[start["id"]][1]["result"]
    need(not set(start["params"]) & {"developerInstructions","baseInstructions","personality"} and
         actual["thread"]["ephemeral"] and not actual["thread"]["turns"] and not actual["instructionSources"],"Reader inherited extra instructions or turns")
    ledger=read(leaf/"PHASE_AND_BUDGET.json")
    rejects=ledger["model"]["unbound_or_duplicate_relay_requests"]
    expected=[None,"bind","preview","measure_sparse","revert"] if state=="live" else [None,"bind","preview","revert","measure_sparse"]
    owner_actions=ledger["operator"]
    need(ledger["model_request_count"]==0 and len(rejects)==1 and rejects[0]["reason"]=="unbound_execution"
         and rejects[0]["wire_sent_ns"] is None and [row["arguments"].get("op") for row in owner_actions]==expected,
         "Operator/reader phase census does not account for actual zero-model read and write refusal")
    production=[source_packets(path.parent,SOURCE,rejects[0]) for path in (leaf/"service_wire").glob("*/IN.jsonl")]
    catalog=[row["catalog"] for row in production if row["catalog"] is not None]
    need(catalog and all(row==catalog[0] for row in catalog),"Actual source tools/list was inconsistent")
    table=read(leaf/"VISIBLE_CATALOG.json")[model.SERVER]
    extras=wire.compare_catalog(table,catalog[0])
    thread=actual["thread"]["id"]
    links=[]
    lookup={(row["tool"],exact_arguments(row["arguments"])) for row in owner_actions}
    with patch.object(wire,"read_only",lambda frame:(frame["name"],exact_arguments(frame["arguments"])) in lookup):
        for action in result["calls"]:
            packet=read(checked(action))
            if model.ARCHIVE.body(packet["reply"]).get("reason")=="r1_unbound_execution":
                continue
            links.append(wire.prove_call(packet,sent,answers,{r["offset"]:r for r in clocks},production,thread,{"requests":ledger["all"]}))
    need(len(links)==5 and len({r["provider_process"]["wrapper"] for r in links})==1,"Actual reader did not use the same staged provider")
    current=read(leaf/"READER_MEASURE_CURRENT.json")
    session=table[model.TOOL]["inputSchema"]["properties"]["session_id"]["const"]
    need(current["actor"]=="reader" and current["arguments"]=={"op":"measure_sparse","measurement_detail":"points",
         "session_id":session,"preview_ref":"current"} and
         current["body"]["current_draft_review"]["status"]==("active" if state=="live" else "none") and
         current["body"]["read_cost"]["native_geometry_reads"]==1 and all(current["body"]["read_cost"][key]==0
         for key in ("full_scene_captures","solver_calls","renders")),
         "Real current request or native cost differs from the ordinary supported shorthand")
    return {"status":"pass","zero_turns":0,"catalog_proof":extras,"raw_pins":{name:pin(leaf/name) for name in (
           "RESULT.json","EMPTY_READER_HISTORY.json","READER_MEASURE_CURRENT.json","PHASE_AND_BUDGET.json","OWNER_EXIT.json")},
           "zero_seed_transport":{name:pin(wire_folder/name) for name in ("TX.jsonl","RX.jsonl","RX_TIMES.jsonl")},
           "ordinary_provider_matches":links,"ordinary_denied_preview":rejects[0],
           "actual_reader_state":current["body"]["current_draft_review"]["status"]}


def main():
    app=ROOT/"preflight/b_app_001"
    exact={slot:prove(app/slot,state) for slot,state in model.ORDER.items()}
    artifacts={name:ROOT/path for name,path in {
        "rubric":"audit/FROZEN_064_RUBRIC.json","frozen_old_gap":"audit/OLD_ORDINARY_GAP_001.json",
        "independent_native_full":"audit/NEW_ORDINARY_FULL_001.json","a_app_initial_unsupported_metadata":"preflight/a_app_001/s01/RESULT.json",
        "a_ordinary_live":"ordinary/a_live_001/RESULT.json","a_ordinary_reverted":"ordinary/a_reverted_001/RESULT.json",
        "b_ordinary_half":"ordinary/b_light_001/RESULT.json","b_ordinary_full":"ordinary/b_moderate_001/RESULT.json",
        "b_ordinary_reverted":"ordinary/b_reverted_001/RESULT.json","b_ordinary_external":"ordinary/b_external_001/RESULT.json",
        "b_ordinary_multi_target":"ordinary/b_ambiguous_001/RESULT.json",
        "candidate":"candidate_B/PRODUCT.json","app_pair":"preflight/b_app_001/RESULT.json",
        "independent_app_active":"audit/APP_B_S01_001.json","independent_app_reverted":"audit/APP_B_S02_001.json"}.items()}
    source=read(artifacts["candidate"])
    need(source["commit"]==COMMIT and source["product"]["identity"]["source_sha256"]==SOURCE and
         model.PROMPT in json.dumps(read(artifacts["rubric"]),ensure_ascii=False) and
         read(artifacts["independent_native_full"])["status"]=="candidate_same_draft_and_safe_controls" and
         all(read(artifacts[key])["status"]=="pass" and read(artifacts[key])["models"]==0
             for key in ("independent_app_active","independent_app_reverted")),
         "Exact unhinted prompt, tested source or true independent ordinary control changed")
    artifacts.update(controller=Path(model.__file__),normal_probe=Path(model.run.__file__),relay=Path(model.relay.__file__))
    put(model.GATE,{"status":"pass","candidate":COMMIT,"source_sha":SOURCE,"prompt":model.PROMPT,"order":model.ORDER,
                    "app":{slot:body["raw_pins"]["RESULT.json"] for slot,body in exact.items()},
                    "pins":{key:pin(path) for key,path in artifacts.items()},"raw_app_verification":exact,
                    "additional_actor_refs_or_instructions":False,"actual_model_turns_before_gate":0})
    print(pin(model.GATE),flush=True)


if __name__=="__main__":
    main()
