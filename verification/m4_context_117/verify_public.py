"""Recount the published observations with the standard library. No access to meshes or labels by path."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def need(ok, field):
    if not ok:
        raise ValueError(field)


def load(name, expected):
    data = (ROOT/(name+".json")).read_bytes().replace(b"\r\n", b"\n")
    need(sha256(data).hexdigest()==expected, name)
    return json.loads(data)


def summarize(items):
    result=Counter()
    for v in items:
        result.update(inputs=1,registered=int(v["status"]=="measured"),
                      skipped=int(v["choice"]=="skip"),incomplete=0,m4=v["calls"][0],m6=v["calls"][1])
        for key in ("primary","any","adjacent","adjacent_distinct"):
            result[key]+=int(v[key])
    return dict(result)


def run():
    new = load("SCORE","16ff3bcf21d523b38a9d897c3bc9db37c9c6b86d275288db5fcaa8a16ae2f630")
    old = load("SEALED_REPLAY","534844ea67dcd9b9725c1862e744f78501c94bda82e595cc67c5ece09eba54da")
    check = load("COMPAT","810bfe91847da9addf262024a9116d0c4e42526e869b73f1fe8be6956b5dc23b")
    rows, totals = new["cases"], new["results"]
    need(len(rows)==40==len(set(r["id"] for r in rows)) and sum(bool(r["sign"]) for r in rows)==30,
         "denominator")
    for mode, pixels in (("full",640**2),("region",352**2)):
        cost=Counter()
        group=totals[mode]
        for row in rows:
            q=row[mode]
            need(q["writes"]==0 and q["cost"]["pixels"]==pixels, "writable_or_size")
            cost.update(q["cost"])
            d=q["signed_delta_mm"]
            peak=row["peak_mm"]
            need((peak==0)==(row["sign"]==0) and row["sign"]*peak>=0,"sign")
            if d is not None:
                need(len(d)==5 and q["calls"]==[2,10] and q["status"]=="measured","measurement")
                hits=[s*peak>0 and abs(s)*2>=abs(peak) and abs(s)>.008 for s in d]
                need(hits==q["meets"],"signed_material")
            else:
                need(q["calls"]==[2,0] and q["status"]=="agent_declined" and q["choice"]=="skip","skip")
                hits=[False]*5
            pairs=any(a and b for a,b in zip(hits,hits[1:]))
            need((hits[2],any(hits),pairs)==(q["primary"],q["any"],q["adjacent"]),"credit")
            need(not q["adjacent_distinct"] or pairs,"distinct_subset")
        need(cost==group["cost"],"wire_totals")
        for name,test in (("overall",lambda r: True),("changed",lambda r:r["sign"]),
                          ("unchanged",lambda r:not r["sign"]),
                          ("first_changed",lambda r:r["sign"] and r["first"]==mode),
                          ("first_unchanged",lambda r:not r["sign"] and r["first"]==mode),
                          ("scan_changed",lambda r:r["sign"] and r["family"]=="scan"),
                          ("analytic_changed",lambda r:r["sign"] and r["family"]=="analytic")):
            need(group[name]==summarize(r[mode] for r in rows if test(r)),name)
    for metric,table in totals["paired"].items():
        expected=Counter("".join(str(int(r[k][metric])) for k in ("full","region"))
                         for r in rows if r["sign"])
        need(table==dict(expected),"paired")
    need(totals["same_label"]==sum(r["full"]["choice"]==r["region"]["choice"] for r in rows),"labels")
    old_counts=sum((Counter(old["arms"][k]) for k in ("agent","v2","designated")), Counter())
    need(old_counts==Counter(old["total_120"]) and old_counts["cases"]==120,"old")
    need(new["lock_sha256"]==check["locked_sha256"] and check["replay"]["views"]==80 and
         check["replay"]["reports_identical"]==160,"release")
    print("OK. 40 pairs, 30 changes, 10 unchanged. 120 earlier windows counted separately.")
    print("Old numbers / prior with focus / new primary", *(old_counts[k+"_o200k_base"]
          for k in ("numbers","with_focus","new_primary")))
    print("Full / region bytes", *(totals[k]["cost"]["model_bytes"] for k in ("full","region")))


if __name__=="__main__":
    run()
