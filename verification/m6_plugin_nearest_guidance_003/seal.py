"""Seal the fixed local evidence after all planned slots end."""
from __future__ import annotations

import argparse

from prepare import BASE, CONTRACT, HERE, RAW, checked, pin, read, require, save

INDEX = HERE / "EVIDENCE.json"
INVENTORY = RAW / "RAW_INVENTORY.json"


def files_at(path, excluding):
    return sorted(file for file in path.rglob("*") if file.is_file() and file != excluding
                  and "__pycache__" not in file.parts)


def seal(critical_keys):
    raw = [dict(pin(p), relative_path=p.relative_to(RAW).as_posix()) for p in files_at(RAW, INVENTORY)]
    inventory = save(INVENTORY, {"cycle_id": RAW.name, "files": raw,
                                 "count": len(raw), "bytes": sum(p["bytes"] for p in raw)})
    source = [dict(pin(p), relative_path=p.relative_to(HERE).as_posix()) for p in files_at(HERE, INDEX)]
    index = save(INDEX, {"cycle_id": RAW.name, "base": BASE, "contract": CONTRACT, "inventory": inventory,
                       "sources": source, "critical": {k: pin(RAW / k) for k in critical_keys}})
    return index


def verify():
    index = read(INDEX)
    inventory = read(checked(index["inventory"]))
    raw = inventory["files"]
    require([p.relative_to(RAW).as_posix() for p in files_at(RAW, INVENTORY)] == [r["relative_path"] for r in raw]
            and inventory["count"] == len(raw) and inventory["bytes"] == sum(p["bytes"] for p in raw),
            "sealed original file set or totals differ")
    for p in [*raw, *index["sources"], *index["critical"].values()]:
        checked(p)
    print({"source_files": len(index["sources"]), "raw_verified": len(raw), "inventory": index["inventory"]})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    opts = cli.parse_args()
    if opts.create:
        seal(opts.create)
    verify()
