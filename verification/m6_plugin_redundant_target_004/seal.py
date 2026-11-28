"""Pin the isolated worktree artifacts and all original local evidence."""
from __future__ import annotations

import argparse

from freeze_controls import BASE, CONTRACT, HERE, RAW, checked, pin, read, require, save

INDEX = HERE / "EVIDENCE.json"
INVENTORY = RAW / "RAW_INVENTORY.json"


def files_at(path, excluding):
    return sorted(p for p in path.rglob("*") if p.is_file() and p != excluding and "__pycache__" not in p.parts)


def create(critical):
    files = [dict(pin(p), relative_path=p.relative_to(RAW).as_posix()) for p in files_at(RAW, INVENTORY)]
    inventory = save(INVENTORY, {"cycle_id": RAW.name, "files": files, "count": len(files),
                                 "bytes": sum(p["bytes"] for p in files)})
    sources = [dict(pin(p), relative_path=p.relative_to(HERE).as_posix()) for p in files_at(HERE, INDEX)]
    return save(INDEX, {"cycle_id": RAW.name, "base": BASE, "contract": CONTRACT, "inventory": inventory,
                       "sources": sources, "critical": {key: pin(RAW / key) for key in critical}})


def verify():
    index = read(INDEX)
    report = read(checked(index["inventory"]))
    files = report["files"]
    require([p.relative_to(RAW).as_posix() for p in files_at(RAW, INVENTORY)] == [f["relative_path"] for f in files]
            and report["count"] == len(files) and report["bytes"] == sum(f["bytes"] for f in files),
            "artifact paths or totals differ")
    for ref in [*files, *index["sources"], *index["critical"].values()]:
        checked(ref)
    print({"verified_raw_files": len(files), "source_files": len(index["sources"]), "inventory": index["inventory"]})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        create(args.create)
    verify()
