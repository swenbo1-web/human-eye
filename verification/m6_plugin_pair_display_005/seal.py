"""Verify hashes for the fixed pair-display sources and private receipts."""
from __future__ import annotations

import argparse

from prepare import BASE, CONTRACT, HERE, RAW, checked, pin, read, require, save

INDEX = HERE / "EVIDENCE.json"
INVENTORY = RAW / "RAW_INVENTORY.json"


def files(path, except_file):
    return sorted(p for p in path.rglob("*") if p.is_file() and p != except_file and "__pycache__" not in p.parts)


def archive(critical):
    raw = [dict(pin(p), relative_path=p.relative_to(RAW).as_posix()) for p in files(RAW, INVENTORY)]
    inventory = save(INVENTORY, {"cycle_id": RAW.name, "files": raw, "count": len(raw),
                                 "bytes": sum(entry["bytes"] for entry in raw)})
    sources = [dict(pin(p), relative_path=p.relative_to(HERE).as_posix()) for p in files(HERE, INDEX)]
    return save(INDEX, {"cycle_id": RAW.name, "base": BASE, "contract": CONTRACT, "inventory": inventory,
                       "sources": sources, "critical": {k: pin(RAW / k) for k in critical}})


def verify():
    index = read(INDEX)
    contents = read(checked(index["inventory"]))
    refs = contents["files"]
    require(contents["count"] == len(refs) and contents["bytes"] == sum(r["bytes"] for r in refs)
            and [p.relative_to(RAW).as_posix() for p in files(RAW, INVENTORY)] == [r["relative_path"] for r in refs],
            "raw evidence set differs")
    for ref in [*refs, *index["sources"], *index["critical"].values()]:
        checked(ref)
    print({"raw_verified": len(refs), "source_files": len(index["sources"]), "inventory": index["inventory"]})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        archive(args.create)
    verify()
