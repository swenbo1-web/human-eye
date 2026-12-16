"""Post-closure verification. No service launches, historical data or selector calls."""
from base64 import b64encode
import json
from math import dist
from pathlib import Path
import sys

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab import BOX, P113, checked, load, pin, require, save
from verify_profile import station, trace_front
sys.path.insert(0, str(P113))
from audit import as_bytes, check_seal, digest, no_authority
from optics import Rays
from check_acceptance import verify_host, MEASURE


def records(work, src):
    raw = load(work/"M6.json")
    count = raw["calls"]
    rows = raw["records"]
    require(raw["transport"]=="in_process_live_spatial_mcp" and 0<=count<=10 and
            count%2==0 and len(rows)==(count+2 if count else 0), "tool count")
    wire={}
    for i,entry in enumerate(rows,1):
        tx = entry["request"]
        require(tx["id"]==i and tx["jsonrpc"]=="2.0","sequence")
        if i<=2:
            require(tx["method"]==("initialize" if i==1 else "tools/list"), "initialize")
            continue
        require(tx["method"]=="tools/call" and tx["params"]["name"]=="human_eye_local_refine",
                "wrong consumer")
        blocks=[dict(type="text",text=entry["text"])]
        if i%2:
            photo=checked(src["views"]["front"]["file"]).read_bytes()
            require(digest(photo)==entry["photo_sha256"],"different photograph")
            blocks.append(dict(type="image",mimeType="image/png",data=b64encode(photo).decode("ascii")))
        else:
            require("photo_sha256" not in entry,"extra image")
        reply=dict(content=blocks,isError=json.loads(entry["text"])["status"]=="unknown")
        require(digest(as_bytes(reply))==entry["result_sha256"], "raw response")
        wire[i]=tx,reply
    return wire


def public(wire,i,binding,src):
    value=json.loads(wire[i][1]["content"][0]["text"])
    no_authority(value)
    require(value["binding_sha256"]==binding and value["region_xyxy_px"]==BOX and
            value["image_sha256"]==src["views"]["front"]["file"]["sha256"] and
            value["oblique_sha256"]==src["views"]["oblique"]["file"]["sha256"] and
            value["source_sha256"]==src["source"]["sha256"] and
            value["geometry_sha256"]==src["geometry_sha256"] and
            value["repair_direction"]==value["historical_correspondence"]=="unknown","consumer scope")
    return value


def rejection(work,src):
    root=work/"m4_actual"
    item=load(root/"RPC_01.json")
    reason=load(root/"REJECTED.json")
    raw=dict(id=1,jsonrpc="2.0",result=dict(isError=True,content=[dict(type="text",text=item["text"])]))
    refusal=json.loads(item["text"])
    require(item["isError"] and item["images"]==[] and
            item["canonical_reply_sha256"]==digest(as_bytes(raw)) and
            refusal["error"]==reason["reason"]=="topology_mismatch" and
            not refusal["execution_authority"] and not refusal["host_mutation_started"] and
            not (root/"RPC_02.json").exists() and not (root/"OBSERVATION.json").exists() and
            not records(work,src), "rejection")
    with np.load(checked(src["native"]),allow_pickle=False) as z:
        ids=np.sort(z["triangles"],axis=1)
        duplicates=len(ids)-len(np.unique(ids,axis=0))
        require(duplicates>0 and (ids[:,1:]>ids[:,:-1]).all(), "not repeated triangles")
    return dict(status="registration_rejected",reason=reason["reason"],duplicates=duplicates,
                m4_calls=1,m6_calls=0,host_calls=0,writes=0,observed=False,confirmed=False,
                verified_stations=0,primary_verified=False)

def measure(root, plan, src, arrays, obs, live, answer, wire):
    calls=len(wire)
    stats=dict(verified_stations=0,primary_verified=False,independent_peak_mm=0.,host_peak_mm=0.,
               path_faces=0,submitted_stations=calls//2, observed=obs["status"]=="observed",
               confirmed=answer["status"]=="confirmed_current_point",status=answer["status"])
    if obs["status"]=="unknown":
        require(calls==0 and not stats["confirmed"] and
                answer["reason"]=="no_current_primary" and answer["point"] is None,"silent fallback")
        return dict(stats,reason=obs["reason"])
    require(calls in (2,4,6,8,10) and obs["point"]["role"]=="primary","unexpected delivery")
    binding=live["binding"]
    photos=src["views"]
    cameras={cam["name"]:cam for cam in binding["cameras"]}
    require(set(cameras)=={"front","oblique"},"camera roles")
    for role,view in photos.items():
        require(view["world_camera"]==cameras[role]["world_camera"] and
                view["scale"]==cameras[role]["scale"] and view["full_resolution"]==[640,640],
                "camera mismatch")
    rays={k:Rays(arrays,v,cameras[k]["clip"]) for k,v in photos.items()}
    section=obs["profile"]
    stats["path_faces"]=trace_front(arrays,cameras["front"],photos["front"],section)
    stats["producer_peak_mm"]=station(rays,arrays,obs["point"],receiver=False)
    require(len(section["stations"])==5 and obs["point"]["pixel"]==section["stations"][2]["pixel"],
            "primary identity")
    axis="xy".index(section["image_axis"])
    focus=obs["point"]["pixel"]
    if plan["control"]=="horizontal_center":
        require(focus==[320.,320.] and axis==0,"wrong control")
    for j,item in enumerate(section["stations"]):
        position=item["pixel"]
        require(abs(position[axis]-focus[axis]-(j-2)*352./13)<1e-10 and
                position[1-axis]==focus[1-axis] and all(144<=p<496 for p in position),"profile extent")
        hit=rays["front"].hit(position)
        require(hit is not None and hit["face"]==item["triangle"] and
                abs(hit["depth"]-item["depth_m"])<=1e-9, "front station")
    if stats["confirmed"]:
        require(calls==10 and answer["point"]==answer["profile"]["stations"][2]["point"] and
                answer["binding_sha256"]==live["binding_sha256"] and
                answer["delta_mm"]<=.008,"missing confirmation")
    else:
        require(answer["point"] is None, "partial should be unknown")
    args=dict(session_id=plan["spec"]["session_id"],op=MEASURE)
    fresh=set()
    for pair, idx in enumerate([2,0,1,3,4][:calls//2]):
        tx=3+2*pair
        s=section["stations"][idx]
        photo=public(wire,tx,live["binding_sha256"],src)
        point=public(wire,tx+1,live["binding_sha256"],src)
        require(wire[tx][0]["params"]["arguments"]==args and photo["status"]=="photo_ready" and
                photo["photo_ref"] not in fresh and
                wire[tx+1][0]["params"]["arguments"]==dict(args,pixel=s["pixel"],photo_ref=photo["photo_ref"])
                and point["pixel"]==s["pixel"],"wrong measurement request")
        fresh.add(photo["photo_ref"])
        if point["status"]=="unknown":
            require(not stats["confirmed"] and pair+1==calls//2,"read past unknown")
            stats["reason"]=point["reason"]
            break
        check=station(rays,arrays,point,receiver=True)
        require(point["triangle"]==s["triangle"],"wrong triangle")
        stats["independent_peak_mm"]=max(stats["independent_peak_mm"],check)
        stats["host_peak_mm"]=max(stats["host_peak_mm"],*(point[k]["native_hit_error_mm"] for k in rays))
        if idx==2:
            p=obs["point"]
            stats["primary_verified"]=True
            stats["primary_mm"]=dist(point["world_m"],p["world_m"])*1000.
            require(stats["primary_mm"]<=.008 and
                    all(p[k]==point[k] for k in ("triangle","pixel","polygon","loop_indices","ordered_vertices",
                                                 "material_slot")), "wrong primary")
        if stats["confirmed"]:
            delivered=answer["profile"]["stations"][idx]
            require(delivered["origin"]==("primary" if idx==2 else "front_station") and
                    set(delivered["point"])==set(answer["point"]) and
                    all(point[k]==v for k,v in delivered["point"].items()),"returned different profile")
        stats["verified_stations"]+=1
    require(stats["confirmed"]==(stats["verified_stations"]==5), "unexpected measurement count")
    return stats

def inspect_one(root,job,rc):
    plan=load(root/"PLAN.json")
    work=root/"workspace"
    m4=work/"m4_actual"
    before=load(root/"BEFORE.json")
    after=load(root/"AFTER.json")
    closed=load(root/"BLENDER_CLOSED.json")
    ready=load(root/"READY.json")
    require(before["pid"]==ready["pid"]==closed["pid"] and not closed["forced"] and
            closed["exit_code"]==0 and b"Blender quit" in (root/"BLENDER.log").read_bytes() and
            not before["auto_save"] and not before["dirty"] and
            after==dict(before,requests=after["requests"]) and
            not (work/"STATE.json").exists() and not any((work/"delivery").iterdir()),"shutdown or write")
    owner=load(plan["owner"])
    reg=load(owner["registration"])
    src=load(job["current"]["source"])
    require(reg["current"]==src and reg.get("focus_policy","chord")==job["policy"] and
            owner["installation"]==job["installation"] and
            reg["capture"]==job["current"]["capture"] and reg["closed"]==job["current"]["closed"],
            "other registration")
    require(plan["current"]==dict(src["source"],path=str(work/"input.blend")) and
            checked(src["source"]).read_bytes()==checked(plan["current"]).read_bytes(),"wrong source")
    require(all(checked(src["views"][k]["file"]).read_bytes()==(work/(k+".png")).read_bytes()
                for k in ("front","oblique")), "changed workspace")
    if rc!=0:
        require(after["requests"]==0,"failed after host calls")
        return rejection(work,src)
    result=load(root/"RESULT.json")
    pins=load(m4/"OWNER_STDOUT.json")
    seal=load(pins["seal"])
    require(pins["seal"]==pin(m4/"SEAL.json") and
            all(pins[k]==seal[k] for k in ("observation","live","status")), "owner receipt")
    obs,live=check_seal(m4,plan["owner"],BOX)
    wire=records(work,src)
    answer=load(result["response"])
    no_authority(answer)
    require(answer["repair_direction"]==answer["historical_correspondence"]=="unknown" and
            result["response"]==pin(work/"PROFILE.json") and
            result["calls"]==[2,len(wire)] and result["writes"]==0,"role escalation")
    first=load(root/"01/RX.bin")
    binding=json.loads(first["result"]["result"].removeprefix("HUMAN_EYE_BLENDER_MCP:"))["result"]
    require(live["source"]==plan["current"] and live["host_port"]==ready["port"]
            and binding["mesh_instance"]==before["mesh"]
            and list(binding["identity"]["object_instances"].values())==[str(before["obj"])]
            and binding["source_sha256"]==src["source"]["sha256"],"scene binding")
    if obs["point"] is not None:
        require(binding==live["binding"] and digest(as_bytes(binding))==live["binding_sha256"] and
                obs["work"].get("policy","chord")==job["policy"] and obs["work"]["front_probes"]==169 and
                obs["work"]["checked_profiles"]<=12,"different runtime selection")
    expected=(5 if obs["point"] else 4)+len(wire)
    require(after["requests"]==result["host_calls"]==expected,"host count")
    verify_host(root,plan,binding,wire,expected=expected)
    with np.load(checked(src["native"]),allow_pickle=False) as data:
        arrays=dict(data)
    for k,v in arrays.items():
        require(binding["arrays"][k]==dict(shape=list(v.shape),dtype=v.dtype.str,sha256=digest(v.tobytes())),
                "current array")
    optics=measure(root,dict(plan,control=job["policy"]),src,arrays,obs,live,answer,wire)
    return dict(**optics,host_calls=expected,m4_calls=2,m6_calls=len(wire),writes=0,
                m4_elapsed_ns=sum(live["elapsed_ns"].values()),review_ns=result["review_ns"],
                elapsed_ns=result["elapsed_ns"],epoch=binding["identity"]["document_epoch"],
                profile=result["response"]["sha256"],observation=pins["observation"]["sha256"])


def main(path, sig, destination):
    index=pin(path/"RUN_FINISHED.json")
    end=load(index)
    require(sig==end["freeze"]["sha256"],"different method")
    freeze=load(end["freeze"])
    for item in freeze["protocol"]:
        checked(item)
    result={}
    errors={}
    for name,entry in end["jobs"].items():
        done=load(entry)
        checked(done["log"])
        require(done["job"]==freeze["tasks"][name],"different slot")
        job=load(done["job"])
        try:
            summary=inspect_one(path/"runs"/name,job,done["returncode"])
            result[name]=dict(summary,driver_ns=done["ended_ns"]-done["started_ns"])
        except Exception as exc:
            errors[name]=str(exc)
        if len(result)+len(errors) in (5,60,120,180,240):
            print("verified",len(result),"errors",len(errors),list(errors.values())[:1],flush=True)
    print(save(destination,dict(source=index,audit=pin(Path(__file__)),geometry=pin(Path(__file__).with_name("verify_profile.py")),
               results=result,errors=errors)))
    require(not errors,"verification incomplete")


if __name__=="__main__":
    path=Path(sys.argv[1])/"formal"
    main(path,sys.argv[2],path/sys.argv[3])
