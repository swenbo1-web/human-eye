"""Compact, source-keyed evidence. Never exports tickets, machine or directory names."""
import statistics as stat
from pathlib import Path
from collections import Counter
from math import dist
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import read, save, pin, loaded, verify, need, ensure_isolated
from reissue import wire_check


def real_follow(run,case,lab):
    record = loaded(run["plan"])["selected"][case]
    sel = record["marks"][lab]
    studies = loaded(record["result"])["study"]
    ks = [loaded(studies[k])["candidate"]["numerator"]/64 for k in ("base","split")]
    results = {}
    for mode in ("exact","rounded"):
        actual = []
        for key,src in record["registrations"].items():
            line = run["issued"][case][key]
            need(line["start"]["returncode"]==0)
            root = verify(line["result"]).parent
            w = wire_check(root)
            data = loaded(line["result"])
            need(len(w["records"])==12 and data["calls"]==dict(m4=2,m6=10))
            p = data["queries"][lab+"_"+mode]
            i = (5 if lab=="A" else 7)+(4 if mode=="rounded" else 0)
            packet = read(root/("rpc-%02d"%(i+1))/"RX.bin")
            import json
            text = json.loads(packet["result"]["content"][0]["text"])
            need(text==p["reply"] and p["measured"])
            v = loaded(src)["current"]
            need(text["source_sha256"]==v["source"]["sha256"] and text["geometry_sha256"]==v["geometry_sha256"])
            q = text["triangle"]
            with np.load(verify(v["native"]),allow_pickle=False) as m:
                xyz,tri = m["world"],m["triangles"][q]
                need(list(tri) == text["ordered_vertices"] and list(m["triangle_loops"][q])==text["loop_indices"])
            predicted = np.asarray(text["barycentric"]) @ xyz[tri]
            world_error = 1e3*dist(predicted, text["world_m"])
            need(world_error<1e-6 and all(text[r]["triangle"]==q and text[r]["native_hit_error_mm"]<.008
                                          for r in ("front","oblique")))
            if mode=="exact":
                need(text["pixel"]==sel["xy"] and q==sel["face"] and
                     dist(text["barycentric"],sel["barycentric"])<1.e-8)
                anchor = (0 if key!="split" else 1)
                state = "current" if key=="current" else "history"
                for angle,expected in sel["projections"][anchor]["reprojections"][state].items():
                    need(dist(text[angle]["pixel"],expected["pixel"])<=1.e-6 and
                         abs(text[angle]["depth_m"]*1000-expected["depth_mm"])<1e-6)
            actual.append((key,text))
        positions = {k:t for k,t in actual}
        now = positions["current"]
        need(all(t["ordered_vertices"]==now["ordered_vertices"] and
                 dist(t["barycentric"],now["barycentric"])<=1.e-8 for _,t in actual))
        values = [(positions[k]["front"]["depth_m"]-now["front"]["depth_m"])*1000*w
                   for k,w in zip(("base","split"),ks)]
        delta = values[0]-values[1]
        if mode=="exact":
            need(abs(delta-sel["difference_mm"])<1e-8)
        results[mode] = dict(xy=now["pixel"],face=now["triangle"],same_face=now["triangle"]==sel["face"],
                  origin_mm=[1000*w for w in now["world_m"]],difference_mm=delta,
                  max_native_error_mm=max(t[q]["native_hit_error_mm"] for _,t in actual
                                          for q in ("front","oblique")),
                  deviation_from_request_mm=delta-sel["difference_mm"])
    results["distance_mm"] = dist(results["exact"]["origin_mm"], results["rounded"]["origin_mm"])
    return results


def quantile(data):
    data = list(data)
    return dict(min=min(data),median=stat.median(data),max=max(data),n=len(data))


def summarise(root):
    import json
    rep = read(root/"audit01/AUDIT.json")
    result = loaded(rep["table"])
    run = read(root/"recheck01/RUN.json")
    issue = loaded(run["plan"])
    need(issue["root"]==rep["table"])
    fresh = {k:{label:real_follow(run,k,label) for label in "AB"} for k in issue["selected"]}
    lines = read(root/"LEDGER.json")["verified"]
    sites = loaded(loaded(result["index"]["lock"])["inputs"])["sites"]
    body,pairs = {},[]
    for k,r in result["issued"].items():
        d = loaded(r)
        shop = lines[k+".base"]
        area = sites[k]
        item = body[k] = dict(current=shop["reason"],calls=shop["calls"],wrapper=shop["analytic_wrapper_passed"],
                     source_face=area["raw_face"],dispersion_deg=area["local_p90_degrees"],estimates={},
                     primary={},controls={},native=fresh.get(k))
        for tag,p in d["study"].items():
            st = loaded(p)
            item["estimates"][tag] = dict(status=st.get("reason",st["status"]),
               numerator=(st.get("candidate") or {}).get("numerator"), elapsed_s=d["times"][tag])
        if d["checks"]:
            item["controls"] = {name:v["reason"] for name,v in d["checks"].items()
                                    if isinstance(v,dict) and "reason"in v}
            item["controls"]["missing"] = d["checks"]["missing"]
            for tag in ("remote","reverse"):
                item["controls"][tag] = d["pairs"][tag]["prior"]["status"]
        for tag in ("split","smooth"):
            data = d["pairs"].get(tag)
            if not data or not data["issued"]:
                item["primary"][tag] = None
                continue
            prior = data["prior"]["effect"]
            cross = rep["checks"][k]["verified"][tag]
            study = [loaded(d["study"][j])["report"] for j in ("base",tag)]
            samples = [[v.get("current_minus_old_mm") for v in s["stations"]] for s in study]
            equal_raw = all(x is not None and x==y for x,y in zip(*samples))
            w = data["window"]
            vals = {key:{s:value[s] for s in ("face","ordered_vertices","xy","barycentric",
                    "difference_mm","fields_mm","retained","radii")} for key,value in w["centres"].items()}
            desc = dict(key=k,pair=tag,faces=prior["faces"],area_mm2=prior["reference_area_current_mm2"],
                 equal_raw_at_five=equal_raw,raw_stations=samples,
                 equal_projection_payload=prior["identical_station_projections"],
                 above_scale_mm2=prior["above_scale_mm2"],comparable=cross,
                 points=vals,continuous_upper_exclusive_px=w["continuous_upper_exclusive_px"],
                 timings={v:w[v] for v in ("prepare_s","select_s","sign_check_s","audit_s")},
                 n=w["eligible"],events=w["events"])
            item["primary"][tag] = desc
            pairs.append(desc)
    stats = {}
    for label in "ACBS":
        ps = [p["points"][label] for p in pairs]
        flip = [p["key"]+"."+p["pair"] for p in pairs
                if p["points"][label]["difference_mm"]*p["points"]["A"]["difference_mm"] < 0]
        statrow = stats[label] = dict(flipped=flip,retained=quantile(s["retained"] for s in ps))
        for kind in ("common","independent"):
            widths = [p["radii"][kind]["half_width_px"] or 0. for p in ps]
            statrow[kind] = dict(width=quantile(widths),
                          at_least={str(size):sum(w>=size for w in widths) for size in (.5,1,2,4)})
    eligible = [p for p in pairs if p["comparable"]["positive_mm2"]>0 and p["comparable"]["negative_mm2"]>0]
    m = tuple(k for k,p in body.items() if all(p["primary"].values()))
    return dict(denominators=dict(sources=6,sites=18,pairs=36,comparable=len(pairs),locations=m,
             opposite_regions=len(eligible),raw_equal=sum(p["equal_raw_at_five"] for p in pairs),
             projection_equal=sum(p["equal_projection_payload"] for p in pairs),
             fresh_slots=len(fresh)*3,unissued=issue["missing"]),
          host=dict(total_slots=len(lines),m4=sum(p["calls"]["m4"] for p in lines.values()),
             m6=sum(p["calls"]["m6"] for p in lines.values()),
             wrappers=sum(p["analytic_wrapper_passed"] for p in lines.values()),
             factory_and_session_s=result["index"]["measured_s"],
             select_build_s=quantile(sum(p["timings"][k] for k in ("prepare_s","select_s")) for p in pairs),
             native_issue_s=sum(e["start"]["elapsed_s"] for q in run["issued"].values() for e in q.values())),
          summary=stats,cases=body)


if __name__=="__main__":
    ensure_isolated()
    src,dest = (Path(k).resolve() for k in sys.argv[1:])
    data = summarise(src)
    print(data["denominators"],data["host"])
    for name,row in data["summary"].items():
        print(name,row)
    print(save(dest,data))
