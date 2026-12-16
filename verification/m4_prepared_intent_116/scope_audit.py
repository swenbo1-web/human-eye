"""Check the separate operator trials from closed artifacts. Never launches a host."""
import json
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from verification.m4_prepared_intent_116.audit import (
    source, camera, read, need, opened, pin, check, audit_kit, centres)
from verification.m4_prepared_intent_116.scope_control import CASES, BOX
from check_acceptance import check_seal, verify_host


def inactive(path):
    p=read(path/"PLAN.json")
    w=path/"workspace"
    obs,live=check_seal(w/"m4_actual",p["owner"],BOX)
    m=read(w/"M6.json")
    need(obs["point"] is live["binding"] is None and m["records"]==[] and not m["calls"] and
         live["host_port"]==read(path/"READY.json")["port"] and live["source"]==p["current"],
         "unexpected_skip")
    raw=read(path/"01/RX.bin")
    first=json.loads(raw["result"]["result"].removeprefix("HUMAN_EYE_BLENDER_MCP:"))["result"]
    verify_host(path,p,first,{},expected=4)
    return dict(m4_calls=2,m6_calls=0,host_calls=4,host_peak_mm=None)


def measure_stations(profile, new, old, values, study, limits):
    src,mesh=new
    prev,ref=old
    proof=values["reference"]
    live=values["current"]
    budget=values["estimate"]
    need(live["primary_index"]==2 and len(live["stations"])==5,"station_count")
    if proof is None or not proof["stations"]:
        need(budget is None,"unexpected_estimate")
        return []
    views=[(camera(m,s,"front"),camera(m,s,"oblique")) for s,m in (new,old)]
    displacement=1000*(ref["world"][:,2]-mesh["world"][:,2])
    events=[]
    if budget:
        proposal=study["candidate"]
        info=study["report"]
        motion=proposal["numerator"]/proposal["denominator"]
        ids=info["vertices"]
        region=limits["scope"]
        mask=np.zeros(len(displacement),dtype=bool)
        mask[ids]=True
        moved=displacement*mask*motion
        affected=set(np.flatnonzero(mask[mesh["triangles"]].any(axis=1)).tolist())
        need(affected==set(info["affected_faces"]) and set(ids)<=set(region["licensed"]) and
             not set(ids).intersection(region["held"]+info["fixed_boundary"]) and
             0<motion<=1 and abs(motion-budget["fraction"])<=1.e-9,"wrong_footprint")
        for k,v in [("peak_mm",np.max(abs(moved))),("total_mm",np.sum(abs(moved)))]:
            need(v<=region[k]+1.e-9 and abs(v-budget[k])<1.e-8,"unproven_limit")
    for j,row in enumerate(profile["profile"]["stations"]):
        q=row["point"]
        hits=[]
        for f,s in views:
            h=f.hit(q["pixel"])
            need(h and h["face"]==q["triangle"] and
                 np.linalg.norm(h["w"]-q["barycentric"])<1.e-7,"wrong_face")
            xyz=np.linalg.solve(np.column_stack((s.axis,-s.direction)),h["world"]-s.t)
            v=s.hit(s.centre+xyz[:2]*[1,-1]/s.pitch)
            need(v and v["face"]==h["face"] and np.linalg.norm(v["world"]-h["world"])<1e-9,
                 "different_side")
            hits.append(h)
        face=q["triangle"]
        corners=mesh["triangles"][face]
        need(corners.tolist()==ref["triangles"][face].tolist()==q["ordered_vertices"],"order")
        signed=float(1000*(hits[0]["depth"]-hits[1]["depth"]))
        need(abs(signed-proof["stations"][j]["current_minus_target_mm"])<1.e-8,"different_gap")
        step=None
        if budget:
            actual=budget["station_depth_change_mm"][j]
            if face in affected:
                step=-float(moved[corners]@hits[0]["w"])
                need(abs(step-actual)<1.e-8 and
                     abs(signed+step-budget["station_remaining_mm"][j])<1.e-8,"local_shift")
            else:
                need(actual is None,"unmeasured_station")
        events.append((round(signed,9),None if step is None else round(step,9)))
    return events


def audit(root):
    base=root/"scope"
    files=read(base/"inputs/CASES.json")
    new=source(files["current"])
    rows={}
    for name,target in CASES.items():
        path=base/name
        w=path/"workspace"
        plan=read(path/"PLAN.json")
        decision=opened(plan["decision"])
        limits=opened(plan["limits"])
        old=source(files[target])
        first,second=[m["world"] for _,m in (new,old)]
        need(np.array_equal(first[:,:2],second[:,:2]) and
             all(np.array_equal(new[1][k],old[1][k]) for k in new[1] if k!="world"),"surface_changed")
        proposal,_=centres(decision["comparison"],new,old,1000*(second[:,2]-first[:,2]))
        label=decision["choice"]
        empty=label=="skip"
        intent=read(w/"INTENT.json")
        receipt=read(w/"REVIEWED.json")
        profile=read(w/"PROFILE.json")
        reviewed=opened(read(path/"RESULT.json")["owner_region"])
        values=reviewed["numbers"]
        pages=read(path/"PAGES.json")
        header=pages["summary"]
        status=values["reason"]
        evidence=read(w/"m4_actual/OBSERVATION.json")
        report=read(w/"STUDY.json") if (w/"STUDY.json").exists() else None
        need(bool(report)==(limits is not None and not empty) and
             label==proposal["suggested"]==evidence["work"]["selection"]["choice"]==receipt["choice"] and
             evidence["current"]==new[0] and receipt["observation_sha256"]==pin(w/"m4_actual/OBSERVATION.json")["sha256"]
             and receipt["intent_sha256"]==pin(w/"INTENT.json")["sha256"]
             and all(intent[k]==v for k,v in decision.items()),"broken_selection")
        need(all(r["read_only"] and r["trial_authorized"] is r["geometry_edit_authorized"] is False
                 and r["health"]=="unknown" and not r["writes"] for r in [*pages.values(),values]) and
             pages["stations"]["current"]==values["current"] and
             pages["reference"]["reference"]==values["reference"] and
             (values["estimate"] is None)==(header["estimate"] is None),"brief")
        technical=inactive(path) if empty else audit_kit(path,"profile")
        initial,final,close=(read(path/(s+".json")) for s in ("BEFORE","AFTER","BLENDER_CLOSED"))
        check(plan["current"])
        need(close["pid"]==initial["pid"] and not close["forced"] and close["exit_code"]==0 and
             final==dict(initial,requests=technical["host_calls"]) and not (w/"STATE.json").exists()
             and not any((w/"delivery").iterdir()),"state_change")
        measures=[] if empty else measure_stations(profile,new,old,values,report,limits)
        sample=(measures[2] if measures else (None,None))
        if sample[1] is not None:
            need(abs(sample[1]-header["estimate"]["primary_depth_change_mm"])<1.e-8,"wrong_station")
        rows[name]=dict(choice=label,calls=header["calls"],lookup=proposal["reason"],
                        reason=status,first_layer_checks=technical["m6_calls"],
                        host_peak_mm=technical["host_peak_mm"],compared_stations=len(measures),
                        primary_delta_mm=sample[0],primary_estimate_mm=sample[1],
                        estimate=(values["estimate"] or {}).get("outcome"),writes=values["writes"])
    a,b,c=(rows[k] for k in ("toward","away","relocated"))
    need(a["choice"]==b["choice"]==rows["locate"]["choice"]!=c["choice"] and
         a["primary_estimate_mm"]<0<b["primary_estimate_mm"] and c["primary_estimate_mm"]<0 and
         rows["skip"]["calls"]==dict(m4=2,m6=0) and rows["limited"]["reason"]=="no_supported_anchor"
         and rows["bad_digest"]["reason"]=="missing_or_changed_scope" and
         all(rows[k]["estimate"] is None for k in ("limited","locate","bad_digest","skip")),
         "counterfactual_failure")
    return dict(synthetic_development_only=True,same_current=True,writes=0,rows=rows)


if __name__=="__main__":
    result=audit(Path(sys.argv[1]).resolve(strict=True))
    out=Path(sys.argv[2])
    if out.exists():
        need(read(out)==result,"changed_evidence")
    else:
        with out.open("x",encoding="utf8",newline="\n") as f:
            json.dump(result,f,indent=2,allow_nan=False,sort_keys=True)
            f.write("\n")
    for name,item in result["rows"].items():
        print(name,item["choice"],item["reason"],item["primary_delta_mm"],item["primary_estimate_mm"])
