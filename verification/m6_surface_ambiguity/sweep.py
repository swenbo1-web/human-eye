"""Repeat a preregistered analytic comparison. All quantities are in mm."""
from collections import Counter
from pathlib import Path
from statistics import fmean, median
from time import perf_counter
import argparse
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from decision import evaluate, NUM

FILES = ["PLAN.md", "DESIGN.md", "surface.py", "independent.py", "decision.py", "sweep.py",
         "storage.py", "native.py", "native_blender.py", "path_bound.py", "test_study.py", "baseline.py"]


def fingerprint():
    return {k: hashlib.sha256((HERE/k).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for k in FILES}


def aggregate(rows):
    n = len(rows)
    summary = dict(grids=n, choices=dict(Counter(r["question"] or "skip" for r in rows)),
                   known_target_mean=fmean(r["oracle"] for r in rows),
                   control={}, questions={}, paired_vs_minimax={})
    for name in rows[0]["answers"]:
        data = [r["answers"][name] for r in rows]
        item = dict(asked=sum(1 for x in data if x.get("choice", True) is not None))
        for key in ("gain", "rms_gain", "worst_regret", "worst_rms"):
            item[key] = fmean(v[key] for v in data)
        item["max_regret"] = max(v["worst_regret"] for v in data)
        summary["questions"][name] = item
        comp = {}
        for key in ("gain", "rms_gain", "worst_regret"):
            d = [(r["answers"]["minimax"][key]-x[key])*(-1 if key == "worst_regret" else 1)
                 for r, x in zip(rows, data)]
            comp[key] = dict(win=sum(x > NUM for x in d), loss=sum(x < -NUM for x in d),
                             tie=sum(abs(x) <= NUM for x in d), min=min(d), max=max(d), mean=fmean(d))
        summary["paired_vs_minimax"][name] = comp
    for name in rows[0]["controls"]:
        data = [r["controls"][name] for r in rows]
        summary["control"][name] = dict(
            violations=sum(not x["passes"] for x in data), max_harm=max(x["peak"] for x in data),
            effort=fmean(x["effort"] for x in data), avg_worst_gain=fmean(x["worst_gain"] for x in data),
            nonzero=sum(x["effort"] > NUM for x in data))
    for key in ("wrong", "absent"):
        data = [r[key] for r in rows if key != "wrong" or r["question"]]
        summary[key] = dict(exposed=len(data), at_risk=sum(x > NUM for x in data),
                            peak=max(data, default=0.))
    # An illustrative cost in the same loss units is not a production threshold.
    summary["one_question_cost"] = []
    for cost in (0., .002, .008, .02):
        yes = [r for r in rows if r["answers"]["none"]["worst_regret"]
               - r["answers"]["minimax"]["worst_regret"] > cost+NUM]
        summary["one_question_cost"].append(dict(
            cost_mm=cost, asked=len(yes), avg_net_reduction=sum(
                r["answers"]["none"]["worst_regret"]-r["answers"]["minimax"]["worst_regret"]-cost
                for r in yes)/n))
    return summary


def summarize(rows):
    sizes = [13, 17]
    groups = [[r for r in rows if r["size"] == s] for s in sizes]
    assert [x["case"] for x in groups[0]] == [x["case"] for x in groups[1]]
    return dict(combined=aggregate(rows), by_size={s: aggregate(gr) for s, gr in zip(sizes, groups)},
                same_question=sum(a["question"] == b["question"] for a, b in zip(*groups)),
                comparison_units=len(groups[0]),
                maximum_added_bend=max(r["added_deg"] for r in rows),
                fixed_changes=sum(r["protected"] for r in rows))


def run(seed, path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=False)
    src = fingerprint()
    (path/"LOCK.json").write_text(json.dumps(dict(seed=seed, scripts=src), indent=2))
    rows, latency = [], []
    start = perf_counter()
    with (path/"CASES.jsonl").open("x", encoding="utf8") as stream:
        for i in range(48):
            for size in (13, 17):
                t0 = perf_counter()
                try:
                    row = evaluate(seed, i, size)
                except Exception as exc:
                    stream.write(json.dumps(dict(case=i, size=size, error=repr(exc)))+"\n")
                    raise
                latency.append(perf_counter()-t0)
                rows.append(row)
                stream.write(json.dumps(row, sort_keys=True, allow_nan=False)+"\n")
                stream.flush()
    assert src == fingerprint()
    summary = summarize(rows)
    (path/"SUMMARY.json").write_text(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
    (path/"TIME.json").write_text(json.dumps(dict(seconds=perf_counter()-start, grids=len(rows),
                                                median=median(latency), times=latency)))
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("seed", type=int)
    cli.add_argument("new_directory")
    args = cli.parse_args()
    print(json.dumps(run(args.seed, args.new_directory)["combined"], indent=2))
