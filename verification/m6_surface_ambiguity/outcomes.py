"""Replay the one-question decision on the sparse differences from cold Blender.

Only endpoint equality and differences are reconstructed. The all-target RMS
and out-of-family regression figures are aggregates of stored diagnostic
columns. Regenerating those columns requires the full recovery.py run.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import action
from integer_surface import need

PIN = "60f13ad15d97c163a4e0fd4dec54cbf3b986690c1bd7a7f2591d67ee6481d62e"


def reconstruct(row):
    n = row["size"]
    need(n in (13, 17) and "Common" not in row["ticks"])
    vectors = {"Common": [0]*(n*n)}
    for key, values in row["ticks"].items():
        v = vectors[key] = [0]*(n*n)
        for i, d in values:
            need(type(i) is int and type(d) is int and d and 0 <= i < n*n and not v[i])
            v[i] = d
    # Subtracting the same common vector preserves the equality relation.
    def encode(key):
        return struct.pack("<%di" % (n*n), *vectors[key])
    states = {}
    original = row["original"]
    used = {"Common"}
    for k in ("A", "B"):
        data = row[k]
        traces = data["traces"]

        def reply(q):
            cells = traces[q]
            need(len(cells) == 2)
            for key, status in cells:
                need(status in ("rejected", "verified", "no_ideal_increment", "recovered"))
                need((status in ("rejected", "no_ideal_increment")) == (key == "Common"))
                used.add(key)
            return tuple(encode(key) for key, _ in cells)

        check = action.select(original, row["other"], encode("Common"), reply)
        need(check["state"] != "unknown" and tuple(traces) == check["checked"])
        chosen = check["question"]
        need(chosen == data["selected"])
        if chosen:
            a, b = (vectors[name] for name, _ in traces[chosen])
            peak = max(abs(u-v) for u, v in zip(a, b, strict=True))*1000./2**26
        else:
            peak = 0.
        need(peak == data["peak_mm"] and bool(peak) == bool(chosen))
        states[k] = ("skip" if not original else "removed" if not chosen else
                     "kept" if chosen == original else "replacement")
    need(used == set(vectors))
    if original:
        for old, new in zip(row["A"]["traces"][original], row["B"]["traces"][original], strict=True):
            need(old == new or old[1] == "rejected" and new[1] == "recovered")
    return states


def tally(rows):
    lookup = {(r["index"], r["size"]): r for r in rows}
    need(len(rows) == 144 and set(lookup) == {(i, n) for i in range(72) for n in (13, 17)})
    statuses = [reconstruct(row) for row in rows]

    def stable(fn):
        return sum(fn(lookup[i, 13]) == fn(lookup[i, 17]) for i in range(72))

    def arm(k):
        first = [s for r in rows if r["original"] for _, s in r[k]["traces"][r["original"]]]
        return dict(states=dict(Counter(s[k] for s in statuses)),
                    paired_branches=len(first), rejected=first.count("rejected"),
                    recovered=first.count("recovered"),
                    agree_including_both_skip=stable(lambda r: r[k]["selected"]),
                    distinct_over_mm={str(t): sum(r[k]["peak_mm"] > t for r in rows)
                                      for t in (0., .003, .008, .021)},
                    max_unlisted_mm=max(r[k]["unlisted_mm"] for r in rows))

    def rms(i):
        diff = [r["B"]["rms"][i]-r["A"]["rms"][i] for r in rows]
        return dict(better=sum(x > 1e-9 for x in diff), worse=sum(x < -1e-9 for x in diff),
                    minimum_gain_mm=min(diff))

    return dict(grid_runs=len(rows), shape_definitions=72,
                initially_asked=sum(bool(r["original"]) for r in rows),
                initial_agreement=stable(lambda r: r["original"]),
                A=arm("A"), B=arm("B"), rms_B_over_A=dict(correct=rms(0), contrary=rms(1)))


def check():
    raw = (HERE/"trials.json").read_bytes().replace(b"\r\n", b"\n")
    need(sha256(raw).hexdigest() == PIN)
    return tally(json.loads(raw))


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, allow_nan=False))
