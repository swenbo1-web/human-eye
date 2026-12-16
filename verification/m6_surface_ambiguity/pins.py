"""Validate the released inputs and optionally materialize repeat locks.

No solver, Blender host, activation or network. A failed source check produces
no new directory. A successful check is about file identity only.
"""
from hashlib import sha256
from pathlib import Path
import argparse
import json

HERE = Path(__file__).resolve().parent
PIN = "f635a72ba4281a2644a299db65648e43bdbf1c469ca71b2fdd38625c465341ef"


def clean(p):
    return p.read_bytes().replace(b"\r\n", b"\n")


def load():
    raw = clean(HERE/"LOCKS.json")
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("lock index mismatch")
    locks = json.loads(raw)
    paths = set()
    n = 0
    for record in locks.values():
        pins, = (record[k] for k in ("method", "files", "scripts") if k in record)
        for rel, digest in pins.items():
            path = (HERE/rel).resolve(strict=True)
            if not path.is_relative_to(HERE.parents[1]) or sha256(clean(path)).hexdigest() != digest:
                raise ValueError("source mismatch: "+rel)
            paths.add(path)
            n += 1
    return locks, dict(experiment_locks=len(locks), file_checks=n, distinct_files=len(paths))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    locks, result = load()
    if args.out is not None:
        args.out.mkdir(exist_ok=False)
        for name, record in locks.items():
            with (args.out/(name+".json")).open("x", encoding="ascii") as f:
                json.dump(record, f, sort_keys=True, indent=2, allow_nan=False)
    print(json.dumps(result))
