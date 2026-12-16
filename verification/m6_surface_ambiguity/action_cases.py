"""Cold readbacks for the lazy answer policy. Synthetic inputs only."""
from collections import Counter
from hashlib import sha256
import argparse
import json
from pathlib import Path
import secrets
from statistics import mean, median
import sys
from time import perf_counter

import highspy as hp
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import action
import materialize as m
import reserves
from carrier import create, write
from decision import EPS, NUM, OPTIONS, QUESTIONS, offer, area_mean
from independent import depth_metrics
from integer_surface import GridCheck, need
from surface import Chart, witness

PILOT = (0, 2, 4, 5, 49, 50, 59)
SIDES = (-1, 1)


def method():
    return {**reserves.fingerprint(), **{s: sha256((HERE/s).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                                         for s in ("ACTION.md", "action.py", "action_cases.py")}}


def setup(seed, i, n):
    sc = m.make(seed, i, n)
    coords = np.column_stack((sc.chart.xy*.001, .1875+sc.height*.001)).astype("f").astype(float)
    ch = Chart(coords[:, :2]*1000., sc.chart.faces, sc.chart.free)
    gate = GridCheck(ch.xy, ch.faces, ch.free, sc.family)
    d = offer(ch, sc.family)
    z = coords[:, 2]
    empty = np.zeros((len(m.W), ch.n))
    full = np.ones(len(sc.family), dtype=bool)
    _, prior, meta = m.encode(ch, gate, z, empty, d["common"], full)
    before = d["question"]
    other = sorted((q for q in QUESTIONS if q != before),
                   key=lambda q: round(d["effects"][q]["regret_mm"], 10))
    keys = {"Common": prior}

    def bytes_at_tip(knots):
        return (z+knots[m.FULL]*.001).astype("<f4").tobytes()

    attempts = []
    alias = {}
    seconds = {}

    def evaluate(q):
        tick = perf_counter()
        aliases = []
        for side in SIDES:
            sel = OPTIONS[:, QUESTIONS.index(q)] == side
            raw, _ = m.confirm.tighten(ch, sc.family, sel, d["common"])
            raw = m.confirm.base.verify(ch, sc.family, d["common"], raw, {})
            pred, desc = reserves.choose(ch, gate, z, raw, sel, prior, d["estimate_mm"])
            equal = np.array_equal(prior[m.FULL], pred[m.FULL])
            if equal:
                need(np.array_equal(pred, prior))
                name = "Common"
            else:
                name = q+("-left" if side < 0 else "-right")
                keys[name] = pred
            aliases.append(name)
            attempts.append(dict(label=q, side=side, key=name, detail=desc))
        alias[q] = aliases
        seconds[q] = perf_counter()-tick
        return tuple(bytes_at_tip(keys[k]) for k in aliases)

    selected = action.select(before, other, bytes_at_tip(prior), evaluate)
    spec = dict(base=coords.tolist(), faces=ch.faces.tolist(),
                keys={name: (z+knots[m.FULL]/1000.).tolist() for name, knots in keys.items()})
    row = dict(index=i, size=n, category=sc.group, prior=meta, original=before, other=other,
               expected=selected, attempts=attempts, alternatives=alias, seconds=seconds)
    return spec, (ch, gate, sc, keys, row)


def read(data, spec, setup_args):
    ch, gate, sc, keys, row = setup_args
    need(data["basis"] == spec["base"] and spec["faces"] == data["faces"])
    need(set(keys) == set(data["keys"]))
    z = np.asarray(data["basis"])[:, 2]
    actual, packed = {}, {}
    for name, expected in keys.items():
        item = data["keys"][name]
        need(item["stored"] == spec["keys"][name])
        need([w for w, loc in item["evaluated"]] == m.W.tolist())
        native = (np.array([loc for _, loc in item["evaluated"]])-z)*1000.
        need(np.array_equal(expected, native))
        packed[name] = np.array(item["stored"], dtype="<f4").tobytes()
        actual[name] = native
    prior = actual["Common"]
    all_targets = np.ones(len(sc.family), dtype=bool)
    need(not any(m.failures(gate, prior, all_targets, np.zeros_like(prior))))
    for t in row["attempts"]:
        sel = OPTIONS[:, QUESTIONS.index(t["label"])] == t["side"]
        need(not any(m.failures(gate, actual[t["key"]], sel, prior)))
    labels = row["alternatives"]
    old = row["original"]
    reread = action.select(old, row["other"], packed["Common"],
                           lambda q: tuple(packed[k] for k in labels[q]))
    need(reread == row["expected"] and reread["state"] != "unknown")
    new = reread["question"]
    if new != old:
        need(labels[old] == ["Common", "Common"])
    if new:
        need(labels[new][0] != labels[new][1])
    outcome = ("kept" if old and old == new else "skip" if not old
               else "removed" if new is None else "replacement")
    v = prior[m.FULL]
    active = [actual[name][m.FULL] for name in labels.get(new, ["Common"]*2)]
    delta = abs(active[1]-active[0])
    peak = int(np.argmax(delta))
    face = np.max(delta[ch.faces], axis=1) > 0

    def err(signal):
        return np.array([depth_metrics(ch.faces, ch.area, u-signal) for u in sc.family])

    baseline = err(v)
    gain = []
    missing = []
    for b in active:
        gain.append(baseline-err(b))
        missing.append(float(witness(ch, sc.absent[None, :], b)[1]))
    good = OPTIONS[:, QUESTIONS.index(new)] == 1 if new else np.zeros(len(sc.family), bool)
    correct = np.where(good[:, None], gain[1], gain[0])
    contrary = np.where(good[:, None], gain[0], gain[1])
    need(min(float(x.min()) for x in gain) >= -NUM)
    return dict(**row, result=outcome, readback=reread, different_vertices=int((delta > 0.).sum()),
                affected_area_mm2=float(np.sum(ch.area[face])), peak_mm=float(delta[peak]),
                peak_xy_mm=ch.xy[peak].tolist() if delta[peak] else None,
                at_peak_mm=[float(y[peak]) for y in active] if delta[peak] else None,
                common_gain_mm=float(area_mean(ch, v)),
                correct_delta=correct.mean(axis=0).tolist(), contrary_delta=contrary.mean(axis=0).tolist(),
                outside_harm_mm=max(missing), native_keys=len(actual))


def summary(rows):
    old = [r for r in rows if r["original"]]
    final = [r for r in rows if r["readback"]["question"]]
    switched = [r for r in rows if r["result"] == "replacement"]
    tags = {(r["index"], r["size"]): r for r in rows}
    paired = [(tags[k, 13], tags[k, 17]) for k, n in tags if n == 13 and (k, 17) in tags]
    before = sum(x["original"] == y["original"] for x, y in paired)
    after = sum(x["readback"]["question"] == y["readback"]["question"] for x, y in paired)
    def zero_mean(v):
        return mean(v) if v else None
    return dict(count=len(rows), original=len(old), new=len(final),
                different_original=sum(r["result"] == "kept" for r in rows),
                states=dict(Counter(r["result"] for r in rows)),
                distinct_choices={str(t): sum(r["peak_mm"] > t for r in final)
                                  for t in (0., .003, .008, .021)},
                target_counted_once_per_row=True,
                switched_extra_true_mae_mm=zero_mean([r["correct_delta"][0] for r in switched]),
                switched_extra_true_rms_mm=zero_mean([r["correct_delta"][1] for r in switched]),
                switched_extra_wrong_mae_mm=zero_mean([r["contrary_delta"][0] for r in switched]),
                maximum_unlisted_harm_mm=max(r["outside_harm_mm"] for r in rows),
                extra_seconds=zero_mean([sum(t for q, t in r["seconds"].items() if q != r["original"])
                                         for r in old]),
                paired=dict(total=len(paired), same_original=before, same_new=after),
                candidate_answers=sum(len(r["attempts"]) for r in rows),
                native_keys=sum(r["native_keys"] for r in rows),
                status=dict(Counter(x["detail"]["status"] for r in rows for x in r["attempts"])))


def run(binary, root, pilot=False, repeat=None):
    root.mkdir(exist_ok=False)
    if repeat:
        pin = json.loads(repeat.read_bytes())
        need(pin["method"] == method() and pin["pilot"] == pilot)
        seed = int(pin["seed"])
    else:
        seed = 9751 if pilot else secrets.randbits(32)
    lock = dict(method=method(), seed=seed, pilot=pilot, numpy=np.__version__, solver=hp.Highs().version())
    write(root/"LOCK.json", lock)
    todo = PILOT if pilot else tuple(range(72))
    rows, failures = [], []
    start = perf_counter()
    for offset in range(0, len(todo), 12):
        dest = root/("part%02d" % (offset//12+1))
        specs, private = {}, {}
        for i in todo[offset:offset+12]:
            for n in (13, 17):
                label = "Study %02d %02d" % (i, n)
                try:
                    specs[label], private[label] = setup(seed, i, n)
                except (ArithmeticError, ValueError, RuntimeError) as e:
                    failures.append(dict(label=label, stage="preflight", reason=str(e)))
        write(root/(dest.name+"_PREPARED.json"), {k: data[-1] for k, data in private.items()})
        create(binary, dest, specs)
        actual = json.loads((dest/"open.json").read_bytes())["objects"]
        need(set(actual) == set(specs))
        measured = []
        for label, data in private.items():
            try:
                r = read(actual[label], specs[label], data)
                rows.append(r)
                measured.append(r)
            except (ArithmeticError, ValueError, RuntimeError) as e:
                failures.append(dict(label=label, stage="cold", reason=str(e)))
        write(dest/"VERIFIED.json", measured)
        print(dest.name, len(rows), len(failures), round(perf_counter()-start, 2), flush=True)
    need(method() == lock["method"])
    report = dict(seconds=perf_counter()-start, planned=2*len(todo), failed=failures, total=summary(rows),
                  densities=[summary([r for r in rows if r["size"] == n]) for n in (13, 17)])
    write(root/"RESULT.json", report)
    print(json.dumps(report["total"]), report["failed"][:6])


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("binary", type=Path)
    cli.add_argument("root", type=Path)
    cli.add_argument("--pilot", action="store_true")
    cli.add_argument("--repeat", type=Path)
    a = cli.parse_args()
    run(a.binary.resolve(), a.root.resolve(), a.pilot, a.repeat)
