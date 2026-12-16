"""Reconcile closed-process MCP replies with the registered gallery and live bindings.

Reuses the independent barycentric-plane verifier from 112. Its legacy header
expects one fixed coordinate and a flat product pin list. Produce a separate
header from the verified public request + installed manifest. Never change a
producer seal, observation, pixel, face or expected status.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reader import canonical, digest, need, pin, put, read, verified


def get(p):
    return json.loads(p.read_bytes())


def host_rows(root):
    plan, closed = get(root/"PLAN.json"), get(root/"CLOSED.json")
    start, stop = get(root/"READY.json"), get(root/"FINISH.json")
    need(start["pid"] == stop["pid"] == closed["pid"] and closed["returncode"]==0
         and closed["forced"] is False and b"Blender quit" in (root/"BLENDER.log").read_bytes(), "closure")
    for k in ("blender","fixture","current","other","host"):
        verified(plan[k])
    for p in plan["developer"]:
        verified(p)
    wire = get(root/"WIRE.json")
    need(wire["checked"] == len(wire["records"]) == stop["requests"],"lost_requests")
    replies=[]
    for i,rec in enumerate(wire["records"],1):
        folder=root/"tcp"/("%03d"%i)
        sent = get(folder/"SENT.json")
        keys = get(folder/"REQUEST.json")
        reply = (folder/"REPLY.bin").read_bytes()
        need(len(reply)==sent["rx_bytes"] and digest(reply)==sent["rx_sha256"], "tcp_changed")
        envelope=json.loads(json.loads(reply)["result"]["result"].removeprefix("HUMAN_EYE_BLENDER_MCP:"))
        need(keys["id"]==rec["id"]==envelope["id"] and rec["index"]==i,"identity")
        if "result" in envelope:
            need(digest(canonical(envelope["result"]))==rec["observed"], "wrong_state")
        else:
            need(rec["reason"]==envelope["error"]["message"], "wrong_rejection")
        replies.append(envelope)
    return replies


def reconcile_owner(root, label, out, xy, section, observed, work_source, optics, origins):
    replies=host_rows(root)
    folder=root/label
    src=get(folder/"SEAL.json")
    live=get(folder/"LIVE.json")
    method=read(src["method"])
    need(method["contract"]==src["contract"] and method["registration"]==src["registration"]
         and method["pair"]==src["pair"] and method["case"]==src["case"],"owner_scope")
    need(method["schema"]=="m4.registered_strip.owned.v1", "owner_schema")
    for key in ("reader","python","current","front"):
        verified(method[key])
    installation=read(method["installation"])
    need(installation["commit"]==method["product"] and
         installation["source_sha256"]==method["source_sha256"], "wrong_install")
    base=Path(installation["installation"])
    manifest=[]
    for item in installation["members"]:
        p=(base/item["path"]).resolve()
        need(p.is_relative_to(base) and digest(p.read_bytes())==item["sha256"], "installed_bytes")
        manifest.append(pin(p))
    need(len(manifest)==installation["installed"],"manifest")
    need(live["binding_sha256"]==digest(canonical(live["binding"])) and
         live["evidence_sha256"]==src["observation"]["sha256"] and
         live["geometry_edit_authorized"] is False and live["read_only"] and not live["writes"] and
         not live["new_render"] and live["tool_calls"]==2 and live["selection"]==xy, "bad_authority")
    need(live["registered_photo"]==method["front"], "wrong_image")
    need(len(replies[section])==5 and all(a["result"]==live["binding"] for a in replies[section]),
         "not_five_current_captures")
    state=live["binding"]
    current=read(src["capture"]["current"])
    opened=verified(live["source"])
    need(digest(opened.read_bytes())==state["source_sha256"]==method["current"]["sha256"],"source")
    need(state["read_only"] and state["execution_authority"] is False, "mutation")
    for k in ("arrays","edges","frame","resolution","object_name","object_matrix","materials","scene",
              "active_layer","units_m","cameras"):
        need(state[k]==current[k], "live_"+k)
    captures=list(range(len(replies)))[section]
    for j in captures:
        tx=get(root/"tcp"/("%03d"%(j+1))/"REQUEST.json")
        need(tx["params"]["document_path_sha256"]==digest(os.fsencode(os.path.normcase(str(opened.resolve())))),
             "wrong_document_pin")
    obs=read(src["observation"])
    photo,point=[read(p) for p in live["rpc"]]
    pbody,body=json.loads(photo["text"]),json.loads(point["text"])
    for idx, packet in enumerate((photo,point),1):
        need(packet["tx"]["params"]["name"]=="human_eye_scene_observe" and
             packet["tx"]["method"]=="tools/call" and packet["tx"]["id"]==idx, "wrong_endpoint")
        blocks=[dict(type="text",text=packet["text"])]
        if idx==1:
            image=verified(method["front"]).read_bytes()
            blocks.append(dict(type="image",mimeType="image/png",data=base64.b64encode(image).decode("ascii")))
            need(packet["images"]==[dict(bytes=len(image),sha256=digest(image))],"photo")
        envelope=dict(jsonrpc="2.0",id=idx,result=dict(isError=False,content=blocks))
        need(digest(canonical(envelope))==packet["canonical_reply_sha256"], "mcp_bytes")
    need(photo["tx"]["params"]["arguments"]==dict(include_image=True,query=dict(mode="reference_strip"))
         and point["tx"]["params"]["arguments"]==dict(include_image=False,query=dict(
             mode="reference_strip",photo_ref=pbody["photo_ref"],origin_xy_px=xy))
         and pbody["photo_ref"]==body["photo_ref"] and body["origin_xy_px"]==xy
         and body["evidence_sha256"]==live["evidence_sha256"], "wrong_photo_or_point")
    need(body["anchor"]==obs["anchor"] and body["segments"]==[
        {k:v for k,v in row.items() if k not in ("correspondence","pieces","visibility")}
        for row in obs["segments"]], "summary")
    original=read(src["contract"])
    request=dict(original["request"],origin_xy_px=xy)
    need(request==obs["request"] and obs["sources"]["current"]["views"]["front"]["file"]["sha256"]
         ==pbody["image_sha256"], "contract")
    previous=get(work_source/"OBSERVATION.json")
    for field in ("request","sources","anchor","segments","work","read_only","geometry_edit_authorized","writes"):
        need(previous[field]==obs[field], "optical_change_"+field)
    out.mkdir()
    contract_pin=put(out/"AUDITED_REQUEST.json",dict(original,request=request))
    checked=put(out/"AUDITED_METHOD.json",dict(contract=contract_pin,product=manifest,owner=src["method"]))
    adapted=put(out/"PROOF_HEADER.json",dict(src,contract=contract_pin,method=checked,original=pin(folder/"SEAL.json")))
    independent=optics(verified(adapted))
    hits=origins(src,xy)
    need(independent["observed"]==body["observed_segments"]==observed,"false_observation")
    need(len(hits["rays"])==4,"missing_view")
    receipts=dict(seal=pin(folder/"SEAL.json"),live=pin(folder/"LIVE.json"),header=adapted,
                  independent=put(out/"OPTICS.json", independent),origins=put(out/"ORIGIN.json", hits))
    return dict(observed=observed,eligible_prefix=sum(s["continuous_from_origin"] for s in obs["segments"]),
               unavailable=[s["start_mm"] for s in obs["segments"] if s["status"]!="observed"],
               maximum_error_m=max(x["world_error_m"] for x in hits["rays"].values()),stats=independent["stats"],
               document_epoch=state["identity"]["document_epoch"],evidence_sha256=live["evidence_sha256"],
               elapsed_ns=live["elapsed_ns"],receipts=receipts)


def audit_stdio(root, candidate, expected):
    replies=host_rows(root)
    close=get(root/"MCP_CLOSED.json")
    meta=get(root/"MCP_EOF.json")
    setup=get(root/"PLAN.json")
    need(close["stdout_eof"] and not close["forced"] and close["returncode"]==0
         and meta["host_closed"] and meta["source_sha256"]==read(setup["package"])["source_sha256"]
         and meta["enabled"]==candidate, "mcp_shutdown_or_identity")
    events=[]
    saved=0
    labels={}
    track=[]
    for index, row in enumerate(close["replies"],1):
        where=root/"rpc"/("%03d"%index)
        need(get(where/"INDEX.json")==row and index==row["id"],"wrong_record")
        tx=(where/"TX.bin").read_bytes()
        raw=(where/"RX.bin").read_bytes()
        if "inline_image" in row:
            front=verified(row["inline_image"]).read_bytes()
            need(row["inline_image"]==read(setup["binding"])["front"], "other_image")
            image=base64.b64encode(front)
            need(raw.count(b"<BASE64_OF_PINNED_IMAGE>")==1, "unbound_image")
            raw=raw.replace(b"<BASE64_OF_PINNED_IMAGE>",image)
            saved+=len(image)-len(b"<BASE64_OF_PINNED_IMAGE>")
        need(len(raw)==row["rx_bytes"] and digest(raw)==row["rx_sha256"]
             and len(tx)==row["tx_bytes"] and digest(tx)==row["tx_sha256"], "stdio_bytes")
        req,reply=json.loads(tx),json.loads(raw)
        need(req["id"]==reply["id"]==index, "mcp_pair")
        if req["method"]!="tools/call":
            continue
        need(req["params"]["name"]=="human_eye_scene_observe", "wrong_tool")
        content=reply["result"]["content"]
        body=json.loads(content[0]["text"])
        args=req["params"]["arguments"]
        label=row["label"]
        labels[label]=(args,body)
        if row["error"]:
            need(reply["result"]["isError"] and len(content)==1 and not body.get("evidence_ref")
                 and row["message"]==body["error"],"false_evidence")
        else:
            need(not reply["result"]["isError"] and not body["geometry_edit_authorized"] and
                 body["read_only"] and body["writes"]==0 and body["execution_authority"] is False, "write_bounds")
            if args["include_image"]:
                need(len(content)==2 and content[1]["type"]=="image" and
                     base64.b64decode(content[1]["data"])==front and body["new_render"] is False,"picture_mismatch")
                need(body["photo_ref"] not in track,"repeated_token")
                track.append(body["photo_ref"])
            else:
                q=args["query"]
                need(q["photo_ref"]==body["photo_ref"]==track[-1] and
                     q["origin_xy_px"]==body["origin_xy_px"],"bad_point")
                saved_key="fraction" if q["origin_xy_px"]==[985,610.25] else "original"
                need(body["evidence_sha256"]==expected[saved_key]["evidence_sha256"]
                     and body["observed_segments"]==15,"other_evidence")
        events.append(row)
    need(replies[0]["error"]["message"]=="native_appearance_render_configuration_unsupported"
         and "native_appearance_render_configuration_unsupported" in labels["unchanged_native"][1]["error"],
         "baseline_lost")
    if candidate:
        need(labels["replacement_ok"][0]==labels["same_bytes_new_epoch"][0] and
            labels["same_bytes_new_epoch"][1]["error"]=="registered_strip_photo_expired","stale_ticket")
        # Bind every public read to its actual, preceding host exchanges.
        offset=1
        current_frame={}
        selected=[]
        for ev in events[1:]:
            args,body=labels[ev["label"]]
            count=0 if body.get("error")=="registered_strip_invalid_request" else (1 if ev["error"] else 2)
            group=replies[offset:offset+count]
            offset+=count
            need(len(group)==count,"unexpected_host_count")
            if not ev["error"]:
                need(group[0]["result"]==group[1]["result"],"changed_in_flight")
                state=group[0]["result"]
                if args["include_image"]:
                    current_frame[body["photo_ref"]]=state
                else:
                    need(state==current_frame[body["photo_ref"]],"wrong_frame")
                selected.append(state["identity"]["document_epoch"])
            if ev["label"]=="same_bytes_new_epoch":
                prior=current_frame[args["query"]["photo_ref"]]
                now=group[0]["result"]
                need(prior["identity"]["document_epoch"]!=now["identity"]["document_epoch"] and
                     all(prior[k]==now[k] for k in ("source_sha256","arrays","cameras","materials")),
                     "missing_real_reopen")
            for action in ("foreground","camera","mesh","different"):
                if ev["label"]==action+"_old_photo":
                    need(body["error"]=="registered_strip_source_unavailable", "stale_publish")
                    if action in ("foreground","different"):
                        why="registered_strip_display_changed" if action=="foreground" else "registered_strip_document_changed"
                        need(group[0]["error"]["message"]==why,"wrong_host_refusal")
                    else:
                        old=current_frame[args["query"]["photo_ref"]]
                        field="cameras" if action=="camera" else "arrays"
                        need(old[field]!=group[0]["result"][field], "not_a_real_change")
                if ev["label"]==action+"_restored_old":
                    need(body["error"]=="registered_strip_photo_expired","restored_stale")
        need(offset==len(replies) and len(track)==7 and len(set(selected))==6, "unexpected_epochs")
    else:
        need(len(track)==0 and len(replies)==1 and "query.mode" in labels["old_rejects_strip"][1]["error"],
             "original_path")
    return dict(sessions=1,calls=len(events),expected_errors=sum(x["error"] for x in events),
                images=len(track),successful_measurements=sum(not x["error"] and "inline_image" not in x for x in events),
                host_requests=len(replies), avoided_repeated_image_bytes=saved, mcp_tx=sum(x["tx_bytes"] for x in close["replies"]),
                mcp_rx=sum(x["rx_bytes"] for x in close["replies"]), elapsed_s=get(root/"CLOSED.json")["elapsed_s"])


def run(root, previous, verifier, output):
    sys.path.insert(0,str(verifier))
    import verify
    import origins
    output.mkdir(exist_ok=False)
    for name in ("verify.py","stage.py","origins.py"):
        need((verifier/name).read_bytes()==(previous/"method"/name).read_bytes() if
             (previous/"method"/name).exists() else name=="origins.py","wrong_verifier")
    options=[
        ("nasal","original",[985,610],slice(0,5),15,"QA"),
        ("nasal","fraction",[985,610.25],slice(7,12),15,"variable/V3"),
        ("micro","original",[985,610],slice(0,5),13,"QD")]
    found={}
    for k,label,xy,section,n,reference in options:
        key="micro" if k=="micro" else label
        found[key]=reconcile_owner(root/"direct"/k, label, output/key, xy, section, n,
                         previous/reference,verify.audit,origins.audit)
    need(found["micro"]["unavailable"]==[4.,4.5] and found["micro"]["eligible_prefix"]==8,
         "bridged_hole")
    need(found["original"]["document_epoch"]!=found["fraction"]["document_epoch"],
         "expected_distinct_generation")
    checks=host_rows(root/"direct/nasal")
    need(len(checks)==12 and checks[5]["error"]["message"]=="registered_strip_display_changed" and
         checks[6]["error"]["message"]=="registered_strip_document_changed","negative_not_exercised")
    stdio={name:audit_stdio(root/"stdio"/name, name=="live",found) for name in ("original","live")}
    output_pin=put(output/"CHECKED.json",dict(owners=found,stdio=stdio,verifiers=[pin(verifier/f) for f in
                      ("verify.py","stage.py","origins.py")],writes=0,geometry_edit_authorized=False))
    print(json.dumps(output_pin))


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
