"""Seal and verify local artifacts for the frozen 006 implementation."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare import BASE, CONTRACT, CYCLE, HERE, RAW, checked, pin, read, require, save


INDEX = HERE / "EVIDENCE.json"
INVENTORY = RAW / "RAW_INVENTORY.json"


def members(root, exclude):
    return sorted(p for p in root.rglob("*")
                  if p.is_file() and p != exclude and "__pycache__" not in p.relative_to(root).parts)


def entries(root, exclude):
    return [dict(pin(p), relative_path=p.relative_to(root).as_posix()) for p in members(root, exclude)]


def seal(paths):
    records = entries(RAW, INVENTORY)
    inventory = save(INVENTORY, {"cycle_id": CYCLE, "count": len(records),
                                 "bytes": sum(row["bytes"] for row in records), "files": records})
    critical = {}
    for name in paths:
        item = (RAW / name).resolve(strict=True)
        require(item.is_relative_to(RAW.resolve()), f"Receipt outside 006: {name}")
        critical[name] = pin(item)
    save(INDEX, {"cycle_id": CYCLE, "base": BASE, "contract": CONTRACT, "inventory": inventory,
                 "critical": critical, "sources": entries(HERE, INDEX)})


def verify():
    index = read(INDEX)
    inv = read(checked(index["inventory"]))
    require(index["cycle_id"] == inv["cycle_id"] == CYCLE and index["base"] == BASE
            and index["contract"] == CONTRACT, "Index bound to another batch")
    require(inv["count"] == len(inv["files"]) and inv["bytes"] == sum(row["bytes"] for row in inv["files"]),
            "Raw evidence inventory totals differ")
    for records, root, exclude in [(inv["files"], RAW, INVENTORY), (index["sources"], HERE, INDEX)]:
        expected = [p.relative_to(root).as_posix() for p in members(root, exclude)]
        require([row["relative_path"] for row in records] == expected, f"Evidence set differs in {root}")
        for row in records:
            require(checked(row) == (root / row["relative_path"]).resolve(), "Stored path does not match index")
    for name, ref in index["critical"].items():
        require(checked(ref) == (RAW / name).resolve(), "Critical receipt escaped its indexed path")
    print({"raw_verified": inv["count"], "raw_bytes": inv["bytes"], "tracked_evidence": len(index["sources"]),
           "inventory": pin(INVENTORY)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    args = parser.parse_args()
    if args.create:
        seal(args.create)
    verify()
