"""One-bin proposal with an angular reserve for binary32. Separate validation.

The reserve does not change the declared bounds. A failure reuses the verified
common estimate. The average-error proof applies to tested weights only.
"""
import argparse
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import secrets
import sys
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import materialize as m
from integer_surface import ANG, GridCheck, need, upper_octagon
from surface import Chart, _slope_constraints, slope_loads
from decision import area_mean, NUM, QUESTIONS, OPTIONS

TICK = 1000.*2**-26
EXTRA = [1./65536, 1./8192, .001, .01, .03125, .1, .21, .333, .42, .666, .87, .999, 0.]


def slope_reserve(gate, encoded):
    """Sufficient bound for all linear interpolants plus 0.51 units per vertex.

    The bound is for the specified one-bin real multiply-add or two-rounding
    model. It is not a guarantee for arbitrary Blender interpolation.
    """
    lift = [gate.ticks(x) for x in encoded]
    tick = gate.ticks(TICK)
    need(max(abs(v) for v in lift)*5 <= 3*gate.unit)
    # k <= 40265 steps and 0 <= w <= 1 imply multiply rounding below 0.003 step.
    need(40266*1000 < 3*2**24)
    cost = []
    for (i, j, k), size in zip(gate.faces, gate.area):
        if lift[i] == lift[j] == lift[k] == 0:
            cost.append(0)
            continue
        (x, y), (u, v), (a, b) = gate.xy[i], gate.xy[j], gate.xy[k]
        def grad(d, e, scale):
            return upper_octagon(d*(b-y)-e*(v-y), e*(u-x)-d*(a-x), size*scale)
        tip = grad(lift[j]-lift[i], lift[k]-lift[i], 1)
        noise = max(grad((q-p)*tick*51, (r-p)*tick*51, 100)
                    for p, q, r in product((-1, 1), repeat=3))
        cost.append(tip+noise)
    seen = {}
    limit = max(cost)
    for f, s in zip(gate.faces, cost):
        for i, j in zip(f, f[1:]+f[:1]):
            limit = max(limit, s+seen.get((j, i), 0))
            seen[i, j] = s
    return limit <= ANG


def choose(ch, gate, z0, target, selected, prior, ideal_prior):
    """Bound each angular load by a scalar times its load plus propagated ulp."""
    if area_mean(ch, target) <= ideal_prior+NUM:
        return prior.copy(), dict(status="no_ideal_increment")
    loads = slope_loads(ch, target)
    err = np.max(np.sum(abs(_slope_constraints(ch)), axis=2), axis=1)*(2*TICK)
    guard = np.r_[err, err[ch.sides].sum(axis=1)]
    maximum = np.radians(ch.bend)
    if max(guard) >= maximum or not np.any(loads):
        return prior.copy(), dict(status="no_room")
    nonzero = loads > 0
    s = min(1., float(np.min((maximum-guard[nonzero])/loads[nonzero])))
    delta = np.trunc(target*s/TICK)*TICK
    pred = m.predict(z0, delta)
    problems = m.failures(gate, pred, selected, prior)
    if any(problems) or not slope_reserve(gate, pred[m.FULL]):
        return prior.copy(), dict(status="rejected", ratio=s,
                                   reasons=sorted(set(x for group in problems for x in group)))
    return pred, dict(status="verified", ratio=s)


def build_case(seed, index):
    spec, source = m.prepare(seed, index)
    ch, gate, family, question, groups, records, metadata = source
    d = m.offer(ch, family)
    prior = records["common-checked"]
    z = np.asarray(spec["base"])[:, 2]
    keep = {"Common": prior}
    desc = {}
    if question:
        for side in ("minus", "plus"):
            sel = groups[side]
            target, _ = m.confirm.tighten(ch, family, sel, d["common"])
            ideal = area_mean(ch, target)
            need(abs(ideal-metadata[side]["ideal_gain"]) < NUM)
            plan, proof = choose(ch, gate, z, target, sel, prior, d["estimate_mm"])
            keep[side+"-line"] = records[side+"-checked"]
            keep[side+"-reserve"] = plan
            desc[side] = dict(**proof, ideal=ideal-d["estimate_mm"])
    spec["keys"] = {label: (z+knots[m.FULL]/1000.).tolist() for label, knots in keep.items()}
    return spec, (ch, gate, groups, keep, desc)


def score_case(label, spec, source, stored):
    ch, gate, groups, keep, info = source
    need(stored["basis"] == spec["base"] and stored["faces"] == spec["faces"])
    z = np.asarray(stored["basis"])[:, 2]
    common = keep["Common"]
    for name, values in keep.items():
        layer = stored["keys"][name]
        need(layer["stored"] == spec["keys"][name])
        need([q[0] for q in layer["evaluated"]] == m.W.tolist())
        native = (np.array([q[1] for q in layer["evaluated"]])-z)*1000.
        need(np.array_equal(values, native))
        if name == "Common":
            need(not any(m.failures(gate, native, groups["common"], np.zeros_like(native))))
            continue
        topic, method = name.split("-")
        need(not any(m.failures(gate, native, groups[topic], common)))
        tip = native[m.FULL]
        gain = area_mean(ch, tip)-area_mean(ch, common[m.FULL])
        info[topic][method] = dict(extra=gain, uniform_slope_bound=slope_reserve(gate, tip),
                                   different=int(np.sum(tip != common[m.FULL])))
    return dict(label=label, answers=info)


def summary(rows):
    all_items = [q for row in rows for q in row["answers"].values()]
    items = [q for q in all_items if q["ideal"] > NUM]
    def total(name):
        return sum(q[name]["extra"] for q in items)
    diff = [q["reserve"]["extra"]-q["line"]["extra"] for q in items]
    available = sum(q["ideal"] for q in items)
    r = dict(instances=len(rows), answers=len(all_items), with_ideal_gain=len(items),
             statuses=dict(Counter(v["status"] for v in all_items)),
             ideal_extra_sum=available, higher=sum(a > NUM for a in diff),
             lower=sum(a < -NUM for a in diff))
    for key in ("line", "reserve"):
        r[key] = dict(retained=sum(v[key]["extra"] > NUM for v in items),
                      fraction=total(key)/available if available else None,
                      extra_mean=total(key)/max(1, len(items)),
                      checked_uniform_slope=sum(v[key]["uniform_slope_bound"] for v in items),
                      spurious=sum(q["ideal"] <= NUM and q[key]["extra"] > NUM for q in all_items))
    return r


def fingerprint():
    return dict(m.fingerprint(), **{
        k: sha256((HERE/k).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for k in ("RESERVES.md", "reserves.py", "weights_blender.py", "weight_audit.py")})


def run(root, binary, source=None, repeat=None, verify=False):
    if not verify:
        root.mkdir(exist_ok=False)
        seed = None
        if source:
            pin = json.loads((source/"LOCK.json").read_bytes())
            need(pin["files"] == m.fingerprint() and not pin["pilot"])
            seed = pin["seed"]
        if repeat:
            old = json.loads(repeat.read_bytes())
            need(old["files"] == fingerprint() and old["previous"] == bool(source))
            seed = old["seed"]
        if seed is None:
            seed = secrets.randbits(32)
        m.write(root/"LOCK.json", dict(files=fingerprint(), seed=seed, previous=bool(source)))
    pin = json.loads((root/"LOCK.json").read_bytes())
    need(pin["files"] == fingerprint())
    start = perf_counter()
    specs, inputs = {}, {}
    for i in m.CASES:
        tag = "Synthetic %02d" % i
        specs[tag], inputs[tag] = build_case(pin["seed"], i)
    if not verify:
        m.create(binary, root/"run", specs)
    else:
        need(json.loads((root/"run"/"build.json").read_bytes()) == specs)
    actual = json.loads((root/"run"/"open.json").read_bytes())["objects"]
    need((root/"run"/"open.json").read_bytes() == (root/"run"/"make.json").read_bytes())
    if source:
        previous = json.loads((source/"run"/"open.json").read_bytes())["objects"]
        for key, obj in actual.items():
            for name, original in obj["keys"].items():
                old = name.replace("Common", "common-checked").replace("-line", "-checked")
                if not name.endswith("-reserve"):
                    need(original == previous[key]["keys"][old])
    rows = [score_case(k, specs[k], inputs[k], actual[k]) for k in specs]
    report = summary(rows)
    need(pin["files"] == fingerprint())
    if verify:
        need(rows == json.loads((root/"DETAIL.json").read_bytes()))
        need(report == json.loads((root/"SUMMARY.json").read_bytes()))
    else:
        m.write(root/"DETAIL.json", rows)
        m.write(root/"SUMMARY.json", report)
        m.write(root/"TIME.json", dict(seconds=perf_counter()-start))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--repeat", type=Path)
    parser.add_argument("--verify", action="store_true")
    a = parser.parse_args()
    run(a.root.resolve(), a.binary.resolve(), source=a.source, repeat=a.repeat, verify=a.verify)
