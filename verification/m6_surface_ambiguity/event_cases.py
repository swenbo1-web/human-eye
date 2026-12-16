"""Read actual storage and predict every distinct binary32 weight in two models."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import breakpoints as ev
from carrier import write, fingerprint
from decision import QUESTIONS, OPTIONS, offer
from integer_surface import need, GridCheck
from interval_cases import pin
from materialize import make
from surface import Chart


def study():
    return {**pin(), **{s: sha256((HERE/s).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                        for s in ("breakpoints.py", "event_cases.py", "event_blender.py", "EVENTS.md")}}


def load(p):
    return json.loads(p.read_bytes())


def inspect(folder):
    data = load(folder/"run"/"open.json")["objects"]
    seed = load(folder/"LOCK.json")["seed"]
    for item in load(folder/"BANDS.json")["bands"]:
        if item["method"] != "reserve" or not item["span"]:
            continue
        name, key = item["label"], item["key"]
        value = data[name]
        coords = np.array(value["basis"])
        z = coords[:, 2]
        sc = make(seed, int(name.split()[-1]), 13)
        ch = Chart(coords[:, :2]*1000., value["faces"], sc.chart.free)
        gate = GridCheck(ch.xy, ch.faces, ch.free, sc.family)
        which = offer(ch, sc.family)["question"]
        selected = OPTIONS[:, QUESTIONS.index(which)] == (1 if key.startswith("plus") else -1)
        b, c = tuple((np.array(value["keys"][k]["stored"])-z)*1000. for k in (key, "Common"))
        yield name, key, (gate, z, b, c, selected)


def predict(folder, out):
    start = perf_counter()
    rows, checks = [], []
    with (out/"ALL.jsonl").open("x", encoding="utf-8", newline="\n") as f:
        for name, key, args in inspect(folder):
            both = [ev.complete(*args, fused=x) for x in (False, True)]
            anchors = sorted(set(both[0]["anchors"]+both[1]["anchors"]))
            # Also take the first and last coordinate-event-neighbour at which
            # the two models disagree for every key, when such a sample exists.
            z, c = args[1], args[3]
            probe = []
            for field in [args[2], c]:
                for (origin, m) in ev.encoded(args[0], z, field):
                    if not m:
                        continue
                    for j in set((0, abs(m)//2, abs(m)-1)):
                        i = ev.transition(origin, abs(m), j, False)
                        k = ev.transition(origin, abs(m), j, True)
                        if i != k:
                            probe.append(min(i, k))
            if probe:
                anchors = sorted(set(anchors+[min(probe), max(probe)]))
            row = dict(label=name, key=key, outcomes=both)
            rows.append(row)
            checks.append([name, key, list(map(ev.weight, anchors))])
            print(json.dumps(row, sort_keys=True), file=f, flush=True)
            print(name, [q["additional_states"] for q in both],
                  [len(q["failed_ranges"]) for q in both], round(perf_counter()-start, 2), flush=True)
    write(out/"TEST_POINTS.json", dict(checks=checks, sha256=fingerprint(out/"ALL.jsonl")))
    return rows


def host(binary, source, out):
    path = source/"run"/"controlled.blend"
    tag = fingerprint(path)
    args = [str(binary), "--background", "--factory-startup", "--disable-autoexec", "-t", "2",
            str(path), "--python-exit-code", "17", "-P", str(HERE/"event_blender.py"),
            "--", str(path), str(out)]
    env = dict(os.environ, BLENDER_USER_CONFIG=str(out/"config"), BLENDER_USER_SCRIPTS=str(out/"scripts"),
               TEMP=str(out), TMP=str(out))
    start = perf_counter()
    with (out/"HOST.log").open("xb") as f, sp.Popen(
            args, cwd=out, env=env, stdin=sp.DEVNULL, stdout=f, stderr=sp.STDOUT,
            creationflags=getattr(sp, "CREATE_NO_WINDOW", 0)) as p:
        try:
            code = p.wait(timeout=120)
        except sp.TimeoutExpired:
            p.terminate()
            p.wait()
            raise
        write(out/"EXIT.json", dict(pid=p.pid, code=code, seconds=perf_counter()-start,
              before=tag, after=fingerprint(path)))
        need(code == 0 and tag == fingerprint(path))


def compare(folder, out, rows):
    test = load(out/"TEST_POINTS.json")
    need(test["sha256"] == fingerprint(out/"ALL.jsonl"))
    want = [(label, key, t) for label, k, ts in test["checks"] for key in (k, "Common") for t in ts]
    info, mismatches = {}, []
    raw = load(out/"HOST_POINTS.json")
    need(len(raw) == len(want))
    entries = {(k, tag): vals for k, tag, vals in inspect(folder)}
    for (name, key), args in entries.items():
        g, z, b, c, sel = args
        info[name, key] = ev.encoded(g, z, b)
        common = ev.encoded(g, z, c)
        need(info.get((name, "Common"), common) == common)
        info[name, "Common"] = common
    matched = [0, 0]
    total = 0
    where = {}
    for tag, (label, key, t, xyz) in zip(want, raw, strict=True):
        need(tag == (label, key, t))
        codes = info[label, key]
        total += len(codes)
        need(len(codes) == len(xyz))
        for i, ((base, delta), x) in enumerate(zip(codes, xyz, strict=True)):
            predicted = [base+ev.ticks_at(base, delta, ev.code(t), fused) for fused in (False, True)]
            for j in range(2):
                matched[j] += int(predicted[j] == x)
            if min(predicted) != max(predicted) or x != predicted[0]:
                mismatches.append(dict(label=label, key=key, bits=ev.code(t), vertex=i, predicted=predicted, got=x))
        where[label, key, ev.code(t)] = xyz
    labels = []
    for name, key, ts in test["checks"]:
        g, z, b, c, sel = entries[name, key]
        for t in ts:
            coords = [(np.array(where[name, k, ev.code(t)])*(1./ev.UNITS)-z)*1000. for k in (key, "Common")]
            flags = g.check(coords[0], sel, coords[1])
            if flags:
                labels.append(dict(label=name, key=key, weight=t, flags=flags))
    summaries = []
    for j in (0, 1):
        relevant = [x["outcomes"][j] for x in rows]
        summaries.append(dict(model=relevant[0]["assumption"], keys=len(rows),
                        full_count=sum(v["covers_all"] for v in relevant),
                        further_states=sum(v["additional_states"] for v in relevant),
                        matched_coordinates=matched[j], total_coordinates=total))
    return dict(models=summaries, challenged_readbacks=len(want), distinct_model_or_host_cases=len(mismatches),
                key_failures=len(set((x["label"], x["key"]) for x in labels)), rejected=labels, examples=mismatches[:8])


def run(folder, dest, binary):
    need(load(folder/"LOCK_ANALYSIS.json")["method"] == pin())
    need(load(folder/"run"/"RUN.json")["files"]["open"] == [fingerprint(folder/"run"/name)
                                                            for name in ("controlled.blend", "open.json")])
    dest.mkdir(exist_ok=False)
    stamp = study()
    write(dest/"LOCK.json", dict(method=stamp, input_sha256=fingerprint(folder/"run"/"open.json")))
    rows = predict(folder, dest)
    host(binary, folder, dest)
    result = compare(folder, dest, rows)
    need(study() == stamp)
    write(dest/"RESULT.json", result)
    print(json.dumps(result["models"]), result["key_failures"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    cli.add_argument("dest", type=Path)
    cli.add_argument("blender", type=Path)
    a = cli.parse_args()
    run(a.folder.resolve(), a.dest.resolve(), a.blender.resolve())
