"""Authenticate a saved App draft against the actual plain-service responses, then cold-open."""
from argparse import ArgumentParser
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from readback100 import execute,assess,read,pin,stamp,ROOT,save


def responses(slot):
    result=[]
    for path in (slot/"service_wire").glob("*/OUT.jsonl"):
        inputs={record["id"]:record["params"]["arguments"] for record in
                map(json.loads,(path.parent/"IN.jsonl").read_bytes().splitlines())
                if record.get("method")=="tools/call"}
        stamp=pin(path)
        with path.open("rb") as data:
            while True:
                idx=data.tell()
                raw=data.readline()
                if not raw:
                    break
                reply=json.loads(raw)
                call=inputs.get(reply.get("id"))
                items=reply.get("result",{}).get("content",[])
                if call and items and items[0]["type"]=="text":
                    try:
                        body=json.loads(items[0]["text"])
                    except json.JSONDecodeError:
                        continue
                    if isinstance(body,dict):
                        result.append({"request":call,"body":body,"rpc_id":reply["id"],
                                       "service":stamp,"actual_offset":idx})
    return result


def capture(slot):
    files=list((slot/"delivery").glob("*.blend"))
    assert len(files)==1,"Missing or ambiguous formal saved file"
    delivered=pin(files[0])
    steps=responses(slot)
    def actual(op,key,ref):
        rows=[row for row in steps if row["request"].get("op")==op and row["body"].get(key)==ref]
        assert rows,(op,key,ref)
        return rows[-1]
    commit=actual("commit","saved_sha256",delivered["sha256"])
    assert stamp({**commit["body"],"sha256":commit["body"]["saved_sha256"]})==delivered
    draft=commit["body"]["preview_ref"]
    opened=actual("preview_skin_colour","preview_ref",draft)
    selection=actual("assess_skin_appearance","assessment_ref",opened["request"]["assessment_ref"])
    before=selection["body"]
    compared=before.get("surround_reference")
    if not compared or not compared.get("views"):
        compared=None
    photos=actual("view_preview","preview_ref",draft)
    gallery=actual("assess_skin_appearance","status","appearance_gallery")
    attached={q["file"]["sha256"] for q in read(ROOT/"fixture/release_001/PUBLIC.json")["cases"]["texture"]["views"].values()}
    assert {item["sha256"] for item in gallery["body"]["originals_delivery"]["files"]}==attached
    assert commit["request"]["preview_ref"]==draft
    return {"ordinary_role":"App_formal_actual_saved_file","ordinary_result":pin(slot/"RESULT.json"),
            "case":"texture","box":selection["request"]["box"],"active_or_saved_file":delivered,
            "assessment":before,"forecast":compared,"review_photos":photos["body"]["originals_delivery"]["files"],
            "preview_ref":draft,"raw_records":[{k:v for k,v in row.items() if k!="body"}
                                              for row in (gallery,selection,opened,photos,commit)]}


if __name__=="__main__":
    cli=ArgumentParser()
    cli.add_argument("leaf")
    cli.add_argument("output")
    cli.add_argument("--score-only",action="store_true")
    args=cli.parse_args()
    slot=(ROOT/"consumer"/args.leaf).resolve(strict=True)
    folder=(ROOT/"fixture"/args.output).resolve()
    assert slot.is_relative_to(ROOT/"consumer") and folder.parent==ROOT/"fixture"
    prepared=capture(slot)
    if not args.score_only:
        execute(slot,folder,prepared)
        save(folder/"SERVICE_WITNESSES.json",prepared["raw_records"])
    assess(slot,folder,prepared)
