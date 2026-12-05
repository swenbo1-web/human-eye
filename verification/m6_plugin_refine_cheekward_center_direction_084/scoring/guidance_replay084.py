"""Authenticate the three actual 083 wrong requests and A/B ordinary continuation receipts."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image

from ordinary084 import raw_engineering_calls
from section084 import ROOT,pin,read,save,wire


def state(cases,tag):
    found=[row for row in cases if row["tag"]==tag]
    if len(found)!=1:
        raise ValueError(f"Expected one actual ordinary request for {tag}")
    return found[0]


def pictures(leaf,row):
    gallery=wire.gallery("artec")
    rendered=[]
    id_=row["rpc_id"]
    for _,packet,raw in wire.lines(leaf / "stdio/RX.jsonl"):
        if packet.get("id")!=id_:
            continue
        if sha256(raw).hexdigest()!=row["wire"]["rx_sha256"]:
            raise ValueError("Inconsistent ordinary wire on the offered read")
        for item in packet["result"]["content"]:
            if item.get("type")!="image":
                continue
            data=b64decode(item["data"],validate=True)
            digest=sha256(data).hexdigest()
            original=[gallery[ref] for ref in row["request"]["image_refs"] if gallery[ref]["sha256"]==digest]
            if len(original)!=1 or wire.checked(original[0]).read_bytes()!=data:
                raise ValueError("New continuation delivered an image that is not one of the exact requested originals")
            with Image.open(BytesIO(data)) as png:
                png.load()
                if png.format!="PNG" or list(png.size)!=original[0]["size"]:
                    raise ValueError("The original PNG size or format differs from the ordinary picture")
            rendered.append({"image_ref":original[0]["image_ref"],"sha256":digest,"bytes":len(data),"size":original[0]["size"]})
    return rendered


def normalized_target(target):
    if "image_ref" in target:
        return target
    gallery=wire.gallery("artec")
    references=[ref for ref,row in gallery.items()
                if row["source"]==target["source"] and row["role"]==target["view"]]
    if len(references)!=1:
        raise ValueError("The original 083 selection did not uniquely name a registered original")
    return {key:value for key,value in target.items() if key not in ("source","view")} | {"image_ref":references[0]}


def compare(a,b):
    source=read(b / "ORDINARY_GUIDANCE_REPLAY.json")
    wire_path=wire.checked(source["original_source"])
    historic=[row for _,row,_ in wire.lines(wire_path)]
    rows_a,rows_b=raw_engineering_calls(a),raw_engineering_calls(b)
    mistakes=[]
    for index in source["zero_based_frames"]:
        claim=historic[index]["params"]["arguments"]
        old=state(rows_a,f"REAL_083_OBSERVATION_ERROR_{index}")
        new=state(rows_b,f"REAL_083_OBSERVATION_ERROR_{index}")
        if not (old["request"]==new["request"]==claim and old["error"] and new["error"] and
                new["body"].get("writes")==0 and new["body"].get("geometry_edit_authorized") is False and
                new["body"].get("caller_selected_current")==normalized_target(claim["target"])):
            raise ValueError(f"084 A/B no longer replay the same original selected target safely: {index}")
        mistakes.append({"source_line_index_zero_based":index,"original_083_request":claim,"A":old,"B":new})
    before_a,before_b=(state(items,"REAL_EXACT_COMPARE_BEFORE_ORIGINALS") for items in (rows_a,rows_b))
    offered_b=before_b["body"]["next_actions"]
    delivered=state(rows_b,"READ_EXACT_MISSING_ORIGINALS_FROM_OWN_ACTION")
    reopened=state(rows_b,"CORRECTED_FIXED_FAR")
    prepared=state(rows_b,"ACTUAL_SIGNED_CENTER_PREPARATION")
    levels=reopened["body"]["next_actions"]["prepare_with_confirmed_strength"]
    matched=[value for value in levels if value["arguments"]==prepared["request"]]
    if not (before_a["error"] and before_b["error"] and before_a["request"]==before_b["request"] and
            offered_b["read_missing_originals"]["arguments"]==delivered["request"] and
            offered_b["retry_after_originals"]["arguments"]==reopened["request"] and
            len(matched)==1 and prepared["body"]["status"]=="prepared" and reopened["body"]["writes"]==0):
        raise ValueError("The actual B action sequence did not follow its own valid ordinary continuation")
    originals=pictures(b,delivered)
    if len(originals)!=2 or [item["sha256"] for item in originals]!=source["both_exact_originals_delivered"]:
        raise ValueError("The two exact ordinary originals failed archival join")
    return {"actual_083_source":pin(wire_path),"all_three_continuation_requests":mistakes,
            "paired_missing_original_rejections":{"A":before_a,"B":before_b},"actual_B_originals_request":delivered,
            "two_exact_reopened_originals":originals,"actual_B_retry":reopened,"matching_actual_B_prepared_request":prepared}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    save(args.out,compare(ROOT/"engineering/c01/A_replay",ROOT/"engineering/b04/B_save"))
