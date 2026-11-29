"""Reconcile consumed 018 App tool events against the actual relay, service and native wire."""
from __future__ import annotations

import argparse
from base64 import b64decode
from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from statistics import median
import sys
import traceback

from PIL import Image

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from audit_app import EYE, SERVER, evidence, qualified, rows
from verify import pin,read

PRIVATE_PATH=re.compile(r"(?i)(?:[a-z]:[\\/]|file://|\\\\)")
RETURN_LAG_TOL_NS=15_000_000
SECTIONS={"appearance","lighting","surface","normals"}


def store(path, body):
    with path.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(body,stream,ensure_ascii=False,allow_nan=False)
        stream.write("\n")


def app_frames(path):
    clock=rows(path/"RX_TIMES.jsonl")
    raw=(path/"RX.jsonl").read_bytes()
    cursor=0
    out=[]
    for row in clock:
        assert row["offset"]==cursor
        cursor+=row["bytes"]
        frame=raw[row["offset"]:cursor]
        assert len(frame)==row["bytes"]
        out.append(({**row,"sha256":sha256(frame).hexdigest()},json.loads(frame)))
    assert cursor==len(raw)
    return out


def plain_blocks(result):
    chunks=(result or {}).get("content") or []
    photos=[]
    for row in chunks:
        if row.get("type")!="image":
            continue
        raw=b64decode(row["data"],validate=True)
        with Image.open(BytesIO(raw)) as frame:
            photos.append({"sha256":sha256(raw).hexdigest(),"bytes":len(raw),"format":frame.format,
                           "mime":row["mimeType"],"width":frame.width,"height":frame.height,
                           "without_png_metadata":not bool(frame.info)})
    return chunks,sum(len(r["text"].encode("utf8")) for r in chunks if r.get("type")=="text"),photos


def relay_receipts(cell,budget):
    readers={}
    output=[]
    for record in budget["requests"]:
        ns=record["namespace"]
        wrapper=cell/(ns+"_wire")/str(record["wrapper_pid"])
        if wrapper not in readers:
            tx=(wrapper/"IN.jsonl").read_bytes()
            rx=(wrapper/"OUT.jsonl").read_bytes()
            receipts=rows(wrapper/"ROUTE.jsonl")
            rx_by_id={str(q["id"]):line for line in rx.splitlines(keepends=True)
                      if "id" in (q:=json.loads(line))}
            child=read(wrapper/"SPAWN.json")
            service=None
            if ns==SERVER:
                argv=child["argv"]
                assert Path(argv[argv.index("--config")-1]).resolve()==HERE/"service.py"
                config=read(Path(argv[-1]))
                rejected={r["request_id"] for r in budget["requests"] if r["wrapper_pid"]==record["wrapper_pid"]
                          and not r["admitted"]}
                expected_wire=b"".join(line for line in tx.splitlines(keepends=True)
                                      if not ((body:=json.loads(line)).get("method")=="tools/call" and
                                              str(body["id"]) in rejected))
                candidates=[p for p in Path(config["root"]).glob("*/WIRE.jsonl")
                            if (p.parent/"MCP_IN.bin").read_bytes()==expected_wire]
                if candidates:
                    wire,=candidates
                    account=wire.parent
                    from_service=(account/"MCP_OUT.bin").read_bytes()
                    assert from_service==rx or from_service.startswith(rx)
                    service=(config,account,{str(line["id"]):line for line in rows(wire)
                                             if line["method"]=="tools/call"},from_service)
            readers[wrapper]=(tx,rx_by_id,receipts,service,child)
        tx,rx_by_id,receipts,service,child=readers[wrapper]
        route,=[item for item in receipts if item["request"]==record["sequence"] and "offset" in item]
        raw=tx[route["offset"]:route["offset"]+route["bytes"]]
        request=json.loads(raw)
        request_id=str(request["id"])
        assert request_id==record["request_id"] and sha256(raw).hexdigest()==record["sha256"]
        assert request["params"]["name"]==record["tool"]
        raw_reply=rx_by_id.get(request_id)
        reply=json.loads(raw_reply).get("result") if raw_reply else None
        assert raw_reply or record["wire_returned_ns"] is None
        if record["wire_sent_ns"] is not None:
            assert record["admitted"] and record["wire_sent_ns"]<budget["gate"]["deadline_ns"]
        item={"clock":record,"server":ns,"tool":record["tool"],"args":request["params"]["arguments"],
              "thread_id":request["params"]["_meta"]["threadId"],"route":route["routing"],
              "provider_reply":reply,"relay_tx_bytes":len(raw),"relay_rx_bytes":len(raw_reply or b""),
              "relay_rx_sha256":sha256(raw_reply).hexdigest() if raw_reply else None,
              "wrapper_spawn":pin(wrapper/"SPAWN.json")}
        if service and request_id in service[2]:
            config,account,frames,raw_service=service
            ordinal=1+sorted(frames,key=lambda key:frames[key]["input_offset"]).index(request_id)
            frame=frames[request_id]
            job=account/f"{ordinal:03d}"
            assert read(job/"MCP_REQUEST.json")==request
            offset=frame["output_offset"]
            encoded=raw_service[offset:offset+frame["output_bytes"]]
            assert raw_reply is None or raw_reply==encoded
            assert (account/"MCP_IN.bin").read_bytes()[frame["input_offset"]:frame["input_offset"]+frame["input_bytes"]]==raw
            assert (frame["received_ns"]>=record["wire_sent_ns"] and
                    (record["wire_returned_ns"] is None or frame["before_reply_ns"]<=record["wire_returned_ns"]))
            file=job/"PUBLIC_RESULT.json"
            facts=read(file)
            first=json.loads(encoded)["result"]["content"][0]
            assert first["type"]=="text" and (first["text"]+"\n").encode("utf8")==file.read_bytes()
            assert not PRIVATE_PATH.search(json.dumps(facts,ensure_ascii=False)),job
            item.update(job=job,config=config,reply_body=facts,service_wire=frame,
                        worker_ns=frame["before_reply_ns"]-frame["received_ns"])
        output.append(item)
    return output


def session_events(frames,thread):
    tool_rows={}
    turns=defaultdict(lambda:{"usage":[],"terminal":[],"model_or_network":[]})
    ack={}
    global_notices=[]
    for stamp,frame in frames:
        if "id" in frame:
            ack[frame["id"]]=(stamp,frame)
        params=frame.get("params") or {}
        method=frame.get("method","")
        turn=params.get("turnId") or (params.get("turn") or {}).get("id")
        if params.get("threadId") not in (None,thread):
            continue
        if turn is None:
            if "rateLimit" in method or "serviceTier" in method or method.startswith("model/") or method=="error":
                global_notices.append({**stamp,"method":method,"params":params})
            continue
        item=params.get("item")
        if method in ("item/started","item/completed") and item["type"]=="mcpToolCall":
            key=turn,item["id"]
            entry=tool_rows.setdefault(key,{})
            entry["begin" if method=="item/started" else "end"]=(stamp,item)
        elif method=="thread/tokenUsage/updated":
            turns[turn]["usage"].append({**stamp,**params["tokenUsage"]})
        elif method=="turn/completed":
            turns[turn]["terminal"].append({**stamp,"status":params["turn"]["status"],"error":params["turn"].get("error")})
        elif method.startswith("model/") or method=="error" or "rateLimit" in method or "serviceTier" in method:
            turns[turn]["model_or_network"].append({**stamp,"method":method,"params":params})
    return tool_rows,turns,ack,global_notices


def match_app(app,wire):
    ports=[]
    for (turn,id_),record in app.items():
        begin=record.get("begin")
        end=record.get("end")
        stamp,item=end or begin
        ports.append({"turn_id":turn,"item_id":id_,"tool":item["tool"],"server":item["server"],
                      "args":item["arguments"],"begin":begin[0] if begin else None,"end":end[0] if end else None,
                      "status":item.get("status"),"error":item.get("error"),"result":item.get("result")})
    ports.sort(key=lambda r:(r["begin"] or r["end"])["at_ns"])
    unused=set(range(len(ports)))
    for row in wire:
        event=row["clock"]["decided_ns"]
        handoff=row["clock"]["wire_returned_ns"]
        candidates=[]
        for i in sorted(unused):
            x=ports[i]
            if (x["server"],x["tool"],x["args"])!=(row["server"],row["tool"],row["args"]):
                continue
            if x["begin"] and x["begin"]["at_ns"]>event+RETURN_LAG_TOL_NS:
                continue
            if x["end"] and (handoff or event)>x["end"]["at_ns"]+RETURN_LAG_TOL_NS:
                continue
            candidates.append(i)
        exact=[i for i in candidates if (ports[i]["result"] or {}).get("content")==
               (row["provider_reply"] or {}).get("content")]
        if len(exact)==1 or len(candidates)==1:
            i=exact[0] if len(exact)==1 else candidates[0]
            unused.remove(i)
            ports[i]["upstream"]=row
        else:
            row["unbound_reason"]="no_matching_app_item" if not candidates else "indistinguishable_concurrent_items"
    return ports,[w for w in wire if "unbound_reason" in w]


def path_times(call,record):
    begin=(call.get("begin") or {}).get("at_ns")
    end=(call.get("end") or {}).get("at_ns")
    ledger=record["clock"]
    sent,back=ledger["wire_sent_ns"],ledger["wire_returned_ns"]
    result={"app_tool_window_ns":end-begin if begin is not None and end is not None else None,
            "app_to_wire_send_ns":sent-begin if sent is not None and begin is not None else None,
            "wire_round_trip_ns":back-sent if back is not None and sent is not None else None,
            "wire_reply_to_app_ns":end-back if end is not None and back is not None else None}
    if "service_wire" in record:
        names=record["service_wire"]
        received,replied=names["received_ns"],names["before_reply_ns"]
        result.update(wire_out_to_service_ns=received-sent,
                      service_ns=replied-received,
                      service_reply_to_wire_return_ns=back-replied if back is not None else None)
        if (record["job"]/"NATIVE_CLOCK.json").is_file():
            native=read(record["job"]/"NATIVE_CLOCK.json")
            queue_in,queue_out=native["begin_ns"],native["end_ns"]
            assert received<=queue_in<=queue_out<=replied
            parts={"service_before_native_ns":queue_in-received,
                   "native_tcp_ns":queue_out-queue_in,"service_after_native_ns":replied-queue_out,
                   "native_tcp_request_bytes":native["request_bytes"],"native_tcp_reply_bytes":native["reply_bytes"]}
            terminal=record["job"]/"NATIVE.json"
            if terminal.is_file():
                source=read(terminal)
                archive_wall=source["wall_ns"]
                assert archive_wall<=parts["native_tcp_ns"]
                parts.update(native_source_wall_ns=archive_wall,native_cpu_ns=source["cpu_ns"],
                             native_tcp_residual_ns=parts["native_tcp_ns"]-archive_wall,
                             native_snapshot_ns=source["snapshot_ns"],native_rays_ns=source["rays_ns"],
                             native_render_count=source["render_count"],
                             native_render_wall_ns=sum(f["render_ns"] for f in source["frames"].values()))
            result.update(parts)
    return result


def wire_call(call,references):
    original=call.get("upstream")
    chunks,text,images=plain_blocks(call.get("result"))
    result={key:call[key] for key in ("turn_id","item_id","tool","server","begin","end","status","error")}
    result.update(app_text_bytes=text,app_images=images,app_has_mapped_relay=bool(original),exact_visible_content=False)
    if not original:
        return result
    child=original["provider_reply"]
    provider,source_text,source_images=plain_blocks(child)
    supported=call["end"] is not None and child is not None and provider==chunks
    result.update(exact_visible_content=supported,provider_text_bytes=source_text,provider_images=source_images,
                  clocks=path_times(call,original),route=original["route"],ledger=original["clock"],
                  relay_tx_bytes=original["relay_tx_bytes"],relay_rx_bytes=original["relay_rx_bytes"],
                  relay_rx_sha256=original["relay_rx_sha256"])
    if original["server"]==SERVER:
        args=original["args"]
        choice="group" if "intent" in args else ("detail" if "evidence_ref" in args else "atom")
        result.update(observation_choice=choice)
        if choice=="group":
            result["requested_intent"]=args["intent"]
        elif choice=="atom":
            result["requested_atom"]=args.get("evidence","appearance")
        if "job" in original:
            job=original["job"]
            body=original["reply_body"]
            result.update(observer_result_status=body["status"],observer_result_artifact=pin(job/"PUBLIC_RESULT.json"))
            assert all(x["without_png_metadata"] and x["format"]=="PNG" for x in source_images)
            if child and not child.get("isError") and (job/"MEASURED_PROCESSING.json").is_file():
                action={**original,"app_reply":child,"app_wire_bytes":call["end"]["bytes"] if call["end"] else 0,
                        "client_ns":result["clocks"]["app_tool_window_ns"]}
                # The evidence function independently rebuilds crop pixels and checks the opaque reference.
                # The result separately records whether those source blocks actually reached the App.
                result["rgb_and_native_binding"]=evidence(action,references)
                if supported:
                    sections=body.get("sections",[body])
                    result["app_visible_common_sections"]=[section["evidence"] for section in sections]
            elif (job/"ERROR.json").is_file():
                result["observer_nonfatal_error"]=pin(job/"ERROR.json")
    return result


def merged_duration(intervals):
    if not intervals:
        return 0
    spans=sorted(intervals)
    low,high=spans[0]
    cost=0
    for now,end in spans[1:]:
        if now>high:
            cost+=high-low
            low,high=now,end
        else:
            high=max(high,end)
    return cost+high-low


def turn_account(turn,raw,group,submitted,prior_usage,slot_end):
    assert turn["posted_ns"] is not None and turn["request_id"]==submitted["id"]
    before=turn["posted_ns"]
    raw_terminal=raw["terminal"]
    terminal_ns=turn["turn_terminal_ns"] or (raw_terminal[-1]["at_ns"] if raw_terminal else turn["controller_end_ns"])
    intervals=[]
    for r in group:
        begin=(r.get("begin") or {}).get("at_ns")
        reply=(r.get("end") or {}).get("at_ns")
        if begin is not None and begin<terminal_ns:
            intervals.append((max(before,begin),min(terminal_ns,reply or terminal_ns)))
    tool_span=merged_duration(intervals)
    usage=raw["usage"][-1]["total"] if raw["usage"] else None
    current={"cumulative_visible":usage,"input_tokens":None,"cached_input_tokens":None,
             "uncached_input_tokens":None,"output_tokens":None}
    if usage is not None:
        start=prior_usage or {}
        track={k:v-start.get(k,0) for k,v in usage.items()}
        if min(track.values(),default=0)>=0:
            current.update(input_tokens=track.get("inputTokens"),cached_input_tokens=track.get("cachedInputTokens"),
                           output_tokens=track.get("outputTokens"),reasoning_output_tokens=track.get("reasoningOutputTokens"),
                           scoped_delta=track)
            if current["input_tokens"] is not None and current["cached_input_tokens"] is not None:
                assert current["input_tokens"]>=current["cached_input_tokens"]
                current["uncached_input_tokens"]=current["input_tokens"]-current["cached_input_tokens"]
        else:
            current["reported_counter_discontinuity"]=track
    proof_usage=turn["token_usage"]
    assert [item["total"] for item in raw["usage"]][:len(proof_usage)]==[item["tokenUsage"]["total"] for item in proof_usage]
    starts=[row["begin"]["at_ns"] for row in group if row["begin"]]
    called=[row["end"]["at_ns"] for row in group if row["end"] and row["exact_visible_content"]]
    tool_stats=Counter(row.get("observation_choice","other") for row in group)
    covered=set()
    all_four=None
    for row in sorted((r for r in group if r["end"]),key=lambda r:r["end"]["at_ns"]):
        covered.update(row.get("app_visible_common_sections",[]))
        if all_four is None and covered==SECTIONS:
            all_four=row["end"]["at_ns"]-before
    return {"status":turn["status"],"id":turn["turn_id"],"post_ns":before,"terminal_ns":terminal_ns,
            "final_ns":turn["final_ns"],"app_time_to_first_tool_attempt_ns":min(starts)-before if starts else None,
            "app_time_to_first_exact_tool_reply_ns":min(called)-before if called else None,
            "post_to_last_terminal_or_controller_end_ns":terminal_ns-before,
            "end_to_end_until_process_receipt_ns":slot_end-before,"tool_app_window_union_ns":tool_span,
            "uncategorized_host_model_and_stream_wait_ns":terminal_ns-before-tool_span,
            "app_received_all_four_sections_ns":all_four,"app_observed_sections":sorted(covered),
            "tool_counts_by_observation_choice":dict(tool_stats),"usage":current,
            "raw_usage_notifications":len(raw["usage"]),"host_notices":raw["model_or_network"],"raw_terminal":raw_terminal},usage


def audit_slot(path):
    leaf=read(path)
    cell=path.parent
    told=leaf["observed_turn_submissions"]
    txfile=cell/"app_protocol/TX.jsonl"
    if not txfile.is_file():
        assert told in (0,None)
        return {"status":"startup_no_app_archive","consumed_model_posts":0,"receipt":pin(path)}
    tx=rows(txfile)
    submissions=[m for m in tx if m.get("method")=="turn/start"]
    assert len(submissions)==told<=2
    assert not any(m.get("method")=="mcpServer/tool/call" for m in tx)
    app=leaf["app_close"]
    gui=leaf["gui_close"]
    closed=bool(app["exit_code"]==0 and app["readers_joined"] and not app["forced"] and not app["pids"] and
                gui["process_reaped"] and gui["exit_code"]==0 and not gui["released_port"]["any_listener"] and
                gui["source_unchanged"] and gui["owned_copy_unchanged"] and gui["original_addon_unchanged"])
    assert closed
    if not submissions:
        return {"status":"no_posted_turn","consumed_model_posts":0,"receipt":pin(path),"closed":closed}
    thread=leaf["opened"]["thread_id"]
    frames=app_frames(cell/"app_protocol")
    calls,events,acks,global_notices=session_events(frames,thread)
    thread_request,=[row for row in tx if row.get("method")=="thread/start"]
    started_thread=acks[thread_request["id"]][1]["result"]
    assert started_thread["thread"]["id"]==thread
    budget=read(qualified(leaf["budget"]))
    assert budget["gate"]["deadline_ns"]-budget["gate"]["begin_ns"]==540_000_000_000
    assert budget["gate"]["cap"]==30 and budget["admitted"]<=30
    physical=relay_receipts(cell,budget)
    assert all(as_run["thread_id"]==thread for as_run in physical)
    for as_run in physical:
        if as_run.get("config"):
            assert as_run["config"]["blender_pid"]==gui["pid"]
            assert Path(as_run["config"]["input_blend"]).resolve()==qualified(leaf["owned_input"])
    matched,orphaned=match_app(calls,physical)
    refs={}
    results=[wire_call(call,refs) for call in matched]
    history=[]
    cumulative=None
    for i,(receipt,outgoing) in enumerate(zip(leaf["turns"],submissions,strict=True),1):
        req=read(cell/f"turn_{i}/PROMPT.json")
        assert req==outgoing["params"] and req["threadId"]==thread
        turn=read(qualified(receipt))
        assert budget["gate"]["deadline_ns"]==turn["budget_deadline_ns"]
        if turn.get("ack_ns"):
            at,echo=acks[outgoing["id"]]
            assert at["at_ns"]==turn["ack_ns"]
            if turn.get("turn_id"):
                assert echo["result"]["turn"]["id"]==turn["turn_id"]
        summary,usage=turn_account(turn,events[turn["turn_id"]],[row for row in results if row["turn_id"]==turn["turn_id"]],
                                   outgoing,cumulative,leaf["ended_ns"])
        if usage is not None:
            cumulative=usage
        history.append({**summary,"model_requested":req["model"],"effort_requested":req["effort"]})
    unbound=[r["clock"]["sequence"] for r in orphaned]
    process_cost={key:read(path) for key,path in (("app_job",cell/"APP_CPU.json"),("gui",cell/"native/GUI_CPU.json"),
                  ("controller",cell/"CONTROLLER_CPU.json")) if path.is_file()}
    return {"status":"audited","receipt":pin(path),"consumed_model_posts":len(submissions),"closed":closed,
            "matched_app_records":sum(r["app_has_mapped_relay"] for r in results),
            "exact_app_result_records":sum(r["exact_visible_content"] for r in results),
            "unbound_relay_records":unbound,"turns":history,"calls":results,"app_cpu_and_native_gui_cpu":process_cost,
            "app_open_thread_model":started_thread["model"],"app_open_thread_effort":started_thread["reasoningEffort"],
            "unscoped_host_notices":global_notices,
            "accepted_budget":{key:budget[key] for key in ("admitted","forwarded","returned","budget_rejects")},
            "whole_cell_ns":leaf["ended_ns"]-leaf["began_ns"],"app_shutdown":app,
            "gui_exit_and_release":{key:gui[key] for key in ("pid","exit_code","elapsed_ns","released_port")},
            "decoded_app_png_bytes":sum(image["bytes"] for row in results for image in row["app_images"]
                                        if image["format"]=="PNG"),
            "decoded_app_image_count":sum(len(row["app_images"]) for row in results),
            "visible_app_content_text_bytes":sum(row["app_text_bytes"] for row in results),
            "typed_payload_image_tokens_separately_available":False}


def aggregate(actors):
    cohorts={}
    for arm in ("A","B"):
        enrolled=[actor for actor in actors if actor.get("arm")==arm]
        live=[actor for actor in enrolled if actor["status"]=="audited"]
        turns=[turn for actor in live for turn in actor.get("turns",[])]
        calls=[call for actor in live for call in actor.get("calls",[])]
        sections={}
        for choice in ("group","atom","detail","ordinary"):
            choices=[call for call in calls if call.get("observation_choice","ordinary")==choice]
            windows=[w["app_tool_window_ns"] for row in choices if (w:=row.get("clocks"))
                     and w["app_tool_window_ns"] is not None]
            sections[choice]={"app_started_or_completed":len(choices),
                              "app_result_exact":sum(c["exact_visible_content"] for c in choices),
                              "median_app_tool_round_trip_ns":median(windows) if windows else None,
                              "actual_native_scene_requests":sum("native_tcp_ns" in c.get("clocks",{}) for c in choices),
                              "actual_native_renders":sum(c.get("clocks",{}).get("native_render_count",0) for c in choices),
                              "actual_native_source_wall_ns":sum(c.get("clocks",{}).get("native_source_wall_ns",0) for c in choices)}
        cohorts[arm]={"enrolled":len(enrolled),"audited":len(live),"formal_posts":sum(c["consumed_model_posts"] or 0 for c in enrolled),
                      "app_tool_events":len(calls),"linked_relay_calls":sum(c["app_has_mapped_relay"] for c in calls),
                      "exact_app_content":sum(c["exact_visible_content"] for c in calls),"scope":sections,
                      "app_reads_terminal_with_network_or_model_notice":sum(bool(turn["host_notices"]) for turn in turns),
                      "input_tokens":sum(turn["usage"]["input_tokens"] or 0 for turn in turns),
                      "cached_input_tokens":sum(turn["usage"]["cached_input_tokens"] or 0 for turn in turns),
                      "uncached_input_tokens":sum(turn["usage"]["uncached_input_tokens"] or 0 for turn in turns),
                      "usage_missing_turns":sum(turn["usage"]["input_tokens"] is None for turn in turns),
                      "decoded_app_images":sum(actor["decoded_app_image_count"] for actor in live),
                      "decoded_app_png_bytes":sum(actor["decoded_app_png_bytes"] for actor in live),
                      "app_visible_content_text_bytes":sum(actor["visible_app_content_text_bytes"] for actor in live)}
    return cohorts


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    src=cli.add_mutually_exclusive_group(required=True)
    src.add_argument("--batch",type=Path)
    src.add_argument("--slot",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    opts=cli.parse_args()
    if opts.slot:
        result=audit_slot(opts.slot.resolve(strict=True))
    else:
        source=opts.batch.resolve(strict=True)
        batch=read(source)
        actors=[]
        for item in batch["slots"]:
            if not item.get("receipt"):
                actors.append({"id":item["id"],"arm":item["arm"],"case":item["case"],
                               "status":item["status"],"consumed_model_posts":0})
                continue
            receipt=qualified(item["receipt"])
            try:
                actors.append({"id":item["id"],"case":item["case"],"arm":item["arm"],**audit_slot(receipt)})
            except Exception:
                actors.append({"id":item["id"],"arm":item["arm"],"case":item["case"],
                               "status":"wire_audit_exception","audit_error":traceback.format_exc(),
                               "receipt":item["receipt"],"consumed_model_posts":read(receipt).get("observed_turn_submissions")})
        result={"status":"audited" if not any(a["status"]=="wire_audit_exception" for a in actors) else "partial",
                "batch":pin(source),"slots":actors,"received_and_served":aggregate(actors),
                "actual_visible_issues_classified_without_answer_or_blind_mark_access":True}
    store(opts.out,result)
    print(pin(opts.out))


if __name__=="__main__":
    main()
