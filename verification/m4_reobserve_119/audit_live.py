"""Closed-file verification only. No production imports, renderer or scene reads."""
from base64 import b64encode
from io import BytesIO
import json
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]),str(HERE),
                str(HERE.parent/"m4_m6_current_point_113"),str(HERE.parent/"m4_observation_118")]
from check_acceptance import (as_bytes, check_evidence, check_seal, digest, fetch, read,
                              require, unpack, verify_host)
from optics import Rays
from independent import audit
from fixture import decode_batch

ANGLES = (45,-45,90,-90,135,-135,180)


def close(a,b,tol=1e-10):
    return np.allclose(a,b,atol=tol,rtol=0)


def public_size(obj):
    text = json.dumps(obj, ensure_ascii=False, separators=(",",":"), allow_nan=False)
    return len(as_bytes([dict(role="user",content=[dict(type="text",text=text)])]))


def check_message(result, page, called, empty):
    old, body = result["before"],page["result"]
    require(body["domain"] == "front_trace_only" and page["schema"]=="m4.reobservation.v1"
            and set(body) == {"status","domain","new_photo","host_requests","read_only",
                            "geometry_edit_authorized","writes","reason"} |
                            ({"original_gap_indices","alternate_intervals"} if called else set()),
            "unexpected_public_detail")
    if called:
        require(not empty and body["status"] == "alternate_visible" and body["reason"]=="native_confirmed"
                and body["alternate_intervals"] == ["visible"]*4
                and old["line"]["status"]=="occluded","bad_confirmation")
    else:
        require("audit" not in page and "response" not in page and
                ((empty and body["reason"]=="no_confirmed_profile" and body["status"]=="unknown")
                 or (not empty and old["line"]["status"]=="visible" and body["status"]=="not_needed"
                     and body["reason"]=="already_visible")
                 or (not empty and old["line"]["status"]=="occluded" and body["status"]=="unknown"
                     and body["reason"] in ("no_supported_direction","ambiguous_blocker"))),
                "wrong_nonresponse")
    require(public_size(dict(old,recheck=body))==result["full_bytes"],"changed_cost")


def matrix_for(view, front, origin, turn):
    # An orthonormal basis change independent of the runtime's axis-angle formula.
    axis = np.array(front["world_camera"])[:3,2]
    axis = axis/np.linalg.norm(axis)
    x = np.eye(3)[np.argmin(np.abs(axis))]
    y = np.cross(axis,x)
    y /= np.linalg.norm(y)
    local = np.column_stack((np.cross(y,axis),y,axis))
    t = np.deg2rad(turn)
    spin = np.array([[np.cos(t),-np.sin(t),0],[np.sin(t),np.cos(t),0],[0,0,1]])
    R = local @ spin @ local.T
    pose = np.array(view["world_camera"],dtype=float)
    pose[:3,3] = origin+R@(pose[:3,3]-origin)
    pose[:3,:3] = R@pose[:3,:3]
    return pose


def ray_hits(mesh, cam, clip, measurements, sample, hit):
    """Replay each ray from its intended camera, all source triangles participate."""
    p = sample["point"]
    direct = measurements.hit(p["pixel"])
    require(direct and direct["face"] == p["triangle"] and
            close(direct["world"],sample["world_m"]) and
            close(direct["w"],p["barycentric"],1.e-7) and
            close(direct["depth"],p["depth_m"]),"different_hit")
    xf = np.array(cam["world_camera"],float)
    n = cam["full_resolution"][0]
    u,v = (np.array(p["pixel"])-n/2)*cam["scale"]/n
    a,b = [(xf@[u,-v,-z,1])[:3] for z in clip]
    length = np.linalg.norm(b-a)
    require(close(sample["ray"],[*a,*((b-a)/length),length]),"changed_ray")
    i = direct["face"]
    for tag,k in (("vertices","triangles"),("loops","triangle_loops"),
                  ("polygon","polygons"),("material","material_slots")):
        require(sample[tag]==hit[tag]==mesh[k][i].tolist(),"material_changed")
    distance = math.dist(hit["world_m"],sample["world_m"])*1000
    require(distance<=.008,"native_deviation")
    return distance


def wire_before(root, plan, before, op, binding, empty):
    work = root/"workspace"
    archive = read(work/"M6.json")
    n = 0 if empty else 10
    require(archive["calls"] == n and archive["transport"]=="in_process_live_spatial_mcp",
            "initial_transport")
    method = unpack(plan["owner"])
    install = unpack(method["installation"])
    if empty:
        require(archive["records"] == [] and not binding and op["point"] is None
                and not (work/"M4_LINE.json").exists(),"unexpected_handoff")
        original = read(root/"01"/"RX.bin")
        state = json.loads(original["result"]["result"].removeprefix("HUMAN_EYE_BLENDER_MCP:"))["result"]
        require(state["mesh_instance"]==before["mesh"],"mesh_changed")
        verify_host(root,plan,state,{},expected=4)
        return
    picture = fetch(op["current"]["views"]["front"]["file"])
    messages = {}
    for i,rec in enumerate(archive["records"],1):
        req = rec["request"]
        require(req["id"]==i and req["jsonrpc"]=="2.0","rpc_id")
        if i<3:
            require(req["method"]==("initialize" if i==1 else "tools/list"),"startup")
            continue
        blocks = [dict(type="text",text=rec["text"])]
        if i%2:
            require(rec["photo_sha256"]==digest(picture),"wrong_photo")
            blocks.append(dict(type="image",mimeType="image/png",data=b64encode(picture).decode("ascii")))
        result = dict(content=blocks,isError=False)
        require(digest(as_bytes(result))==rec["result_sha256"],"response_changed")
        messages[i] = req,result
    require(len(messages)==10,"missing_read")
    receipt = check_evidence(root,work,plan,before,install,messages,profile=True)
    require(receipt["first_layers"]==10,"not_verified")


def follow_wire(root,plan,live):
    io = root/"followup"
    sent = read(io/"SENT.json")
    tx,rx = (io/"TX.bin").read_bytes(),(io/"RX.bin").read_bytes()
    require(len(tx)==sent["tx_bytes"] and len(rx)==sent["rx_bytes"] and
            digest(tx)==sent["tx_sha256"] and digest(rx)==sent["rx_sha256"] and
            digest(fetch(plan["extra"]))==sent["template"], "changed_wire")
    request = decode_batch(tx,sent["template"],plan["current"]["path"])
    answer = json.loads(json.loads(rx)["result"]["result"].removeprefix("HUMAN_EYE_BLENDER_MCP:"))
    binding = live["binding_sha256"]
    require(answer["id"]==request["id"] and answer["protocol_version"]=="1.0" and
            request["params"]["binding_sha256"] == binding and
            sent["ok"]==("result" in answer),"changed_handoff")
    return request["params"]["rays"],answer,dict(tx=len(tx),rx=len(rx),host_ns=sent["elapsed_ns"])


def prove(root, plan, initial, live, profile, report):
    work = root/"workspace"
    obs, views = initial, initial["current"]["views"]
    with np.load(BytesIO(fetch(initial["current"]["native"])),allow_pickle=False) as data:
        mesh = dict(data)
    cameras = {k:next(v for v in live["binding"]["cameras"] if v["world_camera"]==view["world_camera"])
               for k,view in views.items()}
    original = audit(mesh,views,cameras,obs)
    line = read(work/"M4_LINE.json")
    require(line["observed_sha256"]==digest((work/"M4_OBSERVED.json").read_bytes())
            and line["proof"]["intervals"]==original["intervals"]
            and report["old"]==original["intervals"],"original_gap_changed")
    if plan["reload"]:
        rays,answer,report["wire"] = follow_wire(root,plan,live)
        require("result" not in answer and answer["error"]==dict(type="BlenderHostError",
                    message="registered_trace_unavailable",mutation_uncertain=False)
                and len(rays)==8 and not (work/"M4_REOBSERVED.json").exists(),
                "reused_document")
        return
    page = read(work/"M4_REOBSERVED.json")
    if "plan" not in page:
        require(original["intervals"]==["visible"]*4,"should_check")
        return
    P = page["plan"]
    require(page["binding_sha256"] == live["binding_sha256"],"other_binding")
    gaps = [i for i,v in enumerate(original["intervals"]) if v=="occluded"]
    require(gaps and [w["gap"] for w in line["proof"]["witnesses"]]==gaps,"wrong_gaps")
    if report["reason"]=="ambiguous_blocker":
        w, = line["proof"]["witnesses"]
        ids = [q["nearer_face"] for q in original["blocked"]]
        require(not P["attempts"] and len(ids)==2 and not P["samples"] and P["alternative"] is None and
                w["status"]=="unconfirmed_witness" and
                np.array_equal(*mesh["world"][mesh["triangles"][ids]]),"false_ambiguity")
        return

    steps = P["attempts"]
    center = np.asarray(profile["point"]["world_m"])
    require([k["turn_degrees"] for k in steps]==list(ANGLES[:len(steps)]),"wrong_order")
    report["examined"] = []
    for k,item in enumerate(steps):
        pose = matrix_for(views["oblique"],views["front"],center,item["turn_degrees"])
        virtual = dict(views["oblique"],world_camera=pose.tolist())
        candidate = dict(views,oblique=virtual)
        alt = audit(mesh,candidate,cameras,obs)
        vec = pose[:3,2]
        for name, key in (("front","angle_from_front"),("oblique","angle_from_oblique")):
            other = np.array(views[name]["world_camera"])[:3,2]
            measure = np.degrees(np.arccos(np.dot(vec,other)/(np.linalg.norm(vec)*np.linalg.norm(other))))
            require(abs(item[key]-measure)<1.e-9,"wrong_angle")
        require(alt["intervals"]==item["intervals"],"wrong_alternate")
        ok = alt["intervals"]==["visible"]*4
        require(ok==(k==len(steps)-1 and P["alternative"] is not None) and
                item["reason"]==("whole_trace_visible" if ok else "incomplete_trace"),"skipped_legal_direction")
        report["examined"].append(dict(turn=item["turn_degrees"],intervals=alt["intervals"]))
    if P["alternative"] is None:
        require(len(steps)==7 and report["reason"]=="no_supported_direction" and not P["samples"]
                and not (root/"followup").exists(),"wrong_stop")
        return
    use = P["alternative"]
    require(close(use["world_camera"],pose,1.e-13) and use["clip"]==cameras["oblique"]["clip"]
            and all(use[k]==views["oblique"][k] for k in ("full_resolution","scale")),
            "different_look")
    rays, answer,report["wire"] = follow_wire(root,plan,live)
    recorded = answer["result"]
    samples = P["samples"]
    require(page["response"]==recorded and recorded["binding_sha256"]==live["binding_sha256"]
            and recorded["read_only"] and not recorded["writes"] and not recorded["execution_authority"]
            and recorded["state_checks"]==2 and digest(as_bytes(rays))==recorded["rays_sha256"] and
            rays==[q["ray"] for q in samples] and len(rays)==len(recorded["hits"])==5+3*len(gaps),
            "wrong_native_batch")
    roles = [(tag,i) for i in gaps for tag in ("front","old_blocker")]+[
              ("station",i) for i in range(5)]+[("recovered",i) for i in gaps]
    require(roles==[(s["role"],s["index"]) for s in samples],"changed_roles")
    optics = dict(views,alternate=dict(use,crop=None))
    replay = {k:Rays(mesh,cam,cameras.get(k,use)["clip"]) for k,cam in optics.items()}
    errors, targets = [], {}
    for s,hit in zip(samples,recorded["hits"]):
        role,key = s["role"],s["index"]
        lens = dict(front="front",old_blocker="oblique").get(role,"alternate")
        errors.append(ray_hits(mesh,optics[lens],cameras.get(lens,use)["clip"],replay[lens],s,hit))
        if role=="station":
            original_point = profile["profile"]["stations"][key]["point"]
            require(close(original_point["world_m"],s["world_m"]) and
                    original_point["triangle"]==s["point"]["triangle"] and
                    close(original_point["barycentric"],s["point"]["barycentric"],1e-7),
                    "changed_station")
        elif role=="front":
            p = next(w for w in line["proof"]["witnesses"] if w["gap"]==key)
            require(close(p["trace_front"]["pixel"],s["point"]["pixel"]),"different_gap_point")
            targets[key] = s
        elif role=="old_blocker":
            p = targets[key]
            delta = np.array(p["world_m"])-s["world_m"]
            direction = replay["oblique"].direction
            require(np.linalg.norm(np.cross(delta,direction))<1.e-10 and
                    delta @ direction > .000008 and p["point"]["triangle"]!=s["point"]["triangle"],
                    "different_old_ray")
        else:
            p = targets[key]
            require(p["world_m"]==s["world_m"] and p["point"]["triangle"]==s["point"]["triangle"]
                    and close(p["point"]["barycentric"],s["point"]["barycentric"],1e-7),
                    "different_material")
    require(close(page["audit"]["native_error_mm"],errors) and
            page["result"]["original_gap_indices"]==gaps and page["audit"]["confirmed"],
            "wrong_errors")
    report.update(recovered_gaps=gaps,verified_rays=len(errors),peak_native_mm=max(errors),
                  angle=steps[-1]["angle_from_front"],delta_angle=steps[-1]["angle_from_oblique"])


def one(root):
    plan,result = read(root/"PLAN.json"),read(root/"RESULT.json")
    before, after, stopped = (read(root/n) for n in ("BEFORE.json","AFTER.json","BLENDER_CLOSED.json"))
    work = root/"workspace"
    for key in ("current","launcher","fixture","base_fixture","owner","source_pin","entrypoint","example"):
        fetch(plan[key])
    require(stopped["pid"]==before["pid"]==after["pid"] and stopped["exit_code"]==0 and not stopped["forced"]
            and not after["dirty"] and not after["auto_save"] and b"Blender quit" in (root/"BLENDER.log").read_bytes()
            and not (work/"STATE.json").exists() and not any((work/"delivery").iterdir()),"closure")
    if plan["reload"]:
        require(after==dict(read(root/"REOPENED.json"),requests=16) and before["file"]==after["file"] and
                all(before[k]!=after[k] for k in ("scene","obj","mesh")),"not_same_path_reload")
    else:
        require(after==dict(before,requests=result["host_calls"]),"changed_scene")
    initial,live = check_seal(work/"m4_actual",plan["owner"],plan["spec"]["current_reference"]["region_xyxy_px"])
    profile = read(work/"PROFILE.json")
    before_read = read(work/"M4_OBSERVED.json")
    for key, file in (("intent","INTENT"),("profile","PROFILE"),("seal","m4_actual/SEAL"),
                      ("observation","m4_actual/OBSERVATION"),("live","m4_actual/LIVE")):
        require(before_read[key+"_sha256"]==digest((work/(file+".json")).read_bytes()),"wrong_chain")
    call = (root/"followup").is_dir()
    empty = initial["status"]=="unknown"
    require(live["source"]==plan["current"] and live["host_port"]==read(root/"READY.json")["port"]
            and result["host_calls"]==after["requests"]==result["count_before"]+int(call)
            and result["count_before"]==(4 if empty else 15) and result["calls"]==dict(m4=2,m6=0 if empty else 10)
            and result["writes"]==0 and profile["writes"]==0 and not profile["geometry_edit_authorized"]
            and result["before"]["focus"]["choice"]==read(root/"PREPARED.json")["choice"]
            and result["before"]==dict(before_read["facts"],line=result["before"]["line"])
            and public_size(result["before"])==result["base_bytes"],
            "wrong_result")
    wire_before(root,plan,before,initial,live["binding"],empty)
    report = dict(outcome=result["before"]["focus"]["outcome"], host_requests=result["host_calls"],
                  probes=int(call), m4=2,consumer=result["calls"]["m6"],writes=0,
                  first_bytes=result["base_bytes"],seconds=result["seconds"],cold_seconds=result["total_seconds"],
                  old=None if empty else result["before"]["line"]["oblique_intervals"])
    if plan["reload"]:
        report["reason"] = result["rejected"]
    else:
        extra = read(work/"M4_REOBSERVED.json")
        check_message(result,extra,call,empty)
        require(extra["observed_sha256"]==digest((work/"M4_OBSERVED.json").read_bytes())
                and extra["line_sha256"]==(None if empty else digest((work/"M4_LINE.json").read_bytes()))
                and extra["result"]==result["extra"] and extra["result"]["host_requests"]==int(call)
                and extra["result"]["new_photo"] is False and extra["result"]["read_only"] is True
                and not extra["result"]["writes"] and not extra["result"]["geometry_edit_authorized"]
                and result["full_bytes"]<=1024,"bad_summary")
        report.update(reason=result["extra"]["reason"], public_bytes=result["full_bytes"],
                      check_seconds=result["elapsed"])
    if not empty:
        prove(root,plan,initial,live,profile,report)
    return report


def verify(home):
    batch = home/"live"
    index = read(batch/"FINISHED.json")
    lock = unpack(index["lock"])
    for item in lock["pins"]:
        fetch(item)
    require(len(index["rows"])==len(lock["cases"])==12,"incomplete_matrix")
    rows = {}
    for key,asset,mode,expected in lock["cases"]:
        row = index["rows"][key]
        fetch(row["log"])
        result = unpack(row["result"])
        plan = read(batch/key/"PLAN.json")
        require(row["exit"]==0 and result==read(batch/key/"RESULT.json") and
                plan["name"]==asset and plan["preset"]==mode and plan["reload"]==(key=="reopen"),
                "wrong_case")
        data = rows[key] = one(batch/key)
        data.update(expected=expected,met=data["reason"]==expected)
    logs = {k:one(home/k) for k in ("qualification","four")}
    total = list(rows.values())+list(logs.values())
    fields = ("m4","consumer","host_requests","probes","writes","verified_rays")
    counts = {k:sum(r.get(k,0) for r in total) for k in fields}
    counts.update(confirmed=sum(r["reason"]=="native_confirmed" for r in total),
                  windows=len(total),scheduled_outcomes=sum(r["met"] for r in rows.values()),
                  geometric_gaps=sum(len(r.get("recovered_gaps",[])) for r in total))
    return dict(totals=counts,matrix=rows,separate=logs)


if __name__=="__main__":
    root,dest = map(Path,sys.argv[1:])
    report = verify(root)
    with dest.open("x",encoding="utf8") as stream:
        json.dump(report,stream,allow_nan=False,indent=2)
    print(json.dumps(report["totals"]))
