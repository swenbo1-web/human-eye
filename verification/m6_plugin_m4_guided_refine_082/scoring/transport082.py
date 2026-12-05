"""Bind ordinary cross-server calls, neutral user attachment, and real image blocks."""
from base64 import b64decode
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess

from PIL import Image

from nomination082 import CASEBOOK_PATH, CONTRACT, FRONT_IMAGE, HERE, ROOT, pin, prior, read, wire

app_basis = prior.app_basis


def casebook():
    blob = subprocess.check_output(["git","show",f"{CONTRACT}:{CASEBOOK_PATH}"],cwd=HERE.parents[2])
    return json.loads(blob)


def _descriptor_image(item):
    source = item.get("image_url") or item.get("url")
    if isinstance(source,dict):
        source = source.get("url")
    if not isinstance(source,str) or not (header:=re.match(r"^data:(image/[-+.\w]+);base64,",source)):
        return None
    return header.group(1),b64decode(source[header.end():],validate=True)


def raw_model_user_frame(leaf,turn_id):
    route = leaf/"app_protocol/RX.jsonl"
    marks = {row["offset"]:row["at_ns"] for _,row in app_basis.legacy.old.stream(route.with_name("RX_TIMES.jsonl"))}
    for offset,frame in app_basis.legacy.old.stream(route):
        if frame.get("method") != "rawResponseItem/completed":
            continue
        args = frame.get("params",{})
        item = args.get("item",{})
        reported = args.get("turnId") or (item.get("internal_chat_message_metadata_passthrough") or {}).get("turn_id")
        if reported == turn_id and item.get("type") == "message" and item.get("role") == "user":
            yield offset,marks[offset],item.get("content",[])


def user_attachment(leaf,case):
    frozen = casebook()
    prompt = frozen["natural_questions"][case]
    rows = [row["params"] for _,row,_ in wire.lines(leaf/"app_protocol/TX.jsonl") if row.get("method") == "turn/start"]
    evidence = {"actual_submitted_turns":len(rows),"same_thread":bool(rows) and len({row["threadId"] for row in rows})==1,
                "question_text_exact":[[element.get("text") for element in row["input"] if element.get("type")=="text"] == [question]
                                       for row,question in zip(rows,prompt)],"attachments_per_submission":[],"app_payload_origins":[]}
    for row in rows:
        evidence["attachments_per_submission"].append([element.get("type") for element in row["input"] if element.get("type")!="text"])
    if not rows or case == "wind":
        return evidence
    image = frozen["m6_first_user_image_artec_both_arms"]
    original = wire.checked(image)
    expected = original.read_bytes()
    if sha256(expected).hexdigest() != FRONT_IMAGE:
        raise ValueError("Actual neutral front file differs from frozen attachment")
    for element in rows[0]["input"]:
        kind = element.get("type")
        if kind == "localImage":
            actual = Path(element["path"]).resolve(strict=True)
            authorized = actual == original or actual.is_relative_to(leaf.resolve())
            evidence["app_payload_origins"].append({"kind":kind,"file":pin(actual),"exact_frozen_bytes":authorized and actual.read_bytes()==expected})
        elif kind in {"image","input_image"} and (descriptor:=_descriptor_image(element)) is not None:
            mime,content = descriptor
            evidence["app_payload_origins"].append({"kind":kind,"mime":mime,"sha256":sha256(content).hexdigest(),
                                                     "bytes":len(content),"exact_frozen_bytes":content==expected})
    path = leaf/"turn_1/TURN.json"
    if not path.is_file():
        return evidence
    first = read(path)
    evidence["actual_model_user_images"] = []
    for offset,received,blocks in raw_model_user_frame(leaf,first["turn_id"]):
        for part in blocks:
            if not isinstance(part,dict) or part.get("type")!="input_image" or (descriptor:=_descriptor_image(part)) is None:
                continue
            mime,content = descriptor
            with Image.open(BytesIO(content)) as opened:
                opened.load()
                size,fmt = list(opened.size),opened.format
            evidence["actual_model_user_images"].append({"at_ns_after_post":received-first["posted_ns"],"rx_offset":offset,
                "sha256":sha256(content).hexdigest(),"mime":mime,"format":fmt,"size":size,"bytes":len(content),
                "literal_png_equal":mime=="image/png" and fmt=="PNG" and content==expected})
    evidence["exact_first_image_on_both_layers"] = (len(evidence["app_payload_origins"])==1 and
        evidence["app_payload_origins"][0]["exact_frozen_bytes"] and len(evidence["actual_model_user_images"])==1 and
        evidence["actual_model_user_images"][0]["literal_png_equal"] and evidence["actual_model_user_images"][0]["size"]==image["size"])
    path = leaf / "app_protocol/RX.jsonl"
    marks = {row["offset"]:row["at_ns"] for _,row in app_basis.legacy.old.stream(path.with_name("RX_TIMES.jsonl"))}
    requests = [marks[offset]-first["posted_ns"] for offset,row in app_basis.legacy.old.stream(path)
                if row.get("method")=="item/started" and row.get("params",{}).get("turnId")==first["turn_id"] and
                   row.get("params",{}).get("item",{}).get("type")=="mcpToolCall"]
    evidence["first_model_tool_request_ns"] = min(requests,default=None)
    evidence["exact_original_present_before_any_model_tool"] = evidence["exact_first_image_on_both_layers"] and (
        not requests or evidence["actual_model_user_images"][0]["at_ns_after_post"]<=min(requests))
    return evidence


def m4_pictures(body,reply):
    pictures = []
    cards = body.get("registered_frame_pick") or []
    source_frames = body.get("frames") or []
    for index,part in enumerate(reply.get("content",[])):
        if part.get("type") != "image":
            continue
        binary = b64decode(part["data"],validate=True)
        with Image.open(BytesIO(binary)) as image:
            image.load()
            size,fmt = list(image.size),image.format
        digest = sha256(binary).hexdigest()
        candidates = [row for row in cards if type(row) is dict and row.get("native_content_block_index")==index
                      and row.get("frame",{}).get("image_sha256")==digest]
        native = candidates[0] if len(candidates)==1 else {}
        frame_ref = native.get("frame",{}).get("image_ref")
        record = next((row for row in source_frames if row.get("image_ref")==frame_ref),{})
        path = record.get("image_path")
        file=None
        if path:
            actual = Path(path).resolve(strict=True)
            if actual.is_relative_to(ROOT.resolve()):
                receipt = pin(actual)
                if receipt["sha256"] != digest or receipt["bytes"] != len(binary):
                    raise ValueError("Owned M4 frame path differs from its actual native PNG bytes")
                file = receipt
        pictures.append({"role":"native_m4_frame","source":"current","op":"m4_scene_observe","image_ref":frame_ref,
             "native_frame":native.get("frame"),"native_frame_bound":bool(native) and [native["width"],native["height"]]==size,
             "preview_ref":None,"sha256":digest,"size":size,"bytes":len(binary),"format":fmt,
             "file":file,"registered_image_refs":[frame_ref] if frame_ref else [],"content_index":index})
    return pictures


def combined_service(leaf,assets):
    ledger = leaf/"COMBINED_BUSINESS_ATTEMPTS.json"
    book = read(ledger) if ledger.is_file() else {"attempts":[]}
    attempts = {row["execution_id"]:row for row in book["attempts"]}
    rows=[]
    pictures=defaultdict(list)
    for request,body,reply in app_basis.legacy.old.native_calls(leaf):
        value = body if isinstance(body,dict) else {}
        arguments = request.get("arguments") or {}
        execution = (request.get("_meta") or {}).get("callId")
        recorded = attempts.get(execution,{})
        provider = recorded.get("provider") or {}
        namespace = provider.get("namespace") or arguments.get("namespace")
        query = arguments.get("query")
        query_mode = query.get("mode") if isinstance(query,dict) else None
        m4 = namespace == "m4" or namespace is None and query_mode in {"native_appearance","registered_frame_pick"}
        included = m4_pictures(value,reply) if m4 else wire.pictures(request,value,reply,assets)
        mode = query_mode if m4 else arguments.get("op")
        text = wire.text_block(reply)
        rows.append({"tool":request["name"],"namespace":namespace,"m4":m4,"operation":mode,"arguments":arguments,
                     "execution_id":execution,"body":value,"message":text,"status":value.get("status"),"is_error":bool(reply.get("isError")),
                     "comparison_ref":value.get("relation_ref",value.get("comparison_ref")),"preview_ref":value.get("preview_ref"),
                     "wire_returned_ns":provider.get("wire_returned_ns"),"wire_sent_ns":provider.get("wire_sent_ns"),
                     "text_utf8_bytes":len(text.encode("utf8")) if text else 0,"provider_ordinal":recorded.get("ordinal"),"images":included})
        for picture in included:
            pictures[picture["sha256"]].append({**picture,"execution_id":execution,"wire_returned_ns":provider.get("wire_returned_ns")})
    return rows,pictures,book
