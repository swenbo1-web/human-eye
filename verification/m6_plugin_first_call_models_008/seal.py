"""Freeze experiment receipts, tracked reproduction code and stable raw artifacts."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-FIRST-CALL-MODELS-008")
PARENT = "b10aebe5cc139b5b7d245574098d8bfa5c0c339c"
CONTRACT = "7b91be76ec38ea888309e9086d0e5c8a4a6e6020:docs/M6_PLUGIN_FIRST_CALL_MODELS_008_TASK.md"
INVENTORY = RAW / "RAW_INVENTORY.json"
INDEX = HERE / "EVIDENCE.json"


def pin(path):
    resolved = path.resolve(strict=True)
    with resolved.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(resolved), "sha256": digest, "bytes": resolved.stat().st_size}


def records(root, exclude):
    entries = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or path.is_junction() or not path.is_file() or path == exclude:
            continue
        relative = path.relative_to(root)
        if ("__pycache__" in relative.parts
                or any(part.lower() in {"auth.json", "credentials.json", "auth.json.lock"} for part in relative.parts)):
            continue
        if path.resolve().is_relative_to(root.resolve()):
            entries.append({"relative": relative.as_posix(), **pin(path)})
    return entries


def save(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return pin(path)


def read(path):
    return json.loads(path.read_bytes())


def create(paths):
    files = records(RAW, INVENTORY)
    inventory = save(INVENTORY, {"cycle_id": RAW.name, "files": files, "entries": len(files),
                                 "file_bytes": sum(row["bytes"] for row in files),
                                 "scope": "stable local artifacts; auth material, junctions and symlinks excluded"})
    return save(INDEX, {"cycle_id": RAW.name, "parent": PARENT, "contract": CONTRACT,
                        "inventory": inventory, "source_files": records(HERE, INDEX),
                        "primary_evidence": {name: pin(RAW / name) for name in paths}})


def verify():
    index = read(INDEX)
    assert index["parent"] == PARENT and index["contract"] == CONTRACT and index["cycle_id"] == RAW.name
    assert index["inventory"] == pin(INVENTORY) and index["source_files"] == records(HERE, INDEX)
    for name, row in index["primary_evidence"].items():
        assert row == pin(RAW / name), name
    inventory = read(INVENTORY)
    assert inventory["files"] == records(RAW, INVENTORY)
    assert inventory["entries"] == len(inventory["files"])
    assert inventory["file_bytes"] == sum(row["bytes"] for row in inventory["files"])
    print({"count": inventory["entries"], "bytes": inventory["file_bytes"], "inventory": pin(INVENTORY)})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    opts = cli.parse_args()
    if opts.create:
        print(create(opts.create))
    verify()
