"""Join ordinary provider replies, App receipts, actual model input and artifact disposition."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import unquote

from wire080 import ROOT, ORDER, checked, gallery, pictures, pin, read, save, text_block
from audit_app079 import actual_trials, printed_regions, regional_copy
from audit_app079 import prior as legacy


def service(leaf, assets):
    attempt_path = leaf / "COMBINED_BUSINESS_ATTEMPTS.json"
    book = read(attempt_path) if attempt_path.is_file() else {"attempts":[]}
    attempts = {row["execution_id"]:row for row in book["attempts"]}
    receipt_rows = []
    images = defaultdict(list)
    for request, payload, raw in legacy.old.native_calls(leaf):
        arguments = request.get("arguments",{})
        metadata = request.get("_meta") or {}
        execution = metadata.get("callId")
        promoted = attempts.get(execution,{})
        stamps = promoted.get("provider") or {}
        body = payload if isinstance(payload,dict) else {}
        caption = text_block(raw)
        attached = pictures(request,body,raw,assets)
        receipt_rows.append({"tool":request["name"],"operation":arguments.get("op"),"arguments":arguments,
            "execution_id":execution,"body":body,"message":caption,"status":body.get("status"),"is_error":bool(raw.get("isError")),
            "comparison_ref":body.get("relation_ref",body.get("comparison_ref")),"preview_ref":body.get("preview_ref"),
            "wire_returned_ns":stamps.get("wire_returned_ns"),"text_utf8_bytes":len(caption.encode("utf8")) if caption else 0,
            "provider_ordinal":promoted.get("ordinal"),"images":attached})
        for png in attached:
            images[png["sha256"]].append({**png,"execution_id":execution,"wire_returned_ns":stamps.get("wire_returned_ns")})
    return receipt_rows,images,book


def projection(value, body):
    try:
        return regional_copy(value,body)
    except KeyError:
        # A selected-field projection can use the 079 schema. A compact reply
        # may omit those fields, in which case exact JSON matching still applies.
        return None


def recognized_body(text, calls, timestamp):
    known = [row for row in calls if row["execution_id"] and row["message"] and row["wire_returned_ns"] is not None
             and row["wire_returned_ns"] <= timestamp]
    matches = [(row,mode) for row in known if (mode:=legacy.earlier.same_body(text,row["message"]))]
    if matches:
        yield matches,text,[0,len(text)]
        return
    for begin,end,block in printed_regions(text):
        matches = [(row,mode) for row in known if row["status"] == "regional_reference_compared"
                   and (mode:=projection(block,row["body"]))]
        if matches:
            yield matches,text[begin:end],[begin,end]


def media(blocks):
    # The raw model channel normalizes to input_image. An App item receipt can
    # instead contain the MCP type/image/data block. Normalize for hash joins.
    if not isinstance(blocks,list):
        return ()
    converted = [dict(type="input_image",image_url=f"data:{part.get('mimeType','image/png')};base64,{part['data']}")
                 if isinstance(part,dict) and part.get("type") == "image" and part.get("data") else part
                 for part in blocks]
    return legacy.old.host.media_parts(converted)


def client_trace(leaf,calls,pngs,turns):
    path = leaf / "app_protocol/RX.jsonl"
    events = {"model_images":[],"app_images":[],"model_text":[],"app_text":[],"execution_starts":{},"usage":[],
              "app_rejections":[],"rejections_reaching_model":[]}
    if not path.is_file() or not turns:
        return events
    marks = {row["offset"]:row["at_ns"] for _,row in legacy.old.stream(path.with_name("RX_TIMES.jsonl"))}
    first = turns[0][1]["posted_ns"]
    ids = {row["turn_id"]:number for number,row in turns if row.get("turn_id")}
    seen = set()
    known_ids = {call["execution_id"] for call in calls}

    def question(turn_id,timestamp):
        if turn_id in ids:
            return ids[turn_id]
        return next((number for number,item in turns if item.get("posted_ns") is not None
                     and item["posted_ns"] <= timestamp <= (item.get("turn_terminal_ns") or timestamp)),None)

    for offset, frame in legacy.old.stream(path):
        raw = frame.get("params") or {}
        item = raw.get("item") or {}
        kind = frame.get("method")
        now = marks[offset]
        reported = raw.get("turnId") or (item.get("internal_chat_message_metadata_passthrough") or {}).get("turn_id")
        turn = question(reported,now)
        details = {"at_ns":now-first,"absolute_ns":now,"rx_offset":offset,"question":turn,"app_turn_id":reported}
        if kind == "thread/tokenUsage/updated":
            events["usage"].append({**details,"usage":raw.get("tokenUsage")})
        if kind == "item/started" and item.get("type") == "mcpToolCall":
            events["execution_starts"][item["id"]] = {**details,"tool":item.get("tool"),"arguments":item.get("arguments")}
        actual_model = kind == "rawResponseItem/completed" and item.get("type") in {"custom_tool_call_output","function_call_output"}
        app = kind == "item/completed" and item.get("type") == "mcpToolCall"
        if actual_model:
            blocks = item.get("output")
        elif app:
            blocks = (item.get("result") or {}).get("content")
        else:
            continue
        if not isinstance(blocks,list):
            continue
        channel = "model" if actual_model else "app"
        for image in media(blocks):
            matches = [known for known in pngs.get(image["sha256"],()) if tuple(image["size"]) == tuple(known["size"])
                       and (known["wire_returned_ns"] is None or known["wire_returned_ns"] <= now)
                       and (not app or known["execution_id"] == item["id"])]
            events[channel+"_images"].append({**details,**image,"match":matches})
        for block in blocks:
            if not isinstance(block,dict) or not isinstance((text:=block.get("text")),str):
                continue
            if app and item["id"] not in known_ids and item.get("status") == "failed":
                events["app_rejections"].append({**details,"execution_id":item["id"],"text":text})
            if actual_model:
                rejected = [entry["execution_id"] for entry in events["app_rejections"] if entry["text"] == text and entry["text"]]
                if rejected:
                    events["rejections_reaching_model"].append({**details,"candidate_execution_ids":rejected,"text":text})
            candidates = calls if actual_model else [row for row in calls if row["execution_id"] == item["id"]]
            for matches,piece,limit in recognized_body(text,candidates,now):
                fresh = [match for match in matches if match[0]["execution_id"] not in seen] if actual_model else []
                returned, mode = max(fresh or matches,key=lambda row:row[0]["wire_returned_ns"])
                identity = returned["execution_id"]
                if actual_model:
                    seen.add(identity)
                encoded = piece.encode("utf8")
                events[channel+"_text"].append({**details,"execution_id":identity,"kind":mode,"text_slice":limit,
                    "text_sha256":sha256(encoded).hexdigest(),"text_bytes":len(encoded),"text":piece,
                    "candidate_execution_ids":[candidate["execution_id"] for candidate,_ in matches],
                    "operation":returned["operation"],"status":returned["status"]})
    return events


def counts(book,calls,events,turns):
    service_by_id = {row["execution_id"]:row for row in calls}
    setup = set()
    scopes = set()
    rows = []
    cumulative = 0
    for number,item in turns:
        lines = [entry for entry in book["attempts"] if
                 events["execution_starts"].get(entry["execution_id"],{}).get("question") == number]
        counts = Counter()
        for attempt in lines:
            provider = attempt.get("provider") or {}
            counts[provider.get("reason") or "not_forwarded_at_provider"] += 1
            counts["forwarded"] += provider.get("wire_sent_ns") is not None
            counts["returned"] += provider.get("wire_returned_ns") is not None
            native = service_by_id.get(attempt["execution_id"])
            if not native:
                continue
            counts["actual_product_error"] += native["is_error"]
            fingerprint = json.dumps((native["tool"],native["arguments"]),ensure_ascii=False,sort_keys=True)
            counts["repeated_exact_tool_and_arguments"] += fingerprint in setup
            bound = native["body"].get("selection_context") or {}
            scoped = (fingerprint, bound.get("bound_scope_ref"), native["comparison_ref"])
            counts["repeated_with_same_reported_scope_and_reference"] += scoped in scopes
            setup.add(fingerprint)
            scopes.add(scoped)
        cumulative += counts["forwarded"]
        usage = [row for row in events["usage"] if row["question"] == number]
        rows.append({"number":number,"turn":item["turn_id"],"posted_ns":item.get("posted_ns"),
                     "terminal_ns":item.get("turn_terminal_ns"),"status":item["status"],"attempts":len(lines),
                     "ordinal":[row["ordinal"] for row in lines],"separate_counts":dict(counts),"used_cumulative":cumulative,
                     "remaining":book.get("registered_cap",18)-cumulative,"last_usage":usage[-1] if usage else None})
    return rows


def final_links(leaf,known,result):
    media = {Path(row["file"]["path"]).resolve().as_posix().casefold(): row["file"]
             for matches in known.values() for row in matches if row["file"]}
    if result.get("model_saved"):
        model = result["model_saved"]
        media[Path(model["path"]).resolve().as_posix().casefold()] = model
    links = {}
    for number in (1,2):
        answer = leaf / f"turn_{number}/FINAL.txt"
        if answer.is_file():
            links[number] = [{"literal":match.group(0),"resolved_wire_source":media.get(unquote(match.group(1)).replace("\\","/").casefold())}
                             for match in re.finditer(r"\[[^\]\n]+\]\(<?([^)\r\n>]+)>?\)",answer.read_text(encoding="utf8"))]
    return links


def scope_for_cold_draft(calls):
    saved_refs = {call["preview_ref"] for call in calls if call["operation"] == "commit" and call["status"] == "saved"}
    tried = [call for call in calls if call["operation"] == "preview" and call["status"] == "previewed"]
    selected = next((trial for trial in tried if trial["preview_ref"] in saved_refs),tried[0] if tried else None)
    if selected is None:
        return calls
    scope = selected["arguments"].get("scope_ref")
    if not scope:
        raise ValueError("Actual preview does not name its bound repair scope")
    scoped = [call for call in calls if call["operation"] != "bind" or call["body"].get("scope_ref") == scope]
    if not any(call["operation"] == "bind" and call["status"] == "bound" for call in scoped):
        raise ValueError("Could not bind the actual preview to the original native evidence used for the edit")
    return scoped


def inspect(leaf, plan, cold):
    result = read(leaf / "RESULT.json")
    calls, images, book = service(leaf,gallery(result["case"]))
    turns = legacy.turns(leaf)
    events = client_trace(leaf,calls,images,turns)
    evidence = defaultdict(list)
    for entry in events["model_text"]:
        evidence[entry["execution_id"]].append(entry)
    model = {"image_blocks":events["model_images"]}
    model_preview_blocks = sum(any(match["preview_ref"] for match in frame["match"]) for frame in events["model_images"])
    references = {ref for rows in images.values() for block in rows for ref in block["registered_image_refs"]}
    input_contains = {ref:min((image["at_ns"] for image in events["model_images"]
                     if any(ref in match["registered_image_refs"] for match in image["match"])),default=None) for ref in references}
    regional = []
    for call in calls:
        if call["status"] == "regional_reference_compared":
            source = events["execution_starts"].get(call["execution_id"],{})
            ordinary = call["body"]
            regional.append({"execution_id":call["execution_id"],"ordinal":call["provider_ordinal"],"question":source.get("question"),
                             "original_image_model_arrivals":{row["image_ref"]:input_contains.get(row["image_ref"])
                                  for row in ordinary.get("originals",[])}, "actual_args":call["arguments"],
                             "ordinary_reply":ordinary,"actual_model_receipts":evidence[call["execution_id"]]})
    score = None
    if cold and result["case"] == "artec" and result.get("count_actual_turns"):
        try:
            used = scope_for_cold_draft(calls)
            score = legacy.earlier.score_artec(leaf,used,result,plan["cases"][result["slot"]]["registration"]["object_name"])
        except (AssertionError,RuntimeError,ValueError,KeyError,OSError) as error:
            score = {"status":"cold_geometry_unverified","error":str(error)}
    return {"slot":result["slot"],"result":pin(leaf/"RESULT.json"),"real_turn_count":result["count_actual_turns"],
            "actual_service_calls":[{key:value for key,value in row.items() if key not in {"body","message"}} for row in calls],
            "actual_turn_counts":counts(book,calls,events,turns),"actual_client_events":events,
            "recognizable_regional_model_inputs":regional,"gallery_arrival_by_reference_ns":input_contains,
            "actual_model_preview_png_count":model_preview_blocks,
            "same_draft_trials":actual_trials(calls,model,evidence),"final_links":final_links(leaf,images,result),
            "native_before_equals_after":bool(result.get("native_before")) and result.get("native_before") == result.get("native_after"),
            "actual_geometry":score,"operator_and_model_closure":{key:result.get(key) for key in (
               "model_explicit_revert","unselected_model_trial_withdrawn_by_operator","model_saved","model_selection_reopen","app_close","relay_shutdown")}}


def audit(path, output, cold):
    summary = path / "SUMMARY.json"
    records = read(summary)
    plan = read(checked(records["plan"]))
    rows = {slot:inspect(checked(records["slots"][slot]).parent,plan,cold) for slot in ORDER if slot in records["slots"]}
    save(output,{"summary":pin(summary),"slots":rows})
    print({"audit":str(output),"slots":{name:item["real_turn_count"] for name,item in rows.items()}})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--cold", action="store_true")
    args = cli.parse_args()
    audit(args.generation,args.out,args.cold)
