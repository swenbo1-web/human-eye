"""Bind exact real App, provider and scope receipts before the four frozen prompts."""
from pathlib import Path
import argparse
from unittest.mock import patch

import model062 as model
import relay062
import audit_app054 as wire


ROOT, need, read, pin, put, checked = model.ROOT, model.need, model.read, model.pin, model.put, model.checked
LOCKED = "26d6e40a1f137a97cce7e219420fba1b9787201a"
SOURCE = "02e97901dd06ac9d20a7180014da21b0217fac6aa622742cdfe4adfac17d7489"


def source_packets(folder, expected_sha, denial):
    incoming, _, outgoing=wire.pairs(folder,"OUT.jsonl","IN.jsonl")
    _, init=wire.one(incoming,"initialize")
    identity=outgoing[init["id"]][1]["result"]["_meta"]["human_eye"]
    need(identity["production_mode"] and identity["identity_check"]["compatible"] and identity["source_sha256"]==expected_sha,
         "Actual downstream service source changed")
    offers=[outgoing[req["id"]][1]["result"]["tools"] for _,req in incoming if req.get("method")=="tools/list"]
    catalog={item["name"]:item for item in offers[0]} if offers else None
    if offers:
        need(all(len(listing)==len(catalog) and {item["name"]:item for item in listing}==catalog for listing in offers),
             "Actual tools/list disagrees")
    spawn=read(folder/"SPAWN.json")
    business, denied = [], []
    for mark, call in incoming:
        if call.get("method")!="tools/call":
            continue
        if call["id"] not in outgoing:
            need(mark["sha256"]==denial["sha256"] and spawn["wrapper"]==denial["wrapper_pid"]
                 and call["params"]["arguments"]["op"]=="preview", "An unaccounted provider call has no response")
            denied.append(mark)
        else:
            business.append((mark,call,outgoing[call["id"]]))
    return {"folder":folder,"catalog":catalog,"business":business,"spawn":spawn,"denied_pre_provider":denied}


def prove(leaf):
    record=read(leaf/"RESULT.json")
    need(model.safe(record) and record["status"]=="preflight_transport_read" and record["observed_turn_submissions"]==0,
         "Real App preflight did not close unchanged with zero model")
    serial=leaf/"app_protocol"
    sent, received, responses=wire.pairs(serial)
    stamps=[row for _,row in wire.wire(serial/"RX_TIMES.jsonl")]
    need(len(stamps)==len(received) and all((clock["offset"],clock["bytes"])==(area["offset"],area["bytes"])
         for clock,(area,_) in zip(stamps,received,strict=True)), "Raw receive times do not match")
    times={row["offset"]:row for row in stamps}
    thread=record["opened"]["thread_id"]
    binding=read(leaf/"LAUNCH_BINDING.json")
    product=binding["ordinary"]
    expected=SOURCE if record["arm"]=="B" else model.run.intake.SOURCE_SHA
    run=read(leaf/"BUDGET.json")
    denial=run["requests"][-1]
    source_rows=[source_packets(path.parent,expected,denial) for path in sorted((leaf/"service_wire").glob("*/IN.jsonl"))]
    need(sum(len(row["denied_pre_provider"]) for row in source_rows)==1, "Actual relay deny missing from original frame input")
    offered=[s["catalog"] for s in source_rows if s["catalog"] is not None]
    schema=read(leaf/"VISIBLE_CATALOG.json")[model.SERVER]
    need(offered and all(tool_catalog==offered[0] for tool_catalog in offered),"Ordinary process disagrees on real tool catalog")
    extras=wire.compare_catalog(schema,offered[0])
    closure=record["app_close"]
    need(closure["exit_code"]==0 and closure["readers_joined"] and not closure["forced"] and not closure["pids"],
         "Actual App did not close cleanly")
    need(run["admitted"]==run["forwarded"]==run["returned"]==3 and len(run["requests"])==len(record["calls"])==4
         and run["requests"][-1]["reason"]=="readonly_policy" and run["requests"][-1]["wire_sent_ns"] is None,
         "Actual side test preview escaped read-only admission")
    proofs=[]
    with patch.object(wire,"read_only",relay062.readable):
        for item in record["calls"][:3]:
            raw=read(checked(item))
            proofs.append(wire.prove_call(raw,sent,responses,times,source_rows,thread,run))
    r=record["actual_app_measurement"]["body"]
    need(r.get("wrote_shape_key") is False and r["preview_ref"] is None,"Actual App measured from altered endpoint")
    return {"thread":thread,"exact_catalog":extras,"actual_readback":proofs,"denied_preview_ledger":run["requests"][-1],
            "output_status":r["status"],"candidate_decision":r.get("prestroke_check",{}).get("decision"),
            "product":product,"native_unchanged":record["native_unchanged"],"raw":pin(leaf/"RESULT.json")}


def main(directory):
    controls={slot:prove(directory/slot) for slot in model.SLOTS}
    need([controls[k]["candidate_decision"] for k in model.SLOTS]==[None,"unsupported_by_original_stroke",
         "original_native_forecast_calculable",None],"Real App decision did not preserve the fixed contrast")
    numeric=ROOT/"geometry/ACTUAL_NUMERIC_001.json"
    rubric=ROOT/"audit/FROZEN_062_RUBRIC.json"
    package=ROOT/"candidate_B/PRODUCT.json"
    source=read(package)
    need(source["commit"]==LOCKED and source["product"]["identity"]["source_sha256"]==SOURCE
         and all(c["product"]==source["product"] for c in controls.values() if c["candidate_decision"]),
         "App candidate doesn't match the exact frozen source bytes")
    need(read(numeric)["status"]=="pass" and model.PROMPT in str(read(rubric)), "Independent geometry or prompt freeze not ready")
    old_reject=ROOT/"ordinary/b_reject_001/A/RESULT.json"
    good_reject=ROOT/"ordinary/b_reject_002/RESULT.json"
    need(read(old_reject)["status"]=="fail" and read(good_reject)["status"]=="pass","Reject attempt history changed")
    r1=ROOT.with_name("M6-PLUGIN-REFINE-READONLY-MODEL-REVIEW-054-R1")/"counter/GATE.json"
    metering=read(r1)
    need(metering["status"]=="pass" and checked(metering["counter"])==Path(model.counter.__file__).resolve(),
         "Unqualified actual App attempt meter")
    pins={key:pin(path) for key,path in {
        "native_independent":numeric,"rubric":rubric,"source_product":package,"original_failed_reject":old_reject,
        "recovered_reject":good_reject,"controller":Path(model.__file__),"bridge":Path(relay062.__file__),
        "original_counter_gate":r1,"direct_driver":Path(model.run.__file__),"zero_model_preflight":directory/"RESULT.json"}.items()}
    put(model.PROOF,{"status":"pass","models":0,"model_slots":list(model.SLOTS),"prompt":model.PROMPT,
                     "candidate_commit":LOCKED,"app_controls":{slot:c["raw"] for slot,c in controls.items()},
                     "same_scope_provider_wire":controls,"pins":pins,"user_model_write_authority":False,
                     "attempt_cap":model.CAP,"deadline_ns":model.WINDOW_NS})
    print(pin(model.PROOF),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("preflight",type=Path)
    args=cli.parse_args()
    main(args.preflight)
