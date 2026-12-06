"""Verify both frozen 086 decisions directly against ordinary and model-input frames."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_refine_reviewed_draft_decision_086/scoring"))
from replay085_086 import ROOT as PRIOR_ROOT,RUNS,wire_call,four_roles
from audit_app086 import model_decision_exact_receipts
from section084 import pin,read,save


CONTRACT="d9d92eedae18386783ba46dd25f86fdd03ff695d"
ROOT=RUNS/"M6-PLUGIN-REFINE-DECISION-ARGUMENT-RECOVERY-087"
OLD=PRIOR_ROOT/"consumer/formal_001"


def book():
    revision=f"{CONTRACT}:verification/m6_decision_argument_recovery_087/CASEBOOK.json"
    raw=subprocess.check_output(["git","show",revision],cwd=HERE)
    return json.loads(raw),{"git":revision,"sha256":sha256(raw).hexdigest(),"bytes":len(raw)}


def recorded(leaf,signed):
    request,body,blocks,pins=wire_call(leaf,{**signed,"id":signed["rpc_id"]})
    return {"arguments":request,"body":body,"blocks":blocks,"wire":pins}


def timeline(leaf):
    path=leaf/"BUDGET.sqlite"
    with sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True) as conn:
        conn.row_factory=sqlite3.Row
        rows=[dict(row) for row in conn.execute("select requests.*,attempts_r1.execution_id from requests left join attempts_r1 on requests.sequence=attempts_r1.relay_sequence")]
        child=[dict(row) for row in conn.execute("select * from m4_business_083")]
        gate=dict(conn.execute("select * from gate").fetchone())
    return rows,child,gate


def actual_photo_menu(leaf,ledger,photo,expected,gate):
    want=photo["body"]["reviewed_draft"]["choices"]["retain_and_verify"]["arguments"]
    required=expected["required_originals"]
    actual=four_roles(photo["body"],photo["blocks"],photo["arguments"])
    if {r:v["hash"] for r,v in actual["four_roles"].items()}!=required:
        raise ValueError("The frozen picture digest does not match the original production response")
    route=leaf/"app_protocol/RX.jsonl"
    times={r["offset"]:r["at_ns"] for line in route.with_name("RX_TIMES.jsonl").open("rb") if (r:=json.loads(line))}
    with route.open("rb") as stream:
        while True:
            offset=stream.tell()
            raw=stream.readline()
            if not raw:
                break
            at=times[offset]
            if at<ledger["wire_returned_ns"]:
                continue
            event=json.loads(raw)
            if event.get("method")!="rawResponseItem/completed":
                continue
            envelope=event["params"]
            tool=envelope["item"]
            if tool.get("type")!="custom_tool_call_output" or not isinstance(blocks:=tool.get("output"),list):
                continue
            text="".join(row["text"] for row in blocks if row.get("type")=="input_text")
            if want["decision_ref"] not in text or "retain_and_verify" not in text:
                continue
            photos=[sha256(b64decode(row["image_url"].split(",",1)[1],validate=True)).hexdigest() for row in blocks if row.get("type")=="input_image"]
            if photos!=actual["all_kept_png_digests_in_real_wire_order"]:
                continue
            return {"offset":offset,"raw_sha256":sha256(raw).hexdigest(),"turn_id":envelope["turnId"],
                    "at_ns_relative_to_gate":at-gate["begin_ns"],"role_pins":required,"accepted_choice_in_same_model_input":True}
    raise ValueError("The original four images and accepted instructions did not jointly reach the actual model")


def historical(leaf,fixed):
    normal={key:recorded(leaf,value) for key,value in fixed["wires"].items()}
    catalog=leaf/"APP_CATALOG.json"
    tool=next(row["tools"]["human_eye_local_refine"] for row in read(catalog)["data"] if "human_eye_local_refine" in row.get("tools",{}))
    visible=read(leaf/"VISIBLE_CATALOG.json")["human_eye"]["human_eye_local_refine"]
    hashes=pin(catalog)
    if (hashes["sha256"]!=fixed["app_catalog_sha256"] or tool["inputSchema"]!=visible["inputSchema"] or tool["description"]!=visible["description"] or
        tool["inputSchema"]["properties"]["delivery"]!=fixed["catalog_field"]):
        raise ValueError("Ordinary App's real schema disagrees with the actual 086 error context")
    old=normal["rejected"]
    good=normal["accepted"]
    offered=normal["view"]["body"]["reviewed_draft"]["choices"]["retain_and_verify"]["arguments"]
    if not (old["arguments"]==fixed["error_request"]=={**offered,"delivery":"save_copy_and_reopen"} and offered==good["arguments"]==fixed["issued_correct_request"] and
            old["body"]==fixed["error_reply"] and old["body"]["executed"] is False and not old["body"].get("next_actions") and good["body"]["status"]=="verified"):
        raise ValueError("The previously observed decision error is not explained by exactly one extra field")
    outer,child,gate=timeline(leaf)
    mapping={key:next(row for row in outer if row["wrapper_pid"]==meta["wrapper_pid"] and row["request_id"]==meta["rpc_id"]) for key,meta in fixed["wires"].items()}
    actual=[{"operation":"decide_preview","execution_id":mapping[key]["execution_id"],"wire_returned_ns":mapping[key]["wire_returned_ns"],"body":normal[key]["body"]}
            for key in ("rejected","accepted")]
    received=model_decision_exact_receipts(leaf,actual,gate["begin_ns"])
    rejected=received[mapping["rejected"]["execution_id"]]
    accepted=received[mapping["accepted"]["execution_id"]]
    photos=actual_photo_menu(leaf,mapping["view"],normal["view"],fixed,gate)
    corrected=mapping["accepted"]["wire_sent_ns"]-gate["begin_ns"]
    next_delay=mapping["accepted"]["wire_sent_ns"]-gate["begin_ns"]-rejected["at_ns_from_gate_start"]
    counts=sum(mapping["rejected"]["sequence"]<row["sequence"]<mapping["accepted"]["sequence"] and row["admitted"]==1 for row in outer)
    counts+=sum(mapping["rejected"]["wire_returned_ns"]<row["checked_ns"]<mapping["accepted"]["wire_sent_ns"] and row["admitted"]==1 for row in child)
    facts={"four_pictures_and_menu_in_model":photos["at_ns_relative_to_gate"],"error_in_model":rejected["at_ns_from_gate_start"],
           "next_valid_request":corrected,"error_input_to_next_request":next_delay,"verified_receipt_in_model":accepted["at_ns_from_gate_start"],
           "left_after_verified_receipt":gate["deadline_ns"]-gate["begin_ns"]-accepted["at_ns_from_gate_start"],
           "error_native_service_roundtrip":mapping["rejected"]["wire_returned_ns"]-mapping["rejected"]["wire_sent_ns"]}
    if counts!=0 or {key:round(value/1e9,6) for key,value in facts.items()}!=fixed["time_s"]:
        raise ValueError("The original timestamps or intervening business evidence changed")
    for row in normal.values():
        row.pop("blocks")
    return {"actual_wires":normal,"actual_app_catalog":hashes,"exact_menu_photo_model_input":photos,"exact_error_model_input":rejected,
            "exact_verified_model_input":accepted,"observed_timeline_ns":facts,"intervening_real_calls":counts,"explicit_malformed_shape_only_difference":"delivery"}


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    out=p.parse_args().out
    if not out.resolve().is_relative_to(ROOT.resolve()):
        p.error("Recovered evidence stays inside the isolated 087 run")
    fixed,sha=book()
    report={name:historical(OLD/name,fixture) for name,fixture in fixed["historical_requests_engineering_only"].items()}
    w=recorded(OLD/"wind_B",fixed["wind_baseline"]["wire"])
    form=w["body"]["shape_evidence"]
    if w["body"]["writes"]!=0 or form["cross_draft_same_material"]!=fixed["wind_baseline"]["cross_draft_material"]:
        raise ValueError("Wind frozen actual cross-draft material boundary changed")
    out.parent.mkdir(parents=True,exist_ok=True)
    save(out,{"frozen_casebook":sha,"two_actual_history_slots":report,"actual_wind_readonly_boundary":form})
