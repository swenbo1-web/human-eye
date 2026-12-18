"""Receipt-only addendum for a refusal at the first M6 query. No new point or fallback."""
from pathlib import Path
from collections import Counter
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,verify,read,save,pin,loaded,ensure_isolated
import museum_register as mr

ORIGINAL='ef69dd3f3ad54055210f39a5915f33e8ddb78b9de7d930e7ca905b1f637353b8'
ordinary=mr.case


def first_stop(folder, record):
    ready,before,after,closed=[read(folder/(k+".json"))for k in ("READY","BEFORE","AFTER","BLENDER_CLOSED")]
    need(ready["pid"]==before["pid"]==closed["pid"]and not closed["forced"]and not closed["exit_code"])
    n=after['requests']
    need(after==dict(before,requests=n)and n==7 and not before["dirty"]and before["camera"]=="front")
    plan=read(folder/"PLAN.json")
    need(verify(plan['current'])==Path(before['file']))
    work=folder/'workspace'
    lines,profile,m6=[read(work/(k+".json"))for k in ("REGION","PROFILE","M6")]
    owner=read(work/"m4_actual/OWNER_STDOUT.json")
    live,obs,seal=[loaded(owner[k])for k in ("live","observation","seal")]
    need(obs["status"]=="observed"and all(seal[k]==owner[k]for k in ("live","observation")))
    need(profile["status"]=="unknown"and profile["reason"]=="m6_read_refused"and profile["point"]is None)
    need(live["tool_calls"]==len(live["rpc"])==lines["calls"]["m4"]==2)
    need(live['host_port']==ready['port']and live['source']==plan['current'])
    need(live['evidence_sha256']==owner['observation']['sha256'])
    need(not any(loaded(k)["isError"]for k in live["rpc"]))
    ops=[v for v in m6["records"]if v["request"]["method"]=="tools/call"]
    need(m6["calls"]==len(ops)==lines["calls"]["m6"]==n-5==2)
    need(not (work/"STUDY.json").exists()and not (work/"STATE.json").exists()
         and not any((work/"delivery").iterdir()))
    commands=[]
    for i in range(1,n+1):
        d=folder/("%02d"%i)
        wire=pin(d/"RX.bin")
        sent=read(d/"SENT.json")
        need(sent["ok"]and sent["rx_bytes"]==wire["bytes"]and sent["rx_sha256"]==wire["sha256"])
        commands.append(read(d/"REQUEST.json")["command"])
    photo,query=[json.loads(v["text"])for v in ops]
    arg=dict(session_id="owner-116",op="measure_current_reference_point")
    pixel=obs['point']['pixel']
    for rec,want in zip(ops,(arg,dict(arg,pixel=pixel,photo_ref=photo['photo_ref'])),strict=True):
        need(rec['request']['params']==dict(name="human_eye_local_refine",arguments=want))
    for x in (live,obs,lines,profile,photo,query):
        need(x["writes"]==0 and x["read_only"]and not x["geometry_edit_authorized"])
    src=obs['current']
    for x in (photo,query):
        need(x['source_sha256']==src['source']['sha256']==live['source']['sha256'])
        need(x['geometry_sha256']==src['geometry_sha256']and x['binding_sha256']==live['binding_sha256'])
        need(x['image_sha256']==src['views']['front']['file']['sha256']
             and x['oblique_sha256']==src['views']['oblique']['file']['sha256'])
        need(x['repair_direction']==x['historical_correspondence']=='unknown')
        need(x['frame']==before['frame']and x['region_xyxy_px']==live['selection']==[144,144,496,496])
    need(photo['status']=='photo_ready'and pixel==query['pixel']==[320,320])
    need(query['status']=='unknown'and query.get('triangle')is None and query.get('world_m')is None)
    need(query['reason']=='grazing_or_back_facing'and record['succeeded_wrapper'])
    return dict(calls=lines["calls"],portable_host_reads=n,blender_requests=dict(Counter(commands)),
                reason=query["reason"],partial=[[0,"unknown",query["reason"]]],entered_scope=False,
                elapsed_s=record["launcher"]["elapsed_s"],analytic_wrapper_passed=True,physical_exit=0,
                unchanged=True,writes=0,pid=ready["pid"],port=ready["port"])


def case(raw,name,dest,scenes):
    if name!='M341v':
        return ordinary(raw,name,dest,scenes)
    rec=loaded(raw)
    need(rec['stage']=='closed')
    wire=first_stop(mr.va.location(raw),rec['receipts']['base'])
    result=dict(status='no_profile',origin=raw,wire=wire)
    return dict(intake=result,eligible=[],status={},geometry={})


def run(root):
    m=root/'museum'
    need(pin(m/'validation/trial01/MEASURED.json')['sha256']==ORIGINAL)
    prev=m/'intake_001'
    fault=pin(prev/'M341v_FAULT.json')
    need('partial_ledger.py'in loaded(fault)['traceback'])
    saved=save(m/'REPAIR_REGISTER.json',dict(unchanged_source=ORIGINAL,earlier=fault,code=pin(Path(__file__)),
          notice="Validate the two-call refusal. Recompute offline registrations. No acquisitions."))
    mr.case=case
    mr.register(root,'intake_002')
    now=m/'intake_002'
    equal=[]
    for p in sorted(prev.glob('*.json')):
        if p.name in ('M341v_FAULT.json','LOCK.json'):
            continue
        a,b=[read(q)for q in (p,now/p.name)]
        if p.stem.startswith('M')and '_'not in p.stem:
            for q in (a,b):
                q.pop('seconds')
                for v in q['intake'].get('inputs',{}).values():
                    v.pop('assessment_s')
                    v['request'].pop('path')
        need(a==b,p.name)
        equal.append(p.name)
    print(save(now/'EQUAL.json',dict(resume=saved,matched=equal,charts=pin(now/'museum.json.gz'))))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True))
