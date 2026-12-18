"""Frozen owner-side report generation from a single common authenticated current snapshot."""
from fractions import Fraction as F
from pathlib import Path
import sys
import time
import json

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import (AMB, HERE, BOX, pin, hashed, read, loaded, save, need, verify, ensure_isolated)


def install(deployment):
    installed = loaded(deployment["installation"])
    site = Path(installed["installation"])
    for p in installed["members"]:
        need(pin(site/p["path"])["sha256"]==p["sha256"],"runtime drift")
    sys.path[:0] = [str(site),str(AMB)]
    from human_eye_plugin import reference_surface_plan as plan
    need(Path(plan.__file__).parent.parent.resolve()==site.resolve(), "mixed runtime")
    return plan


def raw(p):
    return verify(p).read_bytes()


def inspect(folder, record):
    receipt = loaded(record["receipt"]) if record["receipt"] else None
    job = loaded(record["issue"])
    before,after,stop = [read(folder/(k+".json")) for k in ("BEFORE","AFTER","BLENDER_CLOSED")]
    need(stop["exit_code"]==0 and not stop["forced"] and before["pid"]==stop["pid"] and
         after==dict(before,requests=after["requests"]), "host state mismatch")
    work = folder/"workspace"
    public = read(folder/"PAGES.json")["summary"]
    lines = read(work/"REGION.json")
    calls = lines["calls"]
    need(public["calls"] == calls and not public["trial_authorized"]
         and public["health"] == "unknown" and not (work/"STATE.json").exists()
         and not any((work/"delivery").iterdir()), "not read only")
    if receipt:
        need(receipt["calls"] == calls and loaded(receipt["response"])==lines and receipt["writes"]==0)
    owner = read(work/"m4_actual"/"OWNER_STDOUT.json")
    observation,live,seal = [loaded(owner[k]) for k in ("observation","live","seal")]
    need(seal["live"]==owner["live"] and seal["observation"]==owner["observation"])
    for obj in (public,lines,observation,live):
        need(obj["read_only"] is True and obj["geometry_edit_authorized"] is False and obj["writes"]==0)
    info = dict(calls=calls, reads=after["requests"], wrapper=record["succeeded_wrapper"], closed=True,
                host_s=record["launcher"]["elapsed_s"], writes=0, owner=owner,
                primary=public["primary"], estimate=public["estimate"], reason=public["reason"],
                status=public["status"])
    if not (work/"STUDY.json").is_file():
        need(not public["estimate"])
        return info,None
    profile = (work/"PROFILE.json").read_bytes()
    snap = dict(profile=profile,profile_sha256=hashed(profile),live=raw(owner["live"]),
                live_sha256=owner["live"]["sha256"],region_xyxy_px=job["region"],
                binding_sha256=live["binding_sha256"],observation=raw(owner["observation"]),
                native=raw(observation["current"]["native"]))
    return info,snap


def parameters(pair):
    from human_eye_plugin.reference_footprint import Scope
    from human_eye_plugin.surface_reference import ReferenceIntent
    return dict(pair,intent=ReferenceIntent(**pair["intent"]),
                scope=Scope(**{k:tuple(v) if k in ("licensed","held","region") else v
                               for k,v in pair["scope"].items()}))


def estimate(snap,pair):
    from human_eye_plugin.reference_surface_plan import study_registered_surface
    start = time.perf_counter()
    result = study_registered_surface(snapshot=snap,deadline=start+30.,include_numbers=True,
                                      **parameters(pair))
    need(result["geometry_edit_authorized"] is False and not result["trial_authorized"]
         and not result["writes"] and result["health"]=="unknown" and result["read_only"] is True)
    return result,time.perf_counter()-start


def tuple_for(snap,pair,data,current,points):
    from human_eye_plugin.reference_surface_plan import _previous
    if data["status"]!="bounded_estimate":
        need("candidate" not in data)
        return None
    req = parameters(pair)
    need(set(data["report"]["proof"])=={"current","historical","estimated"}
         and data["binding_sha256"]==snap["binding_sha256"]
         and data["source_scope_sha256"]==pair["scope_sha256"])
    old = _previous(req["registration"],req["intent"],req["scope"],current,json.loads(snap["live"]))
    return current,old,points[2],req["scope"],data


def cause(left,right):
    return [k for k,row in (("base",left),("other",right)) if row is None]


def describe(left,right,recheck):
    from compare_estimates import compare
    from chart import measured
    from windows import choose
    started = time.perf_counter()
    prior = compare(left,right)
    output = dict(prior=prior,comparison_s=time.perf_counter()-started,
                  unavailable=cause(left,right), issued=False)
    if prior["status"]=="different_estimates":
        proof_start = time.perf_counter()
        chart,peak = measured(left,right,prior)
        output["construction_s"] = time.perf_counter()-proof_start
        window = choose(chart,peak)
        if recheck:
            from compare_estimates import frozen,location
            predicted = [frozen(row)[1] for row in (left,right)]
            import numpy as np
            # Analytical reprojection from each registered surface, independent of the box test.
            for data in window["centres"].values():
                f = data["face"]
                w = np.asarray(data["barycentric"])
                mates = [location(row[0],row[1],pred,f,w) for row,pred in zip((left,right),predicted)]
                need(all(abs(m["depth_change_mm"]-z)<1e-8 for m,z in zip(mates,data["fields_mm"])))
                data["projections"] = mates
        output["window"] = window
        output["issued"] = True
    return output


def site(root,record,out):
    from human_eye_plugin.reference_snapshot import open_snapshot
    out.mkdir()
    launch = loaded(record)
    answer = dict(measurement=record,receipt={},study={},pairs={},times={},checks={})
    if launch["stage"]!="closed":
        return dict(answer, reason="host_"+launch["stage"])
    reg = loaded(launch["plans"])
    refs = {k:loaded(v) for k,v in reg["pairs"].items()}
    snaps = {}
    for key,slot in launch["receipts"].items():
        answer["receipt"][key],snaps[key] = inspect(root/key,slot)
        if snaps[key] is not None:
            estimation,seconds = estimate(snaps[key],refs[key])
            need(estimation == read(root/key/"workspace"/"STUDY.json"), "host study differs")
            answer["study"][key] = pin(root/key/"workspace"/"STUDY.json")
            answer["times"][key] = seconds
    snap = snaps["base"]
    if snap is None:
        return dict(answer,reason="missing_profile")
    current,points = open_snapshot(**snap)
    rows = {}
    for name,pair in refs.items():
        if name.endswith("_base"):
            continue
        if name != "base":
            estimation,seconds = estimate(snap,pair)
            answer["study"][name] = save(out/(name+".json"),estimation)
            answer["times"][name] = seconds
        rows[name] = tuple_for(snap,pair,loaded(answer["study"][name]),current,points)
    for name in ("split","smooth","remote","reverse"):
        if name in rows:
            answer["pairs"][name] = describe(rows["base"],rows[name], True)
    if "remote" in rows:
        controls = answer["checks"]
        controls["missing"] = describe(rows["base"],None,False)["prior"]["status"]
        for k,pair in (("stale",dict(refs["base"],scope_sha256="0"*64)),
                       ("wrong_current", refs["behind_base"])):
            rejected,elapsed = estimate(snap,pair)
            need(rejected["status"]=="unknown")
            controls[k] = dict(reason=rejected["reason"],raw=save(out/(k+".json"),rejected),seconds=elapsed)
        changed = dict(snap, profile_sha256="0"*64)
        rejected,elapsed = estimate(changed,refs["base"])
        need(rejected["status"]=="unknown")
        controls["wrong_profile"] = dict(reason=rejected["reason"],raw=save(out/"wrong_profile.json",rejected),
                                         seconds=elapsed)
        controls["near"] = {k:loaded(v).get("reason",loaded(v)["status"]) for k,v in
                            answer["study"].items() if k.endswith("_base")}
    return answer


def score(root,out,index):
    out.mkdir()
    install(loaded(index["deployment"]))
    rows = {}
    for key,record in index["cases"].items():
        record_start = time.perf_counter()
        result = site(root/key,record,out/key)
        result.update(elapsed_s=time.perf_counter()-record_start)
        rows[key] = save(out/(key+".json"),result)
        print(key, result.get("reason","checked"), round(result["elapsed_s"],2),flush=True)
    return save(out/"RESULTS.json",dict(issued=rows,index=index))


if __name__=="__main__":
    ensure_isolated()
    path,version = sys.argv[1:]
    folder = Path(path).resolve(strict=True)
    index = dict(cases={"pilot":pin(folder/"pilot/RAW.json")},deployment=pin(folder.parent/"runtime/DEPLOY.json"))
    print(score(folder,folder/version,index))
