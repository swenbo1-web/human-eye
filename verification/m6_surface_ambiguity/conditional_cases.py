"""Held-out sensitivity to an untrusted preference response, offline only."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import cos, sin
from pathlib import Path
import secrets
from statistics import mean, median
import sys
from time import perf_counter

import highspy as hp
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from conditional import conditional, Alternative
from answer_risk import restrict, line
from decision import EPS, NUM, OPTIONS, QUESTIONS, offer, scene, area_mean, Scene
from surface import bounds, witness, check_limits, signed_rays
from independent import losses, integral, depth_metrics

PIN = ("CONDITIONAL.md", "conditional_cases.py", "conditional.py", "answer_risk.py",
       "decision.py", "surface.py", "independent.py")
LIMITS = (.0, .002, .008, .021)
MAIN = .008
METHODS = ("common", "trust", "local", "line", "line_floor", "max_depth", "floor_zero", "floor_common")


def fingerprint():
    return {s: sha256((HERE/s).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for s in PIN}


def make(seed, i, n):
    sc = scene(seed, i, n)
    if i < 48:
        return sc
    # Two or three signed ribbons. Unlike the first family, the main
    # preferences can affect distinct slopes of the same fold in opposite ways.
    rng = np.random.default_rng([i, seed, 827])
    a = rng.uniform(-1.4, 1.4)
    x, y = (sc.chart.xy-rng.uniform(-.65, .65, 2)).T
    u, v = cos(a)*x+sin(a)*y, cos(a)*y-sin(a)*x
    field = np.maximum(0., 1.-(u/8.5)**2-(v/8.2)**2)**1.3
    w = rng.uniform(1.6, 2.8)
    q = u+.7*np.sin(v*.64)
    ridge = np.exp(-((q-2.7)/w)**2)
    trough = np.exp(-((q+2.7)/w)**2)
    span = np.cos(.45*v-.4)
    along = np.sin(q*.45)
    sign = -1 if i % 2 else 1
    base = sign*rng.uniform(.12, .32)*(ridge-trough)
    s = (i//2) % 3
    amp = rng.uniform(.06, .17, 3)
    amp[s] += rng.uniform(.18, .43)
    terms = np.array([ridge-.12*trough, trough-.12*ridge, span*(.3+along)])
    family = field*(base+(OPTIONS*amp)@terms)
    absent = field*(-base-.12*span*along)
    return Scene(sc.chart, sc.height, family, "ribbons", absent)


def combination(ch, alt, common, b):
    floor = area_mean(ch, common)
    d = b-common
    if np.min(alt.gain(b)) >= floor-1e-10:
        return b
    lo, hi = 0., 1.
    for _ in range(36):
        t = (lo+hi)*.5
        if np.min(alt.gain(common+t*d)) >= floor-1e-10:
            lo = t
        else:
            hi = t
    return common+lo*d


def score(sc, b, selected, alt, *, measured):
    ch, r = sc.chart, sc.family
    check_limits(ch, b)
    yes, no = bounds(ch, r[selected], EPS), bounds(ch, r[~selected], EPS)
    y, h = witness(ch, yes, b), witness(ch, no, b)
    if max(y) > NUM:
        raise ArithmeticError("selected constraint failed")
    gain = area_mean(ch, b)
    wrong = min(alt.gain(b, check=True))
    unlisted = witness(ch, sc.absent[None], b)[1]
    record = dict(gain=gain, wrong_gap=h[0], wrong_harm=h[1], worst_wrong_gain=float(wrong),
                  outside_harm=unlisted)
    if measured:
        # A separate implementation reconstructs the unsplit triangle cuts
        # and exact quadratic integral on every envelope endpoint.
        direct = [losses(ch.faces, ch.area, row, b) for row in no]
        if max(abs(h[0]-max(d["outside_mm"] for d in direct)),
               abs(h[1]-max(d["harm_mm"] for d in direct))) > NUM:
            raise ArithmeticError("independent pointwise check")
        reduced, worst = [], []
        for q in no:
            before, a = depth_metrics(ch.faces, ch.area, q)
            after, z = depth_metrics(ch.faces, ch.area, q-b)
            if before-after < wrong-NUM:
                raise ArithmeticError("robust gain overclaimed")
            reduced.append(before-after)
            worst.append(a-z)
        for q in yes:
            g = float(np.average(integral(q[ch.faces])-integral((q-b)[ch.faces]), weights=ch.area))
            if abs(g-gain) > NUM:
                raise ArithmeticError("gain mismatch")
        record.update(endpoint_worst_mean=min(reduced), endpoint_worst_rms=min(worst))
    return record


def measure(seed, i, n):
    t = perf_counter()
    sc = make(seed, i, n)
    ch, r = sc.chart, sc.family
    d = offer(ch, r)
    question = d["question"]
    row = dict(index=i, size=n, group=sc.group, selected=question, outcomes=[])
    if question is None:
        return dict(row, seconds=perf_counter()-t)
    common = d["common"]
    prior = d["estimate_mm"]
    y = bounds(ch, r, EPS)
    for side in (-1, 1):
        sel = OPTIONS[:, QUESTIONS.index(question)] == side
        q = bounds(ch, r[sel], EPS)
        ans = d["effects"][question]["conditional"][side]
        alt = Alternative(ch, signed_rays(ch, q), r[~sel], EPS)
        for limit in LIMITS:
            b = line(ch, y, common, ans, limit)
            values = dict(common=common, trust=ans, local=restrict(ch, y, q, limit),
                          line=b, line_floor=combination(ch, alt, common, b))
            costs = {}
            for name, floor in (("max_depth", "none"), ("floor_zero", "current"),
                                ("floor_common", "consensus")):
                start = perf_counter()
                plan, trace = conditional(ch, r, sel, error=EPS, limit=limit, common=common, floor=floor)
                values[name] = plan
                costs[name] = dict(trace, seconds=perf_counter()-start)
            metrics = {}
            for name, plan in values.items():
                use = name == "floor_common" or (limit == MAIN and name == "common")
                scores = score(sc, plan, sel, alt, measured=use)
                if name != "trust" and scores["wrong_gap"] > limit+NUM:
                    raise ArithmeticError("undeclared exposure")
                a = scores["worst_wrong_gain"]
                if name in ("line_floor", "floor_common") and a < prior-NUM:
                    raise ArithmeticError("regression against consensus")
                if name == "floor_zero" and a < -NUM:
                    raise ArithmeticError("regression against current")
                metrics[name] = scores
            for order in (("common", "line_floor", "floor_common", "floor_zero", "max_depth", "trust"),
                          ("local", "max_depth"), ("line", "max_depth")):
                for j, k in zip(order, order[1:]):
                    if metrics[j]["gain"] > metrics[k]["gain"]+NUM:
                        raise ArithmeticError("gain nesting: "+j+" > "+k)
            row["outcomes"].append(dict(limit=limit, side=side, values=metrics, costs=costs))
    return dict(row, seconds=perf_counter()-t)


def summarize(rows):
    group = dict(planned=len(rows), valid=sum("failure" not in r for r in rows),
                 questions=dict(Counter(r.get("selected") or ("failure" if "failure" in r else "skip")
                                        for r in rows)), limits={})
    by_side = [d for r in rows for d in r.get("outcomes", [])]
    for limit in LIMITS:
        sub = [q for q in by_side if q["limit"] == limit]
        if not sub:
            continue
        m = [q["values"] for q in sub]
        a = group["limits"][str(limit)] = dict(sides=len(m))
        for key in METHODS:
            values = [e[key] for e in m]
            a[key] = dict(gain=mean(r["gain"] for r in values),
                worst_harm=max(r["wrong_harm"] for r in values),
                mean_below_current=sum(r["worst_wrong_gain"] < -NUM for r in values),
                mean_below_consensus=sum(r["worst_wrong_gain"] < e["common"]["gain"]-NUM
                                         for r, e in zip(values, m)),
                outside_harm=max(r["outside_harm"] for r in values))
        extra = a["trust"]["gain"]-a["common"]["gain"]
        cand = a["floor_common"]
        cand.update(fraction_extra=(cand["gain"]-a["common"]["gain"])/extra if extra > NUM else None,
                    improves=sum(e["floor_common"]["gain"] > e["common"]["gain"]+NUM for e in m),
                    beats_line=sum(e["floor_common"]["gain"] > e["line_floor"]["gain"]+NUM for e in m),
                    worse_rms_count=sum(e["floor_common"]["endpoint_worst_rms"] < -NUM for e in m),
                    min_endpoint_rms_gain=min(e["floor_common"]["endpoint_worst_rms"] for e in m),
                    max_rounds=max(q["costs"]["floor_common"]["rounds"] for q in sub),
                    max_cuts=max(q["costs"]["floor_common"]["cuts"] for q in sub),
                    median_s=median(q["costs"]["floor_common"]["seconds"] for q in sub))
    return group


def run(dest, *, pilot=False, repeat=None):
    dest.mkdir(exist_ok=False)
    if repeat is not None:
        lock = json.loads(repeat.read_bytes())
        if fingerprint() != lock["files"] or pilot != lock["pilot"]:
            raise RuntimeError("changed source")
        seed = lock["seed"]
    else:
        seed = 9751 if pilot else secrets.randbits(32)
    stamp = dict(files=fingerprint(), seed=seed, pilot=pilot, numpy=np.__version__, highs=hp.Highs().version())
    def save(name, d):
        with (dest/name).open("x", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(d, sort_keys=True, indent=2, allow_nan=False)+"\n")
    save("LOCK.json", stamp)
    start = perf_counter()
    rows = []
    with (dest/"CASES.jsonl").open("x", encoding="utf-8", newline="\n") as f:
        for i in ([0, 2, 5, 8, 48, 51, 55] if pilot else range(72)):
            for n in (13, 17):
                try:
                    r = measure(seed, i, n)
                except (ArithmeticError, RuntimeError, ValueError) as e:
                    r = dict(index=i, size=n, failure=type(e).__name__+" "+str(e))
                    print(r, flush=True)
                print(json.dumps(r, sort_keys=True, allow_nan=False), file=f, flush=True)
                rows.append(r)
            if pilot or (i+1) % 12 == 0:
                print(i, round(perf_counter()-start, 2), flush=True)
    if stamp["files"] != fingerprint():
        raise RuntimeError("source changed")
    result = {}
    for k, src in (("all", rows), ("earlier_family", [r for r in rows if r["index"] < 48]),
                   ("ribbons", [r for r in rows if r["index"] >= 48]),
                   ("size13", rows[::2]), ("size17", rows[1::2])):
        result[k] = summarize(src)
    save("SUMMARY.json", result)
    save("TIME.json", {"elapsed_s": perf_counter()-start})
    print(result["all"]["planned"], result["all"]["valid"], flush=True)


if __name__ == "__main__":
    cmd = argparse.ArgumentParser()
    cmd.add_argument("new_directory", type=Path)
    cmd.add_argument("--pilot", action="store_true")
    cmd.add_argument("--repeat", type=Path)
    args = cmd.parse_args()
    run(args.new_directory.resolve(), pilot=args.pilot, repeat=args.repeat)
