"""Verify 047's frozen evidence and seal the appended recovery generations."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent / "m6_plugin_refine_user_direction_readback_047"
sys.path.insert(0, str(ORIGINAL))
from seal047 import ROOT, seal, stable_records

GENERATIONS = ("human_004", "human_005", "human_006", "human_006_support", "human_007", "human_008")
RECOVERY_PREFIXES = tuple(f"bench/{name}/" for name in GENERATIONS)
INVENTORY = ROOT / "bench/human_008/RECOVERY_INVENTORY.json"
INDEX = HERE / "EVIDENCE.json"


def original_evidence():
    index = seal.read(seal.INDEX)
    inventory = seal.read(seal.INVENTORY)
    if not (index["inventory"] == seal.pin(seal.INVENTORY)
            and index["source_files"] == stable_records(ORIGINAL, seal.INDEX)):
        raise ValueError("Original evidence index or source has changed")
    observed = [
        row for row in seal.records(ROOT, seal.INVENTORY)
        if not row["relative"].startswith(RECOVERY_PREFIXES)
    ]
    if inventory["files"] != observed:
        raise ValueError("Original artifact set differs outside the recovery generation")
    return seal.pin(seal.INDEX)


def current_entries():
    return [
        row for row in stable_records(ROOT, INVENTORY)
        if row["relative"].startswith(RECOVERY_PREFIXES)
        and row["relative"] != "bench/human_008/COMPLETION_CALLBACK.json"
    ]


def seal_generation(create):
    original = original_evidence()
    entries = current_entries()
    inventory = {
        "cycle_id": ROOT.name, "generations": GENERATIONS, "original_evidence": original,
        "files": entries, "count": len(entries), "file_bytes": sum(row["bytes"] for row in entries),
    }
    if create:
        seal.save(INVENTORY, inventory)
    if seal.read(INVENTORY) != {**inventory, "generations": list(GENERATIONS)}:
        raise ValueError("Recovery artifacts have changed")
    index = {"original_evidence": original, "inventory": seal.pin(INVENTORY),
             "source_files": stable_records(HERE, INDEX)}
    if create:
        seal.save(INDEX, index)
    if seal.read(INDEX) != index:
        raise ValueError("Recovery report or verification code has changed")
    print({"count": inventory["count"], "inventory": index["inventory"]})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true")
    seal_generation(cli.parse_args().create)
