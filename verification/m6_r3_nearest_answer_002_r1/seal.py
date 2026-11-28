"""Seal only the supplementary R1 raw evidence; keep 002 independently pinned."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from freeze import BASE, CONTRACT, HERE, RAW, file_pin, read, save, verify

INVENTORY = RAW / "RAW_INVENTORY.json"


def raw_rows():
    rows = {}
    for path in sorted(RAW.rglob("*")):
        if path == INVENTORY or not path.is_file():
            continue
        pin = file_pin(path)
        if not Path(pin["path"]).is_relative_to(RAW.resolve()):
            raise ValueError("raw path resolves outside the R1 tree")
        rows[path.relative_to(RAW).as_posix()] = {k: pin[k] for k in ("bytes", "sha256")}
    return rows


def seal():
    rows = raw_rows()
    return save(INVENTORY, {"files": rows, "count": len(rows),
                            "bytes": sum(r["bytes"] for r in rows.values())})


def check():
    r = read(INVENTORY)
    if raw_rows() != r["files"]:
        raise ValueError("raw evidence added, modified, or removed")
    return {**file_pin(INVENTORY), "files": r["count"]}


def index(references):
    inventory = read(INVENTORY)
    refs = {}
    for label, path in read(references)["artifact_paths"].items():
        refs[label] = {"path": (RAW / path).as_posix(), **inventory["files"][path]}
    scope = read(RAW / "SCOPE.json")
    prior = {k: verify(scope[k]) for k in ("original_raw_inventory", "original_session_attempts_separate",
                                         "original_ordinary_gate", "original_question_plan")}
    path = HERE / "EVIDENCE.json"
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump({"cycle_id": scope["cycle_id"], "contract": CONTRACT, "parent": BASE,
                   "R1": {**file_pin(INVENTORY), "private_file_count": inventory["count"]},
                   "artifacts": refs, "prior_002_separate": prior,
                   "disposition": read(references)["disposition"]}, out, ensure_ascii=False, indent=2)
        out.write("\n")
    return file_pin(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("seal", "verify", "index"))
    parser.add_argument("--references", type=Path)
    args = parser.parse_args()
    print(seal() if args.action == "seal" else check() if args.action == "verify" else index(args.references))

