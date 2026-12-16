"""Targeted post-test at gaps of the preliminary interval claim.

Probe every observed failure run at three codes and its neighbours, again
from the sealed diagnostic file. Use a coherent field for each claim.
"""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from carrier import write, fingerprint
from integer_surface import need
import event_cases as ec
import breakpoints as ev
import recheck


def points(rows):
    checks = []
    for row in rows:
        ts = {0, ev.ONE, ev.code(.002), ev.code(.001), ev.code(.00369),
              ev.code(.880001), ev.code(.7149153), ev.code(.02513)}
        for model in row["outcomes"]:
            for u, v, _ in model["failed_ranges"]:
                ts.update([u-1, u, (u+v)//2, v, v+1])
        checks.append([row["label"], row["key"], list(map(ev.weight, sorted(ts)))])
    return checks


def analyze(source, events, dest, rows):
    # event_cases integrity checks are local to the new audit directory.
    target = dest/"ALL.jsonl"
    if not target.exists():
        with target.open("xb") as f:
            f.write((events/"ALL.jsonl").read_bytes())
    need(fingerprint(target) == fingerprint(events/"ALL.jsonl"))
    got = ec.compare(source, dest, rows)
    stats = got["models"][0]
    need(stats["matched_coordinates"] == stats["total_coordinates"])
    raw = {(a, b, ev.code(w)): z for a, b, w, z in ec.load(dest/"HOST_POINTS.json")}
    need(len(raw) == got["challenged_readbacks"])
    summary = []
    direct = {}
    first = None
    for row, (name, key, (g, z, b, c, sel)) in zip(rows, ec.inspect(source), strict=True):
        need((name, key) == (row["label"], row["key"]))
        current = row["outcomes"][0]
        failures = current["failed_ranges"]
        # Enumerate both models at their failure bounds. Neither model is
        # extrapolated to storage outside the single-bin study.
        top = max([hi+1 for v in row["outcomes"] for _, hi, _ in v["failed_ranges"]]+[0])
        need(top <= ev.code(.002))
        basis = [int(v*ev.UNITS) for v in z]
        actual = []
        errors = Counter()
        for label, k, t in raw:
            if label != name or k != key:
                continue
            pair = [raw[name, j, t] for j in (key, "Common")]
            mb, mc = [[(v-u)*1000./ev.UNITS for v, u in zip(seq, basis, strict=True)]
                      for seq in pair]
            flags = g.check(mb, sel, mc)
            predicted = next((bad for u, v, bad in failures if u <= t <= v), [])
            need(flags == predicted)
            if not flags:
                continue
            result = recheck.trial(g, mb, mc)
            need(("wrong_rms" in flags) == (result["adverse"]["delta_mse_mm2"] > 0))
            if result["nominal_worse"]:
                errors["nominal_rms"] += 1
            if "wrong_mean" in flags:
                # Each of these stored fields has one common sign. A single
                # endpoint field is worst simultaneously throughout the mesh.
                sign = 1 if max(mb) > 0 else -1
                need(min(t*sign for t in mb) >= 0)
                deltas = []
                for idx, r in enumerate(g.r):
                    truth = [u-g.e*sign for u in r]
                    diff = [recheck.metrics(g, truth, [g.ticks(x) for x in seq])[0] for seq in (mb, mc)]
                    deltas.append(diff[0]-diff[1])
                need(max(deltas) > 0)
                errors["mean"] += 1
                result["consistent_mean"] = dict(target=deltas.index(max(deltas)),
                                                 change_mm=float(max(deltas)))
            actual.append(dict(weight_code=t, weight=ev.weight(t), flags=flags, **result))
            if first is None and result["nominal_worse"] and "wrong_mean" in flags:
                chosen = [t, top, ev.code(.002), ev.ONE]
                first = dict(schema="research.slider_witness.1", label=name, key=key,
                     xy=[[x/g.unit, y/g.unit] for x, y in g.xy], faces=g.faces,
                     free=g.free, selected=list(map(bool, sel)), basis=basis,
                     residuals_mm=[[v/g.unit for v in rr] for rr in g.r],
                     full_answer=raw[name, key, ev.ONE], full_common=raw[name, "Common", ev.ONE],
                     partition=current["check_sha256"],
                     readbacks={str(pt): [raw[name, j, pt] for j in (key, "Common")] for pt in chosen})
        direct[name] = actual
        summary.append(dict(name=name, key=key, intervals=len(failures), both_from=ev.weight(top),
                            actual_flagged_weights=len(actual), actual_nominal_worse=errors["nominal_rms"],
                            max_nominal_rms_increase_mm=max([d["nominal"]["delta_rms_mm"] for d in actual]+[0]),
                            max_adverse_rms_increase_mm=max([d["adverse"]["delta_rms_mm"] for d in actual]+[0]),
                            actual_consistent_mae=errors["mean"]))
    totals = dict(real_coordinates=stats["total_coordinates"], matched=stats["matched_coordinates"],
                  agreement_fused=got["models"][1]["matched_coordinates"],
                  largest_lower_bound=max(x["both_from"] for x in summary),
                  profiles_with_nominal_witness=sum(x["actual_nominal_worse"] > 0 for x in summary),
                  profiles_with_validation_flags=got["key_failures"],
                  intervals=sum(x["intervals"] for x in summary),
                  peak_observed_adverse_mm=max(x["max_adverse_rms_increase_mm"] for x in summary),
                  peak_observed_nominal_mm=max(x["max_nominal_rms_increase_mm"] for x in summary))
    write(dest/"OBSERVED.json", direct)
    write(dest/"SUMMARY.json", dict(totals=totals, by_profile=summary))
    print(json.dumps(totals), flush=True)
    need(first is not None)
    compact = json.dumps(first, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n"
    with (dest/"witness.json").open("x", encoding="ascii", newline="\n") as f:
        f.write(compact)
    write(dest/"REPLAY.json", recheck.replay(first))


def run(source, events, dest, blender):
    rows = [json.loads(s) for s in (events/"ALL.jsonl").read_bytes().splitlines()]
    need(ec.load(events/"TEST_POINTS.json")["sha256"] == fingerprint(events/"ALL.jsonl"))
    need(ec.load(events/"EXIT.json")["after"] == fingerprint(source/"run"/"controlled.blend"))
    dest.mkdir(exist_ok=False)
    write(dest/"TEST_POINTS.json", dict(checks=points(rows), sha256=fingerprint(events/"ALL.jsonl"),
          files={p: fingerprint(HERE/p) for p in ("edge_audit.py", "recheck.py", "event_blender.py")}))
    ec.host(blender, source, dest)
    analyze(source, events, dest, rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("source", "events", "dest", "blender"):
        p.add_argument(name, type=Path)
    run(*(t.resolve() for t in vars(p.parse_args()).values()))
