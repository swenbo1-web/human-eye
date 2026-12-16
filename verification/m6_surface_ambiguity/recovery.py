"""Paired alternative after the original preflight declines a specific answer."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from statistics import mean
from time import perf_counter
import argparse
import json
import secrets
import sys

import numpy as np
import highspy as hp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import action_cases as cases
import action
import materialize as m
import reserves
from decision import area_mean, QUESTIONS, OPTIONS, offer, NUM
from integer_surface import need
from carrier import create, write


def method():
    return {**cases.method(), **{s: sha256((HERE/s).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                                  for s in ("RECOVERY.md", "recovery.py")}}


def try_again(ch, gate, z, selected, prior, target):
    """Move toward the verified common field. Recompute the angular margin at each trial."""
    c = prior[m.FULL]
    floor = area_mean(ch, c)
    runs = []
    for alpha in m.SHRINK[1:]:
        shift = c*(1-alpha)+target*alpha
        out, info = reserves.choose(ch, gate, z, shift, selected, prior, floor)
        delta = area_mean(ch, out[m.FULL])-floor
        runs.append(dict(alpha=alpha, gain=delta, **info))
        if info["status"] == "verified" and delta > NUM:
            return out, dict(status="recovered", history=runs)
    return prior, dict(status="rejected", history=runs)


def setup(seed, i, n):
    spec, a = cases.setup(seed, i, n)
    ch, gate, sc, keys, before = a
    start = perf_counter()
    z = np.array(spec["base"])[:, 2]
    revise = None
    prior = keys["Common"]
    after = deepcopy(before)
    after.update(attempts=[], alternatives={}, seconds={})
    final = {"Common": prior}

    def identity(k):
        return np.asarray(spec["keys"][k], dtype="<f4").tobytes()

    def check(label):
        nonlocal revise
        tick = perf_counter()
        cells = deepcopy([v for v in before["attempts"] if v["label"] == label])
        need([x["side"] for x in cells] == [-1, 1])
        names = []
        for v in cells:
            name, side = v["key"], v["side"]
            if v["detail"]["status"] != "rejected":
                final[name] = keys[name]
            else:
                need(name == "Common")
                if revise is None:
                    revise = offer(ch, sc.family)
                selected = OPTIONS[:, QUESTIONS.index(label)] == side
                raw, _ = m.confirm.tighten(ch, sc.family, selected, revise["common"])
                target = m.confirm.base.verify(ch, sc.family, revise["common"], raw, {})
                retry, info = try_again(ch, gate, z, selected, prior, target)
                info["original"] = v["detail"]
                v["detail"] = info
                if info["status"] == "recovered":
                    name = label+("-left" if side < 0 else "-right")
                    need(name not in spec["keys"])
                    spec["keys"][name] = (z+retry[m.FULL]/1000.).tolist()
                    final[name] = retry
                    v["key"] = name
            names.append(name)
        after["attempts"].extend(cells)
        after["alternatives"][label] = names
        after["seconds"][label] = before["seconds"][label]+perf_counter()-tick
        return tuple(map(identity, names))

    after["expected"] = action.select(before["original"], before["other"], identity("Common"), check)
    after["recovery_s"] = perf_counter()-start
    need(set(spec["keys"]) == set(keys) | set(final))
    return spec, (a, (ch, gate, sc, final, after))


def score(data, spec, both):
    need(set(data["keys"]) == set(spec["keys"]))
    out = []
    for bundle in both:
        def view(arrays):
            return dict(arrays, keys={k: arrays["keys"][k] for k in bundle[3]})
        out.append(cases.read(view(data), view(spec), bundle))
    a, b = out
    for v in b["attempts"]:
        old = next(x for x in a["attempts"] if x["label"] == v["label"] and x["side"] == v["side"])
        if old["key"] != v["key"]:
            need(old["key"] == "Common" and v["detail"]["status"] == "recovered")
    if a["result"] == "kept":
        need(a["readback"]["question"] == b["readback"]["question"])
    return out


def summary(pairs):
    a, b = [list(c) for c in zip(*pairs, strict=True)]
    arm = {}
    for k, rows in (("A", a), ("B", b)):
        report = cases.summary(rows)
        attempted = [t for r in rows for t in r["attempts"] if t["label"] == r["original"]]
        report["paired_answers"] = len(attempted)
        report["rejected"] = sum(t["detail"]["status"] == "rejected" for t in attempted)
        report["recovered"] = sum(t["detail"]["status"] == "recovered" for t in attempted)
        report["active_area_mean_when_asked_mm2"] = mean(
            r["affected_area_mm2"] for r in rows if r["readback"]["question"])
        arm[k] = report
    need(arm["A"]["paired_answers"] == arm["B"]["paired_answers"])
    need(arm["A"]["rejected"] == arm["B"]["rejected"]+arm["B"]["recovered"])
    out = dict(arms=arm, overhead_s=mean(r["recovery_s"] for r in b))
    for k in ("correct_delta", "contrary_delta"):
        for i, metric in enumerate(("mae", "rms")):
            diff = [v[k][i]-u[k][i] for u, v in pairs]
            # A direct question differs from common only when A kept it.
            direct = [u[k][i] if u["result"] == "kept" else 0. for u in a]
            ref = [v[k][i]-d for v, d in zip(b, direct)]
            out[k+"_"+metric] = dict(average_over_direct=mean(ref), worst_over_direct=min(ref),
                  average_over_A=mean(diff), B_better=sum(x > NUM for x in diff),
                  B_worse=sum(x < -NUM for x in diff), worst_over_A=min(diff))
    return out


def run(binary, root, pilot=False, repeat=None):
    root.mkdir(exist_ok=False)
    if repeat:
        pin = json.loads(repeat.read_bytes())
        need(pin["method"] == method() and pin["pilot"] == pilot)
        seed = pin["seed"]
    else:
        seed = 9751 if pilot else secrets.randbits(32)
    lock = dict(method=method(), seed=seed, pilot=pilot, numpy=np.__version__, solver=hp.Highs().version())
    write(root/"LOCK.json", lock)
    todo = cases.PILOT if pilot else tuple(range(72))
    pairs, failures = [], []
    start = perf_counter()
    for offset in range(0, len(todo), 12):
        part = root/("batch%02d" % (offset//12+1))
        specs, private = {}, {}
        for i in todo[offset:offset+12]:
            for n in (13, 17):
                label = "Study %02d %02d" % (i, n)
                try:
                    specs[label], private[label] = setup(seed, i, n)
                except (ArithmeticError, ValueError, RuntimeError) as e:
                    failures.append(dict(label=label, stage="prepare", reason=str(e)))
        write(root/(part.name+"_PREPARED.json"), {k: [a[-1], b[-1]] for k, (a, b) in private.items()})
        create(binary, part, specs)
        actual = json.loads((part/"open.json").read_bytes())["objects"]
        need(set(actual) == set(specs))
        measured = []
        for name, v in private.items():
            try:
                result = score(actual[name], specs[name], v)
                pairs.append(result)
                measured.append(result)
            except (ArithmeticError, ValueError, RuntimeError) as e:
                failures.append(dict(label=name, stage="read", reason=str(e)))
        write(part/"VERIFIED.json", measured)
        print(part.name, len(pairs), len(failures), round(perf_counter()-start, 2), flush=True)
    need(method() == lock["method"])
    results = dict(seconds=perf_counter()-start, planned=2*len(todo), failed=failures,
                   **summary(pairs))
    write(root/"RESULT.json", results)
    print(failures[:4], {k: (v["states"], v["recovered"], v["paired"])
                         for k, v in results["arms"].items()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("binary", type=Path)
    cli.add_argument("root", type=Path)
    cli.add_argument("--pilot", action="store_true")
    cli.add_argument("--repeat", type=Path)
    a = cli.parse_args()
    run(a.binary.resolve(), a.root.resolve(), a.pilot, a.repeat)
