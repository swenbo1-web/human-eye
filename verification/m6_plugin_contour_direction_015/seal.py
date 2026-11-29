"""Seal the 015 experiment code, original runtime and private scoring receipts."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
spec = spec_from_file_location("direction_015_sealer", PRIOR)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-DIRECTION-015")
seal.INVENTORY = seal.RAW / "RAW_INVENTORY.json"
seal.INDEX = HERE / "EVIDENCE.json"
seal.CONTRACT = "ed10bed3d32d427cf72743d5bd86c544c3d86f54:docs/M6_PLUGIN_CONTOUR_DIRECTION_015_TASK.md"
seal.PARENT = "55c95e8c483ed54e77178c82086d31aa340eacc9"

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
