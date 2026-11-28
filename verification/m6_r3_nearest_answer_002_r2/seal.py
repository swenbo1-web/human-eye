"""Seal R2 raw evidence without mixing files from the two earlier attempts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from freeze import BASE, CONTRACT, HERE, RAW, file_pin, read, save, verify

INVENTORY = RAW / "RAW_INVENTORY.json"


def raw_files():
    rows = {}
    for path in sorted(RAW.rglob("*")):
        if path == INVENTORY or not path.is_file():
            continue
        pin = file_pin(path)
        if not Path(pin["path"]).is_relative_to(RAW.resolve()):
            raise ValueError(f"file outside R2 root: {path}")
        rows[path.relative_to(RAW).as_posix()] = {k: pin[k] for k in ("bytes", "sha256")}
    return rows


def seal():
    rows = raw_files()
    return save(INVENTORY, {"files": rows, "count": len(rows),
                            "bytes": sum(r["bytes"] for r in rows.values())})


def verify_inventory():
    r = read(INVENTORY)
    if raw_files() != r["files"]:
        raise ValueError("R2 raw evidence changed")
    return {**file_pin(INVENTORY), "file_count": r["count"]}


def index(selected_path):
    selected = read(selected_path)
    inv = read(INVENTORY)
    scope = read(RAW / "SCOPE.json")
    artifacts = {
        tag: {"path": (RAW / rel).as_posix(), **inv["files"][rel]}
        for tag, rel in selected["artifacts"].items()
    }
    history = {k: verify(pin) for k, pin in scope["historical"].items()}
    with (HERE / "EVIDENCE.json").open("x", encoding="utf8", newline="\n") as out:
        json.dump({"cycle_id": RAW.name, "parent": BASE, "contract": CONTRACT,
                   "disposition": selected["disposition"], "raw": {**file_pin(INVENTORY), "count": inv["count"]},
                   "artifacts": artifacts, "historical_attempts_separate": history},
                  out, ensure_ascii=False, indent=2)
        out.write("\n")
    return file_pin(HERE / "EVIDENCE.json")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("seal", "verify", "index"))
    p.add_argument("--refs", type=Path)
    args = p.parse_args()
    print(seal() if args.action == "seal" else verify_inventory() if args.action == "verify" else index(args.refs))

