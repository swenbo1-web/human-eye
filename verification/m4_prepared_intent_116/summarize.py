"""Recompute the public paired measures, including abstentions and unmodified load."""
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
import sys

ARMS = ("agent", "v2", "designated")
HITS = ("primary", "any", "adjacent", "adjacent_distinct")


def valid(row, metric):
    a = row.get("meets")
    if a is None:
        return False
    if len(a)!=5 or any(type(v) is not bool for v in a):
        raise ValueError("invalid_station_outcome")
    result = {"primary":a[2], "any":any(a), "adjacent":any(x and y for x,y in zip(a,a[1:])),
              "adjacent_distinct":row["adjacent_distinct"]}
    if result[metric]!=row[metric] or result["adjacent_distinct"] and not result["adjacent"]:
        raise ValueError("mismatched_outcome")
    return result[metric]


def arm_summary(rows, arm):
    changed = [r for r in rows if r["sign"]]
    control = [r[arm] for r in rows if not r["sign"]]
    actual = [r[arm] for r in rows]
    measured = [r for r in actual if r["status"]=="measured"]
    for r in rows:
        data = r[arm]
        if "meets" in data:
            peak = r["peak_mm"]
            test = [bool(peak and s*peak > 0 and abs(s)>=abs(peak)*.5 and abs(s)>.008)
                    for s in data["signed_delta_mm"]]
            if data["meets"]!=test:
                raise ValueError("incorrect_physical_label")
    return dict(changed=len(changed),unmodified=len(control),
                hits={h:sum(valid(r[arm],h) for r in changed) for h in HITS},
                status=dict(Counter(d["status"] for d in actual)),
                changed_measured=sum(r[arm]["status"]=="measured" for r in changed),
                changed_skipped=sum(r[arm].get("choice")=="skip" for r in changed),
                unmodified_measured=sum(r["status"]=="measured" for r in control),
                unmodified_skipped=sum(r.get("choice")=="skip" for r in control),
                calls=[sum(x["calls"][j] for x in actual if x.get("calls")) for j in range(2)],
                m6_on_control=sum(x["calls"][1] for x in control if x.get("calls")),
                stations=len(measured)*5, segments=sum(r["path_faces"] for r in measured),
                worst_native_mm=max((r["native_mm"] for r in measured),default=None))


def statistics(records):
    result={}
    for arm in ARMS:
        actual=[x[arm] for x in records]
        metrics={}
        for key in ("service_seconds","preparation_s","answer_s","before_open_s","host_s",
                    "end_to_end_s","decision_wait_ns","first_bytes","numbers_bytes"):
            values = [x[key] for x in actual if x.get(key) is not None]
            if values:
                metrics[key]=dict(n=len(values),median=median(values),max=max(values),sum=math.fsum(values))
        result[arm]=metrics
    return result


def summarize(study):
    rows = study["records"]
    if len(rows)!=40 or len({r["case"] for r in rows})!=40:
        raise ValueError("wrong_cohort")
    changed = [r for r in rows if r["sign"]]
    if len(changed)!=30:
        raise ValueError("wrong_effect_denominator")
    carriers={}
    for k in sorted({r["carrier"] for r in rows}):
        cohort=[r for r in rows if r["carrier"]==k]
        if len(cohort)!=4 or sum(not r["sign"] for r in cohort)!=1:
            raise ValueError("different_source_balance")
        carriers[k]={arm:{h:sum(valid(r[arm],h) for r in cohort if r["sign"])
                          for h in HITS} for arm in ARMS}
    for row in rows:
        for arm in ARMS:
            d=row[arm]
            measured=d["status"]=="measured"
            if (d.get("calls")!=[2,10 if measured else 0] or
                    ("meets" in d)!=measured or d["writes"]!=0):
                raise ValueError("unexpected_work")
        lookup=row["designated"]["lookup"]
        if (lookup["suggested"]!=row["designated"]["choice"] or
                lookup["eligible"]+sum(lookup["unknown"].values())!=25 or
                not 4*lookup["eligible"]<=lookup["lookup_rays"]<=100):
            raise ValueError("wrong_lookup")
    split={}
    for name in ("all","analytic","scan"):
        group = [r for r in rows if name=="all" or r["family"]==name]
        split[name] = {a:arm_summary(group,a) for a in ARMS}
    gains = {}
    for a,b in (("v2","agent"),("agent","designated"),("v2","designated")):
        gains[a+"_to_"+b] = {h:dict(Counter(
            str(int(valid(r[a],h)))+str(int(valid(r[b],h))) for r in changed)) for h in HITS}
    lookups=[r["designated"]["lookup"] for r in rows if "lookup" in r["designated"]]
    coverage=dict(positions=len(lookups)*25,checks=sum(x["lookup_rays"] for x in lookups),
                  eligible=sum(x["eligible"] for x in lookups),
                  unknown=dict(sum((Counter(x["unknown"]) for x in lookups), Counter())),
                  independent=sum(x["independent_rays"] for x in lookups),
                  reasons=dict(Counter(x["reason"] for x in lookups)))
    return dict(criteria="signed current depth minus independent neutral, >= half peak and > .008 mm",
                arms=split,sources=carriers,registered=coverage,paired_transitions=gains,
                metrics=statistics(rows),invalid_intervention=sum(not r["peak_mm"] for r in changed),
                front_upper_bound=sum(bool(r["reachable"]["primary_count"]) for r in changed),
                measured_arms=sum(r[a]["status"]=="measured" for r in rows for a in ARMS),
                read_only=all(r[a].get("writes")==0 for r in rows for a in ARMS))


if __name__=="__main__":
    score, summary = [Path(n) for n in sys.argv[1:]]
    data=summarize(json.loads(score.read_bytes()))
    if summary.exists():
        if data != json.loads(summary.read_bytes()):
            raise ValueError("summary_changed")
        print("Matched three arms, effect signs, denominators and transitions.")
    else:
        with summary.open("x",encoding="utf8",newline="\n") as f:
            json.dump(data,f,indent=2,sort_keys=True,allow_nan=False)
            f.write("\n")
