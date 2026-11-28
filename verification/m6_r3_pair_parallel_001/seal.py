"""Seal this experiment's private raw files and the tracked audit index."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001")
RAW_INDEX = RAW / "RAW_INVENTORY.json"


def pin(path):
    with path.open("rb") as handle:
        digest = file_digest(handle, "sha256").hexdigest()
    return {"bytes": path.stat().st_size, "sha256": digest}


def write_new(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def inventory():
    return {
        p.relative_to(RAW).as_posix(): pin(p)
        for p in sorted(RAW.rglob("*"))
        if p.is_file() and p != RAW_INDEX
    }


def seal():
    rows = inventory()
    write_new(RAW_INDEX, {"relative_to": RAW.as_posix(), "files": rows,
                          "count": len(rows), "total_bytes": sum(row["bytes"] for row in rows.values())})
    return {"path": RAW_INDEX.as_posix(), "file_count": len(rows), **pin(RAW_INDEX)}


def check():
    index = json.loads(RAW_INDEX.read_bytes())
    if inventory() != index["files"]:
        raise ValueError("raw evidence added, absent or altered")
    return {"path": RAW_INDEX.as_posix(), "file_count": index["count"], **pin(RAW_INDEX)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("seal", "verify"))
    args = parser.parse_args()
    print(json.dumps(seal() if args.action == "seal" else check(), ensure_ascii=False))


if __name__ == "__main__":
    main()

