"""Seal and verify 012 private evidence and the fixed local handoff."""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
spec = importlib.util.spec_from_file_location("contour_edge_012_sealer", PRIOR)
seal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012")
seal.INVENTORY = seal.RAW / "RAW_INVENTORY.json"
seal.INDEX = HERE / "EVIDENCE.json"
seal.CONTRACT = "456bbae578ee06721a88b9eeec34c6fbd2e7c1d1:docs/M6_PLUGIN_CONTOUR_EDGE_012_TASK.md"
seal.PARENT = "06f59aa5769436bc8428e4a9a70c2ff08f7a2807"

all_records = seal.records


def study_records(root, excluded):
    # The unused formal runner draft and post-seal planning receipt are separate.
    return [row for row in all_records(root, excluded) if
            (root != seal.HERE or row["relative"] != "model_evidence.py") and
            (root != seal.RAW or row["relative"] != "coordination/CALLBACK_RECEIPT.json")]


seal.records = study_records


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
