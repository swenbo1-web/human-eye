"""Seal the 013 study evidence and verify immutable local receipts."""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
spec = importlib.util.spec_from_file_location("contour_evidence_013_sealer", PRIOR)
seal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013")
seal.INVENTORY = seal.RAW / "RAW_INVENTORY.json"
seal.INDEX = HERE / "EVIDENCE.json"
seal.CONTRACT = "0c02b877981033f5bda4a079586950abb2d6e2db:docs/M6_PLUGIN_CONTOUR_EVIDENCE_013_TASK.md"
seal.PARENT = "43e8a77a67dcb5aee63720835f2931938a67697f"

all_records = seal.records


def sources(root, excluded):
    return [row for row in all_records(root, excluded)
            if root != seal.RAW or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = sources


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
