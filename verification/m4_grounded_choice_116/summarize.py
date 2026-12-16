"""Recalculate the public 116 counts from signed per-station changes. No application or NumPy required."""
import collections
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
METRICS=("primary","any","adjacent","adjacent_distinct")


def require(ok):
    if not ok:
        raise ValueError("inconsistent matched evidence")


def audit(r):
    peak=r["peak_mm"]
    require((peak*r["sign"]>0 if r["sign"] else peak==0) == r["valid_intervention"])
    for k in ("agent","matched"):
        arm=r[k]
        status=arm["status"]
        if status=="measured":
            require(arm["calls"]==[2,10] and arm["host_calls"]==15)
            u=arm["signed_delta_mm"]
            m=[v*peak>0 and abs(v)>=abs(peak)*.5 and abs(v)>.008 for v in u]
            require(len(m)==5 and m==arm["meets"] and m[2]==arm["primary"] and any(m)==arm["any"])
            require(any(a and b for a,b in zip(m,m[1:]))==arm["adjacent"])
            require(not arm["adjacent_distinct"] or arm["adjacent"])
            require(not arm["primary"] or r["possible"][k]["primary_count"]>0)
        else:
            require(arm["calls"][1]==0 and "meets" not in arm)
    a,b=r["matched"],r["agent"]
    if a["status"]==b["status"]=="measured":
        require([max(4,min(8,x)) for x in b["grid"]]==a["grid"])
        require(not r["same_measured_line"] or a["signed_delta_mm"]==b["signed_delta_mm"])


def group(rows):
    edited=[r for r in rows if r["sign"]]
    controls=[r for r in rows if not r["sign"]]
    answer=dict(total=len(rows), changed=len(edited), unchanged=len(controls))
    for k in ("matched","agent"):
        numeric=[r[k] for r in rows if "numbers_bytes" in r[k]]
        out=dict(outcomes=dict(collections.Counter(r[k]["status"] for r in rows)),
                 controls=dict(collections.Counter(r[k]["status"] for r in controls)),
                 hits={m:sum(bool(r[k].get(m)) for r in edited) for m in METRICS},
                 geometric_opportunity={m:sum(r["possible"][k][m+"_count"]>0 for r in edited)
                                        for m in METRICS[:3]},
                 calls=[sum(r[k]["calls"][i] for r in rows) for i in range(2)],
                 physical_host_reads=sum(r[k]["host_calls"] for r in rows),
                 bytes={b:sum(t[b+"_bytes"] for t in numeric)
                        for b in ("numbers","summary","all_pages","stations")},
                 worker_seconds=round(sum(r[k].get("process_s",0) for r in rows),3),
                 wait_seconds_finished=round(sum(t["waiting_s"] for t in numeric),3),
                 max_native_disagreement_mm=max([0]+[t.get("worst_native_error_mm",0) for t in numeric]))
        answer[k]=out
    answer["changed_hits"]={}
    for m in METRICS:
        answer["changed_hits"][m]=dict(gain=[r["case"] for r in edited if r["agent"].get(m)
                                              and not r["matched"].get(m)],
                                       lost=[r["case"] for r in edited if not r["agent"].get(m)
                                             and r["matched"].get(m)])
    return answer


def summarize(data):
    rows=data["records"]
    require([r["case"] for r in rows]==["P%02d" % i for i in range(1,41)])
    require(len(set(r["carrier"] for r in rows))==10)
    for r in rows:
        audit(r)
    report=dict(all=group(rows), completed_both=group([r for r in rows
                if all(r[k]["calls"][0]==2 for k in ("matched","agent"))]),
                same_measured_line=sum(r["same_measured_line"] for r in rows),
                adapters=dict(collections.Counter(r["agent"]["adapter"] for r in rows)))
    for key in ("scan","analytic"):
        report[key]=group([r for r in rows if r["family"]==key])
    return report


if __name__=="__main__":
    source=Path(sys.argv[1]) if len(sys.argv)>1 else HERE/"SCORE.json"
    result=summarize(json.loads(source.read_bytes()))
    if (HERE/"SUMMARY.json").exists():
        require(result==json.loads((HERE/"SUMMARY.json").read_bytes()))
    print(json.dumps(result, indent=2, allow_nan=False))
