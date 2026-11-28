"""Export arm-blind final text from the closed transport record."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

from prepare import RAW, TRIAL, checked, pin, read, require, save


def key(slot):
    return "q_" + sha256(f"{RAW.name}/{slot}".encode()).hexdigest()[:12]


def export(transport):
    source = read(transport)
    plan = read(TRIAL)
    actual = source["slots"]
    slots = {row["slot"]: row for row in plan["slots"]}
    require(set(actual).issubset(slots), "unknown allocated slot")
    rows = []
    for slot, expected in slots.items():
        cell = actual.get(slot) or {}
        ref = cell.get("final_ref")
        final = checked(ref).read_text(encoding="utf8") if ref else None
        require(not cell or cell["case_id"] == expected["case_id"], "transport-case binding differs")
        rows.append({"blind_id": key(slot), "case_id": expected["case_id"], "final": final})
    return save(RAW / "audit" / "BLIND_FINALS.json", {
        "transport": pin(transport), "scoring_rules": plan["scoring_rules"],
        "slots": sorted(rows, key=lambda row: row["blind_id"]),
    })


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--transport", type=Path, default=RAW / "audit" / "TRANSPORT.json")
    args = cli.parse_args()
    print(export(args.transport))
