"""Independently bind the frozen 085 looking and decision boundary to actual service and model bytes."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys


HERE=Path(__file__).resolve().parent
VERIFY=HERE.parents[1]
sys.path.insert(0,str(VERIFY/"m6_plugin_refine_observation_to_trial_085/scoring"))
from replay084_085 import RUNS,budget,decode,image_digest,model_matches,service
from section084 import pin,read,save,wire


CYCLE="M6-PLUGIN-REFINE-REVIEWED-DRAFT-DECISION-086"
ROOT=RUNS/CYCLE
PRIOR=RUNS/"M6-PLUGIN-REFINE-OBSERVATION-TO-TRIAL-085"/"consumer/formal_001"
CONTRACT="e6c37b76ab008dcb6615469baeafc397d4603f54"
ROLES=("closeup_before","closeup_preview","portrait_before","portrait_preview")


def book():
    identity=f"{CONTRACT}:verification/m6_reviewed_draft_decision_086/CASEBOOK.json"
    raw=subprocess.check_output(["git","show",identity],cwd=HERE)
    return json.loads(raw),{"git":identity,"sha256":sha256(raw).hexdigest(),"bytes":len(raw)}


def wire_call(leaf,identity):
    slot=leaf/"service_wire"/str(identity["wrapper_pid"])
    key=int(identity["id"])
    pairs=[]
    for name in ("IN","OUT"):
        path=slot/(name+".jsonl")
        item,digest=service(path,(key,))[key]
        real_line,=[line for line in path.open("rb") if json.loads(line).get("id")==key]
        if identity[f"{name.lower()}_line_sha256"] not in (digest,sha256(real_line.rstrip(b"\r\n")).hexdigest()):
            raise ValueError("Frozen ordinary request or reply changed")
        pairs.append((item,pin(path)))
    (tx,tx_pin),(rx,rx_pin)=pairs
    return tx["params"]["arguments"],decode(rx["result"]["content"]),rx["result"]["content"],{"tx":tx_pin,"rx":rx_pin,"rpc":identity}


def four_roles(body,content,request):
    states={"before":body["base_geometry_sha256"],"preview":body["evaluated_geometry_sha256"]}
    hashes={}
    ordered=[]
    for row in body["images"]:
        original=content[row["content_index"]]
        digest=image_digest(original["data"])
        if not (body["preview_ref"]==request["preview_ref"]==row["preview_ref"] and states[row["state"]]==row["evaluated_geometry_sha256"] and
                digest==row["sha256"] and len(b64decode(original["data"],validate=True))==row["bytes"] and
                original["type"]=="image" and original["mimeType"]=="image/png"):
            raise ValueError("An original ordinary image fell outside its declared camera, asset or geometry")
        ordered.append(digest)
        hashes[row["role"]]={"hash":digest,"camera":row["camera"],"bytes":row["bytes"],"actual_content_index":row["content_index"],"geometry_sha256":states[row["state"]]}
    for name in ("closeup","portrait"):
        if hashes[f"{name}_before"]["camera"]!=hashes[f"{name}_preview"]["camera"]:
            raise ValueError("Before/after photos changed camera")
    actual_links={}
    for link in body["originals_delivery"]["files"]:
        file=pin(wire.checked(link))
        if link["sha256"]!=hashes[link["role"]]["hash"] or not link["markdown_link"]:
            raise ValueError("Openable file differs from the declared ordinary picture")
        actual_links[link["role"]]=file
    return {"four_roles":{key:hashes[key] for key in ROLES},"all_kept_png_digests_in_real_wire_order":ordered,
            "actual_published_original_roles":list(actual_links),"actual_openable_files":actual_links,
            "required_missing_roles":[key for key in ROLES if key not in actual_links]}


def prior_artec(leaf,expected):
    view,body,raw,pins=wire_call(leaf,expected["picture_rpc"])
    if view["op"]!="view_preview":
        raise ValueError("Frozen 085 packet is not the actual view operation")
    images=four_roles(body,raw,view)
    ordered=images["all_kept_png_digests_in_real_wire_order"]
    if not (len(ordered)==expected["actual_picture_blocks"] and len(set(ordered))==expected["different_pngs"] and
            {key:row["hash"] for key,row in images["four_roles"].items()}==expected["requested_roles_received"] and
            images["actual_published_original_roles"]==expected["published_roles"] and images["required_missing_roles"]==["portrait_before"]):
        raise ValueError("Actual 085 model/user picture distinction changed")
    captions={"view":body}
    saved=None
    if "save_rpc" in expected:
        request,saved,_,save_pin=wire_call(leaf,expected["save_rpc"])
        if not (request["op"]=="commit" and request["preview_ref"]==view["preview_ref"] and saved["status"]=="saved" and
                saved["reopen"]=="verification_pending" and saved["saved_sha256"]==expected["model_saved_file_sha256"] and
                pin(Path(saved["path"]))["sha256"]==saved["saved_sha256"]):
            raise ValueError("Actual model save cannot be tied to the same still-unverified file and picture")
        captions["commit"]=saved
    receipts=model_matches(leaf,captions,{"view":ordered})
    ledger=budget(leaf,{name:row["at_ns"] for name,row in receipts.items()})
    photographed=ledger["timeline"]["view"]
    if round(photographed["after_window_start_ns"]/1e9,6)!=expected["in_model_s"] or photographed["remaining"]!=expected["scene_calls_remaining_at_photos"]:
        raise ValueError("Actual 085 photo arrival or remaining business count changed")
    t=ledger["gate"]
    post=[]
    for row in ledger["outer_rows"]:
        if not (receipts["view"]["at_ns"]<row["decided_ns"]<=t["deadline_ns"] and row["reason"]=="admitted"):
            continue
        source=leaf/"service_wire"/str(row["wrapper_pid"])/"IN.jsonl"
        request,_=service(source,(int(row["request_id"]),))[int(row["request_id"])]
        post.append(request["params"]["arguments"]["op"])
    results=read(leaf/"RESULT.json")
    if post!=expected["observed_model_operations_after_view"] or [item["status"] for item in results["turns"]]!=expected["formal_turn_status"]:
        raise ValueError("The historic observed action or turn status changed")
    completed={"service":pins,"preview_ref":view["preview_ref"],"observed":images,"actual_model_input_receipts":receipts,
               "actual_shared_meter_at_input":ledger["timeline"],"qualified_model_actions_after_originals":post,
               "user_turn_status":[item["status"] for item in results["turns"]]}
    if saved:
        if round(ledger["timeline"]["commit"]["after_window_start_ns"]/1e9,6)!=expected["save_receipt_in_model_s"]:
            raise ValueError("The actual file receipt did not enter the model at the frozen time")
        completed.update(actual_ordinary_save=pin(Path(saved["path"])),ordinary_cold_readback_in_this_slot=False,save_packet=save_pin)
    return completed


def main(output):
    case,case_pin=book()
    lanes={name:prior_artec(PRIOR/name,values) for name,values in case["085_artec"].items()}
    expected=case["085_wind"]
    args,value,_,pins=wire_call(PRIOR/"wind_B",expected["rpc"])
    paired={name:[value[name]["coverage"]["paired_same_material_location"],value[name]["coverage"]["attempted"]] for name in ("target","reference")}
    covered=[value[name]["section"]["covered"] for name in ("target","reference")]
    if paired!=expected["cross_version_coverage"] or covered!=expected["within_draft_stations"] or value["repair_direction"]!=expected["repair_direction"] or value["writes"]!=0:
        raise ValueError("Actual Wind result no longer separates the two known local readings from unknown transfer")
    output.parent.mkdir(parents=True,exist_ok=True)
    save(output,{"contract_casebook":case_pin,"actual_085_artec":lanes,"actual_wind":{"wire":pins,"request":args,"cross_version":paired,
          "covered_within_each":covered,"direction":value["repair_direction"],"writes":value["writes"]}})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    output=cli.parse_args().out
    if not output.resolve().is_relative_to(ROOT.resolve()):
        cli.error("New benchmark evidence belongs in 086's raw directory")
    main(output)
