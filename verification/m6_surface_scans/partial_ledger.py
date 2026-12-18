"""Audit intermediary refusals without assuming the service made all ten calls."""
import sys
from pathlib import Path
import json
from collections import Counter
from math import dist

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,verify,read,save,pin,loaded,ensure_isolated
import ledger


def partial(folder,record):
    ready,before,after,closed = [read(folder/(k+".json")) for k in ("READY","BEFORE","AFTER","BLENDER_CLOSED")]
    need(ready["pid"]==before["pid"]==closed["pid"] and not closed["forced"] and not closed["exit_code"])
    n = after["requests"]
    need(after==dict(before,requests=n))
    verify(read(folder/"PLAN.json")["current"])
    work = folder/"workspace"
    lines,profile,m6 = [read(work/(k+".json")) for k in ("REGION","PROFILE","M6")]
    owner = read(work/"m4_actual/OWNER_STDOUT.json")
    live,obs,seal = [loaded(owner[k]) for k in ("live","observation","seal")]
    need(obs["status"]=="observed" and all(seal[k]==owner[k] for k in ("live","observation")))
    need(profile["status"]=="unknown" and profile["reason"]=="m6_read_refused")
    need(live["tool_calls"]==len(live["rpc"])==lines["calls"]["m4"]==2)
    need(not any(loaded(k)["isError"] for k in live["rpc"]))
    operations = [v for v in m6["records"] if v["request"]["method"]=="tools/call"]
    need(m6["calls"]==len(operations)==lines["calls"]["m6"]==n-5 and len(operations) in (4,6,8,10))
    need(not (work/"STUDY.json").exists() and not (work/"STATE.json").exists()
         and not any((work/"delivery").iterdir()))
    for obj in (live,obs,lines,profile):
        need(obj["writes"]==0 and obj["read_only"] and not obj["geometry_edit_authorized"])
    commands = []
    for i in range(n):
        d = folder/("%02d"%(i+1))
        wire = pin(d/"RX.bin")
        sent = read(d/"SENT.json")
        need(sent["ok"] and sent["rx_bytes"]==wire["bytes"] and sent["rx_sha256"]==wire["sha256"])
        commands.append(read(d/"REQUEST.json")["command"])
    observed = []
    src = obs["current"]
    for i in range(0,len(operations),2):
        first,second = operations[i:i+2]
        for command in (first,second):
            p = command['request']['params']
            need(p["name"]=="human_eye_local_refine" and p["arguments"]["op"]=="measure_current_reference_point")
        photo,query = [json.loads(v["text"]) for v in (first,second)]
        request = second["request"]["params"]["arguments"]
        dx = [0,-2,-1,1,2][i//2]
        mid = obs["point"]["pixel"]
        need(request["photo_ref"]==photo["photo_ref"] and query["pixel"]==request["pixel"]
              and dist(query["pixel"],[mid[0]+352/13*dx,mid[1]])<1e-8)
        need(query["source_sha256"]==src["source"]["sha256"] and query["geometry_sha256"]==src["geometry_sha256"]
           and query["image_sha256"]==src["views"]["front"]["file"]["sha256"]
           and query["oblique_sha256"]==src["views"]["oblique"]["file"]["sha256"]
           and query["binding_sha256"]==photo["binding_sha256"] and not query["writes"]
           and query["read_only"] and not query["geometry_edit_authorized"]
           and query["repair_direction"]==query["historical_correspondence"]=="unknown")
        if not i:
            need(query["triangle"]==obs["point"]["triangle"]
                 and dist(obs["point"]["world_m"],query["world_m"])<.008e-3)
        if i+2<len(operations):
            need(query["status"]=="observed")
        else:
            need(query["status"]=="unknown" and query.get("triangle") is None)
        observed.append([dx,query["status"],query.get("reason")])
    if not record['succeeded_wrapper']:
        need("unexpected_count" in verify(record['launcher']['log']).read_text(encoding='utf8') and n<15)
    return dict(calls=lines["calls"],portable_host_reads=n,blender_requests=dict(Counter(commands)),
                reason=query["reason"],partial=observed,entered_scope=False,elapsed_s=record["launcher"]["elapsed_s"],
                analytic_wrapper_passed=record["succeeded_wrapper"],physical_exit=0,
                unchanged=True,writes=0,pid=ready["pid"],port=ready["port"])


def audit(root):
    source = pin(root/'trial01/MEASURED.json')
    slots = {}
    for key,v in loaded(source)['cases'].items():
        for role,slot in loaded(v)['receipts'].items():
            folder = verify(v).parent/role
            result = read(folder/'workspace/PROFILE.json')
            check = partial if result.get("reason")=="m6_read_refused" else ledger.inspect
            slots[key+"."+role] = check(folder,slot)
    return save(root/'LEDGER.json',dict(verified=slots,source=source,
         note="Original ledger stopped at H13 on partial M6 refusal. Records rechecked, no calls repeated."))


if __name__=="__main__":
    ensure_isolated()
    print(audit(Path(sys.argv[1]).resolve(strict=True)))
