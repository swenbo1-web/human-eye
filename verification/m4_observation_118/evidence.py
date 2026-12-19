"""Independent accounting from sealed local M4 receipts. No private paths in output."""
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from check_live import Rays, audit_kit, audit, read, need, sha, main as check_live
from check_acceptance import fetch
sys.path.insert(0,str(HERE.parent/"m4_prepared_intent_116"))
from verify_package import verify


def count_host(root):
    n = read(root/"AFTER.json")["requests"]
    rows = list(root.glob("[0-9][0-9]/SENT.json"))
    need(len(rows)==n,"incomplete_host_wire")
    return n


def portable(log):
    value = log.read_text(encoding="utf-8-sig")
    count,seconds,skip = re.findall(r"Ran (\d+) tests in ([\d.]+)s\s+OK \(skipped=(\d+)\)",value)[-1]
    return dict(total=int(count), passed=int(count)-int(skip), skipped=int(skip), seconds=float(seconds))


def check_pair(root, name, assignment):
    folder = root/name
    work = folder/"cold"/"workspace"
    original = audit_kit(folder/"cold","profile")
    ready = read(folder/"PREPARED.json")
    record = read(work/"INTENT.json")
    need(ready == {k:v for k,v in record.items() if k!="age_before_live_seconds"}, "choice_changed")
    opt = ready["comparison"]
    need(opt["rays"]==[25]*4 and opt["eligible"]==len(opt["rows"])==25,"lookup_budget")
    link = json.loads(fetch(assignment["registration"]))
    owner = json.loads(fetch(link["input"]))
    need(assignment["provenance"]==owner["pair"]["sha256"],"pair_identity")
    sources = json.loads(fetch(owner["pair"]))["cases"]["registered"]["sources"]
    actual = read(work/"m4_actual/OBSERVATION.json")
    current = sources["current"]
    need(current==actual["current"] and current["views"]["front"]["file"]["sha256"]==ready["photo_sha256"],
         "same_current")
    optical = {}
    for label,src in sources.items():
        cap = json.loads(fetch(link["capture"][label]))
        need(cap["native"]==src["native"] and cap["source"]==src["source"],"wrong_capture")
        with np.load(BytesIO(fetch(src["native"])),allow_pickle=False) as arrays:
            mesh=dict(arrays)
        cl = {k["name"]:k for k in cap["cameras"]}
        rays = {k:Rays(mesh,src["views"][k],cl[k]["clip"]) for k in ("front","oblique")}
        optical[label] = (src,mesh,cl,rays)
    a, b = [optical[k][1] for k in ("current","historical")]
    need(all(np.array_equal(a[k],b[k]) for k in a if k!="world") and
         np.array_equal(a["world"][:,:2],b["world"][:,:2]), "topology_or_lateral_change")
    rows = []
    worst = 0.
    for i,row in enumerate(opt["rows"]):
        y,x=divmod(i,5)
        label = "ABCDE"[y]+str(x+1)
        xy = [144+352*(5+4*k)/26 for k in (x,y)]
        need(label==row["label"], "choice_order")
        hits = []
        for role,(src,mesh,camera,rays) in optical.items():
            hit = rays["front"].hit(xy)
            m = np.asarray(src["views"]["oblique"]["world_camera"])
            local = np.linalg.solve(m[:3,:3],hit["world"]-m[:3,3])
            size = src["views"]["oblique"]["full_resolution"][0]
            uv = size/2 + local[:2]*[size,-size]/src["views"]["oblique"]["scale"]
            side = rays["oblique"].hit(uv)
            projected = "current_oblique_px" if role=="current" else "reference_oblique_px"
            need(np.linalg.norm(uv-row[projected]) < 1.e-6 and
                 hit["face"]==side["face"]==row["triangle"] and
                 np.linalg.norm(hit["world"]-side["world"])<1.e-9, "different_oblique")
            hits.append(hit)
        need(np.linalg.norm(hits[0]["w"]-hits[1]["w"])<1.e-7,"material_mismatch")
        delta = (hits[0]["depth"]-hits[1]["depth"])*1000
        worst = max(worst,abs(delta-row["current_minus_reference_mm"]))
        rows.append((abs(delta),label,delta))
    rows.sort(reverse=True)
    expected = "skip" if rows[0][0] <= .008 else rows[0][1]
    confirm = read(folder/"CHECK.json")
    need(worst<1.e-7 and expected==ready["choice"]==actual["work"]["selection"]["choice"]==
         confirm["facts"]["focus"]["choice"] and confirm["rejection"]=="different_prepared_target","wrong_peak")
    downstream = read(work/"REGION.json")["numbers"]
    need(downstream["reference"] is None and downstream["estimate"] is None and
         not downstream["writes"] and not downstream["geometry_edit_authorized"],"unexpected_history")
    if expected!="skip":
        src,mesh,cams,_ = optical["current"]
        need(audit(mesh,src["views"],cams,actual)["intervals"] ==
             confirm["facts"]["line"]["oblique_intervals"]==["visible"]*4, "wrong_intervals")
    return (current,dict(choice=expected, signed_peak_at_chosen_centre_mm=rows[0][2] if expected!="skip" else None,
                    outcome=confirm["facts"]["focus"]["outcome"], preselection_rays=sum(opt["rays"]),
                    postselection_m4=original["m4_calls"],downstream=original["m6_calls"],
                    host=count_host(folder/"cold"), change_rejected=confirm["rejection"],worst_delta_mm=worst))


def collect(root):
    bundles = {}
    for d in ("release","r2"):
        verified = read(root/d/"VERIFIED.json")
        need(verify(root/d,verified["commit"])==verified,"release_drift")
        bundles[d] = verified
    live = {}
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        for d,f in (("windows","LIVE_VERIFIED.json"),("r2_live","R2_LIVE.json")):
            output = Path(tmp)/f
            check_live(root/d,output)
            live[d] = read(output)
            need(live[d] == read(root/f),"changed_results")
    a,b = live["windows"], live["r2_live"]
    need(a["summary"]==b["summary"],"changed_live_summary")
    for k,v in b["cases"].items():
        for key in ("outcome","selected","verified_stations","note_bytes","note_with_line_bytes",
                    "planner_questions","downstream","host","m4"):
            need(v[key]==a["cases"][k][key],"changed_case")
    need(b["cases"]["near"]["trace"]["verified_distinct_hits"],"missing_witness")
    r = read(root/"reopen"/"INVALIDATION.json")
    check = audit_kit(root/"reopen","profile")
    need(r["denials"]==["observation_expired"]*3 and r["before"]==read(root/"reopen/AFTER.json")
         and r["reload"]==read(root/"reopen/LOAD.json") and check["writes"]==0 and
         all(r["before"][k]==r["reload"][k] for k in ("file","pid")) and
         all(r["before"][k]!=r["reload"][k] for k in ("mesh","obj","scene")), "changed_reload")
    assignments = read(root/"pairs/PAIRS.json")
    same,points = None,{}
    for k in ("neutral","first","second"):
        current,points[k] = check_pair(root/"pairs",k,assignments[k])
        need(same is None or same==current,"current_changed")
        same = current
    replay = read(root/"R2_REPLAY.json")
    prev = read(root/"replay-independent.json")
    need(set(replay["cases"])==set(prev["cases"]) and len(replay["cases"])==80,"archive_count")
    through = replay["summary"].copy()
    for k,row in replay["cases"].items():
        need(all(row[x]==prev["cases"][k][x] for x in ("observation_sha256","outcome","verified")),
             "replay_drift")
        if row["verified"]:
            need(row["proof"]["intervals"] == row["independent"]["intervals"] ==
                 prev["cases"][k]["independent"]["intervals"] and not row["proof"]["witnesses"],
                 "intervals_drift")
    for name in ("pieces","overlaps","comparisons"):
        through[name] = sum(r.get("independent",{}).get(name,0) for r in replay["cases"].values())
    actual = b["summary"]
    r2 = dict(cold_sessions=actual["windows"]+1+len(points),
              m4=actual["m4"]+check["m4_calls"]+sum(p["postselection_m4"] for p in points.values()),
              downstream=actual["downstream"]+check["m6_calls"]+sum(p["downstream"] for p in points.values()),
              host=actual["host"]+check["host_calls"]+sum(p["host"] for p in points.values()))
    need(r2==dict(cold_sessions=12,m4=24,downstream=80,host=136),"r2_accounting")
    former = read(root/"export-diagnostic.json")
    need(former["new_host"]==former["new_requests"]==0, "unexpected_attempt")
    return dict(runtime=bundles["r2"], previous_check=bundles["release"]["commit"],
                r1_portable=portable(root/"portable-r1.log"),r2_portable=portable(root/"portable-r2.log"),
                preparation=dict(cold=1,fixtures=4,base_photos=8),
                first_export_failure=dict(exit=former["exit"],scene_started=False),
                r1_repeated_development_conditions=a["summary"],r2_including_controls=r2,
                r2_development=b, separate_references=points,analytical_stress=read(root/"STRESS.json"),
                sealed_archive_replay=through, owner_same_file_reload=dict(denials=len(r["denials"]),
                    trigger="owner_load_post",same_process=True, calls=r["original_calls"]),
                model_runs=0,asset_edits=0,defaults_changed=False)


if __name__=="__main__":
    reports = collect(Path(sys.argv[1]).resolve(strict=True))
    with Path(sys.argv[2]).open("x",encoding="utf-8",newline="\n") as f:
        json.dump(reports,f,allow_nan=False,indent=2,sort_keys=True)
        f.write("\n")
    print("checked",reports["r2_including_controls"])
