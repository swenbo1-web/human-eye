"""Index and verify the isolated candidate and qualification artifacts."""
from __future__ import annotations

import argparse

from prepare import BASE, CONTRACT, HERE, RAW, checked, pin, read, require, save

INDEX = HERE / "EVIDENCE.json"
INVENTORY = RAW / "RAW_INVENTORY.json"


def raw_files():
    return sorted(p for p in RAW.rglob("*") if p.is_file() and p != INVENTORY)


def create(critical):
    files = [dict(pin(p), relative_path=p.relative_to(RAW).as_posix()) for p in raw_files()]
    raw = save(INVENTORY, {
        "cycle_id": RAW.name, "files": files, "count": len(files), "bytes": sum(f["bytes"] for f in files),
    })
    source = [dict(pin(p), relative_path=p.relative_to(HERE).as_posix())
              for p in sorted(HERE.rglob("*")) if p.is_file() and p != INDEX
              and "__pycache__" not in p.parts]
    save(INDEX, {"cycle_id": RAW.name, "contract": CONTRACT, "parent": BASE,
                 "inventory": raw, "source": source, "critical": {p: pin(RAW / p) for p in critical}})


def verify():
    index = read(INDEX)
    contents = read(checked(index["inventory"]))
    files = contents["files"]
    require(contents["count"] == len(files)
            and contents["bytes"] == sum(row["bytes"] for row in files)
            and [row["relative_path"] for row in files] == [p.relative_to(RAW).as_posix() for p in raw_files()],
            "raw files or totals differ from the seal")
    for ref in [*files, *index["source"], *index["critical"].values()]:
        checked(ref)
    print(f"Verified {len(files)} raw files and {len(index['source'])} source artifacts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+", metavar="RAW_RELATIVE_KEY")
    args = parser.parse_args()
    if args.create:
        create(args.create)
    verify()
