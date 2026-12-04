"""Recover model-visible text and original pixels from the same recorded App turn."""
from argparse import ArgumentParser
from base64 import b64decode
from collections import defaultdict
from hashlib import sha256
import json
from os.path import commonprefix
from pathlib import Path
import re
from urllib.parse import unquote

from PIL import Image

from harness075 import TOOL, host, native_calls, need, pin, put, read, stream


def source_images(leaf, reply, envelope):
    metadata = reply.get("images",())
    blocks = [item for item in envelope.get("content",()) if item.get("type")=="image"]
    offers = {row["role"]:row for row in reply.get("originals_delivery",{}).get("files",())}
    for stated,block in zip(metadata,blocks,strict=True):
        digest = sha256(b64decode(block["data"],validate=True)).hexdigest()
        role = stated["role"]
        need(stated["sha256"]==digest,"Native read RNA returned another image than its digest")
        approved = offers.get(role)
        if approved is not None:
            file=Path(approved["path"]).resolve(strict=True)
            need(file.is_relative_to(leaf.resolve()) and pin(file)["sha256"]==digest,
                 "Published original is outside this same owned App replay or changed")
            with Image.open(file) as picture:
                picture.load()
                need(picture.size==(stated["width"],stated["height"]),"Published original changed image extent")
        yield {"role":role,"sha256":digest,"size":[stated["width"],stated["height"]],
               "file":approved["path"] if approved else None,
               "assessment_ref":reply.get("assessment_ref"),"op":reply.get("op"),
               "file_publication":approved}


def documents(record):
    yield record
    if isinstance(record,dict):
        for key, value in record.items():
            if isinstance(value,(dict,list)) and key not in {"images","originals_delivery","timing","work"}:
                yield from documents(value)
    elif isinstance(record,list):
        for value in record:
            if isinstance(value,(dict,list)):
                yield from documents(value)


def score(leaf):
    native = list(native_calls(leaf))
    originals = defaultdict(list)
    actual = []
    observation_fields = {}
    for req,body,raw in native:
        if not isinstance(body,dict):
            continue
        if body.get("images"):
            for photo in source_images(leaf,body,raw):
                originals[photo["sha256"]].append(photo)
        if req["name"]==TOOL:
            item={"operation":req["arguments"].get("op"),"result":body,"is_error":raw.get("isError")}
            actual.append(item)
            if "error" not in body:
                for value in documents(body):
                    encoded=json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"))
                    if len(encoded)>75:
                        observation_fields.setdefault(sha256(encoded.encode("utf8")).hexdigest(),[]).append(
                            {"op":item["operation"],"native_status":body.get("status"),"is_full_reply":value is body,
                             "assessment_ref":body.get("assessment_ref"),"body_fields":list(value) if isinstance(value,dict) else None})
    app=leaf/"app_protocol"
    clocks={row["offset"]:row["at_ns"] for _,row in stream(app/"RX_TIMES.jsonl")}
    media, measured, use, calls = [],[],[],[]
    for offset, frame in stream(app/"RX.jsonl"):
        params=frame.get("params") or {}
        event=frame.get("method")
        item=params.get("item") or {}
        since=clocks[offset]
        if event=="thread/tokenUsage/updated":
            use.append({"at_ns":since,"usage":params["tokenUsage"]})
        if event=="item/started" and item.get("type")=="mcpToolCall":
            calls.append({"at_ns":since,"namespace":item.get("server"),"tool":item["tool"],"arguments":item.get("arguments")})
        if event!="rawResponseItem/completed" or item.get("type") not in {"custom_tool_call_output","function_call_output"}:
            continue
        blocks=item.get("output") or item.get("content") or []
        if not isinstance(blocks,list):
            continue
        for image in host.media_parts(blocks):
            same=[entry for entry in originals[image["sha256"]] if tuple(entry["size"])==image["size"]]
            media.append({"at_ns":since,"matching_ordinary":same,**image})
        for block in blocks:
            if not isinstance(block.get("text"),str):
                continue
            try:
                value=json.loads(block["text"])
            except ValueError:
                continue
            encoded=json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"))
            digest=sha256(encoded.encode("utf8")).hexdigest()
            if digest in observation_fields:
                measured.append({"at_ns":since,"sha256":digest,"matches":observation_fields[digest]})
    final=leaf/"turn_1/FINAL.txt"
    links=[]
    if final.is_file():
        printed={unquote(x.strip()).replace("\\","/").casefold() for x in
                 re.findall(r"\[[^\]\n]+\]\(<?([^)>\r\n]+)>?\)",final.read_text(encoding="utf8"))}
        links=[photo for same in originals.values() for photo in same if photo["file"] and
               Path(photo["file"]).as_posix().casefold() in printed]
    measured_turn=read(leaf/"turn_1/TURN.json")
    begin=measured_turn["posted_ns"]
    ledger=read(leaf/"PHASE_AND_BUDGET.json")
    setup={row["sequence"] for row in ledger["operator"]}
    formal=[row for row in ledger["all"] if row["sequence"] not in setup]
    return {"exact_native_assessments":actual,"model_receipt_images":media,"model_receipt_text":measured,"model_tools":calls,
            "first_matching_visual_after_prompt_ns":next((row["at_ns"]-begin for row in media if row["matching_ordinary"]),None),
            "first_matching_numeric_after_prompt_ns":next((row["at_ns"]-begin for row in measured),None),
            "usage":use,"final":pin(final) if final.is_file() else None,"valid_user_links":links,
            "wall_ns":read(leaf/"RESULT.json")["wall_ns"],
            "turn_final_ns":measured_turn["final_ns"]-begin if measured_turn.get("final_ns") else None,
            "ordinary_calls":sum(row["wire_returned_ns"] is not None for row in formal),
            "ordinary_stage_ns":sum(row["wire_returned_ns"]-row["wire_sent_ns"] for row in formal if row["wire_returned_ns"] is not None),
            "denials":[row["reason"] for row in formal if not row["admitted"]],
            "close_receipt":pin(leaf/"OWNER_EXIT.json")}


def object_spans(text, start=0):
    """Locate each complete encoded field in a JSON object without re-encoding."""
    decode=json.JSONDecoder().raw_decode
    pos=start
    spans={}
    while text[pos]!="}":
        need(text[pos] in "{,","Refuse non-object response")
        pos+=1
        while text[pos].isspace():
            pos+=1
        key,pos=decode(text,pos)
        while text[pos].isspace() or text[pos]==":":
            pos+=1
        value,end=decode(text,pos)
        spans[key]=(pos,end,value)
        pos=end
        while text[pos].isspace():
            pos+=1
    return spans


def retained_text(leaf):
    source=[(body,raw) for req,body,raw in native_calls(leaf)
            if req["arguments"].get("op")=="assess_surface_target" and isinstance(body,dict) and body.get("status")=="assessed"]
    need(len(source)==1,"This clipped readback control requires exactly one native assessment")
    body,raw=source[0]
    complete=next(item["text"] for item in raw["content"] if item.get("type")=="text")
    app=leaf/"app_protocol"
    times={row["offset"]:row["at_ns"] for _,row in stream(app/"RX_TIMES.jsonl")}
    matches=[]
    for offset,record in stream(app/"RX.jsonl"):
        item=(record.get("params") or {}).get("item") or {}
        if record.get("method")!="rawResponseItem/completed" or item.get("type")!="custom_tool_call_output":
            continue
        for part in item.get("output") or []:
            text=part.get("text","")
            if text.startswith('{"status": "assessed"'):
                matches.append((offset,text))
    need(len(matches)==1,"Did not find the exact model receipt for the one assessment")
    offset,visible=matches[0]
    beginning=len(commonprefix((complete,visible)))
    ending=len(commonprefix((complete[::-1],visible[::-1])))
    hidden=len(complete)-beginning-ending
    middle=visible[beginning:len(visible)-ending]
    need(beginning>10000 and ending>10000 and hidden>0 and len(middle)<100 and "tokens truncated" in middle,
         "Clipped provider body has unexpected source content")
    retained=lambda span: span[1]<=beginning or span[0]>=len(complete)-ending
    top=object_spans(complete)
    checked=("assessment_ref","target_status","native_coverage","native_resolution_qualifies",
             "estimators","basis","geometry_edit_authorized","writes","originals_delivery")
    need(all(retained(top[key]) and top[key][2]==body[key] for key in checked),
         "Model did not receive the full authority, numbers and originals")
    sections=object_spans(complete,top["section_points"][0])
    axes={}
    for method,block in sections.items():
        axes[method]={}
        for name,span in object_spans(complete,block[0]).items():
            axes[method][name]={"whole_section_received":retained(span),"native_samples":len(span[2]),
                "native_states":sorted({node["status"] for node in span[2]})}
    turn=read(leaf/"turn_1/TURN.json")
    return {"ordinary_complete_chars":len(complete),"head_exact_chars":beginning,"tail_exact_chars":ending,
            "omitted_native_chars":hidden,"host_marker":middle,"exact_complete_fields":list(checked),"axes":axes,
            "actual_numeric_after_prompt_ns":times[offset]-turn["posted_ns"],
            "receipt_byte_offset":offset,"native_full_body_sha256":sha256(complete.encode("utf8")).hexdigest(),
            "actual_model_text_sha256":sha256(visible.encode("utf8")).hexdigest()}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("slot",type=Path)
    cli.add_argument("--retained-text",action="store_true")
    args=cli.parse_args()
    if args.retained_text:
        print(put(args.slot/"RETAINED_MEASUREMENTS.json",retained_text(args.slot)))
    else:
        print(put(args.slot/"INDEPENDENT_MODEL_RECEIPTS.json",score(args.slot)))
