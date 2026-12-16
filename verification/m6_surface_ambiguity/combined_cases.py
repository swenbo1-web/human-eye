"""Diagnostics on an existing conditional study or a fresh generated replication."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean, median
import sys
from time import perf_counter
import secrets

import numpy as np
import highspy as hp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import conditional_cases as previous
from conditional import Alternative, conditional
from decision import QUESTIONS, OPTIONS, EPS, NUM, offer, area_mean
from independent import depth_metrics
from squared import coefficients, mass, integer_line, dual_guard
from surface import bounds, signed_rays, witness

LIMIT = .008


def fingerprint():
    return {**previous.fingerprint(), **{s: sha256((HERE/s).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                                        for s in ("COMBINED.md", "combined_cases.py", "squared.py")}}


def verify(ch, family, common, raw, trace):
    """Independent worst-case check and exact comparison with integer line result."""
    q, v, den, k = integer_line(ch, family, common, raw, error=EPS)
    d = raw-common
    high = (q+v)/den
    alpha, beta = coefficients(ch, family, common, d, EPS)
    if max(abs(q/den-alpha), abs(v/den-beta)) > 1e-10:
        raise ArithmeticError("inconsistent second moment")
    worst = family-EPS*np.sign(mass(ch, d))
    brute = max(depth_metrics(ch.faces, ch.area, r-raw)[1]**2-
                depth_metrics(ch.faces, ch.area, r-common)[1]**2 for r in worst)
    if abs(brute-high) > 1e-10 or k*(q*k+v) > 0:
        raise ArithmeticError("invalid mixing proof")
    trace.update(peak_extra_mse_mm2=high, fraction=float(k), exact_whole=bool(q+v <= 0),
                 exact_line_at_integer_fraction=True, end_digest=sha256(raw.astype("<f8").tobytes()).hexdigest(),
                 proof=[str(w) for w in (q, v, den)])
    if k == 1:
        return raw.copy()
    if k == 0:
        return common.copy()
    # This projection to binary64 is evaluated separately with the numerical
    # comparison threshold. The exact inequality is for the real line above.
    return common+float(k)*d


def measure(seed, i, n, old):
    sc = previous.make(seed, i, n)
    ch, r = sc.chart, sc.family
    d = offer(ch, r)
    label = d["question"]
    row = dict(index=i, size=n, group=sc.group, question=label, results=[])
    if old is not None and (old["selected"], old["size"], old["index"]) != (label, n, i):
        raise ArithmeticError("input mismatch")
    if not label:
        return row
    common = d["common"]
    floor = area_mean(ch, common)
    row["prior"] = floor
    for side in (-1, 1):
        sel = OPTIONS[:, QUESTIONS.index(label)] == side
        q = bounds(ch, r[sel], EPS)
        alt = Alternative(ch, signed_rays(ch, q), r[~sel], EPS)
        b, _ = conditional(ch, r, sel, error=EPS, limit=LIMIT, common=common)
        simple = area_mean(ch, b)
        if old is not None:
            source = next(v for v in old["outcomes"] if v["side"] == side and v["limit"] == LIMIT)
            if abs(source["values"]["floor_common"]["gain"]-simple) > 1e-12:
                raise ArithmeticError("prior answer mismatch")
        trial = dict(side=side, full=area_mean(ch, d["effects"][label]["conditional"][side]),
                     absolute_only=simple)
        trial["line"] = {}
        b_line = verify(ch, r, common, b, trial["line"])
        start = perf_counter()
        candidate, detail = dual_guard(ch, r, sel, error=EPS, limit=LIMIT, common=common)
        seconds = perf_counter()-start
        trial["joint"] = dict(**detail, seconds=seconds)
        b_both = verify(ch, r, common, candidate, trial["joint"])
        for plan, ticket in [(b_line, "line"), (b_both, "joint")]:
            info = previous.score(sc, plan, sel, alt, measured=True)
            more = sum(coefficients(ch, r, common, plan-common, EPS))
            if (info["wrong_gap"] > LIMIT+NUM or info["worst_wrong_gain"] < floor-NUM
                    or info["gain"] < floor-NUM or info["gain"] > simple+NUM
                    or more > 1e-13 or info["endpoint_worst_rms"] < -NUM):
                raise ArithmeticError("combined verification")
            trial[ticket]["values"] = info
        row["results"].append(trial)
    return row


def summary(rows):
    out = dict(planned=len(rows), valid=sum("failure" not in row for row in rows),
               no_question=sum(row.get("question", False) is None for row in rows))
    items = [(row["prior"], t) for row in rows for t in row.get("results", ())]
    if not items:
        return out
    out["answers"] = len(items)
    out["common_gain"] = mean(u for u, _ in items)
    out["full_gain"] = mean(t["full"] for _, t in items)
    out["absolute_only_gain"] = mean(t["absolute_only"] for _, t in items)
    for method in ("line", "joint"):
        data = [(u, t[method]) for u, t in items]
        ag = mean(v["values"]["gain"] for _, v in data)
        den, span = [out[key]-out["common_gain"] for key in ("absolute_only_gain", "full_gain")]
        gain = ag-out["common_gain"]
        out[method] = dict(gain=ag, fraction_vs_absolute=gain/den if den > NUM else None,
                           fraction_vs_full=gain/span if span > NUM else None,
                           improves=sum(v["values"]["gain"] > u+NUM for u, v in data),
                           worse_mean=sum(v["values"]["worst_wrong_gain"] < u-NUM for u, v in data),
                           worst_wrong_harm=max(v["values"]["wrong_harm"] for _, v in data),
                           omitted_max=max(v["values"]["outside_harm"] for _, v in data),
                           binary_raw_rejected=sum(not v["exact_whole"] for _, v in data),
                           raw_consequential=sum(v["peak_extra_mse_mm2"] > 1e-12 for _, v in data),
                           largest_unchecked_mse_mm2=max(v["peak_extra_mse_mm2"] for _, v in data))
    extra = [t["joint"]["values"]["gain"]-t["line"]["values"]["gain"] for _, t in items]
    out["joint"].update(beats_line=sum(e > NUM for e in extra), loses_to_line=sum(e < -NUM for e in extra),
                        median_s=median(t["joint"]["seconds"] for _, t in items),
                        max_rounds=max(t["joint"]["rounds"] for _, t in items),
                        max_lp_gap_mm=max(t["joint"]["lp_gap_mm"] for _, t in items),
                        max_seconds=max(t["joint"]["seconds"] for _, t in items))
    return out


def run(directory, source=None, repeat=None):
    directory.mkdir(exist_ok=False, parents=True)
    seed = None
    plan = [(i, n, None) for i in range(72) for n in (13, 17)]
    if source:
        old = json.loads((source/"LOCK.json").read_bytes())
        if previous.fingerprint() != old["files"]:
            raise RuntimeError("previous source changed")
        rows = list(map(json.loads, (source/"CASES.jsonl").read_bytes().splitlines()))
        if len(rows) != 144 or any("failure" in v for v in rows):
            raise RuntimeError("not the complete development sample")
        seed = old["seed"]
        plan = [(v["index"], v["size"], v) for v in rows]
    if repeat:
        data = json.loads(repeat.read_bytes())
        if data["method"] != fingerprint() or data["reanalysis"] != bool(source):
            raise RuntimeError("method or sample changed")
        seed = data["seed"]
    if seed is None:
        seed = secrets.randbits(32)
    signature = fingerprint()
    def save(name, payload):
        with (directory/name).open("x", encoding="utf8", newline="\n") as output:
            print(json.dumps(payload, sort_keys=True, indent=2, allow_nan=False), file=output)
    save("LOCK.json", dict(seed=seed, method=signature, reanalysis=bool(source),
                           numpy=np.__version__, highs=hp.Highs().version()))
    results, start = [], perf_counter()
    with (directory/"CASES.jsonl").open("x", encoding="utf8", newline="\n") as output:
        for i, n, old in plan:
            try:
                row = measure(seed, i, n, old)
            except (ArithmeticError, ValueError, RuntimeError) as error:
                row = dict(index=i, size=n, failure=type(error).__name__+" "+str(error))
                print(row, flush=True)
            results.append(row)
            print(json.dumps(row, sort_keys=True, allow_nan=False), file=output, flush=True)
            if len(results) % 36 == 0:
                print(len(results), round(perf_counter()-start, 2), flush=True)
    if signature != fingerprint():
        raise RuntimeError("source changed")
    save("SUMMARY.json", dict(all=summary(results), similar=summary(results[:96]),
                              ribbons=summary(results[96:]), fine=summary(results[1::2]),
                              coarse=summary(results[::2])))
    save("TIME.json", {"elapsed_s": perf_counter()-start})


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("--source", type=Path)
    cli.add_argument("--repeat", type=Path)
    args = cli.parse_args()
    run(args.output.resolve(), args.source, args.repeat)
