"""Post-reveal descriptive comparisons. No scene reopening, thresholds or re-ranking."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
import sys


def check(value):
    if not value:
        raise ValueError("unexpected measurement or score")


def load(path, digest):
    data = path.read_bytes()
    check(sha256(data).hexdigest() == digest)
    return json.loads(data)


def hit(row, field):
    return row["status"] == "confirmed" and bool(row["raw"][field])


def stats(rows):
    return {field:sum(hit(q,field) for q in rows)
            for field in ["primary", "any", "adjacent", "distinct"]}


def pair_diff(left, right, field):
    tally = Counter()
    check(left.keys() == right.keys())
    for index, s in left.items():
        t = right[index]
        check([s[i] for i in ("source","site","direction","density")] ==
              [t[i] for i in ("source","site","direction","density")])
        tally[(hit(s,field), hit(t,field))] += 1
    return dict(neither=tally[False,False], both=tally[True,True], a_only=tally[True,False],
                c_only=tally[False,True], pair_only_union=len(left)-tally[False,False])


def analyse(parent):
    rows = load(parent/"scores_001/POINTS.json",
                "53e11eac580820a1086a0781d380aeb155b3ada768791ca6b868ac2f8b617cdf")
    anon = load(parent/"anonymous_001/RECEIPT.json",
                "4f592da834be21ecb1b19c8e44e23342a6c466232d4ff7fa7cf7695409f16a42")
    check(len(rows)==240 and len(anon["cases"])==210 and not anon["writes"])

    def line(key):
        r = rows[key]
        if r["status"] != "confirmed":
            return None
        points = anon["cases"][key]["points"]
        check(len(points)==5 and r["measured"]==5)
        return [q["pixel"] for q in points]

    result = {}
    complete = {}
    for group in "ABC":
        one = {k:r for k,r in rows.items() if r["group"] == group}
        baseline = {(r["source"],r["density"]):k for k,r in one.items() if not r["direction"]}
        changed = {k:r for k,r in one.items() if r["direction"]}
        check(len(one)==80 and len(baseline)==16 and len(changed)==64)
        complete[group] = {r["id"]:r for r in changed.values()}
        subsets = defaultdict(list)
        for k,r in changed.items():
            x = line(k)
            y = line(baseline[r["source"],r["density"]])
            flag = ("no_complete_changed" if not x else "no_complete_baseline" if not y else
                    "same_line" if x==y else "different_line")
            subsets[flag].append(r)
        paired = {name:dict(n=len(s),**stats(s)) for name,s in subsets.items()}
        per_source = []
        for source in sorted({r["source"] for r in changed.values()}):
            s = [r for r in changed.values() if r["source"] == source]
            check(len(s)==8)
            per_source.append(dict(confirmed=sum(r["status"]=="confirmed" for r in s),**stats(s)))
        result[group] = dict(repeated_screen_positions=paired, changed_by_source=per_source,
                             all_calls=[sum(v["calls"][j] for v in one.values()
                                            if v["status"]!="not_issued") for j in (0,1)])
    overlap = {k:pair_diff(complete["A"],complete["C"],k)
               for k in ("primary", "any", "adjacent","distinct")}
    return dict(descriptive_only=True, screen_positions_are_not_material_identity=True,
                separate_full_sessions=True, new_measurements=0, edits=0,
                groups=result, paired_a_c=overlap)


if __name__ == "__main__":
    output = analyse(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("x",encoding="ascii") as f:
        json.dump(output, f, indent=2, allow_nan=False)
    print(json.dumps({k:v["repeated_screen_positions"] for k,v in output["groups"].items()}))
