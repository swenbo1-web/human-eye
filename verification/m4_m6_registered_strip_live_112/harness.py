"""Owner-only verification harness. No dependency on a running desktop Blender."""
from contextlib import contextmanager
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from reader import canonical,digest,pin,read,need,put,verified


def data(path):
    return json.loads(path.read_bytes())


def templates(site, commands):
    sys.path.insert(0,str(site))
    from human_eye_plugin.blender_mcp_host import BlenderMCPHost
    host=BlenderMCPHost(site,port=12345)
    try:
        result={}
        for ready in (False,True):
            host._resident_ready=ready
            for command in commands:
                params=dict(deadline_ns=1)
                if command=="capture_registered_strip_state":
                    params.update(document_path_sha256="0"*64)
                raw=host._code(command, params,"a"*32).split("\n")
                raw[1]="<request>"
                key=digest("\n".join(raw).encode("utf8"))
                result[key]=dict(command=command,resident=ready)
        return result
    finally:
        host.close()


def expect_file(proc, path):
    cutoff=time.monotonic()+45
    while not path.exists():
        need(proc.poll() is None and time.monotonic()<cutoff, "host_unavailable_"+path.name)
        time.sleep(.025)
    return data(path)


@contextmanager
def blender(plan, root):
    root.mkdir(parents=True,exist_ok=False)
    site=Path(plan["site"])
    saved=dict(plan,templates=templates(site,plan["commands"]),
               host=pin(site/"human_eye_plugin"/"blender_host.py"))
    put(root/"PLAN.json",saved)
    cmd=[str(verified(plan["blender"])),"--background","--factory-startup","--disable-autoexec",
         "--python-exit-code","17","--python",str(verified(plan["fixture"])),"--",str(root)]
    with (root/"BLENDER.log").open("xb") as log:
        before=time.perf_counter()
        proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                              cwd=root,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        count=0
        def control(name):
            nonlocal count
            path=root/("CTRL_%02d.json"%count)
            tmp=path.with_suffix(".sending")
            put(tmp,name)
            tmp.rename(path)
            count+=1
            reply=expect_file(proc,root/("ACK_%02d.json"%(count-1)))
            need(reply["operation"]==name and reply["pid"]==proc.pid,"wrong_control_receipt")
            return reply
        forced=False
        try:
            ready=expect_file(proc,root/"READY.json")
            need(ready["pid"]==proc.pid,"wrong_blender")
            yield ready["port"],control
        finally:
            try:
                if proc.poll() is None and (root/"READY.json").exists():
                    control("finish")
            finally:
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    forced=True
                    proc.terminate()
                    proc.wait(timeout=10)
                put(root/"CLOSED.json",dict(pid=proc.pid,returncode=proc.returncode,
                    elapsed_s=time.perf_counter()-before,forced=forced,cmd=cmd))
    need(proc.returncode==0 and not forced and b"Blender quit" in (root/"BLENDER.log").read_bytes(),
         "host_close_failure")
    verify_wire(root)


def verify_wire(root):
    records=[]
    sent=data(root/"FINISH.json")
    plan=data(root/"PLAN.json")
    for i in range(1,sent["requests"]+1):
        folder=root/"tcp"/("%03d"%i)
        w=data(folder/"SENT.json")
        req=data(folder/"REQUEST.json")
        # Losslessly reconstruct original production requests from the first
        # instance of each immutable source template and a typed request.
        tpl=data(root/"tcp"/("template-"+w["template"]+".bin"))
        code=tpl["params"]["code"].split("\n")
        code[1]="<request>"
        need(digest("\n".join(code).encode())==w["template"],"template_changed")
        need(plan["templates"][w["template"]]["command"]==req["command"]==w["command"],"wrong_command")
        order={"document_path_sha256":0,"deadline_ns":1,"pose_history":2}
        fields=sorted(req["params"],key=order.__getitem__)
        params={k:req["params"][k] for k in fields}
        msg=dict(id=req["id"],command=req["command"],params=params)
        code[1]="_request = _json.loads("+repr(json.dumps(msg,separators=(",",":")))+")"
        tpl["params"]["code"]="\n".join(code)
        raw=json.dumps(tpl,separators=(",",":")).encode("utf8")
        need(digest(raw)==w["tx_sha256"] and len(raw)==w["tx_bytes"],"wrong_tx")
        rx=(folder/"REPLY.bin").read_bytes()
        need(digest(rx)==w["rx_sha256"] and len(rx)==w["rx_bytes"],"wrong_rx")
        response=json.loads(rx)["result"]["result"].removeprefix("HUMAN_EYE_BLENDER_MCP:")
        result=json.loads(response)
        need(result["id"]==msg["id"] and ("result" in result)==w["success"],"wrong_response")
        records.append(dict(index=i, command=req["command"], id=req["id"], success=w["success"],
            reason=result.get("error",{}).get("message"), observed=digest(canonical(result["result"]))
            if w["success"] else None,elapsed_ms=(w["done_ns"]-w["called_ns"])/1.e6))
    put(root/"WIRE.json",dict(records=records,checked=len(records)))


def one(plan, port, root, xy, expected=True):
    spec=read(plan["binding"])
    cmd=[sys.executable,"-IB",str(verified(spec["reader"])),"--binding-sha256",
         plan["binding"]["sha256"],"--port",str(port),"--current-file",plan["current"]["path"],
         "--out",str(root)]
    start=time.perf_counter()
    value=subprocess.run(cmd,input=canonical({"origin_xy_px":xy})+b"\n",
                         cwd=root.parent,capture_output=True,timeout=70)
    elapsed=time.perf_counter()-start
    put(root.parent/(root.name+"_EXIT.json"), dict(returncode=value.returncode,cmd=cmd,
        stdout=value.stdout.decode("utf8","replace"),stderr=value.stderr.decode("utf8","replace"),elapsed_s=elapsed))
    need((value.returncode==0)==expected, "unexpected_reader_status_"+root.name)
    if expected:
        entry=json.loads(value.stdout)
        for key in ("seal","observation","live"):
            verified(entry[key])
        receipt=read(entry["live"])
        need(receipt["evidence_sha256"]==entry["observation"]["sha256"] and
             digest(canonical(receipt["binding"]))==receipt["binding_sha256"] and
             receipt["selection"]==xy, "owner_binding_rejected")
        return receipt["observed_segments"]
    need(not any((root/n).exists() for n in ("SEAL.json","OBSERVATION.json","LIVE.json")),
         "unexpected_published_evidence")
    return data(root/"REJECTED.json")["reason"]


def single(plan, root):
    with blender(plan,root) as (port,control):
        results={"primary":one(plan,port,root/"original",[985,610])}
        if plan["case"]=="nasal":
            control("foreground")
            results["foreground"]=one(plan,port,root/"foreground",[985,610],False)
            control("different")
            results["different"]=one(plan,port,root/"different",[985,610],False)
            control("reopen")
            results["quarter"]=one(plan,port,root/"fraction",[985,610.25])
    put(root/"RESULT.json",results)
    print(results)


if __name__=="__main__":
    cfg=json.loads(Path(sys.argv[1]).read_bytes())
    single(cfg,Path(sys.argv[2]))
