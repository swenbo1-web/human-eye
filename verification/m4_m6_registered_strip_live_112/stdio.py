"""Persistent stdio verification. The receiver reads the MCP content blocks."""
import base64
from contextlib import contextmanager
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from harness import blender, data
from reader import canonical,digest,need,pin,put,read,verified


def serve(root):
    spec=data(root/"STDIO.json")
    plan=data(root/"PLAN.json")
    site=Path(plan["site"])
    sys.path.insert(0,str(site))
    from human_eye_plugin.production_server import construct_live_service
    from human_eye_plugin.live_spatial_mcp import run_stdio_mcp_server
    from human_eye_plugin.runtime_identity import runtime_identity
    expected=read(plan["package"])
    impl=runtime_identity()
    need(impl["source_sha256"]==expected["source_sha256"],"runtime_drift")
    service=construct_live_service(root/"CONFIG.json")
    options={}
    if spec["enabled"]:
        from human_eye_plugin.registered_strip_live import RegisteredStripSession, ReferenceIntent
        auth=read(plan["binding"])
        sha=auth["pair"]["sha256"]
        intent=ReferenceIntent(sha,auth["object_name"],"same_index_from_owned_copy")
        channel=RegisteredStripSession(auth["registration"],pair_sha256=sha,intent=intent,
                request=read(auth["contract"])["request"], current_file=verified(plan["current"]))
        options["registered_strip"]=channel
    run_stdio_mcp_server(service,**options)
    put(root/"MCP_EOF.json",dict(host_closed=not service.host.is_alive,
        enabled=spec["enabled"],source_sha256=impl["source_sha256"]))


@contextmanager
def endpoint(root, plan, port, enabled, *, launcher=None, expected=None):
    put(root/"STDIO.json",dict(enabled=enabled))
    put(root/"CONFIG.json",dict(schema_version="1.0",enabled=True,project_root=plan["site"],
        state_file="state.json",audit_file="audit.jsonl",request_budget_s=15.,native_pose_history=True,
        native_pose_neighborhood=True,blender=dict(host="127.0.0.1",port=port,timeout_s=12.)))
    index=[]
    packets=root/"rpc"
    packets.mkdir()
    if expected is None:
        expected=read(plan["binding"])["front"]
    if launcher is None:
        launcher=HERE/"stdio.py"
    out=queue.Queue()
    with (root/"MCP_STDERR.txt").open("xb") as err:
        proc=subprocess.Popen([sys.executable,"-IB","-X","utf8",str(launcher),"serve",str(root)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,cwd=root,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))

        def receive():
            for msg in proc.stdout:
                out.put(msg)
            out.put(None)
        reader=threading.Thread(target=receive,daemon=True)
        reader.start()

        def call(label, arguments=None, method="tools/call", refusal=None, tool_name="human_eye_scene_observe"):
            params=dict(name=tool_name,arguments=arguments) if method=="tools/call" else {}
            if method=="initialize":
                params=dict(protocolVersion="2024-11-05",capabilities={},
                            clientInfo={"name":"m4-observation-check","version":"1"})
            rpc_id=len(index)+1
            request=dict(jsonrpc="2.0",id=rpc_id,method=method,params=params)
            sent=canonical(request)+b"\n"
            start=time.perf_counter_ns()
            proc.stdin.write(sent)
            proc.stdin.flush()
            raw=out.get(timeout=30)
            stop=time.perf_counter_ns()
            need(raw is not None,"no_reply")
            parsed=json.loads(raw)
            need(parsed["id"]==rpc_id and "result" in parsed,"expected_mcp_result")
            result=parsed["result"]
            row=dict(label=label,id=rpc_id,tx_bytes=len(sent),tx_sha256=digest(sent),
                     rx_bytes=len(raw),rx_sha256=digest(raw),duration_ns=stop-start)
            saved=raw
            decoded=result
            if method=="tools/call":
                blocks=result["content"]
                decoded=json.loads(blocks[0]["text"])
                row.update(error=bool(result["isError"]),blocks=[b["type"] for b in blocks])
                if len(blocks)>1:
                    need(len(blocks)==2 and blocks[1]["type"]=="image"
                         and blocks[1]["mimeType"]=="image/png","extra_image")
                    encoded=blocks[1]["data"].encode("ascii")
                    need(base64.b64decode(encoded,validate=True)==verified(expected).read_bytes()
                         and raw.count(encoded)==1,"wrong_photo_bytes")
                    row["inline_image"]=expected
                    saved=raw.replace(encoded,b"<BASE64_OF_PINNED_IMAGE>")
                if row["error"]:
                    row["message"]=decoded.get("error")
            path=packets/("%03d"%rpc_id)
            path.mkdir()
            (path/"TX.bin").write_bytes(sent)
            (path/"RX.bin").write_bytes(saved)
            put(path/"INDEX.json",row)
            index.append(row)
            if method=="tools/call":
                need(row["error"]==(refusal is not None),"unexpected_status_"+label)
                if refusal:
                    need(refusal in row["message"] and len(blocks)==1, "wrong_reason_"+label)
                else:
                    need(decoded["geometry_edit_authorized"] is False and decoded["writes"]==0
                        and decoded["execution_authority"] is False and decoded["read_only"] is True,
                        "unexpected_authority")
                    need(not any(key in blocks[0]["text"] for key in (":\\",":/","registration_path")),
                         "source_path_exposed")
            return decoded
        try:
            yield call
        finally:
            forced=False
            if proc.stdin:
                proc.stdin.close()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                forced=True
                proc.terminate()
                proc.wait(timeout=10)
            reader.join(timeout=5)
            put(root/"MCP_CLOSED.json",dict(pid=proc.pid,returncode=proc.returncode,forced=forced,
                stdout_eof=not reader.is_alive() and out.qsize()==1 and out.get_nowait() is None,
                replies=index))
    need(data(root/"MCP_CLOSED.json")["stdout_eof"] and data(root/"MCP_EOF.json")["host_closed"]
         and proc.returncode==0 and not forced, "stdio_unclosed")


def sequence(plan, root):
    enabled=plan["enabled"]
    with blender(plan,root) as (port,ctrl):
        with endpoint(root,plan,port,enabled) as send:
            send("handshake",method="initialize")
            tools=send("catalog",method="tools/list")["tools"]
            offer=next(t for t in tools if t["name"]=="human_eye_scene_observe")
            need(("reference_strip" in json.dumps(offer))==enabled,"wrong_schema")
            send("unchanged_native",dict(query=dict(mode="native_appearance"),include_image=True),
                 refusal="native_appearance_render_configuration_unsupported")
            def photo(label):
                return send(label,dict(include_image=True,query=dict(mode="reference_strip")))["photo_ref"]
            def request(frame,y=610):
                return dict(include_image=False,
                    query=dict(mode="reference_strip",photo_ref=frame,origin_xy_px=[985,y]))
            if not enabled:
                send("old_rejects_strip",dict(include_image=True,query=dict(mode="reference_strip")),
                     refusal="query.mode")
            else:
                expired="registered_strip_photo_expired"
                stale="registered_strip_source_unavailable"
                invalid="registered_strip_invalid_request"
                one=photo("registered_original")
                first=send("first_measurement",request(one))
                need(first["observed_segments"]==15, "expected_clean_band")
                send("other_session",dict(request(one),session_id="new"),refusal=expired)
                send("bad_token",request("strip-photo:"+"0"*32),refusal=expired)
                send("extra_path",dict(request(one),path="elsewhere"),refusal=invalid)
                send("boolean",request(one,False),refusal=invalid)
                send("out_of_frame",request(one,1440),refusal=invalid)
                quarter=send("quarter_shift",request(one,610.25))
                need(first["evidence_ref"]!=quarter["evidence_ref"]
                    and first["anchor"]["triangle_index"]==quarter["anchor"]["triangle_index"]
                    and first["anchor"]["barycentric"]!=quarter["anchor"]["barycentric"],"point_substitution")
                alt=photo("renew_same_photo")
                need(alt!=one,"reissued_same_frame")
                send("superseded_ticket",request(one),refusal=expired)
                send("replacement_ok",request(alt))
                ctrl("reopen")
                send("same_bytes_new_epoch",request(alt),refusal=expired)
                live=photo("reissued_after_reopen")
                send("recovered",request(live))
                for action in ("foreground","camera","mesh","different"):
                    ctrl(action)
                    send(action+"_old_photo",request(live),refusal=stale)
                    ctrl("reopen")
                    send(action+"_restored_old",request(live),refusal=expired)
                    live=photo(action+"_new_photo")
                    state=send(action+"_new_ok",request(live))
                    need(state["anchor"]==first["anchor"] and state["segments"]==first["segments"]
                        and state["evidence_sha256"]==first["evidence_sha256"],"bad_recovery")
            need(not (root/"state.json").exists(),"state_written")
    rows=data(root/"MCP_CLOSED.json")["replies"]
    for x in rows:
        folder=root/"rpc"/("%03d"%x["id"])
        tx=(folder/"TX.bin").read_bytes()
        raw=(folder/"RX.bin").read_bytes()
        if "inline_image" in x:
            raw=raw.replace(b"<BASE64_OF_PINNED_IMAGE>",base64.b64encode(verified(x["inline_image"]).read_bytes()))
        need(len(tx)==x["tx_bytes"] and digest(tx)==x["tx_sha256"]
             and len(raw)==x["rx_bytes"] and digest(raw)==x["rx_sha256"],"mcp_changed")
    counts=dict(calls=len(rows)-2, images=sum("inline_image" in x for x in rows),
                tx=sum(r["tx_bytes"] for r in rows),rx=sum(r["rx_bytes"] for r in rows),
                expected_rejections=sum(r.get("error",False) for r in rows),
                host_requests=data(root/"WIRE.json")["checked"])
    put(root/"RESULT.json",counts)
    print(counts)


if __name__=="__main__":
    if sys.argv[1]=="serve":
        serve(Path(sys.argv[2]))
    else:
        sequence(data(Path(sys.argv[1])),Path(sys.argv[2]))
