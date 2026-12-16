"""Check the interval certificate on cold readbacks for registered synthetic inputs.

No search depends on results of secondary weight checks. Evaluate all scheduled
keys with the original stopping/selection rules, including abstentions.
"""
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import argparse
import json
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reserves as rs
from slider import Interval
from integer_surface import GridCheck, need
from surface import Chart
from decision import NUM, QUESTIONS, OPTIONS, offer


def pin():
    return {**rs.fingerprint(), **{
        name: sha256((HERE/name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for name in ("slider.py", "INTERVALS.md", "interval_cases.py")}}


def build(r, face, which, selection):
    field = lambda name: (np.asarray(face["keys"][name]["stored"])-r[:, 2])*1000.
    return field(which), field("Common"), selection


def assess(folder):
    prev = json.loads((folder/"LOCK.json").read_bytes())
    need(prev["files"] == rs.fingerprint())
    read = json.loads((folder/"run"/"open.json").read_bytes())["objects"]
    need((folder/"run"/"make.json").read_bytes() == (folder/"run"/"open.json").read_bytes())
    jobs = json.loads((folder/"DETAIL.json").read_bytes())
    checks = {}
    out = []
    for row in jobs:
        label = row["label"]
        source = read[label]
        i = int(label.split()[-1])
        data = rs.m.make(prev["seed"], i, 13)
        p = np.array(source["basis"])
        ch = Chart(p[:, :2]*1000., source["faces"], data.chart.free)
        identity = np.column_stack((data.chart.xy*.001, .1875+data.height*.001)).astype("f").astype(float)
        need(np.array_equal(identity, p) and np.array_equal(ch.faces, data.chart.faces))
        gate = GridCheck(ch.xy, ch.faces, ch.free, data.family)
        label_name = offer(ch, data.family)["question"]
        need(bool(label_name) == bool(row["answers"]))
        for side, info in row["answers"].items():
            if info["ideal"] <= NUM:
                continue
            selected = OPTIONS[:, QUESTIONS.index(label_name)] == (1 if side == "plus" else -1)
            for method in ("line", "reserve"):
                k = side+"-"+method
                u, c, sel = build(p, source, k, selected)
                obj = Interval(gate, p[:, 2], u, c, sel)
                report = obj.record()
                if not report["extra"]:
                    report.update(span=None, exact_endpoints=None, covers_quarter_full=False)
                out.append(dict(label=label, key=k, method=method, **report))
                checks[label, k] = report
    # Intersect the certified interval with the independent readbacks only now.
    more = json.loads((folder/"OTHER_WEIGHTS.json").read_bytes())
    counts = {}
    for method in ("line", "reserve"):
        f = [v for v in out if v["method"] == method]
        counts[method] = dict(ideal=len(f), moved=sum(t["extra"] for t in f),
            nonempty=sum(bool(t["span"]) for t in f),
            quarter_full=sum(t["covers_quarter_full"] for t in f),
            core=sum(bool(t["span"] and t["span"][0] <= .25 and t["span"][1] >= .75) for t in f),
            inside=0, outside=0, flags_inside=0, flags_outside=0)
    for record in more["detail"]:
        k = (record["label"], record["key"])
        if k not in checks:
            continue
        result, stats = checks[k], counts[record["group"]]
        band = result["span"]
        for w, problems in zip(more["weights"], record["flags"], strict=True):
            if w == 0:
                continue
            side = "inside" if band and band[0] <= w <= band[1] else "outside"
            stats[side] += 1
            stats["flags_"+side] += int(bool(problems))
    return dict(summary=counts, bands=out)


def run(folder, previous=False):
    if not previous:
        rs.m.write(folder/"LOCK_ANALYSIS.json", dict(method=pin(), existing=True))
    archive = json.loads((folder/"LOCK_ANALYSIS.json").read_bytes())
    need(archive["method"] == pin())
    data = assess(folder)
    rs.m.write(folder/"BANDS.json", data)
    print(json.dumps(data["summary"], indent=2))
    need(all(row["flags_inside"] == 0 for row in data["summary"].values()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    cli.add_argument("--fresh", type=Path, metavar="BLENDER")
    cli.add_argument("--repeat", type=Path)
    args = cli.parse_args()
    if args.fresh:
        import weight_audit
        d = args.folder.resolve()
        # Lock before generating a new material fixture, in its own parent.
        d.mkdir(exist_ok=False)
        rs.m.write(d/"STUDY.json", dict(method=pin(), existing=False))
        source = d/"files"
        rs.run(source, args.fresh.resolve(), repeat=args.repeat)
        weight_audit.run(source, args.fresh.resolve())
        need(json.loads((d/"STUDY.json").read_bytes())["method"] == pin())
        rs.m.write(source/"LOCK_ANALYSIS.json", json.loads((d/"STUDY.json").read_bytes()))
        run(source, previous=True)
    else:
        run(args.folder.resolve())
