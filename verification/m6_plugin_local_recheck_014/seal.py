"""Seal the 014 code and raw experiment receipts."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
spec = spec_from_file_location("local_recheck_014_sealer", PRIOR)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-RECHECK-014")
seal.INVENTORY = seal.RAW / "RAW_INVENTORY.json"
seal.INDEX = HERE / "EVIDENCE.json"
seal.CONTRACT = "817d6caa0b553e2389cfefd7b3379f3e9c15a536:docs/M6_PLUGIN_LOCAL_RECHECK_014_TASK.md"
seal.PARENT = "aeefd9a53f72b756135c805dceb2e6a9c027893b"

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
