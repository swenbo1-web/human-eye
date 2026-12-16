"""Factory materialization study for finite Blender readbacks. Never opens an asset.

Every hypothetical target is a declared depth field relative to the original
stored positions. The file contains raw counterexamples as well as guarded
answers. It is an isolated diagnostic, never a product preview.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import secrets
import sys
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import confirm
from carrier import create, write
from conditional_cases import make
from decision import EPS, NUM, OPTIONS, QUESTIONS, area_mean, offer
from integer_surface import GridCheck, need
from surface import Chart, witness, bounds
from independent import depth_metrics, path_check

W = np.array([0., .25, .5, .75, 1., .375, .37, 0.], "f")
FULL = 4
SHRINK = [1.]+[1.-2.**(-i) for i in range(14, 0, -1)]+[.25, .125]
PILOT = (0, 2, 3, 49, 50)
CASES = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 48, 49, 50, 51, 52, 53)


def fingerprint():
    return dict(confirm.fingerprint(), **{
        s: sha256((HERE/s).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for s in ("materialize.py", "integer_surface.py", "native_blender.py", "carrier.py", "NATIVE.md")})


def predict(z0, delta):
    """Predict the eight independent raw readbacks on one binary32 interval."""
    a = z0.astype("f")
    key = (z0+delta*.001).astype("f")
    need(np.all((a >= .125) & (a < .25) & (key >= .125) & (key < .25)))
    z = a+W[:, None]*(key-a)
    need(np.array_equal(z[FULL], key))
    return (z.astype(float)-z0)*1000.


def failures(gate, knots, subset, prior):
    return [gate.check(b, subset, c) for b, c in zip(knots, prior, strict=True)]


def encode(ch, gate, z0, prior, ideal, selected):
    """Search near the requested estimate, then return a checked fallback.

    A fallback is a measured no-increment result. No threshold or target changes.
    """
    raw = predict(z0, ideal)
    base = prior[FULL]
    backward = Counter()
    for gain in SHRINK:
        delta = (ideal-base)*gain
        ticks = np.trunc(delta*(2.**26/1000.))
        encoded = base+(ticks*1000.)*(2.**-26)
        pred = predict(z0, encoded)
        bad = failures(gate, pred, selected, prior)
        if not any(bad):
            return raw, pred, dict(retained=gain, exclusions=dict(backward))
        backward.update({reason for item in bad for reason in item})
    need(not any(failures(gate, prior, selected, prior)))
    return raw, prior.copy(), dict(retained=0., exclusions=dict(backward))


def prepare(seed, index):
    sc = make(seed, index, 13)
    # x,y,z in m, all quantized before planning. No identity from outside the fixture.
    points = np.column_stack((sc.chart.xy*.001, .1875+sc.height*.001)).astype("f").astype(float)
    ch = Chart(points[:, :2]*1000., sc.chart.faces, sc.chart.free)
    gate = GridCheck(ch.xy, ch.faces, ch.free, sc.family)
    d = offer(ch, sc.family)
    question = d["question"]
    prior = np.zeros((len(W), ch.n))
    z0 = points[:, 2]
    groups = dict(common=np.ones(len(sc.family), dtype=bool))
    records, metadata = {}, {}
    def select(k, ideal, subset, baseline):
        raw, ok, info = encode(ch, gate, z0, baseline, ideal, subset)
        groups[k] = subset
        records[k+"-direct"] = raw
        records[k+"-checked"] = ok
        metadata[k] = dict(ideal_gain=area_mean(ch, ideal), **info)
        return ok
    prior = select("common", d["common"], groups["common"], prior)
    if question:
        for side in (-1, 1):
            selected = OPTIONS[:, QUESTIONS.index(question)] == side
            b, trace = confirm.tighten(ch, sc.family, selected, d["common"])
            select("minus" if side < 0 else "plus", b, selected, prior)
    build = dict(base=points.tolist(), faces=ch.faces.tolist(),
                 keys={k: (z0+v[FULL]/1000.).tolist() for k, v in records.items()})
    return build, (ch, gate, sc.family, question, groups, records, metadata)


def tally(name, build, saved, source):
    ch, gate, family, question, groups, expected, metadata = source
    need(build["base"] == saved["basis"] and build["faces"] == saved["faces"])
    basis = np.array(saved["basis"])[:, 2]
    rows = {}
    for k, steps in expected.items():
        data = saved["keys"][k]
        need(build["keys"][k] == data["stored"])
        need([w for w, z in data["evaluated"]] == W.tolist())
        obs = np.asarray([z for w, z in data["evaluated"]])
        rows[k] = (obs-basis)*1000.
        need(np.array_equal(rows[k], steps))
        need(np.array_equal(obs[FULL], data["stored"]))
    result = dict(label=name, question=question, vertices=ch.n, metadata=metadata, variations={})
    for key, seq in rows.items():
        topic, encoding = key.split("-")
        sel = groups[topic]
        base = np.zeros_like(seq) if topic == "common" else rows["common-checked"]
        signals = failures(gate, seq, sel, base)
        if encoding == "checked":
            need(not any(signals))
        b = seq[FULL]
        table = []
        for w, value, c in zip(W, seq, base, strict=True):
            # Second implementation, in the measured binary64 material chart.
            checks = path_check(ch, basis*1000., value)
            v = witness(ch, bounds(ch, family[sel], EPS), value)
            q = witness(ch, bounds(ch, family[~sel], EPS), value) if not sel.all() else (0., 0.)
            gains = []
            for r in family:
                x = depth_metrics(ch.faces, ch.area, r-c)
                y = depth_metrics(ch.faces, ch.area, r-value)
                gains.append((x[0]-y[0], x[1]-y[1]))
            if encoding == "checked":
                need(max(v) < NUM and max(q) < .008+NUM and np.min(gains) > -NUM)
                need(not checks["fixed_moves"] and checks["added_deg"] <= 8.+1e-7)
            table.append(dict(w=float(w), actual_gain=area_mean(ch, value),
                              worst_vs_common=np.min(gains, axis=0).tolist(),
                              strict_gap=max(v), adverse_gap=max(q), added_deg=checks["added_deg"]))
        diff = area_mean(ch, b)-area_mean(ch, base[FULL])
        result["variations"][key] = dict(flags=signals, measurements=table, extra=diff,
               different_vertices=int(np.sum(b != base[FULL])), nonzero=int(np.sum(b != 0)))
    return result


def report(rows):
    results = {}
    for field in ("common", "answer"):
        for encoder in ("direct", "checked"):
            data = [v for row in rows for k, v in row["variations"].items() if k.endswith(encoder)
                    and (k.startswith("common") == (field == "common"))]
            any_f = [set(y for group in v["flags"] for y in group) for v in data]
            result = dict(sets=len(data), passed=sum(not x for x in any_f),
                          failed_at_full=sum(bool(v["flags"][FULL]) for v in data),
                          nonzero=sum(v["nonzero"] > 0 for v in data),
                          extra_gain_cases=sum(v["extra"] > NUM for v in data),
                          unchanged=sum(v["different_vertices"] == 0 for v in data),
                          worst_selected_gap=max(e["strict_gap"] for r in data for e in r["measurements"]),
                          worst_wrong_gap=max(e["adverse_gap"] for r in data for e in r["measurements"]),
                          mean_extra_mm=float(np.mean([v["extra"] for v in data])),
                          flags=dict(Counter(v for tags in any_f for v in tags)))
            results[field+"_"+encoder] = result
    inc = [item["ideal_gain"]-row["metadata"]["common"]["ideal_gain"]
           for row in rows for k, item in row["metadata"].items() if k != "common"]
    return dict(instances=len(rows), skipped=sum(not row["question"] for row in rows),
                ideal_gain_cases=sum(delta > NUM for delta in inc), ideal_extra_mm=float(np.mean(inc)),
                **results)


def run(root, binary, *, pilot=False, repeat=None, verify=False):
    t = perf_counter()
    folder = root/"run"
    if not verify:
        root.mkdir(exist_ok=False, parents=True)
        seed = (9751 if pilot else secrets.randbits(32)) if repeat is None else json.loads(repeat.read_bytes())["seed"]
        write(root/"LOCK.json", dict(seed=seed, pilot=pilot, files=fingerprint()))
    pin = json.loads((root/"LOCK.json").read_bytes())
    need(pin["files"] == fingerprint() and pin["pilot"] == pilot)
    builds, sources = {}, {}
    for i in PILOT if pilot else CASES:
        label = "Synthetic %02d" % i
        builds[label], sources[label] = prepare(pin["seed"], i)
    if not verify:
        create(binary, folder, builds)
    else:
        need(json.loads((folder/"build.json").read_bytes()) == builds)
    need((folder/"make.json").read_bytes() == (folder/"open.json").read_bytes())
    source = json.loads((folder/"open.json").read_bytes())
    reports = [tally(k, builds[k], source["objects"][k], sources[k]) for k in builds]
    result = report(reports)
    need(pin["files"] == fingerprint())
    if verify:
        need(result == json.loads((root/"SUMMARY.json").read_bytes()))
        need(reports == json.loads((root/"DETAIL.json").read_bytes()))
    else:
        write(root/"DETAIL.json", reports)
        write(root/"SUMMARY.json", result)
        write(root/"TIME.json", dict(seconds=perf_counter()-t))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("fresh_root", type=Path)
    parser.add_argument("blender", type=Path)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--repeat", type=Path)
    parser.add_argument("--verify", action="store_true")
    a = parser.parse_args()
    run(a.fresh_root.resolve(), a.blender.resolve(), pilot=a.pilot, repeat=a.repeat, verify=a.verify)
