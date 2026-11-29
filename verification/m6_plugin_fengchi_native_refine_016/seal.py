"""Seal the live and independent 016 diagnostics without copying private assets to Git."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
spec = spec_from_file_location("fengchi_016_sealer", PRIOR)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016")
seal.INVENTORY = seal.RAW / "RAW_INVENTORY.json"
seal.INDEX = HERE / "EVIDENCE.json"
seal.CONTRACT = "669ccb5261f99daedbe914f012ab2329f1be2b25:docs/M6_PLUGIN_FENGCHI_NATIVE_REFINE_016_TASK.md"
seal.PARENT = "86396d2e5451c2fcb4dcbff9f272b4a8f99d4577"

prior_records = seal.records


def records(root, excluded):
    return [row for row in prior_records(root, excluded)
            if root != seal.RAW or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = records

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    args = parser.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
