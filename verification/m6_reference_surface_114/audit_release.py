"""Re-read the second installation from the host wires, assert R1 equivalence and check its bounds."""
from io import BytesIO
import json
import math
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit_controls import verify_controls
from audit_live import inspect_one
from check_acceptance import check_evidence, fetch, read, require, unpack
from verify_scope import close, metric


def audit_limit(plan, record):
    ref=plan["reference"]
    info=unpack(unpack(ref["registration"])["input"])
    rows=info["sources"]
    with np.load(BytesIO(fetch(rows["current"]["native"])),allow_pickle=False) as a:
        x, tri = a["world"],a["triangles"]
    with np.load(BytesIO(fetch(rows["historical"]["native"])),allow_pickle=False) as b:
        y=b["world"]
        require(np.array_equal(tri,b["triangles"]) and np.array_equal(x[:,:2],y[:,:2]),"pair")
    report=record["report"]
    candidate=record["candidate"]
    vertices=report["vertices"]
    support=report["affected_faces"]
    score=candidate["reference_residual"]
    require(len(np.setdiff1d(vertices,ref["scope"]["licensed"]))==0
            and len(np.intersect1d(vertices,ref["scope"]["held"]))==0
            and not record["trial_authorized"] and score["status"]=="partial_only_under_limits","scope")
    displacements=(y-x)*1e3
    axial=displacements[vertices,2]
    direction="toward_front_camera" if min(axial)>0 else "away_from_front_camera" if max(axial)<0 else None
    require(direction is not None and score["direction_toward_reference"]==direction, "direction")
    # A lower bound for the complete footprint, including the fixed ring.
    total=0.
    peak=0.
    for i in set(tri[support].ravel()):
        minimum=max(math.dist(x[i],y[i])*1000-.105,0.)
        if minimum>0:
            require(i in vertices,"missing_corner")
        total+=minimum
        peak=max(peak,minimum)
    partial=[]
    for k,v in [("peak_mm",peak),("total_mm",total)]:
        close(score["necessary_minimum"][k],v)
        limit=ref["scope"][k]
        close(score["limits"][k],limit)
        close(score["shortfall"][k],max(0.,v-limit))
        if v>limit:
            partial.append(k)
    require(partial and partial==score["insufficient_limits"],"misleading_strength")
    new=x.copy()
    k=candidate["fraction"]
    new[vertices]+=k*(y-x)[vertices]
    for world,prefix in ((x,"before"),(new,"remaining")):
        stats=metric(y,world,tri,support)
        close(stats["max_mm"],score[prefix+"_max_mm"])
        close(stats["beyond_105um_mm2"],score[prefix+"_excess_mm2"])
        close(stats["rms_mm"],report["before_rms_mm"] if prefix=="before" else candidate["after_rms_mm"])
    return score


def audit(parent):
    entries={}
    meta=read(parent/"PLAN_LOCK.json")
    for name, pin in meta["plans"].items():
        first=meta["source"][name]
        current=parent/name
        original=parent.parent/first/name
        w=current/"workspace"
        old=original/"workspace"
        source=unpack(pin)
        other=unpack(read(original.parent/"PLAN_LOCK.json")["plans"][name])
        keys=("region","blender","current","reference","profile")
        require(all(source[k]==other[k] for k in keys),"different_plan")
        evidence=inspect_one(current,pin,verifier=check_evidence if first=="live_001" else verify_controls)
        a,b=[read(t/"m4_actual/OBSERVATION.json") for t in (w,old)]
        require(fetch(a.pop("registration"))==fetch(b.pop("registration")) and a==b,"observation")
        for record in ("PROFILE.json","CONTEXT.json"):
            a,b=[read(t/record) for t in (w,old)]
            require(a.pop("binding_sha256")!=b.pop("binding_sha256") and a==b,"current_changed")
        if source["reference"]:
            note=read(w/"REGION.json")["reference"]
            a,b=[read(t/"STUDY.json") for t in (w,old)]
            stage=a["report"].pop("stage")
            expected={"primary":"measured_anchor","front":"current_visibility",
                      "history_front":"historical_visibility","strict":"selection_extent"}
            require(stage==note["report"]["stage"]==expected.get(name,"complete"),"wrong_reason")
            evidence["stage"]=stage
            if a["candidate"]:
                evidence["feasibility"]=audit_limit(source,a)
                require(note["reference"]=="owner_designated_same_pose","unconfirmed")
                a["candidate"].pop("reference_residual")
                require(a.pop("binding_sha256")!=b.pop("binding_sha256"), "old_snapshot")
            else:
                require(note["reference"]=="unconfirmed","false_claim")
            require(a==b,"different_assessment")
        entries[name]=evidence
    require(len({x["binding"] for x in entries.values()})==len(entries),"session_reuse")
    return entries


if __name__=="__main__":
    result=audit(Path(sys.argv[1]).resolve(strict=True))
    with Path(sys.argv[2]).open("x",encoding="ascii") as out:
        json.dump(result,out,allow_nan=False,indent=2)
    print(json.dumps({k:v.get("stage") for k,v in result.items()}))
