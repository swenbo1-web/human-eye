"""Post-study explanation on the same generated cases. No edits or rescoring."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from statistics import median
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np
from transfer import case, freeze
from secant import analyze, development
from certificate import need


def save(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(data, out, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")


def summarize(items):
    out = {}
    for direction in (False, True):
        rows = [item for item in items if item["reverse"] == direction]
        out["reverse" if direction else "main"] = dict(
            n=len(rows),
            conflict=sum(row["incompatible"] for row in rows),
            conflict_margin=sum(row["incompatible_with_numeric_margin"] for row in rows),
            conflict_one_way=sum(row["one_way_incompatible"] for row in rows),
            depth_matches=sum(row["depth_match"] for row in rows),
            conflict_given_depth_match=sum(row["depth_match"] and row["incompatible"] for row in rows),
            conflict_by_density=dict(Counter(row["density"] for row in rows if row["incompatible"])),
            both=sum(all(row["incompatible"] for row in rows if row["index"] == i)
                     for i in {row["index"] for row in rows}),
            tradeoff_floor_median_mm=median(row["tradeoff_floor_mm"] for row in rows),
            tradeoff_floor_max_mm=max(row["tradeoff_floor_mm"] for row in rows),
            strictly_above_mm={str(s): sum(row["tradeoff_floor_mm"] > s for row in rows)
                               for s in (.0005, .002, .008, .021)})
    return out


def run(source, dest):
    start = perf_counter()
    dest.mkdir(exist_ok=False)
    lock = json.loads((source/"LOCK.json").read_bytes())
    need(freeze() == lock["method"])
    raw = (source/"ALL.jsonl").read_bytes()
    rows = list(map(json.loads, raw.splitlines()))
    data = []
    with (dest/"WITNESSES.jsonl").open("x", encoding="utf-8", newline="\n") as file:
        for row in rows:
            if row["unchanged"]:
                continue
            config = {k: row[k] for k in ("index", "density", "reverse")}
            d, old, meta = case(lock["seed"], row["index"], row["density"], reverse=row["reverse"])
            digest = sha256(old.astype("<f8").tobytes()).hexdigest()
            need(digest == row["A"]["digest"])
            x, f, free, count = d
            core = dict(xyzr=x.tolist(), faces=f.tolist(), free=np.flatnonzero(free).tolist(),
                        footprint_count=count)
            v = analyze(core, meta["level"]["fraction"], actual=old)
            need(abs(v["baseline_deg"]-row["A"]["normal"]["residual"]["peak_deg"]) < 1.e-7)
            v.update(config, digest=digest, depth_match=row["C"]["grades"]["quality"])
            data.append(v)
            print(json.dumps(v, sort_keys=True, allow_nan=False), file=file, flush=True)
            if len(data) % 12 == 0:
                print(len(data), round(perf_counter()-start, 2), flush=True)
    need(len(data) == len(set((v["index"], v["density"], v["reverse"]) for v in data)) == 96)
    result = dict(development=development(), seed=lock["seed"], source_sha256=sha256(raw).hexdigest(),
                  witness_sha256=sha256((dest/"WITNESSES.jsonl").read_bytes()).hexdigest(),
                  **summarize(data))
    save(dest/"SUMMARY.json", result)
    print(json.dumps(result, indent=2), round(perf_counter()-start, 2))


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
