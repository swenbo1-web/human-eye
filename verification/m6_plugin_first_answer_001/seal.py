"""Index the sealed study's local evidence and verify it against the file bytes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from study import BASE, CONTRACT, HERE, RAW, pin, read, save, verify


INVENTORY = RAW / "RAW_INVENTORY.json"
INDEX = HERE / "EVIDENCE.json"
KEY_FILES = (
    "SCOPE.json", "SCORING_RULES.json",
    "TRIAL_PLAN.json", "TRIAL_PLAN_002.json", "TRIAL_RECOVERY_CHECK.json",
    "fixtures/FREEZE.json", "fixtures/recovery_001/FREEZE.json",
    "relay/QUALIFICATION.json", "runtime/qualification_003/RESULT.json",
    "PREFLIGHT_RUN_GATE.json", "PREFLIGHT_RUN_GATE_002.json",
    "runtime/preflight_001/SEALED_ANSWERS.json", "runtime/preflight_002/SEALED_ANSWERS.json",
    "PREFLIGHT_ASSESSMENT.json", "audit/PREFLIGHT_AUDIT_002.json", "FORMAL_RUN_GATE.json",
    "runtime/formal_001/SEALED_ANSWERS.json", "runtime/RUNTIME_SUMMARY.json",
    "evaluation/BLIND_FINALS.json", "evaluation/TIMELINES_PRIVATE.json",
    "evaluation/BLIND_TEXT_REVIEW.json", "evaluation/BLIND_REVIEW.json",
    "evaluation/VERDICT.json", "evaluation/COST.json", "audit/FINAL_AUDIT.json",
    "audit/APP_RELAY_ITEM_RECONCILIATION.json",
)


def enumerate_raw():
    return sorted(p for p in RAW.rglob("*") if p.is_file() and p != INVENTORY)


def create():
    paths = enumerate_raw()
    files = [dict(pin(p), relative_path=p.relative_to(RAW).as_posix()) for p in paths]
    raw_ref = save(INVENTORY, {
        "cycle_id": RAW.name, "count": len(files),
        "bytes": sum(f["bytes"] for f in files), "files": files,
    })
    keys = {name: pin(RAW / name) if (RAW / name).is_file() else None for name in KEY_FILES}
    sources = [{"relative_path": p.relative_to(HERE).as_posix(), **pin(p)}
               for p in sorted(HERE.rglob("*.py"))]
    with INDEX.open("x", encoding="utf8", newline="\n") as target:
        json.dump({
            "cycle_id": RAW.name, "parent": BASE, "contract": CONTRACT,
            "inventory": raw_ref, "keys": keys, "scripts": sources,
            "report": pin(HERE / "REPORT.md"),
        }, target, ensure_ascii=False, indent=2)
        target.write("\n")


def validate():
    index = read(INDEX)
    verify(index["inventory"])
    inventory = read(INVENTORY)
    listed = inventory["files"]
    actual_paths = [p.relative_to(RAW).as_posix() for p in enumerate_raw()]
    if ([x["relative_path"] for x in listed] != actual_paths or inventory["count"] != len(actual_paths)
            or inventory["bytes"] != sum(x["bytes"] for x in listed)):
        raise ValueError("raw path set or recorded totals differ")
    for ref in [*listed, *index["scripts"], index["report"], *filter(None, index["keys"].values())]:
        verify(ref)
    print(json.dumps({"files_verified": len(listed), "bytes": inventory["bytes"],
                      "inventory_sha256": index["inventory"]["sha256"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true")
    if parser.parse_args().create:
        create()
    validate()
