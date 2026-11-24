"""Seal the frozen source, both gates, and the complete locally retained experiment receipts."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
CYCLE = "M6-SAME-FRAME-SCOPED-BATCH-034"


def relative_ref(path):
    path = path.resolve(strict=True)
    assert path.is_relative_to(HERE)
    with path.open("rb") as source:
        sha256 = hashlib.file_digest(source, "sha256").hexdigest()
    return {"path": path.relative_to(HERE).as_posix(), "bytes": path.stat().st_size,
            "sha256": sha256}


def write(path, value):
    with path.open("x", encoding="utf8", newline="\n") as output:
        json.dump(value, output, indent=2, ensure_ascii=False, allow_nan=False)
        output.write("\n")


def retained(path):
    relative = path.relative_to(PRIVATE)
    return (path.is_file() and path.suffix.lower() != ".pyc"
            and path.name != "RAW_EVIDENCE.json"
            and not (relative.parts[0] == "runtime" and "repo" in relative.parts))


def sources():
    allow = (".py", ".ps1", ".md", ".json", ".patch")
    ignore = {"HANDOFF.json", "EVIDENCE.json"}
    selected = {path for path in HERE.iterdir()
                if path.is_file() and path.suffix in allow and path.name not in ignore}
    if (HERE / "patches").is_dir():
        selected.update((HERE / "patches").glob("*.patch"))
    return sorted(selected)


def seal(receipts):
    selected = sorted(path for path in PRIVATE.rglob("*") if retained(path))
    raw_index = PRIVATE / "RAW_EVIDENCE.json"
    write(raw_index, {"cycle_id": CYCLE, "files": [relative_ref(path) for path in selected],
                      "runtime_repo_rule": "Generated Git copies are bound by each arm's BUILD.json."})
    write(HERE / "EVIDENCE.json",
          {"cycle_id": CYCLE, "sources_and_outputs": [relative_ref(path) for path in sources()],
           "stage_receipts": [relative_ref(path) for path in receipts],
           "raw_inventory": relative_ref(raw_index), "raw_file_count": len(selected)})
    print("sealed", len(selected), "local raw artifacts")


def verify():
    evidence = json.loads((HERE / "EVIDENCE.json").read_bytes())
    raw = evidence["raw_inventory"]
    refs = json.loads((HERE / raw["path"]).read_bytes())["files"]
    assert len(refs) == evidence["raw_file_count"]
    assert len({row["path"] for row in refs}) == len(refs)
    for row in [raw, *evidence["sources_and_outputs"], *evidence["stage_receipts"], *refs]:
        assert relative_ref(HERE / row["path"]) == row, row["path"]
    print("verified", len(refs), "local raw SHA-256 digests and committed evidence")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("receipt", nargs="*", type=Path)
    args = parser.parse_args()
    if args.verify:
        verify()
    else:
        seal(args.receipt)
