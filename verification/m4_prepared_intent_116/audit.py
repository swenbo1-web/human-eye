"""Post-lock check with independent world rays, original captures and ordered mesh arrays."""
from collections import Counter
from fractions import Fraction
from io import BytesIO
import json
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from trial import ARMS, frozen, check, need, opened, pin, put
sys.path.insert(0, str(HERE.parent/"m4_grounded_choice_116"))
from score_study import audit_kit, physical_line, BOX, Rays, table, possible, tight


def read(path):
    return json.loads(path.read_bytes())


def source(document):
    src = opened(document["source"])
    with np.load(BytesIO(check(src["native"])), allow_pickle=False) as f:
        arrays = {k:f[k] for k in f.files}
    return src, arrays


def camera(mesh, src, view):
    return Rays(mesh, src["views"][view], (.01, .9))


def exact_profile_key(label):
    if label == "skip":
        return None
    need(len(label)==2 and label[0] in "ABCDE" and label[1] in "12345","bad_label")
    return [int(label[1])*2, 2*(ord(label[0])-64)]


def centres(report, current, previous, delta):
    """Do not use the production projection math, face index or comparison to pick a winner."""
    now,mesh = current
    old,rest = previous
    views = []
    for data,body in (current, previous):
        views.append((camera(body,data,"front"),camera(body,data,"oblique")))
    def pixel(i):
        return float(Fraction(144) + Fraction(352*(2*i+1),26))
    def oblique(xyz, view):
        m = np.asarray(view["world_camera"],float)
        local = np.linalg.solve(m[:3,:3], xyz-m[:3,3])
        width = view["full_resolution"][0]
        return width*(.5+local[:2]*np.array([1,-1])/view["scale"])
    accepted, errors, private = [], Counter(), []
    need(len(report["rows"])==25 and sum(report["rays"])<=100 and
         len(report["rays"])==4 and all(type(n) is int and 0<=n<=25 for n in report["rays"]),
         "candidate_budget")
    for i,row in enumerate(report["rows"]):
        j,k = divmod(i,5)
        xy = [pixel(2*k+2),pixel(2*j+2)]
        label = "ABCDE"[j]+str(k+1)
        need(row["label"] == label,"wrong_label_order")
        if "unknown" in row:
            need(set(row)=={"label","unknown"},"unverified_winner")
            errors[row["unknown"]] += 1
            continue
        hits = []
        for side,(data,body) in enumerate((current,previous)):
            f,s = views[side]
            u = f.hit(xy)
            need(u is not None,"missing_front")
            uv = oblique(u["world"],data["views"]["oblique"])
            v = s.hit(uv)
            name = "reference_oblique_px" if side else "current_oblique_px"
            need(v is not None and u["face"]==v["face"]==row["triangle"]
                 and math.dist(u["w"],v["w"])<1.e-7 and math.dist(uv,row[name])<1.e-6
                 and math.dist(u["world"],v["world"])<1.e-9,"lost_first_layer")
            ids=body["triangles"][u["face"]]
            a,b,c=body["world"][ids]
            n=np.cross(b-a,c-a)
            need(all(float(n@(-r.direction))>.15*np.linalg.norm(n)*np.linalg.norm(r.direction)
                     for r in (f,s)) and body["material_slots"][u["face"]] in data["skin_material_slots"],
                 "unsupported_surface")
            hits.append(u)
        a,b = hits
        signed = float(a["w"] @ delta[mesh["triangles"][a["face"]]])
        need(math.dist(a["w"],b["w"])<1.e-7 and
             abs(signed-1000*(a["depth"]-b["depth"]))<1.e-7 and
             abs(signed-row["current_minus_reference_mm"])<1.e-7, "changed_material_point")
        accepted.append((abs(signed),label))
        private.append([label,a["face"],signed])
    accepted.sort(reverse=True)
    chosen = "skip"
    if accepted and accepted[0][0]>.008 and (len(accepted)==1 or accepted[0][0]-accepted[1][0]>1.e-9):
        chosen=accepted[0][1]
    need(report["eligible"]==len(accepted) and chosen==report["suggested"] and
         errors==report["unknown"] and report["writes"]==0 and not report["live_evidence"]
         and report["geometry_edit_authorized"] is False, "wrong_comparison_outcome")
    return dict(suggested=chosen, eligible=len(accepted),unknown=dict(errors),
                lookup_rays=sum(report["rays"]),independent_rays=sum(r.count for pair in views for r in pair),
                reason=report["reason"]),private


def outcome(root, arm, current, previous, delta, peak, grid):
    src,mesh=current
    cold = root/"cold"
    workspace = cold/"workspace"
    result = read(cold/"RESULT.json")
    audit = audit_kit(cold,"profile")
    obs = read(workspace/"m4_actual/OBSERVATION.json")
    live = read(workspace/"m4_actual/LIVE.json")
    r = read(workspace/"REGION.json")
    numbers = r["numbers"]
    brief = read(workspace/"BRIEF.json")
    sm = brief["summary"]
    profile = read(workspace/"PROFILE.json")
    row=dict(calls=result["calls"], service_seconds=result["review_seconds"],
             host_calls=result["host_calls"], end_to_end_s=result["seconds"],
             decision_wait_ns=live.get("decision_wait_ns"),
             status="measured" if obs["status"]=="observed" else obs["reason"],
             first_bytes=tight(sm),numbers_bytes=tight(numbers),writes=audit["writes"])
    need(audit["writes"]==0 and audit["m4_calls"]==2 and audit["m6_calls"]==result["calls"][1]
         and sm["calls"]==r["calls"] and obs["current"]==src and obs["request"]=={"region_xyxy_px":BOX}
         and live["selection"]==BOX and numbers["current"]==brief["pages"]["stations"]["current"]
         and all(x["status"]==numbers["status"] and x["read_only"] and x["writes"]==0 and
                 x["health"]=="unknown" and x["trial_authorized"] is x["geometry_edit_authorized"] is False
                 and x.get("reference") is x.get("estimate") is None
                 for x in [sm,numbers,*brief["pages"].values()]),"authority_or_source")
    if arm=="v2":
        need(obs["work"]["policy"]=="horizontal_center" and not live.get("selection_receipt"),
             "not_centre")
        chosen="C3"
    else:
        receipt = read(workspace/"INTENT.json")
        after = read(workspace/"REVIEWED.json")
        chosen = receipt["choice"]
        need(read(root/"interaction/DECIDED.json")["choice"]==chosen and
             after["choice"]==chosen and after["calls"]==r["calls"] and
             after["observation_sha256"]==pin(workspace/"m4_actual/OBSERVATION.json")["sha256"] and
             after["intent_sha256"]==pin(workspace/"INTENT.json")["sha256"],"broken_chain")
        need((root/"interaction/DECIDED.json").stat().st_mtime_ns<=
             (cold/"BLENDER.log").stat().st_mtime_ns and
             result["before_host_seconds"]+.1>=receipt["answer_seconds"],"wrong_order")
        grid_key = exact_profile_key(chosen)
        selection = live["selection_receipt"]
        need(selection["choice"]==chosen and selection["grid_xy"]==grid_key
             and obs["work"]["selection"]==selection and obs["work"]["policy"]=="assisted_grid"
             and obs["work"]["front_probes"]==(0 if not grid_key else 5), "wrong_grid")
        row.update(preparation_s=receipt["preparation_seconds"],answer_s=receipt["answer_seconds"],
                   before_open_s=result["before_host_seconds"],host_s=result["host_window_seconds"])
        if arm in ("agent","override"):
            wire = read(root/"interaction/WIRE.json")
            ans = read(root/"interaction/ANSWER.json")
            need(wire["image"] == src["views"]["front"]["file"] and
                 ({"choice":chosen} if wire["structured"] else chosen) == ans, "wrong_choice_record")
            row["format"] = wire["format"]
        if arm in ("designated","override"):
            row["lookup"],proof=centres(receipt["comparison"],current,previous,delta)
            audit["candidate_proof"]=proof
            if arm=="designated":
                need(chosen==row["lookup"]["suggested"] and not (root/"interaction/WIRE.json").exists(),
                     "wrong_designated_decision")
        else:
            need(receipt["comparison"] is receipt["designation_sha256"] is None, "reference_leak")
    row.update(choice=chosen)
    if numbers["current"] is None:
        need(obs["point"] is profile["point"] is None and row["calls"]==[2,0] and
             numbers["status"]=="unknown","invented_point")
    else:
        need(row["calls"]==[2,10] and sm["primary"]["index"]==2 and obs["status"]=="observed",
             "incomplete_five")
        values=physical_line(numbers,profile,obs,mesh,delta,peak)
        physical=grid[tuple(exact_profile_key(chosen))]
        need(all(x is not None and abs(x-y)<1.e-8 for x,y in
                 zip(physical,values["signed_delta_mm"])) and
             sm["primary"]["depth_mm"]==numbers["current"]["stations"][2]["depth_mm"],
             "wrong_physical_value")
        row.update(values, path_faces=audit["optical_audit"]["path_faces"],
                   native_mm=audit["host_peak_mm"],independent_mm=audit["independent_peak_mm"])
        del row["primary_pixel"]
    return row,audit


def material(cases, originals, name):
    current=source(cases[name])
    reference=source(cases[originals[name]])
    _, mesh=current
    _, rest=reference
    need(mesh.keys()==rest.keys() and all(np.array_equal(rest[k],v) for k,v in mesh.items() if k!="world")
         and np.array_equal(mesh["world"][:,:2],rest["world"][:,:2]),"wrong_topology_or_lateral_motion")
    delta=1000*(rest["world"][:,2]-mesh["world"][:,2])
    peak=float(delta[int(np.argmax(abs(delta)))])
    return current, reference, delta, peak, table(mesh,current[0],delta)


def develop(root):
    cases=read(root/"inputs/CASES.json")
    original=read(root/"OWNER_MAP.json")
    results={}
    for folder in sorted(root.glob("*/cold/RESULT.json")):
        prefix=folder.parents[1]
        arm,key=prefix.name.split("-") if prefix.name!="latency" else ("agent","P03")
        results[prefix.name]=outcome(prefix,arm,*material(cases,original,key))[0]
    return results


def study(root, key, final_sha):
    state = frozen(root,key)
    base = root/"study"
    signatures={}
    records={}
    ordered=sorted(opened(state["cases"]))
    previous=None
    for arm in ARMS:
        seal=pin(base/(arm.upper()+"_LOCK.json"))
        lock=opened(seal)
        need(lock["frozen"]==key and lock["arm"]==arm and lock["prior"]==previous and
             sorted(lock["records"])==ordered,"wrong_seal")
        previous=seal
        signatures[arm]=seal["sha256"]
        records[arm]={k:opened(v) for k,v in lock["records"].items()}
        for row in records[arm].values():
            check(row["log"])
            for f in row["files"]:
                check(f)
    need(signatures[ARMS[-1]]==final_sha, "unlocked")
    hidden=pin(base/"inputs/EVALUATOR_ONLY.json")
    need(hidden["sha256"]==state["draw_sha256"], "wrong_truth")
    draw=opened(hidden)
    vault=read(base/"inputs/CASES.json")
    mapping=opened(state["mapping"])
    all_rows=[]
    folder=root/"independent"
    folder.mkdir(exist_ok=True)
    for name in ordered:
        data=material(vault,mapping,name)
        src,rest,delta,peak,grid=data
        d=draw[name]
        need(opened(opened(state["cases"])[name]["source"])==src[0] and
             draw[mapping[name]]["carrier"]==d["carrier"] and draw[mapping[name]]["sign"]==0 and
             not np.any(delta*d["sign"]<0) and (d["sign"] or not peak),"wrong_cause")
        item=dict(case=name, family="scan" if len(d["carrier"])==1 else "analytic",
                  carrier=d["carrier"],sign=d["sign"],peak_mm=peak,
                  reachable=possible(grid,peak,{2,4,6,8,10}))
        for arm in ARMS:
            record=records[arm][name]
            location=base/arm/name
            if record["code"]:
                item[arm]=dict(status="incomplete",exit=record["code"],calls=None)
                continue
            row,proof=outcome(location,arm,*data)
            audit=folder/(arm+"_"+name+".json")
            if audit.exists():
                need(read(audit)==proof, "proof_changed")
            else:
                put(audit,proof)
            item[arm]=row
        all_rows.append(item)
    return dict(protocol=key,seals=signatures,records=all_rows)


if __name__=="__main__":
    home=Path(sys.argv[1]).resolve(strict=True)
    if sys.argv[2]=="development":
        result=develop(home/"dev")
        print(json.dumps(put(home/"DEVELOPMENT.json",result)))
    else:
        result=study(home,sys.argv[2],sys.argv[3])
        print(json.dumps(put(home/"SCORED.json",result)))
