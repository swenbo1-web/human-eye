"""Study rejecting or reordering questions after enforcing response constraints."""
from pathlib import Path
from hashlib import sha256
from time import perf_counter
from statistics import mean, median
import argparse
import json
import secrets
import sys

import highspy as hp
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import confirm as prev
from confirm import base, Alternative, QUESTIONS, OPTIONS, EPS, NUM, offer, area_mean
from independent import depth_metrics
from question import decide
from surface import signed_rays, bounds

RHO = (0., .25, .5, 1.)
COST = (0., .0001, .0005, .001)
DEV = (0, 2, 4, 5, 49, 50, 59)


def pin():
    return {**prev.fingerprint(), **{f: sha256((HERE/f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for f in ("question.py", "question_cases.py", "QUESTION.md")}}


def trial(sc, prior, flag, true_value):
    ch, r = sc.chart, sc.family
    floor = area_mean(ch, prior)
    start = perf_counter()
    raw, trace = prev.tighten(ch, r, flag, prior)
    motion = base.verify(ch, r, prior, raw, trace)
    elapsed = perf_counter()-start
    alt = Alternative(ch, signed_rays(ch, bounds(ch, r[flag], EPS)), r[~flag], EPS)
    info = base.previous.score(sc, motion, flag, alt, measured=True)
    if (info["wrong_gap"] > base.LIMIT+NUM or info["worst_wrong_gain"] < floor-NUM
            or not floor-NUM <= info["gain"] <= true_value+NUM
            or sum(base.coefficients(ch, r, prior, motion-prior, EPS)) > 1e-13
            or info["endpoint_worst_rms"] < -NUM):
        raise ArithmeticError("unverified candidate")
    gain = np.full(len(r), info["gain"])
    gain[~flag] = alt.gain(motion, check=True)
    used_common = info["gain"] <= floor+NUM
    if used_common:
        motion = prior
        gain[:] = floor
    return motion, gain, dict(seconds=elapsed, prior_only=bool(used_common),
                              rounds=trace["rounds"], bounds=info)


def row(seed, index, n):
    start = perf_counter()
    sc = base.previous.make(seed, index, n)
    ch, r = sc.chart, sc.family
    ref = offer(ch, r)
    prior = ref["common"]
    floor = area_mean(ch, prior)
    initial = perf_counter()-start
    direct = list(map(float, ref["own"]))
    old = ref["question"]
    peak = max(QUESTIONS, key=lambda label: ref["effects"][label]["peak"])
    if max(ref["effects"][label]["peak"] for label in QUESTIONS) <= NUM:
        peak = None

    def rms(loss):
        return np.array([depth_metrics(ch.faces, ch.area, q)[1] for q in loss])

    initial_rms = rms(r)
    scores = {"none": (initial_rms-rms(r-prior))[:, None].repeat(2, axis=1)}
    pairs, evaluated = {}, {}
    for col, q in enumerate(QUESTIONS):
        pair = np.empty((len(r), 2))
        scores[q] = np.empty_like(pair)
        evaluated[q] = []
        for sign in (-1, 1):
            mask = OPTIONS[:, col] == sign
            cap = area_mean(ch, ref["effects"][q]["conditional"][sign])
            b, gain, receipt = trial(sc, prior, mask, cap)
            pair[mask, 0] = gain[mask]
            pair[~mask, 1] = gain[~mask]
            readback = initial_rms-rms(r-b)
            scores[q][mask, 0] = readback[mask]
            scores[q][~mask, 1] = readback[~mask]
            evaluated[q].append(receipt)
        pairs[q] = pair.tolist()
    policies = {}
    for rho in RHO:
        d = decide(direct, floor, pairs, wrong_upper=rho)
        results = {}
        for mode, q in (("prior", None), ("old", old), ("peak", peak), ("new", d["question"])):
            v = scores[q or "none"]
            lower = v[:, 0]-rho*np.maximum(0., v[:, 0]-v[:, 1])
            regret = d["other_regret_mm"][q] if q else d["common_regret_mm"]
            results[mode] = dict(question=q, regret_mm=regret, avg_rms_mm=float(lower.mean()),
                                 min_rms_mm=float(lower.min()), margin_mm=d["common_regret_mm"]-regret)
        policies[str(rho)] = dict(scores=results, **d)
    return dict(index=index, group=sc.group, size=n, direct=direct, common=floor, responses=pairs,
                initial_seconds=initial, evaluation=evaluated, policy=policies,
                seconds=perf_counter()-start)


def stats(rows, rho):
    x = [r["policy"][str(rho)] for r in rows]
    out = {}
    for name in x[0]["scores"]:
        arms = [p["scores"][name] for p in x]
        out[name] = dict(asks=sum(bool(a["question"]) for a in arms),
                         useful=sum(a["margin_mm"] > NUM for a in arms),
                         mean_rms_mm=mean(a["avg_rms_mm"] for a in arms),
                         mean_min_rms_mm=mean(a["min_rms_mm"] for a in arms),
                         mean_regret_mm=mean(a["regret_mm"] for a in arms))
    out["break_even"] = {str(cost): sum(p["margin_mm"] > cost+NUM for p in x) for cost in COST}
    old, new = [[p["scores"][k] for p in x] for k in ("old", "new")]
    out["cut"] = sum(a["question"] is not None and b["question"] is None for a, b in zip(old, new))
    out["add"] = sum(a["question"] is None and b["question"] is not None for a, b in zip(old, new))
    out["switch"] = sum(bool(a["question"] and b["question"] and a["question"] != b["question"])
                        for a, b in zip(old, new))
    labels = {(row["index"], row["size"]): a["question"] for row, a in zip(rows, new)}
    pairs = [(v, labels[(i, 17)]) for (i, n), v in labels.items() if n == 13 and (i, 17) in labels]
    out["stable"] = [sum(a == b for a, b in pairs), len(pairs)]
    for metric in ("avg_rms_mm", "min_rms_mm"):
        diff = [b[metric]-a[metric] for a, b in zip(old, new)]
        out[metric] = dict(win=sum(d > NUM for d in diff), loss=sum(d < -NUM for d in diff),
                           worst=min(diff), best=max(diff))
    return out


def run(root, dev=False, repeat=None):
    root.mkdir(exist_ok=False)
    if repeat:
        req = json.loads(repeat.read_bytes())
        if req["method"] != pin() or req["dev"] != dev:
            raise ValueError("non-matching rerun method")
        seed = req["seed"]
    else:
        seed = 9751 if dev else secrets.randbits(32)

    def save(name, obj):
        with (root/name).open("x", encoding="utf8", newline="\n") as f:
            print(json.dumps(obj, sort_keys=True, indent=2, allow_nan=False), file=f)

    lock = dict(seed=seed, dev=dev, method=pin(), numpy=np.__version__, solver=hp.Highs().version())
    save("LOCK.json", lock)
    planned, rows, failed = (DEV if dev else range(72)), [], []
    start = perf_counter()
    with (root/"CASES.jsonl").open("x", encoding="utf8", newline="\n") as f:
        for i in planned:
            for n in (13, 17):
                try:
                    a = row(seed, i, n)
                    rows.append(a)
                except (ArithmeticError, ValueError, RuntimeError) as e:
                    a = dict(index=i, size=n, failure=str(e))
                    print(a, flush=True)
                    failed.append(a)
                print(json.dumps(a, sort_keys=True, allow_nan=False), file=f, flush=True)
            if (i+1) % 12 == 0:
                print(i+1, round(perf_counter()-start, 2), flush=True)
    if not rows or lock["method"] != pin():
        raise RuntimeError("missing results or changed method")
    solves = [sum(w["seconds"] for s in r["evaluation"].values() for w in s) for r in rows]
    receipts = [w for r in rows for s in r["evaluation"].values() for w in s]
    summary = dict(seed=seed, planned=len(planned)*2, valid=len(rows), failures=failed,
                   old_median=median(r["initial_seconds"] for r in rows),
                   extra_median=median(solves), total_median=median(r["seconds"] for r in rows),
                   no_extra=sum(w["prior_only"] for w in receipts),
                   responses=len(receipts), seconds=perf_counter()-start,
                   main={str(rho): stats(rows, rho) for rho in RHO},
                   groups={group: stats([r for r in rows if r["group"] == group], .25)
                           for group in sorted({r["group"] for r in rows})})
    save("SUMMARY.json", summary)
    print(json.dumps(summary["main"]["0.25"]), flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("destination", type=Path)
    a.add_argument("--dev", action="store_true")
    a.add_argument("--repeat", type=Path)
    args = a.parse_args()
    run(args.destination, args.dev, args.repeat)
