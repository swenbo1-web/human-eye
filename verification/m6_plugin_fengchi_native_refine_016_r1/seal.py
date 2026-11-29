"""Bind the R1 sources and private receipts to an immutable local index."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE_SEAL = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
spec = spec_from_file_location("fengchi_r1_sealer", BASE_SEAL)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1")
seal.INVENTORY = seal.RAW / "RAW_INVENTORY.json"
seal.INDEX = HERE / "EVIDENCE.json"
seal.CONTRACT = "89017770e9a0ea1e027d967ee82dbf0a6dd080f4:docs/M6_PLUGIN_FENGCHI_NATIVE_REFINE_016_R1_TASK.md"
seal.PARENT = "75086223f8312c129772fe7cd8ccbbdf59bce019"

base_records = seal.records


def records(root, excluded):
    return [row for row in base_records(root, excluded)
            if root != seal.RAW or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = records

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    args = parser.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
