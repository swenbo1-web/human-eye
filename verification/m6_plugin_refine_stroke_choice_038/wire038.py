"""Bind ordinary stdio, App model-history and neutral visual review in 038."""
from __future__ import annotations

import argparse
from base64 import b64decode
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from secrets import SystemRandom
from shutil import copyfile
from struct import unpack
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_plugin_refine_last_stroke_review_031"))
import run031 as inherited
import formal031 as transport
from formal027 import wait_cost
from prior025 import last_turn_usage, read_frames
from run025 import publication

READ, PIN, CHECK = inherited.read, inherited.pin, inherited.checked
PROFILE = "horizontal_radius_div_2"
REQUIRED = {"target_angle_before","target_angle_preview","portrait_before","portrait_preview"}
TOLERANCE_NS = 20_000_000


def put(path, data):
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(data,out,ensure_ascii=False,allow_nan=False)
        out.write("\n")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def request_records(path, accepted):
    rows = {}
    with path.open("rb") as stream:
        for raw in stream:
            packet = json.loads(raw)
            identifier = str(packet.get("id"))
            if identifier in accepted:
                require(identifier not in rows,"The same request ID was logged twice on one relay")
                rows[identifier] = raw,packet
    return rows


def wire_rows(leaf, budget, expected_tools):
    # Closed process receipts are evaluated separately from transport provenance.
    by_wrapper = defaultdict(dict)
    for item in budget["requests"]:
        by_wrapper[item["wrapper_pid"]][str(item["request_id"])] = item
    gate = budget["gate"]
    require(gate["cap"] <= 30 and gate["deadline_ns"] - gate["begin_ns"] <= 540_000_000_000,
            "Original resource cap changed")
    require(sum(bool(r["admitted"]) for r in budget["requests"]) == budget["admitted"] <= 30,
            "Admission counter disagrees with original scheduler")
    rows = []
    for pid, entries in by_wrapper.items():
        directory = leaf / "service_wire" / str(pid)
        incoming = request_records(directory/"IN.jsonl",entries)
        outgoing = request_records(directory/"OUT.jsonl",entries)
        wire = PIN(directory/"OUT.jsonl")
        spawn = READ(directory/"SPAWN.json")
        require(spawn["wrapper"] == pid,"Relay wrapper identity disagrees with actual spawn")
        for identifier, entry in entries.items():
            outbound, request = incoming[identifier]
            incoming_reply, reply = outgoing.get(identifier,(b"",{}))
            sent, returned = entry["wire_sent_ns"],entry["wire_returned_ns"]
            require((not sent or (entry["admitted"] and sent < gate["deadline_ns"]))
                    and (not returned or bool(incoming_reply)), "Unlogged reply or illegal forwarding")
            require(request["method"] == "tools/call" and request["params"]["name"] == entry["tool"]
                    and (entry["namespace"],entry["tool"]) in expected_tools and
                    sha256(outbound).hexdigest()==entry["sha256"],"Original relay request provenance differs")
            rows.append({"clock":entry,"server":entry["namespace"],"tool":entry["tool"],
                         "ordinary_pid":spawn["downstream"],
                         "args":request["params"]["arguments"],"provider_reply":reply.get("result"),
                         "rpc_error":reply.get("error"),"wire_out":wire,
                         "wire_tx_bytes":len(outbound),"wire_rx_bytes":len(incoming_reply),
                         "reply_sha256":sha256(incoming_reply).hexdigest() if incoming_reply else None})
    require(len(rows)==len(budget["requests"]) and
            (sum(bool(r["clock"]["wire_sent_ns"]) for r in rows),
             sum(bool(r["clock"]["wire_returned_ns"]) for r in rows)) == (budget["forwarded"],budget["returned"]),
            "Wire attempt counts disagree with the scheduler")
    return sorted(rows,key=lambda r:r["clock"]["sequence"])

def bind_native_costs(leaf, packets):
    path = leaf/"LIVE_AUDIT.jsonl"
    if not path.is_file():
        return
    wanted = {(row["ordinary_pid"],str(row["clock"]["request_id"])):row for row in packets}
    matches = defaultdict(list)
    with path.open("rb") as stream:
        for line in stream:
            event = json.loads(line)
            trace = event.get("trace") or {}
            annotations = trace.get("annotations") or {}
            key = event.get("pid"),str(annotations.get("mcp_request_id"))
            if key in wanted and trace.get("operation","").startswith("mcp."):
                matches[key].append(trace)
    for key, packet in wanted.items():
        candidates = matches[key]
        if len(candidates) == 1:
            trace, = candidates
            packet["native_cost"] = {"status":"direct_request_pid_and_id","clock":trace["clock"],
                "trace_id":trace["trace_id"],"duration_ns":trace["duration_ns"],
                "spans":[{name:span.get(name) for name in ("name","start_offset_ns","duration_ns",
                          "timing_semantics","outcome")} for span in trace["spans"]]}
        else:
            packet["native_cost"] = {"status":"ambiguous" if candidates else "not_recorded"}

def read_app(leaf, receipt, turn, packets):
    wire = transport.scaffold.prior.base.audit023.run.SETUP.ctl.load(
        "stroke038_app_envelopes",
        transport.scaffold.prior.base.audit023.run.SETUP.HERE / "observe" / "audit_formal_wire.py")
    thread = receipt["opened"]["thread_id"]
    frames = wire.app_frames(leaf/"app_protocol")
    events, _, _, notices = wire.session_events(frames,thread)
    calls, orphans = wire.match_app(events,packets)
    model, requests = [],[]
    for clock, packet in frames:
        p = packet.get("params") or {}
        if packet.get("method") != "rawResponseItem/completed" or (p.get("threadId"),p.get("turnId")) != (thread,turn["turn_id"]):
            continue
        item = p["item"]
        if item.get("type") in {"custom_tool_call","function_call"}:
            requests.append({"clock":clock,"name":item.get("name"),"call_id":item.get("call_id")})
        if item.get("type") not in {"custom_tool_call_output", "function_call_output"}:
            continue
        output = item.get("output")
        if isinstance(output,str):
            output = [{"type":"input_text","text":output}]
        if not isinstance(output,list):
            continue
        parts = []
        for index, part in enumerate(output):
            if part.get("type") in {"text","input_text"}:
                parts.append((index,"text",part["text"]))
            elif part.get("type") == "input_image":
                url = part.get("image_url","")
                if isinstance(url,str) and url.startswith("data:image/png;base64,"):
                    raw = b64decode(url.split(",",1)[1],validate=True)
                    parts.append((index,"image",(sha256(raw).hexdigest(),len(raw))))
        model.append({"clock":clock,"call_id":item.get("call_id"),"item_id":item.get("id"),"parts":parts})
    posted = {row["call_id"]:row["clock"]["at_ns"] for row in requests}
    for row in model:
        row["initiated_ns"] = posted.get(row["call_id"])
    return calls, orphans, model, requests, notices


def same_text(text, serialized, body):
    if text == serialized:
        return "exact"
    if text.lstrip().startswith("{"):
        try:
            parsed = json.loads(text)
        except ValueError:
            return None
        if parsed == body:
            return "complete_equivalent_JSON"
        # A printed extract can prove the number only if it carries the entire
        # profile, including the original preview, scope and geometry binding.
        if body.get("local_profile") and parsed == body["local_profile"]:
            return "complete_bound_local_profile_extract"
    return None


def model_history(serialized, body, images, frames, began, returned, next_identical, claimed):
    """Match the published media only inside the owning actual model tool call."""
    wanted = [(image["sha256"],image["bytes"]) for image in images.values()]
    for frame in frames:
        clock = frame["clock"]
        if returned is None or clock["at_ns"] + TOLERANCE_NS < returned:
            continue
        if began is not None and frame["initiated_ns"] is not None and frame["initiated_ns"] > began + TOLERANCE_NS:
            continue
        if next_identical is not None and next_identical <= clock["at_ns"]:
            continue
        parts = frame["parts"]
        for i,(index,kind,value) in enumerate(parts):
            mark = clock["offset"],index
            identity = same_text(value,serialized,body) if kind=="text" and mark not in claimed else None
            if identity is None:
                continue
            follow = parts[i+1:i+1+len(wanted)]
            figures = [value for _,typ,value in follow if typ=="image"] == wanted
            claimed.add(mark)
            return {**{k:frame[k] for k in ("clock","call_id","item_id")}, "text_index":index,
                    "body_matches":identity,"all_pngs_match":bool(figures and wanted)}
    return None


def other_pngs(chunks, output):
    """Count actual context images without offering them as the selected draft."""
    pictures = {}
    for chunk in chunks:
        if chunk.get("type") != "image" or chunk.get("mimeType") != "image/png":
            continue
        raw = b64decode(chunk["data"],validate=True)
        require(raw[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" and len(raw) >= 33,
                "Ordinary observation carried a non-PNG image")
        role = f"context_{len(pictures)+1:02}"
        output.mkdir(parents=True,exist_ok=True)
        path = output/f"{role}.png"
        with path.open("xb") as out:
            out.write(raw)
        pictures[role] = {"file":PIN(path),"bytes":len(raw),"sha256":sha256(raw).hexdigest(),
                          "dimensions":list(unpack(">II",raw[16:24])),"draft_geometry_bound":False}
    return pictures


def calls_and_pictures(calls, model, post, output):
    history, used = [], set()
    def ms(ns):
        return None if ns is None else (ns-post)/1e6
    for ordinal, call in enumerate(calls,1):
        packet = call.get("upstream") or {}
        clock = packet.get("clock") or {}
        reply = packet.get("provider_reply") or {}
        op = (call["args"] or {}).get("op")
        if op is None and call["tool"]=="human_eye_scene_observe":
            op = "observe"
        result = call.get("result") or {}
        start, finish = [(call[k] or {}).get("at_ns") for k in ("begin","end")]
        sent, back = [clock.get(k) for k in ("wire_sent_ns","wire_returned_ns")]
        entry = {"ordinal":ordinal,"item_id":call["item_id"],"tool":call["tool"],"server":call["server"],
                 "op":op,"args":call["args"],"app_begin_ns":start,"app_end_ns":finish,
                 "app_begin_ms":ms(start),"app_end_ms":ms(finish),"clock":clock,"wire":packet.get("wire_out"),
                 "wire_tx_bytes":packet.get("wire_tx_bytes",0),"wire_rx_bytes":packet.get("wire_rx_bytes",0),
                 "send_ms":ms(sent),"back_ms":ms(back),"app_error":call.get("error"),
                 "rpc_error":packet.get("rpc_error"),"relay_reply_sha256":packet.get("reply_sha256"),
                 "ordinary_pid":packet.get("ordinary_pid"),"native_cost":packet.get("native_cost"),
                 "provider_error":reply.get("isError"),"body":{},"pictures":{},"model_output":None,
                 "content_arrived_at_app":False,"status":None,"verification_failure":None}
        chunks = reply.get("content") or []
        if chunks and chunks[0].get("type")=="text":
            try:
                text = chunks[0]["text"]
                body = json.loads(text)
                entry.update(body=body,status=body.get("status"))
                if not entry["provider_error"] and body.get("status")=="preview_view":
                    proof = publication(reply,output/f"call_{ordinal:02}",call["args"]["preview_ref"])
                    entry["pictures"] = proof["images"]
                else:
                    entry["pictures"] = other_pngs(chunks[1:],output/f"call_{ordinal:02}")
                entry["native_content_exact_in_app_completion"] = chunks==result.get("content")
                # This App caps bulky completion notifications. Its model-history event may
                # still contain the exact original JSON and every picture, as in the archived 032 control.
                if finish is not None and not entry["app_error"]:
                    retry = [r["begin"]["at_ns"] for r in calls[ordinal:] if r.get("begin") and
                             (((r.get("upstream") or {}).get("provider_reply") or {}).get("content")==chunks)]
                    entry["model_output"] = model_history(text,body,entry["pictures"],model,start,back or finish,
                                                         min(retry,default=None),used)
                entry["content_arrived_at_app"] = bool(entry["native_content_exact_in_app_completion"] or
                    (entry["model_output"] and (not entry["pictures"] or entry["model_output"]["all_pngs_match"])))
            except (ValueError,KeyError,RuntimeError,OSError,AssertionError) as exc:
                entry["verification_failure"] = f"{type(exc).__name__}: {exc}"
        history.append(entry)
    return history


def trial_evidence(calls, interval_mm, post):
    trials, choices = {}, []
    for call in calls:
        body, args = call["body"], call["args"] or {}
        status, op, preview_ref = call["status"], call["op"], body.get("preview_ref")
        started = call["app_begin_ns"] or call["clock"].get("wire_sent_ns")
        model_event = call["model_output"]
        if op=="preview" and status=="previewed" and call["provider_error"] is False:
            for case in trials.values():
                if case["expires_ns"] is None:
                    case["expires_ns"] = started
            trials[preview_ref] = {"preview_ref":preview_ref,"geometry_sha256":body["evaluated_geometry_sha256"],
                                  "base_geometry_sha256":body["base_geometry_sha256"],"strength":args.get("strength"),
                                  "preview_call":call["ordinal"],"expires_ns":None,
                                  "measurements":[],"model_views":[],"choices":[]}
        profile = body.get("local_profile") or {}
        binding = profile.get("binding") or {}
        case = trials.get(binding.get("preview_ref"))
        if (case and model_event and binding["phase"]=="active_trial"
                and args.get("preview_ref")==case["preview_ref"]==preview_ref
                and binding["before_geometry_sha256"]==case["base_geometry_sha256"]
                and binding["current_geometry_sha256"]==case["geometry_sha256"]
                and profile["writes"]==0 and profile["reference_target_depth_mm"] is None):
            section = profile.get("sections", {}).get(PROFILE) or {}
            if section.get("full_width_mm")==7.:
                when = model_event["clock"]["at_ns"]
                depth = (section.get("after") or {}).get("center_sag_mm") if section["status"]=="measured" else None
                case["measurements"].append({"call":call["ordinal"],"ns":when,"ms":(when-post)/1e6,
                    "status":section["status"],"reason":section.get("reason"),"depth_mm":depth,
                    "in_interval_with_allowance":bool(interval_mm and depth is not None and
                                                      interval_mm[0]+.008 <= depth <= interval_mm[1]-.008)})
        if status=="preview_view" and model_event and model_event["all_pngs_match"] and preview_ref in trials:
            trials[preview_ref]["model_views"].append({"call":call["ordinal"],
                   "ns":model_event["clock"]["at_ns"],"roles":list(call["pictures"])})
        if op in {"commit","revert"}:
            choice = {"call":call["ordinal"],"ns":started,"op":op,"status":status,"preview_ref":args.get("preview_ref"),
                      "provider_error":call["provider_error"],"operation_id":body.get("operation_id",args.get("operation_id")),
                      "saved_sha256":body.get("saved_sha256")}
            choices.append(choice)
            if case := trials.get(args.get("preview_ref")):
                case["choices"].append(choice)
                if op=="revert" and status=="reverted":
                    case["expires_ns"] = case["expires_ns"] or started
    for case in trials.values():
        while_current = lambda r: case["expires_ns"] is None or r["ns"] <= case["expires_ns"]
        photos = [r for r in case["model_views"] if while_current(r)]
        case["saw_required_views"] = REQUIRED <= {role for view in photos for role in view["roles"]}
        for row in case["measurements"]:
            row["current_at_receipt"] = while_current(row)
        for pick in case["choices"]:
            if pick["ns"] is None:
                continue
            seen = {}
            for view in photos:
                if view["ns"] <= pick["ns"]:
                    for role in view["roles"]:
                        seen[role] = min(view["ns"],seen.get(role,view["ns"]))
            reads = [m for m in case["measurements"] if m["current_at_receipt"] and m["ns"] <= pick["ns"]]
            ready = max(seen[r] for r in REQUIRED) if REQUIRED <= seen.keys() else None
            suitable = min((m["ns"] for m in reads if m["in_interval_with_allowance"]),default=None)
            pick.update(scoped_images_before_choice=ready is not None,
                        numeric_interval_before_choice=suitable is not None,
                        whole_line_unknown_before_choice=any(m["status"]=="unknown" for m in reads),
                        first_required_picture_ms=(ready-post)/1e6 if ready is not None else None,
                        first_sufficient_measure_and_photo_ms=(max(ready,suitable)-post)/1e6
                                                   if ready is not None and suitable is not None else None)
    return trials, choices


def audit_slot(leaf, destination, *, result=None, interval_mm=None):
    leaf,destination = Path(leaf),Path(destination)
    destination.mkdir(parents=True,exist_ok=False)
    result_path = leaf/"RESULT.json"
    if not result_path.is_file():
        result_path = leaf/"SLOT_APP_RESULT.json"
    receipt = result if result is not None else READ(result_path)
    report = {"slot":leaf.name,"receipt":PIN(result_path) if result_path.is_file() else None,
              "runner_status":receipt.get("status"),"observed_turns":receipt.get("observed_turn_submissions"),
              "cleanup":{k:receipt.get(k) for k in ("app_close","gui_close")}}
    turn_path = leaf/"turn_1"/"TURN.json"
    if not turn_path.is_file():
        return {**report,"status":"no_recorded_turn","cost":{}}
    turn = READ(turn_path)
    post = turn["posted_ns"]
    budget_path = CHECK(receipt["budget"]) if receipt.get("budget") else leaf/"BUDGET.json"
    budget = READ(budget_path)
    catalog = READ(CHECK(receipt["opened"]["catalog"]))
    allowed = {(server,name) for server,tools in catalog.items() for name in tools}
    packets = wire_rows(leaf,budget,allowed)
    bind_native_costs(leaf,packets)
    app, orphans, model, raw_requests, notices = read_app(leaf,receipt,turn,packets)
    calls = calls_and_pictures(app,model,post,destination)
    trials, choices = trial_evidence(calls,interval_mm,post)
    usage = last_turn_usage(leaf,receipt,turn)
    terminal = usage["terminal"][-1]["clock"]["at_ns"] if usage["terminal"] else None
    cost = wait_cost({"calls":[call for call in calls if call["clock"]]},
                     {**turn,"turn_terminal_ns":terminal})
    cost = {"turn":cost,"owned_wall_ns":receipt["ended_ns"]-receipt["began_ns"] if "ended_ns" in receipt else None,
            "post_to_end_ms":(receipt["ended_ns"]-post)/1e6 if "ended_ns" in receipt else None,
            "independent_reopen_ns":receipt.get("post_owner_reopen_ns"),
            "app_shutdown_ns":(receipt["app_close"]["closed_ns"]-receipt["app_close"]["began_ns"])
                              if {"closed_ns","began_ns"} <= (receipt.get("app_close") or {}).keys() else None,
            "owner_shutdown":READ(leaf/"OWNER_EXIT.json") if (leaf/"OWNER_EXIT.json").is_file() else None,
            "controller_cpu_ns":receipt.get("controller_cpu_ns"),
            "relay_tx_bytes":sum(c["wire_tx_bytes"] for c in packets),
            "relay_rx_bytes":sum(c["wire_rx_bytes"] for c in packets),
            "raw_client_rx_bytes":(leaf/"app_protocol"/"RX.jsonl").stat().st_size,
            "raw_client_tx_bytes":(leaf/"app_protocol"/"TX.jsonl").stat().st_size,
            "process_costs":{name:READ(leaf/relative) for name,relative in
                  (("app","APP_CPU.json"),("blender","native/GUI_CPU.json"),("controller","CONTROLLER_CPU.json"))
                  if (leaf/relative).is_file()},
            "png_count_in_model_history":sum(len(c["pictures"]) for c in calls if c["model_output"] and
                                              c["model_output"]["all_pngs_match"]),
            "model_received_png_bytes":sum(p["bytes"] for c in calls if c["model_output"] and
                                           c["model_output"]["all_pngs_match"] for p in c["pictures"].values()),
            "nested_product_costs":[{"call":c["ordinal"],"op":c["op"],"view":c["body"].get("work"),
            "profile_ns":(c["body"].get("local_profile") or {}).get("wall_ns"),
            "visual_before":c["body"].get("visual_before"),"save_or_reopen_ns":c["body"].get("elapsed_ns"),
            "native_trace":(c["body"].get("checks") or {}).get("contact_and_face_orientation")}
            for c in calls if c["op"] in {"preview","review","view_preview","commit","revert","verify_delivery"}]}
    visible = READ(CHECK(turn["visible"]))
    return {**report,"status":"wire_partial" if orphans or any(c["verification_failure"] for c in calls) else "audited",
            "turn":PIN(turn_path),"posted_ns":post,"actual_app_rx":PIN(leaf/"app_protocol"/"RX.jsonl"),
            "first_tool_ms":calls[0]["app_begin_ms"] if calls else None,
            "first_raw_model_tool_request":({**raw_requests[0],
                "ms":(raw_requests[0]["clock"]["at_ns"]-post)/1e6} if raw_requests else None),
            "calls":calls,"orphan_provider_replies":[q["clock"] for q in orphans],
            "actual_drafts":trials,"choice":choices,
            "measurements":[m for case in trials.values() for m in case["measurements"]],
            "model_compared_two_drafts":len({case["geometry_sha256"] for case in trials.values()
                                              if case["saw_required_views"]})>=2,
            "saw_whole_line_unknown_then_reverted":any(p["op"]=="revert" and p["status"]=="reverted" and
                                                       p.get("whole_line_unknown_before_choice") for p in choices),
            "decision_stream":[{**entry,"ms":(entry["at_ns"]-post)/1e6} for entry in visible],
            "first_evidenced_visible_text":"requires_text_review",
            "final_text":(leaf/"turn_1"/"FINAL.txt").read_text(encoding="utf8")
                         if (leaf/"turn_1"/"FINAL.txt").exists() else turn.get("final"),
            "final_ms":(turn["final_ns"]-post)/1e6 if turn.get("final_ns") else None,
            "turn_end_ms":(terminal-post)/1e6 if terminal is not None else None,
            "settled_usage":usage,"model_notices":notices,"budget":PIN(budget_path),
            "provider_errors":sum(c["provider_error"] is True or bool(c["rpc_error"]) for c in calls),
            "app_only_errors":sum(bool(c["app_error"]) and not c["clock"] for c in calls),
            "business_attempts":len(packets),"cost":cost,"price_available":False}


def locate_visible_clause(events, text):
    """Return the first time the exact sentence was readable within one message."""
    require(bool(text),"A visible sentence is required")
    messages = defaultdict(str)
    for event in events:
        key = event["item_id"]
        if event["event"].endswith("/delta"):
            messages[key] += event["text"]
        elif event["text"]:
            messages[key] = event["text"]
        if text in messages[key]:
            return {"item_id":key,"at_ns":event["at_ns"],"readable_ms":event["ms"]}
    return None


PRIVATE_LABELS = re.compile(r"(?:local-refine-(?:preview|scope|review):[a-f0-9]+|"
                            r"[A-Za-z]:[\\/][^\s。；，、）]+|human_eye_[a-z_]+|(?i:local_profile|profile_detail))")


def blind_natural(reports, directory, private_map):
    """Separate human appraisal data from the sole chronological ID mapping."""
    directory,private_map = Path(directory),Path(private_map)
    require(not private_map.resolve().is_relative_to(directory.resolve()),"Review folder must not contain its mapping")
    directory.mkdir(parents=True,exist_ok=False)
    private_map.parent.mkdir(parents=True,exist_ok=True)
    order = sorted(reports)
    SystemRandom().shuffle(order)
    identities = {}
    for position, row_id in enumerate(order,1):
        alias = f"稿组{position:02}"
        identities[alias] = row_id
        result = reports[row_id]
        item = directory/alias
        item.mkdir()
        messages = defaultdict(lambda: {"text":"","first_ms":None,"last_ms":None})
        for event in result.get("decision_stream",[]):
            message = messages[event["item_id"]]
            if message["first_ms"] is None:
                message["first_ms"] = event["ms"]
            message["last_ms"] = event["ms"]
            if event["event"].endswith("/delta"):
                message["text"] += event["text"]
            elif event["text"]:
                message["text"] = event["text"]
        calls = {c["ordinal"]:c for c in result.get("calls",[])}
        shown = []
        for draft in result.get("actual_drafts",{}).values():
            images = {}
            for view in draft["model_views"]:
                for role, photo in calls[view["call"]]["pictures"].items():
                    images.setdefault(role,photo["file"])
            if images:
                trial = item/f"试稿{len(shown)+1:02}"
                trial.mkdir()
                for role, file in images.items():
                    copyfile(CHECK(file),trial/f"{role}.png")
                received = [{"ms":(view["ns"]-result["posted_ns"])/1e6,"views":view["roles"]}
                            for view in draft["model_views"]]
                shown.append({"draft":trial.name,"views":list(images),"actual_receipt":received})
        context = []
        for call in calls.values():
            record = call.get("model_output") or {}
            if call["status"] == "preview_view" or not record.get("all_pngs_match"):
                continue
            folder = item/"现场图"
            folder.mkdir(exist_ok=True)
            for role,photo in call["pictures"].items():
                target = folder/f"现场图{len(context)+1:02}.png"
                copyfile(CHECK(photo["file"]),target)
                context.append({"figure":target.name,"ms":(record["clock"]["at_ns"]-result["posted_ns"])/1e6})
        scrub = lambda t: PRIVATE_LABELS.sub("〔工具或文件引用〕",t)
        actions = [{"operation":step["op"],"evidence":step["status"],
                    "tool_start_ms":step["app_begin_ms"],"tool_reply_ms":step["app_end_ms"]}
                   for step in calls.values()]
        put(item/"审阅.json",{"messages":[{**m,"text":scrub(m["text"])} for m in messages.values()],
                              "actions":actions,"time_origin":"发起本格自然题",
                              "final_text":scrub(result.get("final_text") or ""),"actual_shown_drafts":shown,
                              "actual_context_photos":context,
                              "has_recorded_turn":result.get("observed_turns")==1})
    put(private_map,identities)
    return {"review_directory":str(directory.resolve()),"review_items":len(order)}


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("leaf",type=Path)
    cli.add_argument("destination",type=Path)
    cli.add_argument("--interval",type=float,nargs=2)
    options = cli.parse_args()
    result = audit_slot(options.leaf,options.destination,interval_mm=options.interval)
    put(options.destination/"WIRE.json",result)
    print(result["status"],result.get("business_attempts"))
