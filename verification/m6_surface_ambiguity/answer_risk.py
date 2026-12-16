"""How much error could be introduced by *one mistaken preference answer*?

This restriction applies to a closed family. Any missing credible witness
invalidates an unconditional claim. No error budget is inferred from repeatability.
The experiment has no write path, no interactive question and no user data.
"""
from pathlib import Path
import argparse
import json
import math
from hashlib import sha256
import sys
from statistics import mean
import secrets
import time
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from decision import scene, area_mean, offer, EPS, OPTIONS, QUESTIONS, NUM
from surface import (Rays, bounds, signed_rays, maximize, witness, check_limits, crossings)
from independent import depth_metrics, losses

LEVELS = (0., .002, .008, .021)
STRATEGIES = ("consensus", "answer", "from_zero", "from_consensus", "local")
FILES = ("ANSWER.md", "answer_risk.py", "decision.py", "surface.py", "independent.py")


def fingerprint():
    return {s: sha256((HERE/s).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for s in FILES}


def _limit(mm):
    if type(mm) not in (int, float) or not math.isfinite(mm) or mm < 0.:
        raise ValueError("an explicit nonnegative research limit is required")


def line(ch, all_q, initial, answer, mm):
    """Largest admissible interpolation toward an answer from a safe baseline."""
    _limit(mm)
    if witness(ch, all_q, initial)[0] > NUM:
        raise ValueError("unsafe baseline")
    delta = answer-initial
    cap = 1.

    def reduce(b, db, lo, hi):
        nonlocal cap
        moving = abs(db) > 1e-13
        if moving.any():
            bound = np.where(db >= 0., hi+mm-b, lo-mm-b)
            cap = min(cap, float(np.min(bound[moving]/db[moving])))

    diff = np.broadcast_to(delta, all_q.shape)
    reduce(np.broadcast_to(initial, all_q.shape), diff,
           np.minimum(all_q, 0.), np.maximum(all_q, 0.))
    for i, j, a, b in crossings(ch, all_q):
        at_zero = lambda x: (b*x[i]+a*x[j])/(a+b)
        reduce(at_zero(initial), at_zero(delta), 0., 0.)
    return initial+min(1., max(0., cap))*delta


def restrict(ch, all_q, selected_q, mm):
    """Restrict the selected amplitudes, with the original LP left unchanged.

    Inputs are numerical arrays generated in this module. Every selected row
    must also be a member of the original family. No missing-target fallback.
    """
    _limit(mm)
    if not len(selected_q) or not len(all_q) or not all(
            np.any(np.all(all_q == row, axis=1)) for row in selected_q):
        raise ValueError("undeclared target")
    shared = signed_rays(ch, all_q).extreme
    selected = signed_rays(ch, selected_q)
    x, g = selected.extreme, selected.group
    keep = np.flatnonzero(x)
    if not len(keep):
        return x.copy()
    # Every selected mixed-sign triangle with a nonzero lift is one component.
    # Its signed field and the shared extreme are proportional on that face.
    # On a same-sign face affine vertex bounds interpolate directly.
    level = np.ones(int(g.max())+1)
    np.minimum.at(level, g[keep], (abs(shared[keep])+mm)/abs(x[keep]))
    cap = np.zeros_like(x)
    cap[keep] = x[keep]*level[g[keep]]
    # Preserve a shared variable for each nonzero component. Strip empty groups.
    live = cap != 0
    groups = np.full(len(cap), -1, int)
    groups[live] = np.unique(g[live], return_inverse=True)[1]
    result = maximize(ch, Rays(cap, groups), strict=True)
    if max(witness(ch, selected_q, result)) > NUM or max(witness(ch, all_q, result)) > mm+NUM:
        raise ArithmeticError("restricted bound failed")
    return result


def measure(seed, index, size):
    sc = scene(seed, index, size)
    ch, family = sc.chart, sc.family
    q = bounds(ch, family, EPS)
    decision = offer(ch, family)
    common = decision["common"]
    question = decision["question"]
    row = dict(index=index, size=size, question=question, family=sc.group)
    if question is None:
        return row
    outcomes = []
    for side in (-1, 1):
        select = OPTIONS[:, QUESTIONS.index(question)] == side
        yes, no = bounds(ch, family[select], EPS), bounds(ch, family[~select], EPS)
        answered = decision["effects"][question]["conditional"][side]
        for limit in LEVELS:
            methods = dict(consensus=common, answer=answered,
                           from_zero=line(ch, q, np.zeros(ch.n), answered, limit),
                           from_consensus=line(ch, q, common, answered, limit),
                           local=restrict(ch, q, yes, limit))
            detail = {}
            for name, b in methods.items():
                if max(witness(ch, yes, b)) > NUM:
                    raise ArithmeticError("would fail even if true")
                check_limits(ch, b)
                gap, harm = witness(ch, no, b)
                if name not in ("answer",) and gap > limit+NUM:
                    raise ArithmeticError("wrong answer exposure")
                if name == "local":
                    # Independent polygon cuts on ALL excluded envelope endpoints.
                    other = [losses(ch.faces, ch.area, v, b) for v in no]
                    miss = max(abs(gap-max(i["outside_mm"] for i in other)),
                               abs(harm-max(i["harm_mm"] for i in other)))
                    if miss > NUM:
                        raise ArithmeticError("cross-check mismatch")
                target_gain = area_mean(ch, b)
                wrong_gain = min(depth_metrics(ch.faces, ch.area, v)[0]-
                                 depth_metrics(ch.faces, ch.area, v-b)[0] for v in family[~select])
                outside = witness(ch, sc.absent[None], b)[1]
                detail[name] = dict(gain=target_gain, wrong_gap=gap, wrong_harm=harm,
                                    worst_wrong_mean=wrong_gain, unlisted=outside)
            local = detail["local"]["gain"]
            if local < detail["consensus"]["gain"]-NUM or local > detail["answer"]["gain"]+NUM:
                raise ArithmeticError("nested action values")
            if limit == 0. and abs(local-detail["consensus"]["gain"]) > NUM:
                raise ArithmeticError("zero limit")
            outcomes.append(dict(limit=limit, side=side, scores=detail))
    return dict(row, outcomes=outcomes)


def summary(rows):
    asked = [row for row in rows if row["question"]]
    report = dict(planned=len(rows), asked=len(asked), levels={})
    for limit in LEVELS:
        key = str(limit)
        selected = [o["scores"] for row in asked for o in row["outcomes"] if o["limit"] == limit]
        r = report["levels"][key] = {"sides": len(selected)}
        if not selected:
            continue
        for method in STRATEGIES:
            cases = [s[method] for s in selected]
            r[method] = dict(gain=mean(v["gain"] for v in cases),
                             worst_gap=max(v["wrong_gap"] for v in cases),
                             peak_harm=max(v["wrong_harm"] for v in cases),
                             worse_mean=sum(v["worst_wrong_mean"] < -NUM for v in cases),
                             worst_wrong_mean=min(v["worst_wrong_mean"] for v in cases),
                             worst_unlisted=max(v["unlisted"] for v in cases))
        extra = r["answer"]["gain"]-r["consensus"]["gain"]
        for method in ("from_zero", "from_consensus", "local"):
            r[method]["fraction_of_extra"] = ((r[method]["gain"]-r["consensus"]["gain"])/extra
                                              if extra > NUM else None)
        r["local_minus_consensus_line"] = dict(
            wins=sum(v["local"]["gain"]-v["from_consensus"]["gain"] > NUM for v in selected),
            losses=sum(v["local"]["gain"]-v["from_consensus"]["gain"] < -NUM for v in selected))
    return report


def run(folder, pilot, repeat):
    folder.mkdir(exist_ok=False, parents=True)
    stamp = fingerprint()
    if repeat:
        previous = json.loads(repeat.read_bytes())
        if stamp != previous["files"] or pilot != previous["pilot"]:
            raise ValueError("different method")
        seed = previous["seed"]
    else:
        seed = 9751 if pilot else secrets.randbits(32)
    lock = dict(files=stamp, seed=seed, pilot=pilot)
    (folder/"LOCK.json").write_text(json.dumps(lock, sort_keys=True, indent=2), encoding="ascii")
    rows, start = [], time.monotonic()
    with (folder/"CASES.jsonl").open("x", newline="\n") as f:
        for i in range(4 if pilot else 48):
            row = measure(seed, i, 13)
            f.write(json.dumps(row, allow_nan=False, sort_keys=True)+"\n")
            f.flush()
            rows.append(row)
    if stamp != fingerprint():
        raise ValueError("source changed")
    d = summary(rows)
    (folder/"SUMMARY.json").write_text(json.dumps(d, sort_keys=True, indent=2), encoding="ascii")
    print(len(rows), d["asked"], round(time.monotonic()-start, 3))


if __name__ == "__main__":
    cmd = argparse.ArgumentParser()
    cmd.add_argument("new_directory", type=Path)
    cmd.add_argument("--pilot", action="store_true")
    cmd.add_argument("--repeat", type=Path)
    args = cmd.parse_args()
    run(args.new_directory.resolve(), args.pilot, args.repeat)
