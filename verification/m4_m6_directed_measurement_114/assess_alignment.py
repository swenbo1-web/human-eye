"""Descriptive only. Never supply this table to the selector or choose a threshold from it.

This program reads the already scored cases after the experiment. It has no
model, candidate, image, camera, geometry, or service input. It recomputes the
station tests to separate success near and far from the requested line.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys


def check(value, reason):
    if not value:
        raise ValueError(reason)


def verified(path, expected):
    raw = path.read_bytes()
    check(sha256(raw).hexdigest() == expected, "different_frozen_evidence")
    return json.loads(raw)


def outcomes(row, sign):
    if row["confirmed"]:
        depths = row["values_mm"]
        check(len(depths) == len(row["faces"]) == 5, "missing_station")
        hits = [sign*z >= 0.5*row["peak_mm"] and sign*z > 0.008 for z in depths]
    else:
        check(row["reason"] == "topology_mismatch", "unexpected_missingness")
        hits = [False]*5
    pairs = [i for i in range(4) if hits[i] and hits[i+1]]
    result = dict(primary=hits[2], any=any(hits), adjacent=bool(pairs),
                  adjacent_distinct=any(row["faces"][i] != row["faces"][i+1] for i in pairs))
    check(all(row[k] == v for k, v in result.items()), "different_scoring")
    result.update(confirmed=row["confirmed"], m6_calls=row["m6_calls"])
    return result


def study(root):
    scores = verified(root/"VALUE.json",
                      "70a9a7bb31fbf5b472fa096c6ce19ebe50f365b8fc6b0feff9d0288c506d7929")
    keys = verified(root/"REVEAL.json",
                    "60226ece71af09b161cd84a22a96737bbeb3503067685372fa652048b5391a82")["cases"]
    original = verified(root/"PUBLIC.json",
                        "2583a84fda50a2c19994399d946581c13055f03ba2b0597a5c71144bfb105354")
    check(set(keys) == scores["results"].keys() and len(keys) == 80, "denominator")
    groups = {"nearer_half": [], "outer_half": []}
    for name, row in keys.items():
        if not row["depth_sign"]:
            continue
        check(row["depth_sign"] in (-1, 1) and max(map(abs, row["center_xy_mm"])) <= 16, "position")
        groups["nearer_half" if abs(row["center_xy_mm"][1]) < 8 else "outer_half"].append(name)
    check(sum(map(len, groups.values())) == 64, "changed_count")
    result = {}
    for label, names in groups.items():
        near_rows = set((keys[i]["source"], keys[i]["site"]) for i in names)
        check(4*len(near_rows) == len(names), "split_pair")
        table = dict(n=len(names), sites=len(near_rows),
                     sources=len({keys[i]["source"] for i in names}))
        for arm in ("A", "C"):
            rows = [outcomes(scores["results"][i][arm], keys[i]["depth_sign"]) for i in names]
            table[arm] = {field: sum(x[field] for x in rows) for field in rows[0]}
        result[label] = table
    for arm in ("A", "C"):
        total = original["paired"]["arms"][arm]["changed"]
        check(all(total[k] == sum(s[arm][k] for s in result.values())
                  for k in result["nearer_half"][arm]), "changed_aggregate")
    return dict(frozen_scoring=True, analysis_after_reveal=True, new_measurements=0,
                axis="registered front, absolute distance to the horizontal centre line",
                grouping="inside the middle half of the 32 mm design span if abs(y) < 8 mm",
                changed_inputs=64, independent_sources=8, groups=result)


if __name__ == "__main__":
    print(json.dumps(study(Path(sys.argv[1])), ensure_ascii=False, sort_keys=True, indent=2))
