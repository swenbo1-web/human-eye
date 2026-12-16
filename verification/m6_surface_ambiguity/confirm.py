"""Tighter numerical confirmation after a recorded comparison failure.

This does not change the frozen runs. It solves at a tighter internal threshold
and keeps the original output checks. It uses only the synthetic generator.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter
import argparse
import secrets

import highspy as hp
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import combined_cases as base
from conditional import Alternative, ConditionalLP
from squared import Quadratic, shorten
from decision import QUESTIONS, OPTIONS, EPS, NUM, offer, area_mean
from surface import signed_rays, bounds, check_limits


def tighten(ch, r, sel, prior):
    """One change: tighten inner absolute-gain convergence from 1e-10 to 2e-12."""
    rays = signed_rays(ch, bounds(ch, r[sel], EPS))
    if not rays.extreme.any():
        return np.zeros(ch.n), dict(rounds=0, mean_cuts=0, rms_cuts=0, lp_gap_mm=0.)
    floor = area_mean(ch, prior)
    alt = Alternative(ch, rays, r[~sel], EPS)
    lp = ConditionalLP(ch, rays, bounds(ch, r[~sel], EPS), base.LIMIT)
    lp.separate(alt, floor)
    second = Quadratic(lp, r, prior, EPS)
    a = b = 0
    for k in range(1, 49):
        estimate = lp.solve()
        check_limits(ch, estimate)
        fail = np.flatnonzero(alt.gain(estimate) < floor-2.e-12)
        for i in fail:
            a += lp.cut(alt, estimate, i)
        m = second.cut(estimate)
        b += m
        if not len(fail) and m == 0:
            value, t = shorten(ch, r, prior, estimate, error=EPS)
            return value, dict(rounds=k, mean_cuts=a, rms_cuts=b, shorten=t,
                               lp_gap_mm=area_mean(ch, estimate)-area_mean(ch, value))
    raise ArithmeticError("tighter convergence not verified")


def recompute(seed, i, n, collect=None):
    sc = base.previous.make(seed, i, n)
    ch, r = sc.chart, sc.family
    d = offer(ch, r)
    label = d["question"]
    rec = dict(index=i, size=n, group=sc.group, question=label, results=[])
    if not label:
        return rec
    c = d["common"]
    rec["prior"] = floor = area_mean(ch, c)
    for side in (-1, 1):
        sel = OPTIONS[:, QUESTIONS.index(label)] == side
        alt = Alternative(ch, signed_rays(ch, bounds(ch, r[sel], EPS)), r[~sel], EPS)
        mae, _ = base.conditional(ch, r, sel, error=EPS, limit=base.LIMIT, common=c)
        limit = area_mean(ch, mae)
        start = perf_counter()
        raw, trace = tighten(ch, r, sel, c)
        trace["seconds"] = perf_counter()-start
        trial = dict(side=side, full=area_mean(ch, d["effects"][label]["conditional"][side]),
                     absolute_only=limit, line={}, joint=trace)
        for method, plan in (("line", mae), ("joint", raw)):
            b = base.verify(ch, r, c, plan, trial[method])
            info = base.previous.score(sc, b, sel, alt, measured=True)
            more = sum(base.coefficients(ch, r, c, b-c, EPS))
            if (info["wrong_gap"] > base.LIMIT+NUM or info["worst_wrong_gain"] < floor-NUM
                    or info["gain"] < floor-NUM or info["gain"] > limit+NUM
                    or more > 1e-13 or info["endpoint_worst_rms"] < -NUM):
                raise ArithmeticError("combined verification")
            trial[method]["values"] = info
            if collect is not None and method == "joint":
                collect(sc, i, n, sel, side, c, b, info)
        rec["results"].append(trial)
    return rec


def fingerprint():
    return dict(base.fingerprint(), **{"confirm.py": sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()})


def run(dest, failed=None, repeat=None):
    dest.mkdir(exist_ok=False)
    files = fingerprint()
    def save(name, payload):
        with (dest/name).open("x", encoding="utf8", newline="\n") as f:
            print(json.dumps(payload, sort_keys=True, indent=2, allow_nan=False), file=f)
    rows = []
    seed = None
    if failed:
        lock = json.loads((failed/"LOCK.json").read_bytes())
        if lock["method"] != base.fingerprint():
            raise ValueError("snapshot changed")
        seed = lock["seed"]
        rows = list(map(json.loads, (failed/"CASES.jsonl").read_bytes().splitlines()))
        missing = [(row["index"], row["size"]) for row in rows if "failure" in row]
        if missing != [(59, 13)]:
            raise ValueError("not the original failure")
    if repeat:
        pin = json.loads(repeat.read_bytes())
        if pin["method"] != files or pin["failure_only"] != bool(failed):
            raise ValueError("different inputs")
        seed = pin["seed"]
    if seed is None:
        seed = secrets.randbits(32)
    save("LOCK.json", dict(method=files, seed=seed, failure_only=bool(failed),
                           highs=hp.Highs().version(), numpy=np.__version__))
    todo = missing if failed else [(i, n) for i in range(72) for n in (13, 17)]
    start = perf_counter()
    with (dest/"CASES.jsonl").open("x", encoding="utf8", newline="\n") as f:
        measured = []
        for i, n in todo:
            try:
                item = recompute(seed, i, n)
            except (ArithmeticError, RuntimeError, ValueError) as e:
                item = dict(index=i, size=n, failure=str(e))
                print(item, flush=True)
            measured.append(item)
            print(json.dumps(item, sort_keys=True, allow_nan=False), file=f, flush=True)
            if len(measured) % 36 == 0:
                print(len(measured), round(perf_counter()-start, 2), flush=True)
    if files != fingerprint():
        raise RuntimeError("source changed")
    save("SUMMARY.json", dict(all=base.summary(measured),
                              similar=base.summary([m for m in measured if m["index"] < 48]),
                              ribbons=base.summary([m for m in measured if m["index"] >= 48]),
                              fine=base.summary([m for m in measured if m["size"] == 17]),
                              coarse=base.summary([m for m in measured if m["size"] == 13])))
    save("TIME.json", {"elapsed_s": perf_counter()-start})


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("directory", type=Path)
    cli.add_argument("--failed", type=Path)
    cli.add_argument("--repeat", type=Path)
    args = cli.parse_args()
    run(args.directory.resolve(), args.failed, args.repeat)
