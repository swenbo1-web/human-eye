"""Read locked files only. Reuse the independent optical validator and 115 physical criterion."""
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent/"m4_assisted_inspection_115"))
from batch import verify, put, pin, read, check, need
from score import physical_line, audit_kit
from optics import Rays

BOX = [144, 144, 496, 496]
KINDS = ("matched", "agent")


def tight(obj):
    return len(json.dumps(obj, ensure_ascii=False, separators=(",",":"), allow_nan=False).encode("utf8"))


def table(mesh, src, displacement):
    """65 offline front rays. These do not certify a whole profile or issue a second option."""
    rays = Rays(mesh, src["views"]["front"], (.01,.9))
    def axis(t):
        return float(144+352*Fraction(2*t+1,26))
    cells = {}
    for j in range(2,11,2):
        for i in range(13):
            hit = rays.hit([axis(i),axis(j)])
            value = None
            if hit is not None:
                value = float(hit["w"] @ displacement[mesh["triangles"][hit["face"]]])
            cells[i,j] = value
    return {(x,y):[cells[x+s,y] for s in range(-2,3)]
            for x in range(2,11,2) for y in range(2,11,2)}


def possible(grid, peak, K):
    """An upper bound using privileged changed vertices, without any ranking."""
    mask = lambda d: d is not None and d*peak>0 and abs(d)>=abs(peak)/2 and abs(d)>.008
    options = [[bool(mask(d)) for d in row] for key,row in grid.items() if set(key)<=K]
    return dict(centres=len(options), primary_count=sum(m[2] for m in options),
                any_count=sum(any(m) for m in options),
                adjacent_count=sum(any(a and b for a,b in zip(m,m[1:])) for m in options))


def per_arm(home, arm, case, raw, key, lock, mesh, src, delta, peak, grid):
    actual = key
    if arm=="matched" and key is not None:
        actual=[max(4, min(8,i)) for i in key]
    if case not in raw:
        need(arm=="matched" and lock["failures"][case]=="no_valid_intent", "missing_original")
        return dict(status="not_dispatched", calls=[0,0], host_calls=0)
    path = home/arm/case
    files=raw[case]
    for rel, item in files.items():
        need(pin(path/rel)==item, "raw_mismatch")
    done = read(lock["terminals"][case])
    check(done["log"])
    take=lambda p:read(files[p])
    rpc1=take("cold/workspace/m4_actual/RPC_01.json")
    frame=json.loads(rpc1["text"])
    wire=take("interaction/WIRE.json")
    need(wire["original"]==frame["image_sha256"]==src["views"]["front"]["file"]["sha256"]
         and frame["menu"]["region_xyxy_px"]==BOX and frame["menu"]["axis"]=="x",
         "different_image_or_scope")
    out=dict(adapter=wire["format"], structured=wire["structured"], original_bytes=src["views"]["front"]["file"]["bytes"],
             prompt_bytes=wire["prompt_bytes"], transfer_bytes=wire["transfer_bytes"],
             process_s=done["elapsed_s"])
    if done["code"] != 0:
        need(arm=="agent" and case in lock["failures"] and
             take("cold/workspace/M6.json")["calls"]==0 and
             "cold/workspace/m4_actual/RPC_02.json" not in files, "unrecorded_failure")
        return dict(out,status=lock["failures"][case],calls=[1,0],host_calls=2)
    result=take("cold/RESULT.json")
    review=take("cold/workspace/REGION.json")
    report=review["numbers"]
    profile=take("cold/workspace/PROFILE.json")
    obs=take("cold/workspace/m4_actual/OBSERVATION.json")
    live=take("cold/workspace/m4_actual/LIVE.json")
    a=audit_kit(path/"cold","profile")
    audit=home.parent/"audit"/arm
    audit.mkdir(parents=True,exist_ok=True)
    audit_file=audit/(case+".json")
    if audit_file.exists():
        need(read(pin(audit_file))==a,"audit_drift")
    else:
        put(audit_file,a)
    selection=live["selection_receipt"]
    reply=take("interaction/ANSWER.json")
    label=reply["choice"] if wire["structured"] else reply
    expected=dict(choice=label, menu_id=frame["menu"]["menu_id"])
    need(obs["current"]==src and obs["request"]==dict(region_xyxy_px=BOX) and
         live["selection"]==BOX and take("interaction/HOST.json")==expected and
         selection==dict(expected,grid_xy=actual) and obs["work"]["selection"]==selection and
         obs["work"]["front_probes"]==(5 if actual else 0) and
         obs["work"]["policy"]==("assisted_grid" if arm=="agent" else "assisted_horizontal"),
         "different_choice_or_budget")
    brief=take("cold/workspace/BRIEF.json")
    summary,pages=brief["summary"], brief["pages"]
    need(report["current"]==pages["stations"]["current"] and
         summary["estimate"] is summary["reference"] is None and
         all(x["status"]==report["status"] and x["health"]=="unknown" and
             x["read_only"] is True and x["geometry_edit_authorized"] is x["trial_authorized"] is False
             and x["writes"]==0 for x in [summary,report,*pages.values()]), "snapshot_mismatch")
    need(a["m4_calls"]==2 and a["m6_calls"]==result["calls"][1] and
         a["host_calls"]==result["host_calls"] and a["writes"]==0,"call_audit")
    out.update(status=report["status"],grid=actual, calls=result["calls"],host_calls=a["host_calls"],
               waiting_s=take("interaction/COST.json")["wait_ns"]*1.e-9,
               numbers_bytes=tight(report),summary_bytes=tight(summary),
               all_pages_bytes=tight(summary)+sum(map(tight,pages.values())),
               stations_bytes=tight(pages["stations"]))
    if report["current"] is None:
        need(profile["point"] is None and a["m6_calls"]==0, "unexpected_partial")
        out["status"]=obs["reason"]
        return out
    physical=physical_line(report,profile,obs,mesh,delta,peak)
    need(len(physical["signed_delta_mm"])==5 and all(
        y is not None and abs(x-y)<1.e-8
        for x,y in zip(physical["signed_delta_mm"],grid[tuple(actual)])), "wrong_grid_delta")
    need(summary["primary"]["index"]==2 and
         summary["primary"]["depth_mm"]==report["current"]["stations"][2]["depth_mm"]
         and summary["primary"]["minus_chord_mm"]==physical["chord_mm"], "wrong_primary")
    out.update(physical, path_faces=a["optical_audit"]["path_faces"],
               worst_native_error_mm=a["host_peak_mm"],
               independent_error_mm=a["independent_peak_mm"])
    del out["primary_pixel"]
    return out


def score(root, frozen, agent, matched):
    state=verify(root, frozen)
    home=root/"study"
    keys=dict(agent=agent,matched=matched)
    locks={}
    raw={}
    for arm in KINDS:
        fp=pin(home/(arm.upper()+"_LOCK.json"))
        need(fp["sha256"]==keys[arm],"unlocked_answers")
        lock=read(fp)
        need(lock["frozen"]==frozen, "crossed_run")
        check(lock["audit"])
        locks[arm]=lock
        raw[arm]=read(lock["records"])
    names=state["order"]
    sources=read(state["cases"])
    group=pin(home/"inputs/EVALUATOR_ONLY.json")
    need(group["sha256"]==state["draw_commitment"], "different_draw")
    draw=read(group)
    def current(name):
        src=read(sources[name]["source"])
        with np.load(BytesIO(check(src["native"])),allow_pickle=False) as f:
            return src,{k:f[k] for k in f.files}
    clean={d["carrier"]:current(k)[1] for k,d in draw.items() if not d["sign"]}
    need(len(clean)==10,"controls")
    scored=[]
    for name in names:
        d=draw[name]
        src,mesh=current(name)
        rest=clean[d["carrier"]]
        need(set(rest)==set(mesh) and all(np.array_equal(rest[k],v) for k,v in mesh.items() if k!="world")
             and np.array_equal(rest["world"][:,:2],mesh["world"][:,:2]),"material_identity")
        delta=1000.*(rest["world"][:,2]-mesh["world"][:,2])
        peak=float(delta[int(np.argmax(abs(delta)))])
        need(not np.any(delta*d["sign"]<0) and (d["sign"] or peak==0),"wrong_sign")
        grid=table(mesh,src,delta)
        wanted=locks["agent"]["answers"].get(name)
        label=read(wanted)["choice"] if wanted else None
        key=([int(label[1])*2, 2*(ord(label[0])-64)] if label and label!="skip" else None)
        actual={k:per_arm(home,k,name,raw[k],key,locks[k],mesh,src,delta,peak,grid) for k in KINDS}
        old,new=actual["matched"],actual["agent"]
        equal=old["status"]==new["status"]=="measured" and old["grid"]==new["grid"]
        if equal:
            need(old["signed_delta_mm"]==new["signed_delta_mm"] and old["chord_mm"]==new["chord_mm"],
                 "unexpected_same_line_regression")
        scored.append(dict(case=name, carrier=d["carrier"],family="scan" if len(d["carrier"])==1 else "analytic",
                           sign=d["sign"], peak_mm=peak, valid_intervention=bool(peak or not d["sign"]),
                           choice=label, same_measured_line=equal, **actual,
                           possible=dict(matched=possible(grid,peak,{4,6,8}),
                                         agent=possible(grid,peak,{2,4,6,8,10}))))
    return put(root/"SCORE.json", dict(protocol=frozen, seals=keys, records=scored))


if __name__=="__main__":
    print(json.dumps(score(Path(sys.argv[1]).resolve(),*sys.argv[2:])))
