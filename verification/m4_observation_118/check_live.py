"""Audit closed 118 controls without importing any plugin or consumer module."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE), str(HERE.parent/"m4_m6_current_point_113")]
from independent import audit
from check_kit_run import audit_kit
from optics import Rays

EXPECTED = dict(control="visible", near="occluded", behind="visible", plain="visible",
                offset="visible", front="profile_occlusion", skip="choice_skipped",
                empty="no_eligible_front")


def need(value, why):
    if not value:
        raise ValueError(why)


def read(file):
    return json.loads(file.read_bytes())


def sha(file):
    return sha256(file.read_bytes()).hexdigest()


def verify_control(key, work, obs, live):
    src = obs["current"]
    path = Path(src["native"]["path"])
    need(sha(path) == src["native"]["sha256"],"wrong_native")
    with np.load(path, allow_pickle=False) as data:
        arrays = dict(data)
    for k,v in arrays.items():
        need(sha256(v.tobytes()).hexdigest() == live["binding"]["arrays"][k]["sha256"],"different_array")
    cameras = {c["name"]:c for c in live["binding"]["cameras"]}
    verify = audit(arrays,src["views"],cameras,obs)
    saved = read(work/"M4_LINE.json")
    proof = saved["proof"]
    need(saved["observed_sha256"] == sha(work/"M4_OBSERVED.json") and
         proof["intervals"] == verify["intervals"] and proof["status"] == EXPECTED[key], "line_mismatch")
    if key == "near":
        a,b = [np.asarray(obs["profile"]["stations"][i]["pixel"]) for i in [0,4]]
        m = np.array(src["views"]["oblique"]["world_camera"])
        scale = src["views"]["oblique"]["scale"]
        n = src["views"]["oblique"]["full_resolution"][0]
        to_camera = np.linalg.inv(m[:3,:3])
        front,side = (Rays(arrays,src["views"][k],cameras[k]["clip"]) for k in ("front","oblique"))

        def pair(t):
            p = front.hit(a+(b-a)*t)
            camera = to_camera @ (p["world"]-m[:3,3])
            q = side.hit(n/2+camera[:2]*np.array([1,-1])*n/scale)
            return p["face"], q["face"], float((-camera[2]-q["depth"])*1000)

        need(len(verify["blocked"]) == 1,"unexpected_obstacle")
        mark, = verify["blocked"]
        need(mark["gap"] == 2 and .5 < mark["t"] < .75 and mark["separation_mm"] > 0,
             "wrong_gap")
        p,q,d = pair(mark["t"])
        need((p,q)==(mark["material_face"],mark["nearer_face"]) and
             abs(d-mark["separation_mm"]) < 1.e-6, "wrong_oblique_layer")
        if "witnesses" in proof:
            witness, = proof["witnesses"]
            xy = a+(b-a)*mark["t"]
            direct = front.hit(witness["trace_front"]["pixel"])
            obstacle = side.hit(witness["obstacle_oblique"]["pixel"])
            need(witness["status"] == "two_distinct_hits" and witness["gap"] == 2 and
                 direct["face"] == witness["trace_front"]["triangle"] == p and
                 obstacle["face"] == witness["obstacle_oblique"]["triangle"] == q and
                 abs(mark["width_px"]-witness["overlap_px"]) < 1.e-9 and
                 np.linalg.norm(xy-direct["pixel"]) < 1.e-9 and
                 abs(d-witness["oblique_depth_lead_m"]*1000) < 1.e-6, "wrong_witness")
            verify["verified_distinct_hits"] = True
        grid = [pair(t) for t in np.linspace(0,1,513)]
        need(all(i==j and abs(d)<1.e-6 for i,j,d in grid),"grid_found_obstacle")
        verify["uniform_pairs"] = len(grid)
    return verify


def one(folder, *, standalone=False):
    key = folder.name
    cold, work = folder/"cold",folder/"cold/workspace"
    kit = audit_kit(cold,"profile")
    answer, facts = read(folder/"OBSERVED.json"), read(work/"M4_OBSERVED.json")
    initial = read(folder/"BEFORE_HOST.json")
    live = read(work/"m4_actual/LIVE.json")
    obs = read(work/"m4_actual/OBSERVATION.json")
    profile = read(work/"PROFILE.json")
    run = read(cold/"RESULT.json")
    expected = EXPECTED[key]
    complete = expected in ("visible","occluded")
    for tag,name in (("intent","INTENT"), ("live","m4_actual/LIVE"), ("observation","m4_actual/OBSERVATION"),
                     ("profile","PROFILE"), ("seal","m4_actual/SEAL")):
        need(facts[tag+"_sha256"] == sha(work/(name+".json")), "chain")
    tiny, full = answer["tiny"], answer["expanded"]
    f = tiny["focus"]
    need(tiny == facts["facts"] and full == dict(tiny,line=full["line"]) and
         f["selected_by"] == "callback" and
         f["choice"] == initial["choice"] == obs["work"]["selection"]["choice"] and
         f["outcome"] == ("measured" if complete else expected) and
         tiny["verified_stations"] == (5 if complete else 0) and
         tiny["read_only"] and not tiny["geometry_edit_authorized"] and not tiny["writes"] and
         facts["binding_sha256"] == live["binding_sha256"] and not live["new_render"],"wrong_facts")
    need(answer["before"] == 0 and answer["after"] == answer["total"] == run["host_calls"] and
         answer["early"] == "observation_not_ready" and answer["reused"] == "observation_spent" and
         answer["stale"] == "observation_expired", "scope")
    if standalone:
        need("planner" not in answer, "mixed_consumers")
    elif key != "control":
        need(answer["bad_question"] == "intent_mismatch" and
             answer["first_host_calls"] == run["host_calls"] and
             answer["expired_consumer"] == "source_unavailable" and
             len(answer["summaries"]) == 4, "planner_boundary")
        for k,reply in enumerate(answer["summaries"]):
            need(reply["read_only"] and not reply["geometry_edit_authorized"] and
                 not reply["trial_authorized"] and not reply["writes"] and reply["health"]=="unknown"
                 and reply["state"]==("measured" if complete and k<3 else "unknown"), "planner_claim")
    verified = None
    if complete:
        verified = verify_control(key,work,obs,live)
        need(full["line"] == dict(status=expected, oblique_intervals=verified["intervals"],
                                  domain="front_trace_only"),"wrong_summary")
        need(profile["profile"]["stations"][2]["point"] == profile["point"],"primary_changed")
    else:
        need(full["line"] is None and not (work/"M4_LINE.json").exists() and
             not profile["point"] and live["binding"] is None,"unexpected_probe")
    return dict(outcome=f["outcome"], selected=f["choice"], verified_stations=tiny["verified_stations"],
                m4=kit["m4_calls"], downstream=kit["m6_calls"], host=run["host_calls"],
                host_window_seconds=run["host_window_seconds"], check_seconds=answer["line_seconds"] if complete else None,
                planner_questions=len(answer.get("summaries",[])), note_bytes=answer["default_bytes"],
                note_with_line_bytes=answer["full_bytes"], trace=verified, writes=run["writes"],
                independent_peak_mm=kit.get("independent_peak_mm"), native_peak_mm=kit.get("host_peak_mm"),
                profile=kit.get("normalized_profile_sha256"))


def main(root, target, *, standalone=False):
    need({p.name for p in root.iterdir()}==set(EXPECTED),"unexpected_windows")
    cases = {k:one(root/k, standalone=standalone) for k in EXPECTED}
    need(cases["control"]["profile"] == cases["plain"]["profile"] and cases["plain"]["profile"],
         "changed_primary_control")
    for r in cases.values():
        del r["profile"]
    summary = {k:sum(x[k] for x in cases.values()) for k in
               ("m4","downstream","host","verified_stations","planner_questions","writes")}
    summary.update(windows=len(cases), outcomes=Counter(r["outcome"] for r in cases.values()),
                   intervals=Counter(k for r in cases.values() if r["trace"] for k in r["trace"]["intervals"]),
                   independent_front_pieces=sum(r["trace"]["pieces"] for r in cases.values() if r["trace"]))
    with target.open("x",encoding="utf-8") as fp:
        json.dump(dict(summary=summary,cases=cases),fp,allow_nan=False,indent=2)
    print(json.dumps(summary))


if __name__ == "__main__":
    need(sys.argv[3:] in ([],["--standalone"]), "args")
    main(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]), standalone="--standalone" in sys.argv)
