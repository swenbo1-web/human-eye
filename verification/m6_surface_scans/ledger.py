"""Separate raw task returns from the previous analytic driver's expected request count."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import read,pin,loaded,save,verify,need,ensure_isolated


def inspect(folder,record):
    ready,before,after,closed = [read(folder/(k+".json")) for k in ("READY","BEFORE","AFTER","BLENDER_CLOSED")]
    need(ready["pid"]==before["pid"]==closed["pid"] and not closed["forced"] and closed["exit_code"]==0)
    n = after["requests"]
    need(after==dict(before,requests=n))
    spec = read(folder/"PLAN.json")
    verify(spec["current"])
    work = folder/"workspace"
    m4 = work/"m4_actual"
    line = read(work/"REGION.json")
    profile = read(work/"PROFILE.json")
    owner = read(m4/"OWNER_STDOUT.json")
    live = loaded(owner["live"])
    obs = loaded(owner["observation"])
    manifest = loaded(owner["seal"])
    need(all(manifest[k]==owner[k] for k in ("live","observation")))
    m4_commands = [loaded(k) for k in live["rpc"]]
    need(len(m4_commands)==line["calls"]["m4"]==live["tool_calls"]==2)
    need(not any(x["isError"] for x in m4_commands))
    for info in (profile,line,live,obs):
        need(info["writes"]==0 and info["read_only"] and not info["geometry_edit_authorized"])
    need(not (work/"STATE.json").exists() and not any((work/"delivery").iterdir()))
    m6 = read(work/"M6.json")
    operations = [v for v in m6["records"] if v["request"]["method"]=="tools/call"]
    need(m6["calls"]==len(operations)==line["calls"]["m6"])
    native_commands = []
    for j in range(1,n+1):
        d = folder/("%02d"%j)
        tx,rx = read(d/"REQUEST.json"),pin(d/"RX.bin")
        sent = read(d/"SENT.json")
        need(sent["ok"] and sent["rx_bytes"]==rx["bytes"] and sent["rx_sha256"]==rx["sha256"])
        native_commands.append(tx["command"])
    if obs["status"]=="unknown":
        need(n==4 and live["binding"] is None and len(operations)==0 and not (work/"STUDY.json").exists())
        need(not record["succeeded_wrapper"] and
             "changed_scene_or_unclean_exit" in verify(record["launcher"]["log"]).read_text(encoding="utf8"))
        cause = obs["reason"]
    else:
        need(n==15 and len(operations)==10 and record["succeeded_wrapper"])
        rows = profile["profile"]["stations"]
        mapped = {tuple(st["point"]["pixel"]):st["point"] for st in rows}
        for i in range(0,10,2):
            first,second = operations[i:i+2]
            for raw in (first,second):
                params = raw["request"]["params"]
                need(params["name"]=="human_eye_local_refine" and
                     params["arguments"]["op"]=="measure_current_reference_point")
            photo,point = (json.loads(r["text"]) for r in (first,second))
            call = second["request"]["params"]["arguments"]
            given = mapped.pop(tuple(point["pixel"]))
            src = obs["current"]
            need(call["photo_ref"]==photo["photo_ref"] and point["pixel"]==call["pixel"] and
                 all(point[k]==v for k,v in given.items()) and point["status"]=="observed"
                 and point["source_sha256"]==src["source"]["sha256"]
                 and point["geometry_sha256"]==src["geometry_sha256"]
                 and point["image_sha256"]==src["views"]["front"]["file"]["sha256"]
                 and point["oblique_sha256"]==src["views"]["oblique"]["file"]["sha256"]
                 and point["binding_sha256"]==photo["binding_sha256"] and not point["writes"]
                 and point["read_only"] and not point["geometry_edit_authorized"]
                 and point["repair_direction"]==point["historical_correspondence"]=="unknown")
        need(not mapped)
        study = read(work/"STUDY.json")
        cause = study.get("reason",study["status"])
    return dict(calls=line["calls"],portable_host_reads=n,blender_requests=dict(Counter(native_commands)),
                reason=cause,entered_scope=(len(operations)>0),elapsed_s=record["launcher"]["elapsed_s"],
                analytic_wrapper_passed=record["succeeded_wrapper"],physical_exit=0,
                unchanged=True,writes=0,pid=ready["pid"],port=ready["port"])


def offline(measured,output):
    data = loaded(measured)
    slots = {}
    for k,md in data["cases"].items():
        root = verify(md).parent
        for lab,slot in loaded(md)["receipts"].items():
            slots[k+"."+lab] = inspect(root/lab,slot)
    print(save(output,dict(verified=slots,source=measured)))
    print(len(slots),Counter(e["reason"] for e in slots.values()))


if __name__=="__main__":
    ensure_isolated()
    offline(pin(Path(sys.argv[1])),Path(sys.argv[2]))
