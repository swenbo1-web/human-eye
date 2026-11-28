"""Common paths and immutable evidence helpers for pair display entry 006."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parents[1]
CYCLE = "M6-PLUGIN-PAIR-DISPLAY-ENTRY-006"
RAW = Path("D:/HumanEye/runs") / CYCLE
BASE = "ee8faa2622a8cb5c0458164cb0ff0eb54758d37d"
CONTRACT = "eb7c0ab121a9da72e3e6e03c3f3ebd9fb2d1b13a:docs/M6_PLUGIN_PAIR_DISPLAY_ENTRY_006_TASK.md"
STOCK = RAW.parent / "M6-PLUGIN-NEAREST-ENTRY-002/candidate/PINS.json"
STOCK_PIN = "10b9f9f70c0d83d517ed064f1971015a661ae5aeaf64bef82b26602865b08f0f"
CANDIDATE = RAW / "candidate/PINS.json"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "sha256": digest, "bytes": path.stat().st_size}


def checked(ref):
    path = Path(ref["path"])
    current = pin(path)
    require(all(current[key] == ref[key] for key in ("bytes", "sha256")), f"Evidence changed at {path}")
    return path.resolve()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
    return pin(path)
