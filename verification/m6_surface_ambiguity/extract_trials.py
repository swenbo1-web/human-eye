"""Convert the original cold reads from recovery.py into an anonymized ledger.

Only the Z differences from the actual Common key are needed. Each unit is
2**-26 m in these test objects. No model, file names or camera state needed.
"""
import argparse
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from integer_surface import need

STEP = 2.**-26


def pack(a, b, obj):
    for field in ("index", "size", "original", "other"):
        need(a[field] == b[field])
    n = a["size"]
    keys = obj["keys"]
    common = keys["Common"]["stored"]
    need(len(common) == n*n)
    tips = {}
    for key, data in keys.items():
        need(data["evaluated"][4] == [1., data["stored"]])
        need(data["evaluated"][0] == data["evaluated"][-1] ==
             [0., [p[2] for p in obj["basis"]]])
        sparse = []
        for i, (v, c) in enumerate(zip(data["stored"], common, strict=True)):
            need(.125 <= v < .25 and .125 <= c < .25)
            d = (v-c)/STEP
            need(d == int(d))
            if d:
                sparse.append([i, int(d)])
        if key != "Common":
            tips[key] = sparse

    def arm(row):
        def trace(q):
            cells = [t for t in row["attempts"] if t["label"] == q]
            need([v["side"] for v in cells] == [-1, 1])
            need([v["key"] for v in cells] == row["alternatives"][q])
            return [[v["key"], v["detail"]["status"]] for v in cells]
        return dict(traces={q: trace(q) for q in row["readback"]["checked"]},
                    selected=row["readback"]["question"], peak_mm=row["peak_mm"],
                    rms=[row[name+"_delta"][1] for name in ("correct", "contrary")],
                    unlisted_mm=row["outside_harm_mm"])

    return dict(index=a["index"], size=n, original=a["original"], other=a["other"],
                ticks=tips, A=arm(a), B=arm(b))


def extract(root):
    records = []
    for batch in sorted(root.glob("batch*/VERIFIED.json")):
        opened = json.loads((batch.parent/"open.json").read_bytes())["objects"]
        for a, b in json.loads(batch.read_bytes()):
            name = "Study %02d %02d" % (a["index"], a["size"])
            records.append(pack(a, b, opened.pop(name)))
        need(not opened)
    need(len(records) == 144)
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("destination", type=Path)
    a = parser.parse_args()
    with a.destination.open("x", encoding="ascii", newline="\n") as f:
        f.write("[\n"+",\n".join(json.dumps(x, allow_nan=False, separators=(",", ":"))
                                  for x in extract(a.root))+"\n]\n")
